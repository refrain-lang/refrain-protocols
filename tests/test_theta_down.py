"""Behaviour gates for theta_down.refrain, run on BOTH evaluator backends.

Theta (4-7 Hz) is the single thing the feedback follows: a tone that grows as
the theta envelope falls below its threshold, a de-bounce-only reward on
`below(theta, threshold)`, the EMG and high-beta mutes from smr_consolidated,
and an eye-movement guard so a blink is not scored as a theta rise and, since
1.1.0, does not move the tone either (it holds it; needs Refrain 0.29).

These tests drive the real evaluator with authored synthetic EEG (sinusoids at
5.5 Hz, 14 Hz and 25 Hz plus low white noise, amplitudes switched per
segment; the blink is a 100 uV, 0.3 s sin^2 bump) and read the per-sample
recorded streams. A sinusoid's envelope is its amplitude, so each segment's
answer is known before the engine runs. They test code behaviour, not anything
about a person.

The structural fuzz gate cannot see this file (a `band_envelope` reward has no
SOS for the fuzzer to classify; see test_smr_spindle.py's docstring), so these
are its behavioural gates.
"""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import numpy as np
import pytest

refrain = pytest.importorskip("refrain")
from refrain.amp_profile import load_amp_profile  # noqa: E402
from refrain.eval_ import Evaluator  # noqa: E402
from refrain.ir_json import ir_to_json_obj  # noqa: E402
from refrain.resolver import resolve  # noqa: E402

from test_declared_latency import _chain, _floor_violation, _num  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "protocols" / "eeg" / "theta_down.refrain"
_PROFILES = Path(refrain.__file__).parent / "amp_profiles"
Q21 = load_amp_profile(str(_PROFILES / "q21.json"))
BRAINBIT = load_amp_profile(str(_PROFILES / "brainbit_flex.json"))
FS = 250
CHUNK = 25  # 100 ms, as the recorder pushes
CHANS = tuple(sorted(BRAINBIT.channel_names()))
SITE = [c.upper() for c in CHANS].index("CZ")
WARMUP_S = 120
SEED_WINDOW_S = 60


def _backends() -> list:
    return [
        "python",
        pytest.param(
            "rust",
            marks=pytest.mark.skipif(
                importlib.util.find_spec("refrain_core") is None,
                reason="refrain_core wheel not built (build with maturin, as CI does)",
            ),
        ),
    ]


def _ir(amp=BRAINBIT, **bindings):
    return resolve(refrain.parse_file(str(PATH)), amp, bindings=bindings or None)


def _signal(segments, seed: int = 0) -> np.ndarray:
    """Concatenate (seconds, smr_uv, theta_uv, hbeta_uv) segments at FS.

    Phase runs continuously across segments so a switch changes amplitude
    only. Low white noise (0.3 uV) keeps every band non-degenerate.
    """
    rng = np.random.default_rng(seed)
    parts, n0 = [], 0
    for seconds, smr, theta, hbeta in segments:
        n = int(round(seconds * FS))
        t = (n0 + np.arange(n)) / FS
        parts.append(
            smr * np.sin(2 * np.pi * 14.0 * t)
            + theta * np.sin(2 * np.pi * 5.5 * t)
            + hbeta * np.sin(2 * np.pi * 25.0 * t)
            + rng.normal(0.0, 0.3, n)
        )
        n0 += n
    return np.concatenate(parts)


def _run(
    ir, x: np.ndarray, backend: str, *, skip_warmup: bool = False, controls=None, fine=None,
    schedule=None,
) -> dict:
    """Push `x` on Cz; return each recorded stream, concatenated, one value per sample.

    Chunks are 100 ms, as the recorder pushes, except inside `fine` (start_s,
    end_s), where they are one sample: inhibit taps and `muted` are reported
    once per chunk (and so is `held`), so that is where they are read sample
    by sample. Outside it
    such a tap is the chunk's last value repeated. `_state` is the evaluator
    state each sample was processed in. `schedule` maps a time in seconds to
    `{control: value}`, written with `set_control` before that sample's chunk.
    """
    ev = Evaluator.live(
        ir, sample_rate_hz=float(FS), channel_names=CHANS,
        backend=backend, record_streams=True,
    )
    for name, value in (controls or {}).items():
        ev.set_control(name, value)
    ev.start(skip_warmup=skip_warmup)
    X = np.zeros((len(x), len(CHANS)))
    X[:, SITE] = x
    a, b = (int(fine[0] * FS), int(fine[1] * FS)) if fine else (-1, -1)
    pending = sorted((int(t * FS), c) for t, c in (schedule or {}).items())
    out: dict[str, list] = {}
    states: list[str] = []
    k = 0
    while k + CHUNK <= len(x) or (a <= k < b):
        step = 1 if a <= k < b else CHUNK
        while pending and pending[0][0] <= k:
            for name, value in pending.pop(0)[1].items():
                ev.set_control(name, value)
        states += [ev.state] * step
        ev.step_chunk(X[k: k + step])
        for key, v in ev.last_streams().items():
            out.setdefault(key, []).append(np.asarray(v, dtype=float))
        for key, v in ev.last_taps().items():
            if key.startswith("inhibit/") or key in ("muted", "held"):
                out.setdefault(key, []).append(np.full(step, float(bool(v))))
        k += step
    streams = {k: np.concatenate(v) for k, v in out.items()}
    streams["_state"] = states
    streams["_seeds"] = ev.seed_report()
    return streams


def _window(streams: dict, start_s: float, end_s: float) -> dict:
    a, b = int(start_s * FS), int(end_s * FS)
    return {k: v[a:b] for k, v in streams.items() if isinstance(v, np.ndarray)}


# The run every behaviour test shares: the declared 2-minute warm-up at a
# middling level (theta 3 uV), which seeds the baseline-style threshold (the
# default) at about 3 uV, then a run segment. High-beta drops after the warm-up
# so the high-beta mute - a 95th percentile of the warm-up - never trips, and
# the EMG guard is off: on white noise its percentile mute fires on about a
# quarter of samples (measured), zeroing the tone for reasons not under test.
WARMUP = (WARMUP_S, 5.0, 3.0, 1.5)


def _session(run_segments, backend, *, blink_at=None, blink_uv=0.0, fine=None, **bindings):
    x = _signal([WARMUP, *run_segments])
    if blink_at is not None and blink_uv:
        n = int(0.3 * FS)
        at = int(blink_at * FS)
        x[at: at + n] += blink_uv * np.sin(np.pi * np.arange(n) / n) ** 2
    ir = _ir(artifact_guard="off", **bindings)
    s = _run(ir, x, backend, fine=fine)
    assert s["_state"][WARMUP_S * FS] == "run"
    return s


# --------------------------------------------------------------------------
# structure
# --------------------------------------------------------------------------
@pytest.mark.parametrize("backend", _backends())
def test_resolves_and_steps_on_both_backends(backend):
    # A research amp (linked ears) and a consumer amp (device reference): the
    # montage reads amp.reference, so both must resolve with no bindings.
    for amp in (Q21, BRAINBIT):
        ir = resolve(refrain.parse_file(str(PATH)), amp)
        chans = tuple(sorted(amp.channel_names()))
        ev = Evaluator.live(ir, sample_rate_hz=float(FS), channel_names=chans, backend=backend)
        ev.start(skip_warmup=True)
        rng = np.random.default_rng(7)
        for _ in range(20):
            ev.step_chunk(rng.normal(0, 10, size=(CHUNK, len(chans))))
        assert ev.state == "run"


def test_declared_latency_meets_floor():
    ir = ir_to_json_obj(_ir(Q21))
    want = {"theta_envelope": 400.0, "high_beta_envelope": 320.0, "emg_envelope": 50.0}
    envelopes = {
        n for n, d in ir["derives"].items() if _chain(d["expression"])[0] == ["band_envelope"]
    }
    assert envelopes == set(want)
    for derive, ms in want.items():
        _, call = _chain(ir["derives"][derive]["expression"])
        args = {a["name"]: a["value"] for a in call["args"] if a["name"]}
        assert _num(args["latency"]) == ms, derive
        lo, hi = (_num(e) for e in args["band"]["elements"])
        assert _num(args["latency"]) >= 1000.0 / (hi - lo), derive
        assert _floor_violation(call) is None, derive


def test_chime_is_unbound():
    # One sound: a de-bounce-only reward is held most of the time, so a chime
    # on it would be a buzzer (the argument in smr_consolidated's `output`).
    ir = ir_to_json_obj(_ir(Q21))
    assert "audio_chime" not in ir["output"]
    gain = ir["output"]["audio_gain"]
    assert (gain["node"], gain["field_path"]) == ("reward_field", "continuous")


# --------------------------------------------------------------------------
# the tone follows theta, and only theta
# --------------------------------------------------------------------------
@pytest.mark.parametrize("backend", _backends())
def test_tone_rises_when_theta_falls(backend):
    s = _session([(10.0, 5.0, 1.5, 0.5), (10.0, 5.0, 6.0, 0.5)], backend)
    # Skip the first second of each segment: the envelope's own delay.
    low = _window(s, WARMUP_S + 1, WARMUP_S + 10)
    high = _window(s, WARMUP_S + 11, WARMUP_S + 20)
    gain_low, gain_high = low["output/audio_gain"].mean(), high["output/audio_gain"].mean()
    assert gain_low - gain_high >= 0.3, (gain_low, gain_high)
    assert (low["reward.event.holds"] > 0.5).mean() >= 0.80
    assert (high["reward.event.holds"] > 0.5).mean() <= 0.10


@pytest.mark.parametrize("backend", _backends())
def test_smr_level_does_not_move_the_tone(backend):
    s = _session([(10.0, 5.0, 2.0, 0.5), (10.0, 15.0, 2.0, 0.5)], backend)
    before = _window(s, WARMUP_S + 1, WARMUP_S + 10)["output/audio_gain"].mean()
    after = _window(s, WARMUP_S + 11, WARMUP_S + 20)["output/audio_gain"].mean()
    assert abs(after - before) < 0.05, (before, after)


@pytest.mark.parametrize("backend", _backends())
def test_baseline_threshold_comes_from_the_warmup_and_holds(backend):
    ir = _ir(threshold_style="baseline")
    j = ir_to_json_obj(ir)
    assert j["session"]["phases"][0]["name"] == "warmup"
    assert j["session"]["phases"][0]["duration_ms"] == WARMUP_S * 1000
    default = _num(j["controls"]["theta_threshold_uv"]["default"])
    pct = _num(j["controls"]["theta_reward_rate"]["default"])
    # Theta envelope about 4 uV through the warm-up, then the same signal for a
    # minute of run - long enough that a rolling threshold would have moved.
    s = _run(ir, _signal([(WARMUP_S + 60, 5.0, 4.0, 1.5)], seed=3), backend)
    run_at = s["_state"].index("run")
    assert run_at == WARMUP_S * FS, "warm-up did not end where declared"
    seed_from = run_at - SEED_WINDOW_S * FS
    want = float(np.percentile(s["theta_envelope"][seed_from:run_at], pct))
    got = float(s["theta_t"][run_at])
    assert got != pytest.approx(default), "theta_t is still the literal default"
    assert got == pytest.approx(want, rel=0.30), (got, want)
    held = s["theta_t"][run_at:]
    assert len(held) == 60 * FS
    assert held.max() - held.min() < 1e-9, "theta_t moved during the run phase"


# A warm-up whose last minute ramps the band from 1 to 6 uV in 2 s steps, so
# its envelope is spread close to evenly over that range: neighbouring
# percentiles ten points apart differ by 10-30%, the 30th and 90th about
# twofold. The test above uses a near-stationary warm-up, where every
# percentile is close.
SPREAD_LEVELS_UV = tuple(np.linspace(1.0, 6.0, SEED_WINDOW_S // 2))
SEED_PCT_TOL = 0.02


def spread_warmup(band: str) -> np.ndarray:
    """(seconds, smr_uv, theta_uv, hbeta_uv) segments; `band` is "smr" or "theta"."""
    def seg(seconds, level):
        return (seconds, level, 3.0, 1.5) if band == "smr" else (seconds, 5.0, level, 1.5)
    head = seg(WARMUP_S - SEED_WINDOW_S, 3.0)
    return _signal([head, *(seg(2, a) for a in SPREAD_LEVELS_UV), seg(10, 3.0)], seed=3)


def assert_reward_setting_sets_the_seeded_threshold(ir, envelope, threshold, setting, backend):
    """The reward-rate setting is the percentile the held threshold is seeded at.

    At the default it lands on that percentile of the warm-up's last minute
    within 2% (the engine computes it exactly; on this warm-up a percentile ten
    points away is at least 10% off, so a wrong one cannot pass), and moving the
    setting moves the seed in the same direction.
    """
    band = "smr" if envelope.startswith("smr") else "theta"
    x = spread_warmup(band)
    default = _num(ir_to_json_obj(ir)["controls"][setting]["default"])
    seeds = {}
    for pct in (30.0, default, 90.0):
        s = _run(ir, x, backend, controls={setting: pct})
        run_at = s["_state"].index("run")
        env = s[envelope][run_at - SEED_WINDOW_S * FS: run_at]
        want = float(np.percentile(env, pct))
        got = float(s[threshold][run_at])
        assert got == pytest.approx(want, rel=SEED_PCT_TOL), (pct, got, want)
        seeds[pct] = got
        if pct == default:
            # a plain median seed is the likeliest slip; it must be clearly off
            median = float(np.percentile(env, 50.0 if default != 50.0 else 60.0))
            assert abs(median - want) > 5 * SEED_PCT_TOL * want, (
                "the warm-up does not separate the default percentile from the median")
    assert seeds[30.0] < seeds[default] < seeds[90.0], seeds
    assert seeds[90.0] > 2 * seeds[30.0], seeds


@pytest.mark.parametrize("backend", _backends())
def test_reward_rate_sets_the_seeded_threshold(backend):
    assert_reward_setting_sets_the_seeded_threshold(
        _ir(threshold_style="baseline"), "theta_envelope", "theta_t", "theta_reward_rate", backend)


# --------------------------------------------------------------------------
# the eye-movement guard
# --------------------------------------------------------------------------
# A blink is a large slow transient with real 4-7 Hz content: the 100 uV,
# 0.3 s bump below drives the theta envelope far over its threshold for about
# half a second, which would score as "theta went up". The guard marks those
# samples unobservable (`kind = "artifact"`), so the reward's streak freezes,
# and since 1.1.0 it HOLDS the tone where it was (`action = hold(release: 200
# ms)`, Refrain 0.29) instead of letting it dip with the envelope - see THE EYE
# GUARD HOLDS THE TONE below.
BLINK_AT = WARMUP_S + 10.0
BLINK_WINDOW = (BLINK_AT - 0.5, BLINK_AT + 2.5)  # read sample by sample
CLEAN_RUN = (20.0, 5.0, 1.5, 0.5)  # theta low: the reward holds


def _blink(blink_uv: float, backend: str, eye_guard: str = "on") -> dict:
    return _session(
        [CLEAN_RUN], backend, blink_at=BLINK_AT, blink_uv=blink_uv,
        fine=BLINK_WINDOW, eye_guard=eye_guard,
    )


def _after_onset(s: dict, seconds: float) -> dict:
    return _window(s, BLINK_AT, BLINK_AT + seconds)


# The eye guard's limit is relative to the warm-up (median of `eye_level` x
# `eye_guard_margin`, 2.0), so its tests run on a REALISTIC eye-band floor:
# 1.3-4 Hz noise at 8 uV rms, a ~5.4 uV `eye_level` median, as on both real
# recordings. On the test signal's own near-silent eye band (0.64 uV) a
# relative limit means nothing. The earlier "a 30 uV bump must not fire" rule
# is dropped (it contradicts tail coverage on a realistic floor, and a 30 uV
# slow deflection does contaminate the theta reading); tail coverage is a
# measured fraction, pinned with a band.
def eye_floor(n: int, rms: float = 8.0, seed: int = 3) -> np.ndarray:
    from scipy import signal as sg

    sos = sg.butter(2, [1.3, 4.0], "band", fs=FS, output="sos")
    y = sg.sosfilt(sos, np.random.default_rng(seed).standard_normal(n + 5000))[5000:]
    return y / np.sqrt(np.mean(y ** 2)) * rms


def eye_session(path: Path, backend: str, *, blink_uv: float = 0.0, run=None,
                transient_at: float | None = None, src: str | None = None, **bindings) -> dict:
    x = _signal([WARMUP, run or (20.0, 8.0, 1.5, 0.5)])
    x += eye_floor(len(x))
    if blink_uv:
        n = int(0.3 * FS)
        at = int(BLINK_AT * FS)
        x[at: at + n] += blink_uv * np.sin(np.pi * np.arange(n) / n) ** 2
    if transient_at is not None:
        at = int(transient_at * FS)
        x[at: at + int(0.5 * FS)] += 500.0
    ast = refrain.parse(src) if src is not None else refrain.parse_file(str(path))
    ir = resolve(ast, BRAINBIT, bindings={"artifact_guard": "off", **bindings})
    return _run(ir, x, backend, fine=(WARMUP_S - 20.0, WARMUP_S + 20.0))


def assert_eye_guard_fires_on_a_blink_and_stays_quiet_on_the_floor(backend, path):
    blink = eye_session(path, backend, blink_uv=100.0)
    on = np.flatnonzero(_window(blink, BLINK_AT, BLINK_AT + 2.0)["inhibit/eye"] > 0.5)
    # Measured at margin 2.0: on from 136 ms to 1020 ms after onset.
    assert on.size and on[0] * 1000 / FS <= 200, "the guard missed the blink's peak"
    assert on[-1] * 1000 / FS >= 900, on[-1] * 1000 / FS
    floor = eye_session(path, backend)
    rate = _window(floor, WARMUP_S - 20.0, WARMUP_S + 20.0)["inhibit/eye"].mean()
    # Measured 1.1% on the realistic floor alone; pinned as a band.
    assert 0.002 <= rate <= 0.03, rate


@pytest.mark.parametrize("backend", _backends())
def test_eye_guard_fires_on_a_blink_and_stays_quiet_on_the_floor(backend):
    assert_eye_guard_fires_on_a_blink_and_stays_quiet_on_the_floor(backend, PATH)


def assert_eye_limit_is_the_warmup_median(backend, path):
    s = eye_session(path, backend)
    run_at = s["_state"].index("run")
    want = float(np.median(s["eye_level"][run_at - 60 * FS: run_at]))
    seed = s["_seeds"]["eye_guard_uv"]
    assert seed["status"] == "seeded"
    assert seed["value"] == pytest.approx(want, rel=0.02), (seed["value"], want)
    # One 0.5 s, 500 uV step in the warm-up moves the seeded limit <= 10%.
    hit = eye_session(path, backend, transient_at=90.0)["_seeds"]["eye_guard_uv"]["value"]
    assert hit == pytest.approx(seed["value"], rel=0.10), (hit, seed["value"])


@pytest.mark.parametrize("backend", _backends())
def test_eye_guard_limit_is_the_warmup_median(backend):
    assert_eye_limit_is_the_warmup_median(backend, PATH)


def assert_eye_margin_scales_the_limit(backend, path):
    """The level the guard compares is `eye_level / eye_guard_margin`, live.

    Raising the margin before start divides the level by it exactly, and the
    guard's on-time on the realistic floor falls as the margin rises.
    """
    rates = {}
    for margin in (1.2, 2.0, 4.0):
        ir = resolve(refrain.parse_file(str(path)), BRAINBIT, bindings={"artifact_guard": "off"})
        x = _signal([WARMUP, (20.0, 8.0, 1.5, 0.5)]) + eye_floor(len(_signal([WARMUP, (20.0, 8.0, 1.5, 0.5)])))
        s = _run(ir, x, backend, controls={"eye_guard_margin": margin},
                 fine=(WARMUP_S - 20.0, WARMUP_S + 20.0))
        np.testing.assert_allclose(s["eye_guard_level"], s["eye_level"] / margin, rtol=1e-12)
        rates[margin] = _window(s, WARMUP_S - 20.0, WARMUP_S + 20.0)["inhibit/eye"].mean()
    assert rates[1.2] > rates[2.0] >= rates[4.0], rates


@pytest.mark.parametrize("backend", _backends())
def test_eye_margin_scales_the_limit(backend):
    assert_eye_margin_scales_the_limit(backend, PATH)


@pytest.mark.parametrize("backend", _backends())
def test_slow_contact_wobble_does_not_fire_the_guard(backend):
    # A poorly settled contact leaves tens of uV of slow wobble between the
    # host's 0.5 Hz high-pass and about 1.5 Hz. It is not an eye event. 25 uV
    # at 0.8 Hz through the whole run, on the realistic floor: the guard stays
    # within the floor's own band.
    floor = eye_session(PATH, backend)
    t = np.arange(len(floor["output/audio_gain"])) / FS
    x = _signal([WARMUP, CLEAN_RUN]) + eye_floor(len(t))
    x[t >= WARMUP_S] += 25.0 * np.sin(2 * np.pi * 0.8 * t[t >= WARMUP_S])
    w = _run(_ir(artifact_guard="off"), x, backend, fine=(WARMUP_S, WARMUP_S + 20.0))
    rate = _window(w, WARMUP_S, WARMUP_S + 20.0)["inhibit/eye"].mean()
    base = _window(floor, WARMUP_S, WARMUP_S + 20.0)["inhibit/eye"].mean()
    assert rate <= max(0.03, 2 * base), (rate, base)


@pytest.mark.parametrize("backend", _backends())
def test_eye_guard_covers_the_theta_tail(backend):
    # Theta over threshold BECAUSE of the blink (over in the blink run, not in
    # the matched run without it - the floor itself pushes theta over now and
    # then, and no blink detector should cover that). Measured at margin 2.0:
    # 388 ms of such samples, 100% covered. Pinned as a band.
    blink = _window(eye_session(PATH, backend, blink_uv=100.0), BLINK_AT, BLINK_AT + 2.0)
    floor = _window(eye_session(PATH, backend), BLINK_AT, BLINK_AT + 2.0)
    due = (blink["theta_envelope"] > blink["theta_t"]) & ~(floor["theta_envelope"] > floor["theta_t"])
    assert due.sum() >= 0.2 * FS, due.sum()
    covered = (blink["inhibit/eye"][due] > 0.5).mean()
    assert 0.95 <= covered <= 1.0, covered


@pytest.mark.parametrize("backend", _backends())
def test_blink_is_not_scored_with_guard_on(backend):
    on = _after_onset(_blink(100.0, backend, "on"), 2.0)
    off = _after_onset(_blink(100.0, backend, "off"), 2.0)
    lost_on = (on["reward.event.holds"] < 0.5).sum() / FS
    lost_off = (off["reward.event.holds"] < 0.5).sum() / FS
    assert lost_off >= 0.4, f"without the guard a blink cost only {lost_off:.2f} s - tests nothing"
    assert lost_on <= 0.4 * lost_off, (lost_on, lost_off)


@pytest.mark.parametrize("backend", _backends())
def test_sustained_theta_is_still_scored_with_guard_on(backend):
    # A real theta rise - a few uV, no large transient - is not an eye event:
    # it lowers the tone and drops the reward with the guard on.
    s = _session(
        [(10.0, 5.0, 1.5, 0.5), (10.0, 5.0, 6.0, 0.5)], backend,
        fine=(WARMUP_S + 9.0, WARMUP_S + 14.0), eye_guard="on",
    )
    low = _window(s, WARMUP_S + 1, WARMUP_S + 10)
    high = _window(s, WARMUP_S + 11, WARMUP_S + 20)
    assert high["output/audio_gain"].mean() < low["output/audio_gain"].mean() - 0.3
    assert (high["reward.event.holds"] > 0.5).mean() <= 0.10
    # ...and, on the realistic eye-band floor, the guard stays within the
    # floor's own band while theta is up.
    e = eye_session(PATH, backend, run=(20.0, 5.0, 6.0, 0.5))
    assert _window(e, WARMUP_S, WARMUP_S + 20)["inhibit/eye"].mean() <= 0.03


# THE LIMIT HAS AN ABSOLUTE FLOOR (`eye_guard_floor_uv`, 7 uV). The limit is
# twice the warm-up's slow-activity level, and this signal's warm-up has almost
# none (median 0.64 uV, so 1.3 uV). Without a floor a real theta rise leaked
# enough into 1.3-4 Hz to keep the guard up, and the hold then kept the tone at
# its low-theta level for as long as theta stayed high (measured: held 100% of
# the time from 6 uV up). The guard now also needs the slow level over the
# floor: `all_of([above(level / margin, median), above(level, floor)])`, which
# is "over max(median x margin, floor)".
@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("style", ["baseline", "adaptive"])
@pytest.mark.parametrize("theta_uv", [9.0, 20.0])
def test_a_theta_rise_on_a_silent_slow_band_does_not_latch_the_hold(backend, style, theta_uv):
    s = _session([(10.0, 5.0, 1.5, 0.5), (10.0, 5.0, theta_uv, 0.5)], backend,
                 fine=(WARMUP_S + 10.0, WARMUP_S + 20.0),
                 guard_style=style, emg_guard_style=style)
    low = _window(s, WARMUP_S + 1, WARMUP_S + 10)
    high = _window(s, WARMUP_S + 11, WARMUP_S + 20)
    # Measured: never held (0.0%); with no floor, held the whole time.
    assert (high["held"] > 0.5).mean() <= 0.05
    assert not high["inhibit/eye"].any()
    assert high["output/audio_gain"].mean() < low["output/audio_gain"].mean() - 0.5
    assert (high["reward.event.holds"] > 0.5).mean() <= 0.05


@pytest.mark.parametrize("backend", _backends())
def test_the_eye_limit_is_the_larger_of_the_relative_limit_and_the_floor(backend):
    # Sample for sample, on the bare signal (the floor decides) and on the
    # realistic floor (the relative limit decides), with a blink in each; and
    # the floor is live: lowered to 0.5 uV mid-run it stops deciding.
    for realistic in (False, True):
        x = _signal([WARMUP, (20.0, 5.0, 9.0, 0.5)])
        if realistic:
            x += eye_floor(len(x))
        n, at = int(0.3 * FS), int(BLINK_AT * FS)
        x[at: at + n] += 100.0 * np.sin(np.pi * np.arange(n) / n) ** 2
        ir = _ir(artifact_guard="off")
        j = ir_to_json_obj(ir)["controls"]
        floor, margin = _num(j["eye_guard_floor_uv"]["default"]), _num(j["eye_guard_margin"]["default"])
        assert floor == 7.0
        change_at = WARMUP_S + 15.0
        s = _run(ir, x, backend, fine=(WARMUP_S, WARMUP_S + 20.0),
                 schedule={change_at: {"eye_guard_floor_uv": 0.5}})
        median = s["_seeds"]["eye_guard_uv"]["value"]
        w = _window(s, WARMUP_S, WARMUP_S + 20.0)
        t = np.arange(len(w["eye_level"])) / FS + WARMUP_S
        limit = np.where(t < change_at, max(margin * median, floor), max(margin * median, 0.5))
        want = w["eye_level"] > limit
        np.testing.assert_array_equal(w["inhibit/eye"] > 0.5, want)
        before = want[t < change_at]
        assert before.any(), "the blink did not trip the guard"
        if realistic:
            assert margin * median > floor, "this run is meant to be decided by the relative limit"
        else:
            # 9 uV of theta sits between the relative limit and the floor: off
            # while the floor is 7 uV (but for the blink), on once it is 0.5 uV.
            assert before.mean() <= 0.15
            assert want[t >= change_at + 1.0].mean() >= 0.95


@pytest.mark.parametrize("backend", _backends())
def test_eye_guard_off_never_fires(backend):
    s = _window(_blink(100.0, backend, "off"), *BLINK_WINDOW)
    assert not s["inhibit/eye"].any()


# --------------------------------------------------------------------------
# the eye guard holds the tone (helpers take a path, so another file that
# adopts the hold can reuse them)
# --------------------------------------------------------------------------
# `action = hold(release: 200 ms)`: while the guard is up, and for 200 ms
# after, the tone repeats the value it had at the last sample with no mute or
# hold gate up, and the `held` tap is true. A mute still wins and reads 0.
# `muted` does not go true for a hold alone. The copy with the guard put back
# to `flag()` is what every behaviour here is compared against.
EYE_HOLD = "action    = hold(release: 200 ms)"
HOLD_RUN = (20.0, 8.0, 1.5, 0.5)  # theta low, so the tone is up
MUSCLE_AT = BLINK_AT + 0.1


def flag_copy(path: Path) -> str:
    """The file with its eye guard put back to the `flag()` it was before."""
    src = path.read_text()
    assert src.count(EYE_HOLD) == 1, f"{path.name}: the eye guard is not a 200 ms hold"
    return src.replace(EYE_HOLD, "action    = flag()")


def hold_blink(path: Path, backend: str, *, src: str | None = None,
               muscle: bool = False, hbeta: bool = False, blink_uv: float = 100.0,
               settings: dict | None = None) -> dict:
    """A 0.3 s blink (100 uV unless given) at BLINK_AT on the steady test signal, read sample by sample.

    `muscle` adds a 0.2 s, 5 uV burst at 75 Hz from MUSCLE_AT with the
    muscle guard on; otherwise that guard is off, as in every other blink
    test. `hbeta` adds a 0.3 s, 10 uV burst at 25 Hz from MUSCLE_AT.
    """
    x = _signal([WARMUP, HOLD_RUN])
    n = int(0.3 * FS)
    at = int(BLINK_AT * FS)
    x[at: at + n] += blink_uv * np.sin(np.pi * np.arange(n) / n) ** 2
    t = np.arange(len(x)) / FS
    if muscle:
        m = (t >= MUSCLE_AT) & (t < MUSCLE_AT + 0.2)
        x[m] += 5.0 * np.hanning(m.sum()) * np.sin(2 * np.pi * 75.0 * t[m])
    if hbeta:
        m = (t >= MUSCLE_AT) & (t < MUSCLE_AT + 0.3)
        x[m] += 10.0 * np.hanning(m.sum()) * np.sin(2 * np.pi * 25.0 * t[m])
    ast = refrain.parse(src) if src is not None else refrain.parse_file(str(path))
    ir = resolve(ast, BRAINBIT, bindings=None if muscle else {"artifact_guard": "off"},
                 settings=settings)
    s = _run(ir, x, backend, fine=BLINK_WINDOW)
    assert s["_state"][int(BLINK_AT * FS)] == "run"
    return s


def _held_value(s: dict) -> float:
    """The tone at the last sample before the blink's hold rose."""
    held = s["held"] > 0.5
    first = int(BLINK_AT * FS) + int(np.argmax(held[int(BLINK_AT * FS):]))
    assert held[first] and not held[first - 1]
    return float(s["output/audio_gain"][first - 1])


def assert_a_blink_does_not_move_the_tone(backend: str, path: Path, *, flag_moves: float,
                                          within: float = 0.03,
                                          blink_uv: float = 100.0) -> None:
    """Through a blink and for 1.5 s after it the audible tone stays where it was.

    Wherever the tone is not silenced by a mute it is `within` its pre-blink
    value (0.03; measured 0.005 in theta_down), and while held it is
    exactly the value from just before the hold. `flag_moves` is how far the `flag()` copy
    must move over the same samples, so that this is known to test something:
    0.5 where the tone follows theta (measured 0.87).
    Once the hold lets go the tone is the `flag()` copy's, sample for sample:
    it follows the signal again, from the same engine state.
    """
    s = hold_blink(path, backend, blink_uv=blink_uv)
    at = int(BLINK_AT * FS)
    pre = float(s["output/audio_gain"][at - 1])
    w = _after_onset(s, 1.8)
    audible = w["muted"] < 0.5
    assert audible.mean() >= 0.5
    assert np.abs(w["output/audio_gain"][audible] - pre).max() <= within
    held = w["held"] > 0.5
    assert (w["output/audio_gain"][held & audible] == _held_value(s)).all()
    f = hold_blink(path, backend, src=flag_copy(path), blink_uv=blink_uv)
    wf = _after_onset(f, 1.8)
    assert np.abs(wf["output/audio_gain"][audible] - pre).max() >= flag_moves
    # Released within 2 s of the blink's start (measured 1.26 s on this
    # signal), and from
    # there to the end of the run the tone is the flag copy's.
    released = at + int(2.0 * FS)
    assert not (s["held"][released:] > 0.5).any(), "the hold did not let go"
    free = (s["held"] < 0.5) & (s["muted"] < 0.5)
    np.testing.assert_array_equal(s["output/audio_gain"][free], f["output/audio_gain"][free])


def assert_held_is_up_through_a_blink_and_muted_is_not(backend: str, path: Path) -> None:
    s = hold_blink(path, backend)
    before = _window(s, BLINK_AT - 0.5, BLINK_AT)
    assert not before["held"].any() and not before["muted"].any()
    # Measured: the guard is on from 160 to 1064 ms after onset on this signal.
    during = _window(s, BLINK_AT + 0.2, BLINK_AT + 1.0)
    assert (during["held"] > 0.5).all()
    f = hold_blink(path, backend, src=flag_copy(path))
    # A hold alone never sets `muted`: it reads exactly what it reads in the
    # flag copy (never, in theta_down), which has no `held` time at all.
    np.testing.assert_array_equal(s["muted"], f["muted"])
    assert (during["held"] > during["muted"]).any()
    assert not f["held"].any()
    # The hold outlasts the guard by its 200 ms release, exactly.
    w = _window(s, *BLINK_WINDOW)
    eye, held = w["inhibit/eye"] > 0.5, w["held"] > 0.5
    assert held[eye].all()
    extra = np.flatnonzero(held)[-1] - np.flatnonzero(eye)[-1]
    assert extra == int(0.2 * FS), extra


def assert_a_muscle_mute_during_a_hold_still_silences(backend: str, path: Path,
                                                      guard: str = "emg") -> None:
    """Zero wins: a muscle mute inside the hold cuts the tone, then the hold resumes.

    The 75 Hz burst starts 0.1 s after the blink, so its mute falls inside
    the blink's hold (measured: hold 160-1264 ms after onset, muscle mute
    284-1092 ms). While the muscle mute and the hold are both up the tone is 0
    and `muted` is true; when the mute lets go with the hold still up, the
    tone comes back at the value from before the hold, not at the mute's zero.
    `guard = "hbeta"` does the same with a 25 Hz burst and the high-beta mute.
    """
    s = hold_blink(path, backend, muscle=guard == "emg", hbeta=guard == "hbeta")
    want = _held_value(s)
    assert want > 0.1, want
    w = _after_onset(s, 2.5)
    held, emg, muted = w["held"] > 0.5, w[f"inhibit/{guard}"] > 0.5, w["muted"] > 0.5
    both = held & emg
    assert both.sum() >= int(0.1 * FS), both.sum()
    assert (w["output/audio_gain"][both] == 0).all()
    assert muted[both].all()
    after = np.zeros_like(held)
    after[np.flatnonzero(both)[-1] + 1:] = True
    resumed = after & held & ~muted
    assert resumed.sum() >= int(0.1 * FS), resumed.sum()
    assert (w["output/audio_gain"][resumed] == want).all()


def assert_scoring_through_a_blink_is_unchanged(backend: str, path: Path, *, run=None) -> None:
    """The hold changes what is heard, not what is scored.

    On the steady test signal the reward through a blink is the `flag()`
    copy's, sample for sample, and so is every seeded threshold. On the
    realistic eye-band floor, where the reward is changing state when the
    guard lets go, the two differ only inside the hold - whose 200 ms release
    is unobservable as well - and the reward never changes state while held.
    `run` is the realistic-floor run segment; it must leave the reward
    changing state.
    """
    s, f = hold_blink(path, backend), hold_blink(path, backend, src=flag_copy(path))
    np.testing.assert_array_equal(s["reward.event.holds"], f["reward.event.holds"])
    assert s["_seeds"] == f["_seeds"]
    s = eye_session(path, backend, blink_uv=100.0, run=run)
    f = eye_session(path, backend, blink_uv=100.0, run=run, src=flag_copy(path))
    assert s["_seeds"] == f["_seeds"]  # the guard fires in this warm-up too
    w, wf = _window(s, WARMUP_S, WARMUP_S + 20.0), _window(f, WARMUP_S, WARMUP_S + 20.0)
    held = w["held"] > 0.5
    assert 0.02 <= held.mean() <= 0.5, held.mean()
    np.testing.assert_array_equal(
        w["reward.event.holds"][~held], wf["reward.event.holds"][~held])
    changes = np.flatnonzero(np.diff(w["reward.event.holds"]) != 0) + 1
    assert changes.size >= 4, "the reward never changed state - this run tests nothing"
    assert not held[changes].any(), "the reward changed state inside a hold"


@pytest.mark.parametrize("backend", _backends())
def test_a_blink_does_not_move_the_tone(backend):
    # 0.06, not 0.03: on this signal the 7 uV floor decides the limit, so the
    # guard rises about 160 ms after onset where the relative limit alone had
    # it at 96 ms, and the tone has moved 0.04 by then (measured).
    assert_a_blink_does_not_move_the_tone(backend, PATH, flag_moves=0.5, within=0.06)
    # Nothing but the hold is involved here: no mute fires through the blink.
    assert not _after_onset(hold_blink(PATH, backend), 1.8)["muted"].any()


@pytest.mark.parametrize("backend", _backends())
def test_held_is_up_through_a_blink_and_muted_is_not(backend):
    assert_held_is_up_through_a_blink_and_muted_is_not(backend, PATH)
    assert not _window(hold_blink(PATH, backend), *BLINK_WINDOW)["muted"].any()


@pytest.mark.parametrize("backend", _backends())
def test_a_muscle_mute_during_a_hold_still_silences(backend):
    assert_a_muscle_mute_during_a_hold_still_silences(backend, PATH)


@pytest.mark.parametrize("backend", _backends())
def test_scoring_through_a_blink_is_unchanged_by_the_hold(backend):
    assert_scoring_through_a_blink_is_unchanged(backend, PATH)


def test_the_eye_guard_is_a_hold_and_needs_ir_0_9():
    # `hold` is what moves the wire version: an engine that does not know it
    # refuses the file at load instead of running it with the action dropped.
    ir = ir_to_json_obj(_ir(Q21))
    eye = ir["inhibits"]["eye"]
    assert (eye["action_kind"], eye["kind"]) == ("hold", "artifact")
    assert ir["refrain_ir_version"] == "0.9"


# --------------------------------------------------------------------------
# guard debounce (shared helpers; smr_consolidated's tests use them too)
# --------------------------------------------------------------------------
_STYLE_FOLD = re.compile(
    r'(?:emg_)?guard_style == "baseline"\n\s*\? (?P<base>.*?)\n\s*: (?P<adapt>.*?)(?=\n  \})',
    re.S,
)


_MARGIN_FOLD = re.compile(r'\((?:emg_)?guard_style == "baseline" \? (?P<margin>\w+) : 1\)')


def _one_style(src: str, style: str) -> str:
    """`src` with every guard limit's `guard_style` fold resolved to one branch.

    Resolving the fold by hand is what an inhibit's own `threshold` needs (it
    must be a literal constructor call), and it is the R4 arrangement when
    `style` is "adaptive": each guard's rolling percentile, unconditionally.
    """
    out, n = _STYLE_FOLD.subn(
        lambda m: m.group("base" if style == "baseline" else "adapt"), src
    )
    assert n >= 1, "no guard_style fold found"
    # ...and the margin fold inside each guard's level derive.
    out = _MARGIN_FOLD.sub(
        lambda m: m.group("margin") if style == "baseline" else "1", out
    )
    return out


_GUARD = re.compile(
    r'  threshold "(?P<g>\w+)_guard_t" \{\n'
    r'    signal = "(?P<env>\w+)"\n'
    r'    type   = (?P<type>.*?)\n'
    r'  \}\n'
    r'  inhibit "(?P=g)" \{\n'
    r'    metric    = hold_for\(condition: above\("(?P=env)", "(?P=g)_guard_t"\), duration: guard_debounce\)\n'
    r'    threshold = absolute\(value: 0\.5\)\n'
    r'    action    = (?P<action>mute\([^\n]*\))\n'
    r'  \}',
    re.S,
)


def _undebounced(src: str, style: str = "adaptive") -> str:
    """The un-debounced arrangement of every debounced guard, in one style.

    Each `threshold "<g>_guard_t"` + `inhibit "<g>" { metric = hold_for(...) }`
    pair becomes a plain inhibit: `linear(<envelope>)` against that style's
    limit, same action. In "adaptive" style this is the pre-debounce (R4)
    form of the high-beta and theta guards; the muscle guard keeps its new
    50-100 Hz envelope (its old `bandpower` form is not reproduced).
    """
    out, n = _GUARD.subn(
        lambda m: (
            f'  inhibit "{m.group("g")}" {{\n'
            f'    metric    = linear("{m.group("env")}", midpoint: 0 uV, slope: 1)\n'
            f'    threshold = {m.group("type")}\n'
            f'    action    = {m.group("action")}\n'
            f'  }}'
        ),
        _one_style(src, style),
    )
    assert n >= 1, "no debounced guard found"
    return out


def _debounce_samples(ir) -> int:
    ms = _num(ir_to_json_obj(ir)["controls"]["guard_debounce"]["default"])
    return int(round(ms / 1000.0 * FS))


def _longest_run(mask: np.ndarray) -> tuple[int, int]:
    """(start index, length) of the longest True run."""
    best = (0, 0)
    start = None
    for i, v in enumerate(np.r_[mask, False]):
        if v and start is None:
            start = i
        elif not v and start is not None:
            if i - start > best[1]:
                best = (start, i - start)
            start = None
    return best


HB_BURST_AT = WARMUP_S + 5.0


def _hbeta_burst(dur_s: float, uv: float, backend: str, *, src: str | None = None,
                 settings: dict | None = None, path: Path = PATH,
                 bindings: dict | None = None) -> dict:
    """A Hann-windowed 25 Hz burst on a steady 1.5 uV high-beta background."""
    x = _signal([WARMUP, (10.0, 5.0, 1.5, 1.5)])
    t = np.arange(len(x)) / FS
    m = (t >= HB_BURST_AT) & (t < HB_BURST_AT + dur_s)
    x[m] += uv * np.hanning(m.sum()) * np.sin(2 * np.pi * 25.0 * t[m])
    ast = refrain.parse(src) if src is not None else refrain.parse_file(str(path))
    ir = resolve(ast, BRAINBIT, bindings={"artifact_guard": "off", **(bindings or {})},
                 settings=settings)
    s = _run(ir, x, backend, fine=(HB_BURST_AT - 0.5, HB_BURST_AT + 3.0))
    s["_debounce"] = _debounce_samples(ir)
    return s


# The debounce mechanics are tested in "adaptive" guard style, where the
# guard level is the envelope itself and the limit the rolling percentile -
# the same `hold_for` either way (the minimum-debounce equivalence below runs
# both styles). Baseline-style detection is in test_guard_limits.py.
_ADAPTIVE = {"guard_style": "adaptive"}


def assert_short_hbeta_crossing_does_not_cut(backend: str, path: Path) -> None:
    s = _hbeta_burst(0.2, 0.5, backend, path=path, bindings=_ADAPTIVE)
    w = _window(s, HB_BURST_AT - 0.5, HB_BURST_AT + 3.0)
    _, run = _longest_run(w["hbeta_guard_level"] > w["hbeta_guard_t"])
    assert 0 < run < s["_debounce"], f"crossing {run} samples - not a sub-debounce crossing"
    assert not w["inhibit/hbeta"].any()
    assert (w["output/audio_gain"] > 0).all(), "a sub-debounce crossing cut the tone"


def assert_long_hbeta_crossing_cuts_and_stays_cut(backend: str, path: Path) -> None:
    s = _hbeta_burst(1.0, 10.0, backend, path=path, bindings=_ADAPTIVE)
    w = _window(s, HB_BURST_AT - 0.5, HB_BURST_AT + 3.0)
    start, run = _longest_run(w["hbeta_guard_level"] > w["hbeta_guard_t"])
    assert run > 3 * s["_debounce"], run
    cut = np.flatnonzero(w["output/audio_gain"] == 0)
    delay = cut[0] - start
    # The hold is true on the debounce's last sample: one sample either side.
    assert s["_debounce"] - 2 <= delay <= s["_debounce"] + 1, delay
    # ...and the cut is unbroken from there to the end of the crossing.
    assert (w["output/audio_gain"][cut[0]: start + run] == 0).all()


def assert_rate_moves_guard_threshold(backend: str, path: Path, control: str, threshold: str):
    """A live change to a guard's rate control moves its declared threshold.

    The percentile moved from the inhibit into a `threshold` block when the
    guard was debounced; the rate control is still `live_tunable = true`, so
    a host's `set_control` must still reach it. The rates drive the limit in
    "adaptive" guard style only.
    """
    ir = resolve(refrain.parse_file(str(path)), BRAINBIT,
                 bindings={"artifact_guard": "off", "guard_style": "adaptive"})
    x = _signal([(60.0, 5.0, 3.0, 1.5)], seed=4)
    x += np.random.default_rng(1).normal(0.0, 2.0, len(x))
    X = np.zeros((len(x), len(CHANS)))
    X[:, SITE] = x

    def final(change: bool) -> float:
        ev = Evaluator.live(ir, sample_rate_hz=float(FS), channel_names=CHANS,
                            backend=backend, record_streams=True)
        ev.start(skip_warmup=True)
        for k in range(0, len(x), CHUNK):
            if change and k == 40 * FS:
                ev.set_control(control, 50.0)
            ev.step_chunk(X[k: k + CHUNK])
        return float(ev.last_streams()[threshold][-1])

    # Same input, with and without the change: lowering the rate from 95 to
    # 50 must lower the guard threshold (a median sits below a 95th percentile).
    unchanged, changed = final(False), final(True)
    assert changed < unchanged - 0.1, (control, unchanged, changed)


@pytest.mark.parametrize("backend", _backends())
def test_a_crossing_shorter_than_the_debounce_does_not_cut_the_tone(backend):
    assert_short_hbeta_crossing_does_not_cut(backend, PATH)


@pytest.mark.parametrize("backend", _backends())
def test_a_longer_crossing_cuts_after_the_debounce_and_stays_cut(backend):
    assert_long_hbeta_crossing_cuts_and_stays_cut(backend, PATH)


@pytest.mark.parametrize("backend", _backends())
def test_the_high_beta_rate_is_live(backend):
    assert_rate_moves_guard_threshold(backend, PATH, "hbeta_inhibit_rate", "hbeta_guard_t")


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("style", ["baseline", "adaptive"])
def test_minimum_debounce_is_the_undebounced_guard(backend, style):
    # At the 4 ms floor (one sample) the debounced guards are the guards they
    # replaced: every stream and tap, sample for sample, on a short and a
    # long burst, in either guard style.
    for dur, uv in ((0.2, 0.5), (1.0, 10.0)):
        both = {"guard_style": style, "emg_guard_style": style}
        a = _hbeta_burst(dur, uv, backend, settings={"guard_debounce": 0.004}, bindings=both)
        # The un-debounced copy has both guard styles folded in by hand, so
        # nothing in it reads those controls and Refrain >= 0.29 refuses a
        # binding for either.
        b = _hbeta_burst(dur, uv, backend, src=_undebounced(PATH.read_text(), style))
        shared = (set(a) & set(b)) - {"_state", "_debounce", "_seeds"}
        assert {"output/audio_gain", "inhibit/hbeta", "muted"} <= shared
        for key in sorted(shared):
            np.testing.assert_array_equal(a[key], b[key], err_msg=f"{key} ({dur} s)")
