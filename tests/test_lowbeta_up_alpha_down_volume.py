# Copyright 2026 Refrain Protocols Authors.
"""Gates for lowbeta_up_alpha_down_volume.refrain: the gate sibling as a volume.

`lowbeta_up_alpha_down` (a gate measured alongside it, not in this library)
switches a tone on and off. This file's `audio_gain` is
continuous instead: a score that rises as 13-15 Hz goes above its threshold,
times a score that rises as 8-12 Hz goes below its own, both read from
envelopes averaged over about a second. 20-30 Hz is a guard that mutes, and a
65-100 Hz muscle guard is there but off. These tests pin:

- the wiring (envelopes, the two averaging stages, the session, what is visible);
- the volume, on synthetic signals whose answer is known by construction, on
  BOTH evaluator backends: it rises with 13-15 Hz, rises as 8-12 Hz falls, is
  the product of the two scores, and never reaches zero because a band flickers;
- the guards: the debounce before the mute, the release after it, the muscle
  guard off unless asked for;
- the smoothing: how much the volume moves from one tenth of a second to the
  next on a noisy signal, and how long a sustained change takes to arrive;
- the thresholds: held in the default style, moving in the other;
- the scoring event and the optional chime.

They say nothing about EEG. The header's figures come from replaying recordings
that do not ship here.

As in the sibling's tests, a seeded control that never gets its seed fails
closed and mutes the session, so every test runs the real two-minute warm-up.
Where a test needs known thresholds it pins them with `set_control` right after
the seed has fired.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import pytest

refrain = pytest.importorskip("refrain")
sg = pytest.importorskip("scipy.signal")
from refrain.amp_profile import load_amp_profile  # noqa: E402
from refrain.eval_ import Evaluator  # noqa: E402
from refrain.ir_json import ir_to_json_obj  # noqa: E402
from refrain.resolver import resolve  # noqa: E402

from switches import assert_switch, split  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "protocols" / "eeg" / "lowbeta_up_alpha_down_volume.refrain"
_PROFILES = Path(refrain.__file__).parent / "amp_profiles"
Q21 = load_amp_profile(str(_PROFILES / "q21.json"))
BRAINBIT = load_amp_profile(str(_PROFILES / "brainbit_flex.json"))
FS = 250
WARMUP_S = 120

# What the file declares. A change to either side has to change both.
ENVELOPES = {
    "up_envelope": ((13.0, 15.0), 256.0),
    "alpha_envelope": ((8.0, 12.0), 256.0),
    "high_beta_envelope": ((20.0, 30.0), 100.0),
}
SMOOTHING_DEFAULT_MS = 100.0   # `volume_smoothing`: one average per trained band (two of 400 ms until 1.3.0)
STEEPNESS = 6.0                # of both scores
DEBOUNCE = int(0.100 * FS)     # samples a guard's level must stay over its limit
RELEASE = int(0.200 * FS)      # samples the mute outlasts the excursion

# Thresholds pinned for the rule tests, in microvolts. The 20-30 Hz limit is
# the pinned base level times the default margin: 1.0 x 3 = 3 uV.
UP_T, ALPHA_T, HBETA_BASE = 2.0, 6.0, 1.0
# The rule tests are about the volume, not the drowsiness guard (on by
# default): its base level is pinned at the top of its range, a limit of
# 90 uV that none of their signals reach. The guard's own tests below leave
# it where the warm-up put it (`GUARD_PINS`).
DROWSY_OUT_OF_REACH = 60.0
GUARD_PINS = {"up_threshold_uv": UP_T, "alpha_threshold_uv": ALPHA_T, "hbeta_guard_uv": HBETA_BASE}
PINS = {**GUARD_PINS, "drowsy_guard_uv": DROWSY_OUT_OF_REACH}
DROWSY_BAND, DROWSY_WINDOW_S, DROWSY_MARGIN = (5.0, 8.0), 30.0, 1.5


def _backends() -> list[str]:
    return ["python"] + (["rust"] if importlib.util.find_spec("refrain_core") else [])


def _ir(amp=BRAINBIT, choices=None):
    """`choices` may name the mode (`threshold_style`) and the switches
    (`artifact_guard`, `drowsy_guard`, `chime`: "on"/"off"); the switches are
    compile-time settings since 1.7.0."""
    return resolve(refrain.parse_file(str(PATH)), amp, **split(choices))


def _json(amp=Q21, choices=None) -> dict:
    return ir_to_json_obj(_ir(amp, choices))


def _named(call: dict) -> dict:
    return {a["name"]: a["value"] for a in call["args"] if a.get("name")}


def _ms(node: dict) -> float:
    v = float(node["value"] if node["node"] == "number" else node["default"])
    return v * 1000.0 if node.get("unit") == "s" else v


def _sig(z):
    return 1.0 / (1.0 + np.exp(-z))


# --------------------------------------------------------------------------
# synthetic input
# --------------------------------------------------------------------------
def _signal(seconds, tones=(), seed=0, noise=0.3):
    """White noise at 0.3 uV plus steady tones given as (Hz, uV)."""
    n = int(seconds * FS)
    t = np.arange(n) / FS
    x = noise * np.random.default_rng(seed).standard_normal(n)
    for hz, uv in tones:
        x = x + uv * np.sin(2 * np.pi * hz * t)
    return x


def _band_noise(seconds, band, rms, seed):
    """Gaussian noise confined to `band`: its envelope wanders the way a rhythm's does."""
    n = int(seconds * FS)
    sos = sg.butter(4, band, "band", fs=FS, output="sos")
    y = sg.sosfilt(sos, np.random.default_rng(seed).standard_normal(n + 5 * FS))[5 * FS:]
    return y / np.sqrt(np.mean(y ** 2)) * rms


def _rhythms(seconds, seed, up=1.5, alpha=4.0):
    """Two wandering rhythms, 13-15 Hz and 8-12 Hz, over weak white noise."""
    return (_band_noise(seconds, (13.0, 15.0), up, seed)
            + _band_noise(seconds, (8.0, 12.0), alpha, seed + 100)
            + _signal(seconds, seed=seed + 200))


def _warmup(seed=1):
    # Something for the seeds to read: a little of every band.
    return _signal(WARMUP_S, [(14.0, 1.5), (10.0, 4.0), (25.0, 1.5)], seed=seed)


def _run(block, *, backend="rust", warm=None, choices=None, pins=PINS, amp=BRAINBIT, rates=None):
    """Warm-up then block, stepped like a host.

    Returns (streams, block_start_sample, events), events as (sample, channel).
    `pins=None` leaves the thresholds where the warm-up seeded them. `rates`
    sets controls (the two difficulty rates) before the warm-up, so the seeds
    read them.
    """
    if backend == "rust" and "rust" not in _backends():
        backend = "python"
    ir = _ir(amp, choices)
    chans = tuple(sorted(amp.channel_names()))
    ev = Evaluator.live(ir, sample_rate_hz=float(FS), channel_names=chans,
                        backend=backend, record_streams=True)
    ev.start()
    for name, value in (rates or {}).items():
        ev.set_control(name, value)
    col = [c.upper() for c in chans].index("FZ")
    x = np.concatenate([_warmup() if warm is None else warm, block])
    X = np.zeros((len(x), len(chans)))
    X[:, col] = x
    out: dict[str, list[np.ndarray]] = {}
    events: list[tuple[int, str]] = []
    step, start = FS // 10, WARMUP_S * FS
    for k in range(0, len(x) - step + 1, step):
        for e in ev.step_chunk(X[k: k + step]):
            if e.kind == "event":
                events.append((int(round(e.timestamp_s * FS)), e.channel))
        for name, v in ev.last_streams().items():
            out.setdefault(name, []).append(np.asarray(v, dtype=float))
        if pins and k + step == start + step:
            # The seed has fired by now. Pin the thresholds so the volume is tested
            # against known numbers rather than whatever the warm-up produced.
            for name, uv in pins.items():
                ev.set_control(name, uv)
    return {k: np.concatenate(v) for k, v in out.items()}, start, events


def _settled_volume(block, **kw) -> float:
    """Mean volume over the last third of the block."""
    s, start, _ = _run(block, **kw)
    g = s["output/audio_gain"][start:]
    return float(g[-len(g) // 3:].mean())


def _runs(mask):
    """(first index, length) of each run of True."""
    d = np.diff(np.r_[0, mask.astype(int), 0])
    a, b = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
    return list(zip(a.tolist(), (b - a).tolist()))


# --------------------------------------------------------------------------
# wiring
# --------------------------------------------------------------------------
def test_resolves_and_runs_at_250_hz_on_both_backends_with_the_default_site():
    for amp in (Q21, BRAINBIT):
        j = ir_to_json_obj(_ir(amp))
        assert _named(j["inputs"]["raw"]["montage"])["active"]["value"] == "Fz"
    for backend in _backends():
        s, start, _ = _run(_signal(10.0), backend=backend)
        assert len(s["raw"]) == start + 10 * FS


def test_the_two_backends_agree_on_every_stream_that_matters():
    # Wandering rhythms and a burst of 25 Hz, so the volume moves and the guard cuts.
    block = _rhythms(40.0, seed=3, up=2.5, alpha=6.0)
    block[20 * FS: 22 * FS] += 8.0 * np.sin(2 * np.pi * 25.0 * np.arange(2 * FS) / FS)
    runs = {b: _run(block, backend=b)[0] for b in _backends()}
    if len(runs) < 2:
        pytest.skip("refrain_core wheel not built in this environment")
    py, rs = runs["python"], runs["rust"]
    for name in ("up_smooth", "alpha_smooth", "hbeta_guard_level", "up_t", "alpha_t",
                 "hbeta_guard_t", "output/audio_gain"):
        np.testing.assert_allclose(py[name], rs[name], rtol=1e-6, atol=1e-9, err_msg=name)
    assert np.array_equal(py["reward.event.holds"] > 0, rs["reward.event.holds"] > 0)
    g = py["output/audio_gain"][WARMUP_S * FS:]
    assert np.ptp(g) > 0.5 and (g == 0).any() and (py["reward.event.holds"] > 0).any(), \
        "the agreement is vacuous unless the volume moves, the guard cuts and the event holds"


def test_the_three_envelopes_are_the_gate_siblings():
    ir = _json()
    for name, (band, latency) in ENVELOPES.items():
        args = _named(ir["derives"][name]["expression"])
        assert args["kind"]["value"] == "weighted", name
        assert _ms(args["latency"]) == latency, name
        assert [e["default"] for e in args["band"]["elements"]] == list(band), name


def _smooth_chain(expr: dict) -> tuple[list[float], str]:
    """The `smooth` time constants applied, outermost last, and the stream they start from."""
    taus: list[float] = []
    while expr.get("callee") == "smooth":
        taus.append(_ms(_named(expr)["tau"]))
        expr = expr["args"][0]["value"]
    return taus[::-1], expr["target"]


def test_each_trained_band_is_averaged_once_by_the_volume_smoothing_setting():
    ir = _json()
    for smooth, envelope in (("up_smooth", "up_envelope"), ("alpha_smooth", "alpha_envelope")):
        expr = ir["derives"][smooth]["expression"]
        assert expr["callee"] == "smooth", smooth
        assert _named(expr)["tau"]["target"] == "control/volume_smoothing", smooth
        assert expr["args"][0]["value"]["target"] == f"derive/{envelope}", smooth
    # Latency first: fast by default, a live setting for a trainee who finds it jittery.
    c = ir["controls"]["volume_smoothing"]
    assert _ms(c["default"]) == SMOOTHING_DEFAULT_MS
    assert (_ms(c["range_low"]), _ms(c["range_high"])) == (20.0, 800.0)
    assert c["live_tunable"] is True
    # The thresholds and their warm-up seeds read the averaged envelopes too.
    assert ir["thresholds"]["up_t"]["signal"] == "derive/up_smooth"
    assert ir["thresholds"]["alpha_t"]["signal"] == "derive/alpha_smooth"
    text = PATH.read_text()
    for control, stream in (("up_threshold_uv", "up_smooth"), ("alpha_threshold_uv", "alpha_smooth")):
        seed = text.split(f"{control} = voltage", 1)[1].split("seed = percentile", 1)[1].split("}", 1)[0]
        assert f'"{stream}"' in seed, control


def test_the_volume_the_timbre_and_the_chime_are_the_only_outputs():
    ir = _json()
    assert set(ir["output"]) == {"audio_gain", "audio_timbre", "audio_chime"}
    assert set(ir["inhibits"]) == {"hbeta", "emg", "drowsy"}


def test_session_is_two_minutes_muted_one_twenty_minute_block_and_a_cooldown():
    ph = _json()["session"]["phases"]
    assert [(p["name"], p["duration_ms"], p["output_muted"]) for p in ph] == [
        ("warmup", 120_000.0, True),
        ("block", 1_200_000.0, False),
        ("cooldown", 30_000.0, True),
    ]


def test_visible_settings_are_threshold_style_and_one_rate_per_trained_band():
    text = PATH.read_text()
    adv = text.split("advanced_controls", 1)[1].split("]", 1)[0]
    declared = {
        line.split("=")[0].strip()
        for line in text.split("controls {", 1)[1].split("\n  autopilot {", 1)[0].splitlines()
        if "= " in line and line.startswith("    ") and not line.startswith("     ")
    }
    visible = {c for c in declared if f'"{c}"' not in adv}
    assert visible == {"threshold_style", "up_reward_pct", "alpha_inhibit_rate"}


# --------------------------------------------------------------------------
# the volume
# --------------------------------------------------------------------------
# 13-15 Hz at twice its threshold, 8-12 Hz at a third of its own: both on target.
ON = [(14.0, 4.0), (10.0, 2.0)]


@pytest.mark.parametrize("backend", _backends())
def test_volume_rises_with_the_low_beta(backend):
    levels = [_settled_volume(_signal(20.0, [(14.0, uv), (10.0, 2.0)]), backend=backend)
              for uv in (1.0, 1.5, 2.0, 2.5, 3.0, 4.0)]
    assert all(b > a + 0.03 for a, b in zip(levels, levels[1:])), levels
    assert levels[0] < 0.1 and levels[-1] > 0.9, levels
    # At the threshold the up score is one half, and the down score is about 1.
    assert abs(levels[2] - 0.5) < 0.08, levels


@pytest.mark.parametrize("backend", _backends())
def test_volume_rises_as_alpha_falls(backend):
    levels = [_settled_volume(_signal(20.0, [(14.0, 4.0), (10.0, uv)]), backend=backend)
              for uv in (12.0, 8.0, 6.0, 5.0, 4.0, 2.0)]
    assert all(b > a + 0.03 for a, b in zip(levels, levels[1:])), levels
    assert levels[0] < 0.1 and levels[-1] > 0.9, levels
    assert abs(levels[2] - 0.5) < 0.08, levels


@pytest.mark.parametrize("backend", _backends())
def test_either_band_off_target_pulls_the_volume_down(backend):
    assert _settled_volume(_signal(20.0, ON), backend=backend) > 0.9
    assert _settled_volume(_signal(20.0, [(14.0, 0.8), (10.0, 2.0)]), backend=backend) < 0.05
    assert _settled_volume(_signal(20.0, [(14.0, 4.0), (10.0, 14.0)]), backend=backend) < 0.05


@pytest.mark.parametrize("backend", _backends())
def test_volume_is_the_product_of_the_two_scores(backend):
    s, start, _ = _run(_rhythms(60.0, seed=4, up=2.5, alpha=6.0), backend=backend)
    sl = slice(start + 2 * FS, None)
    up = _sig(STEEPNESS * (s["up_smooth"][sl] / s["up_t"][sl] - 1.0))
    down = _sig(STEEPNESS * (s["alpha_t"][sl] / s["alpha_smooth"][sl] - 1.0))
    g = s["output/audio_gain"][sl]
    np.testing.assert_allclose(g, up * down, rtol=1e-6, atol=1e-9)
    # Not vacuous: each score moves on its own, and the product is under both.
    assert np.ptp(up) > 0.5 and np.ptp(down) > 0.5
    assert (g <= np.minimum(up, down) + 1e-12).all()
    assert abs(np.corrcoef(up, down)[0, 1]) < 0.5


@pytest.mark.parametrize("backend", _backends())
def test_the_timbre_is_the_down_score_alone(backend):
    # The volume is up x down, so it cannot say which band is off target. The
    # timbre carries the down score by itself, for a host that can let the
    # trainee hear the two apart.
    s, start, _ = _run(_rhythms(60.0, seed=4, up=2.5, alpha=6.0), backend=backend)
    sl = slice(start + 2 * FS, None)
    down = _sig(STEEPNESS * (s["alpha_t"][sl] / s["alpha_smooth"][sl] - 1.0))
    up = _sig(STEEPNESS * (s["up_smooth"][sl] / s["up_t"][sl] - 1.0))
    timbre = s["output/audio_timbre"][sl]
    np.testing.assert_allclose(timbre, down, rtol=1e-6, atol=1e-9)
    # It moves with the alpha and not with the low beta.
    assert np.ptp(timbre) > 0.5
    assert abs(np.corrcoef(timbre, up)[0, 1]) < 0.5


@pytest.mark.parametrize("backend", _backends())
def test_too_much_alpha_veils_without_the_low_beta_mattering(backend):
    high_alpha = _run(_signal(20.0, [(14.0, 4.0), (10.0, 14.0)]), backend=backend)
    low_alpha = _run(_signal(20.0, [(14.0, 0.8), (10.0, 2.0)]), backend=backend)
    for (s, start, _), want in ((high_alpha, "low"), (low_alpha, "high")):
        t = s["output/audio_timbre"][start:]
        settled = float(t[-len(t) // 3:].mean())
        # Both have the volume near 0; only the timbre says which band did it.
        assert (settled < 0.05) if want == "low" else (settled > 0.9), (want, settled)


@pytest.mark.parametrize("backend", _backends())
def test_band_flicker_alone_never_cuts_the_volume_to_zero(backend):
    # Rhythms that hover at their thresholds: the raw envelopes cross them many
    # times a minute, which is what made the gate sibling's tone stop and start.
    s, start, _ = _run(_rhythms(120.0, seed=5, up=2.2, alpha=6.5), backend=backend)
    sl = slice(start + 2 * FS, None)
    crossings = (len(_runs(s["up_envelope"][sl] > UP_T)) + len(_runs(s["alpha_envelope"][sl] < ALPHA_T)))
    assert crossings > 200, "the signal has to flicker for this to mean anything"
    g = s["output/audio_gain"][sl]
    assert g.min() > 0.0
    assert np.ptp(g) > 0.5, "and the volume has to be moving, not parked"


# --------------------------------------------------------------------------
# the guards
# --------------------------------------------------------------------------
def _guard_block(seed=6):
    """Both bands on target, with bursts of 25 Hz from 76 ms to 2 s long.

    The guard reads 20-30 Hz through a 200 ms average, so a burst has to last
    about 80 ms before its level crosses the limit at all; the lengths here are
    chosen to put excursions on both sides of the 100 ms debounce.
    """
    block = _signal(80.0, ON, seed=seed)
    for k, d in enumerate((0.076, 0.08, 0.084, 0.088, 0.092, 0.10, 0.12, 0.20, 0.50, 1.0, 2.0)):
        a, m = int((5 + 6 * k) * FS), int(d * FS)
        block[a: a + m] += 12.0 * np.sin(2 * np.pi * 25.0 * np.arange(m) / FS)
    return block


@pytest.mark.parametrize("backend", _backends())
def test_high_beta_guard_mutes_after_the_debounce_and_releases(backend):
    s, start, _ = _run(_guard_block(), backend=backend)
    over = (s["hbeta_guard_level"] > s["hbeta_guard_t"])[start:]
    silent = (s["output/audio_gain"] == 0.0)[start:]
    excursions, mutes = _runs(over), _runs(silent)
    short = [(a, n) for a, n in excursions if n < DEBOUNCE]
    long_ = [(a, n) for a, n in excursions if n >= DEBOUNCE]
    assert len(short) >= 3 and len(long_) >= 5, excursions  # the signal must exercise both sides
    # An excursion shorter than the debounce does not cut the volume at all.
    for a, n in short:
        assert not silent[a: a + n + RELEASE].any(), (a, n)
    # A longer one cuts it once the debounce has run, for as long as the level
    # stays over, and for the release after that.
    assert len(mutes) == len(long_), (mutes, long_)
    for (a, n), (ma, mn) in zip(long_, mutes):
        assert ma == a + DEBOUNCE - 1, (a, n, ma, mn)
        assert ma + mn == a + n + RELEASE, (a, n, ma, mn)
    # And with the limit pinned at 3 uV, the limit is the base level times the margin.
    assert np.allclose(s["hbeta_guard_t"][start + FS:], HBETA_BASE)
    np.testing.assert_allclose(s["hbeta_guard_level"][start + FS:], s["hbeta_smooth"][start + FS:] / 3.0)


def test_high_beta_guard_limit_follows_its_margin():
    # The same bursts, with the limit raised far out of reach: nothing is cut.
    assert _json()["controls"]["hbeta_guard_margin"]["default"]["value"] == 3.0
    s, start, _ = _run(_guard_block(), pins={**PINS, "hbeta_guard_margin": 20.0})
    assert (s["output/audio_gain"][start + 2 * FS:] > 0).all()


def _muscle_block(seed=7):
    block = _signal(30.0, ON, seed=seed)
    a, m = 10 * FS, 4 * FS
    block[a: a + m] += 10.0 * np.sin(2 * np.pi * 80.0 * np.arange(m) / FS)
    return block, slice(a + FS, a + m)


@pytest.mark.parametrize("backend", _backends())
def test_muscle_guard_is_off_by_default_and_mutes_when_switched_on(backend):
    block, burst = _muscle_block()
    s, start, _ = _run(block, backend=backend)
    assert (s["output/audio_gain"][start:][burst] > 0.5).all(), "off: 80 Hz does not touch the volume"
    s, start, _ = _run(block, backend=backend, choices={"artifact_guard": "on"},
                       pins={**PINS, "emg_guard_uv": 1.0})
    g = s["output/audio_gain"][start:]
    assert (g[burst] == 0.0).all(), "on: the volume is cut for the burst"
    assert (g[burst.stop + FS:] > 0.5).all() and (g[2 * FS: burst.start - FS] > 0.5).all()
    # Switched on mid-session instead (a live switch since 1.7.0): set with the
    # pins at the start of the block, on the default program. Same cut.
    live, start, _ = _run(block, backend=backend, pins={**PINS, "emg_guard_uv": 1.0, "artifact_guard": 1.0})
    np.testing.assert_array_equal(live["output/audio_gain"][start + FS // 10:], g[FS // 10:])


# --------------------------------------------------------------------------
# the smoothing
# --------------------------------------------------------------------------
def test_more_volume_smoothing_steadies_the_volume():
    # Two wandering rhythms with the same statistics through the warm-up and
    # the block, thresholds where the warm-up seeds them. The default is fast
    # (latency first); a practitioner who finds it jittery raises
    # `volume_smoothing`, and at 400 ms the 90th percentile of the change
    # between samples 100 ms apart is at most 0.21 (two 400 ms averages, the
    # 1.2.0 chain, gave 0.10; the gate it replaced, heard as choppy, 0.40-0.45),
    # while the volume still uses most of its range. 1.6.0's rates (80 / 60)
    # give 0.19-0.20 here, 1.5.0's (72 / 75) 0.19: the 8-12 Hz line now sits
    # mid-range instead of on the flat top of its sigmoid, so 8-12 Hz moves the
    # volume a little more (median volume 0.45-0.60, was 0.60-0.68).
    for seed in (11, 12, 13):
        x = _rhythms(WARMUP_S + 180.0, seed=seed)
        s, start, _ = _run(x[WARMUP_S * FS:], warm=x[: WARMUP_S * FS], pins={"volume_smoothing": 400.0})  # ms, live
        g = s["output/audio_gain"][start + 2 * FS:]
        change = np.abs(np.diff(g[:: FS // 10]))
        assert np.percentile(change, 90) <= 0.21, (seed, np.percentile(change, 90))
        p10, p90 = np.percentile(g, [10, 90])
        assert p10 < 0.25 and p90 > 0.6, (seed, p10, p90)  # most of the range


def test_a_sustained_change_in_both_bands_reaches_the_volume_fast():
    # Both bands off target, then both on target at once and held. Two 400 ms
    # averages took about 1 s to half the change here (1.12 s on recordings);
    # the 100 ms default takes about 0.3 s to start and 0.4 s to half, inside
    # or near the 250-350 ms latency guideline.
    block = np.concatenate([_signal(15.0, [(14.0, 1.0), (10.0, 9.0)], seed=1),
                            _signal(15.0, [(14.0, 4.0), (10.0, 3.0)], seed=2)])
    s, start, _ = _run(block)
    g = s["output/audio_gain"][start:]
    before, after = g[10 * FS: 15 * FS].mean(), g[-5 * FS:].mean()
    assert before < 0.05 and after > 0.9
    half = int(np.argmax(g[15 * FS:] >= (before + after) / 2.0)) / FS
    assert 0.2 <= half <= 0.45, half
    first = int(np.argmax(g[15 * FS:] >= before + 0.1 * (after - before))) / FS
    assert first <= 0.35, first


# --------------------------------------------------------------------------
# thresholds: held in the default style, moving in the other
# --------------------------------------------------------------------------
# What these two pin is the threshold STYLE (held vs following), so they run at
# the rates their volume figures were written for, 1.5.0's 72 / 75; 1.6.0's
# 80 / 60 put the 8-12 Hz line mid-range and every level here lower.
OLD_RATES = {"up_reward_pct": 28.0, "alpha_inhibit_rate": 75.0}


def _sustained_rise(style):
    """Wandering rhythms through the warm-up, then 13-15 Hz at twice that level for four minutes."""
    warm = _rhythms(WARMUP_S, seed=21)
    block = _rhythms(240.0, seed=22, up=3.0)
    return _run(block, warm=warm, choices={"threshold_style": style}, pins=None, rates=OLD_RATES)


def test_default_style_holds_the_thresholds_where_the_warm_up_put_them():
    s, start, _ = _sustained_rise("baseline")
    for name, pct in (("up_t", 28), ("alpha_t", 75)):
        t = s[name][start + FS:]
        assert np.ptp(t) == 0.0, f"{name} must not move after the warm-up"
        smooth = s[name.replace("_t", "_smooth")][(WARMUP_S - 60) * FS: WARMUP_S * FS]
        want = np.percentile(smooth, pct)
        assert abs(t[0] - want) <= 0.05 * want, (name, t[0], want)
    assert np.ptp(s["hbeta_guard_t"][start + FS:]) == 0.0
    # A sustained rise therefore keeps the volume up.
    assert s["output/audio_gain"][-60 * FS:].mean() > 0.6


def test_adaptive_style_follows_the_signal_so_the_bar_climbs_to_meet_the_rise():
    held, start, _ = _sustained_rise("baseline")
    s, start, _ = _sustained_rise("adaptive")
    assert s["up_t"][-1] > 1.6 * s["up_t"][start + FS]
    assert s["output/audio_gain"][-60 * FS:].mean() < held["output/audio_gain"][-60 * FS:].mean() - 0.2


def test_the_default_style_is_baseline():
    text = PATH.read_text()
    assert 'default = "baseline"' in text.split("threshold_style = mode", 1)[1].split("}", 1)[0]


# --------------------------------------------------------------------------
# scoring and the optional chime
# --------------------------------------------------------------------------
def _held(block, **kw) -> float:
    s, start, _ = _run(block, **kw)
    h = s["reward.event.holds"][start:]
    return float((h[len(h) // 2:] > 0).mean())


@pytest.mark.parametrize("backend", _backends())
def test_the_scoring_event_holds_only_while_both_bands_are_on_target(backend):
    assert _held(_signal(20.0, ON), backend=backend) > 0.95
    assert _held(_signal(20.0, [(14.0, 1.0), (10.0, 2.0)]), backend=backend) == 0.0
    assert _held(_signal(20.0, [(14.0, 4.0), (10.0, 12.0)]), backend=backend) == 0.0


def test_the_scoring_event_does_not_hold_while_the_high_beta_guard_is_over_its_limit():
    assert _held(_signal(20.0, ON + [(25.0, 12.0)])) == 0.0


def test_the_scoring_event_uses_the_gate_siblings_timing():
    ev = _named(_json()["reward"]["event"])
    assert _ms(ev["duration"]) == 304.0
    assert _ms(ev["tolerance"]) == 300.0


def _on_off_block():
    """Both bands on target for 6 s, off for 6 s, five times."""
    return np.concatenate([_signal(6.0, tones, seed=k)
                           for k in range(5) for tones in (ON, [(14.0, 0.8), (10.0, 2.0)])])


#: The chime waits for both bands to stay on target for 0.5 s; the scoring
#: event comes true after 304 ms of the same condition. So a chime lands this
#: many samples after the scoring event's onset (give or take one host chunk).
CHIME_HOLD_S = 0.5
CHIME_LAG = round((CHIME_HOLD_S - 0.304) * FS)


def _lands_after_its_onset(events, onsets):
    return len(events) == len(onsets) and all(
        abs(t - (o + CHIME_LAG)) <= FS // 10 for (t, _), o in zip(events, onsets))


def test_the_chime_waits_half_a_second_on_target_and_is_spaced_by_the_host():
    ev = _named(_json()["output"]["audio_chime"])
    assert _ms(ev["duration"]) == CHIME_HOLD_S * 1000
    # Refrain has no refractory period; the host keeps chimes 20 s apart.
    assert _json()["meta"]["chime_min_interval_s"]["value"] == 20.0


@pytest.mark.parametrize("backend", _backends())
def test_one_chime_per_sustained_hold_by_default_and_none_when_switched_off(backend):
    _, _, events = _run(_on_off_block(), backend=backend, choices={"chime": "off"})
    assert events == []
    s, start, events = _run(_on_off_block(), backend=backend)
    assert [c for _, c in events] == ["audio_chime"] * 5, events
    # Each lands 0.5 s into its hold. The first hold is already under way when
    # the block starts (the event's state in the first chunk predates the
    # pinned thresholds), so its onset and its chime are both left out.
    onsets = [start + a for a, _ in _runs(s["reward.event.holds"][start:] > 0) if a > FS // 10]
    assert _lands_after_its_onset(events[1:], onsets), (events, onsets)


def test_the_chime_does_not_repeat_until_the_condition_has_been_false_for_a_second():
    # On target, a gap of under a second, on target again, a long gap, on target:
    # the scoring event comes true three times, the chime sounds twice.
    off = [(14.0, 0.2), (10.0, 2.0)]
    block = np.concatenate([_signal(d, tones, seed=k) for k, (d, tones) in enumerate(
        [(1.0, off), (6.0, ON), (1.0, off), (6.0, ON), (6.0, off), (6.0, ON)])])
    s, start, events = _run(block)
    held = s["reward.event.holds"][start + FS // 2:] > 0
    onsets = [start + FS // 2 + a for a, _ in _runs(held)]
    gaps = [n for _, n in _runs(~held)][1:]      # the two stretches between the three
    assert len(onsets) == 3, onsets
    assert len(gaps) == 2 and gaps[0] < FS < gaps[1], gaps  # one under a second, one over
    assert _lands_after_its_onset(events, [onsets[0], onsets[2]]), (events, onsets)


# --------------------------------------------------------------------------
# the drowsiness guard
# --------------------------------------------------------------------------
# A sustained rise of 5-8 Hz activity mutes the volume; blinks, which carry
# most of their energy below 5 Hz, and a rise of alpha above 8 Hz do not.
# Every signal here has steady 5-8 Hz activity at `SLOW_UV` in the warm-up,
# so the guard's base level is set by the warm-up, as in a session.
SLOW_UV = 3.0
SLOW = (5.5, 7.5)   # inside the guard's band, clear of both its edges


def _drowsy_warmup(seed=21):
    return _warmup() + _band_noise(WARMUP_S, SLOW, SLOW_UV, seed)


def _slow_block(levels, seed=22):
    """Both trained bands on target, with 5-8 Hz noise at `levels`: a list of
    (seconds, uV) stretches. The noise is one stream scaled stretch by stretch,
    so only its amplitude steps."""
    total = sum(d for d, _ in levels)
    noise = _band_noise(total, SLOW, 1.0, seed)
    scale = np.concatenate([np.full(int(d * FS), uv) for d, uv in levels])
    return _signal(total, ON, seed=seed + 1) + noise * scale


def _blinks(seconds, amp_uv, seed):
    """One blink every 2-4 s: a 0.2-0.4 s raised-cosine pulse of 80-100% of `amp_uv`."""
    rng = np.random.default_rng(seed)
    n = int(seconds * FS)
    x = np.zeros(n)
    k = int(rng.uniform(0, 2) * FS)
    while True:
        w = int(rng.uniform(0.2, 0.4) * FS)
        if k + w >= n:
            return x
        x[k: k + w] += amp_uv * rng.uniform(0.8, 1.0) * np.hanning(w)
        k += int(rng.uniform(2, 4) * FS)


def _fz_background(seconds, seed, slow_rms=4.5):
    """Broadband 1/f noise (power falling as 1/f), scaled so 5-8 Hz carries
    `slow_rms`: about what the warm-ups of three Fz sessions on a clinical
    amplifier measured. Blinks are judged against this, not against a bare
    band, because the rest of the spectrum is what they have to stand out from."""
    n = int(seconds * FS)
    spec = np.fft.rfft(np.random.default_rng(seed).standard_normal(n))
    f = np.fft.rfftfreq(n, 1 / FS)
    spec[1:] /= np.sqrt(f[1:])
    spec[0] = 0
    x = np.fft.irfft(spec, n)
    y = sg.sosfilt(sg.butter(4, DROWSY_BAND, "band", fs=FS, output="sos"), x)[5 * FS:]
    return x * slow_rms / y.std()


def _drowsy_run(block, **kw):
    kw.setdefault("pins", GUARD_PINS)
    return _run(block, warm=kw.pop("warm", _drowsy_warmup()), **kw)


def test_drowsiness_guard_defaults_on_5_to_8_hz_30_s_margin_1_5():
    ir = _json()
    assert_switch(_ir(Q21), "drowsy_guard", True)  # a live switch since 1.7.0
    assert ir["controls"]["drowsy_margin"]["default"]["value"] == DROWSY_MARGIN
    args = _named(ir["derives"]["theta_envelope"]["expression"])
    assert [e["default"] for e in args["band"]["elements"]] == list(DROWSY_BAND)
    window, src = _smooth_chain(ir["derives"]["theta_slow"]["expression"])
    assert (window, src) == ([DROWSY_WINDOW_S * 1000.0], "derive/theta_envelope")
    # Held in both styles: the limit is the seeded base level, never a percentile.
    for style in ("baseline", "adaptive"):
        t = _json(choices={"threshold_style": style})["thresholds"]["drowsy_guard_t"]
        assert "percentile" not in str(t), style


@pytest.mark.parametrize("backend", _backends())
def test_drowsiness_guard_mutes_on_a_sustained_slow_rise_after_the_debounce_and_releases(backend):
    # 60 s as in the warm-up, 150 s at 2.5 times that, then 150 s back.
    s, start, _ = _drowsy_run(_slow_block([(60, SLOW_UV), (150, 2.5 * SLOW_UV), (150, SLOW_UV)]),
                              backend=backend)
    over = (s["drowsy_guard_level"] > s["drowsy_guard_t"])[start:]
    silent = (s["output/audio_gain"] == 0.0)[start:]
    assert not over[: 60 * FS].any() and not silent[: 60 * FS].any()
    excursions, mutes = _runs(over), _runs(silent)
    assert len(excursions) == 1 and len(mutes) == 1, (excursions, mutes)
    (a, n), (ma, mn) = excursions[0], mutes[0]
    # The 30 s average crosses 1.5 times its warm-up level about 30 s x ln(2.5/1)
    # = 27 s after the rise; allow for the noise in both.
    assert 5 * FS < a - 60 * FS < 45 * FS, a / FS
    # Then the debounce, then the release, exactly as for the other guards.
    assert ma == a + DEBOUNCE - 1, (a, ma)
    assert ma + mn == a + n + RELEASE, (a, n, ma, mn)
    # It holds the volume off for the rest of the raised stretch and lets go
    # within a minute of the fall (about 30 s x ln(1.5/0.5) = 33 s).
    assert ma + mn > 210 * FS
    assert ma + mn < 270 * FS


def _blink_on_time(amp_uv, *, in_warmup, backend="rust"):
    warm = _warmup() + _fz_background(WARMUP_S, 51)
    if in_warmup:
        warm = warm + _blinks(WARMUP_S, amp_uv, 52)
    block = _signal(180.0, ON, seed=53) + _fz_background(180.0, 54) + _blinks(180.0, amp_uv, 55)
    s, start, _ = _run(block, warm=warm, backend=backend, pins=GUARD_PINS)
    return float((s["drowsy_guard_level"] > s["drowsy_guard_t"])[start:].mean())


@pytest.mark.parametrize("backend", _backends())
def test_blink_trains_do_not_trip_the_drowsiness_guard(backend):
    # One blink every 2-4 s. Up to 200 uV it never trips, even when the blinks
    # start only after the warm-up and so are measured against a warm-up that
    # had none; up to 300 uV when the warm-up had them too, as it does for a
    # person who blinks that much.
    for amp_uv in (100.0, 200.0):
        assert _blink_on_time(amp_uv, in_warmup=False, backend=backend) == 0.0, amp_uv
    for amp_uv in (100.0, 200.0, 300.0):
        assert _blink_on_time(amp_uv, in_warmup=True, backend=backend) == 0.0, amp_uv


def test_known_limit_a_300_uv_blink_train_that_starts_after_the_warm_up_trips_it():
    # Pinned so a change that moves it is seen. 300 uV blinks every 2-4 s add
    # about as much 5-8 Hz activity as a 1.5-fold rise, and nothing in the
    # language can tell them apart by band alone. The guide says so.
    assert _blink_on_time(300.0, in_warmup=False) > 0.2


def test_a_rise_of_alpha_does_not_trip_the_drowsiness_guard():
    # 9-11 Hz going from nothing to 8 uV over two minutes: the volume falls, as
    # the rule says, but the drowsiness guard does not cut it.
    n = 240 * FS
    ramp = np.clip(np.arange(n) / (120 * FS), 0, 1)
    block = _slow_block([(240, SLOW_UV)]) + ramp * _band_noise(240, (9.0, 11.0), 8.0, 41)
    s, start, _ = _drowsy_run(block)
    assert not (s["drowsy_guard_level"] > s["drowsy_guard_t"])[start:].any()


@pytest.mark.parametrize("style", ["baseline", "adaptive"])
def test_the_drowsiness_limit_is_held_from_the_warm_up_in_either_style(style):
    s, start, _ = _drowsy_run(_slow_block([(60, SLOW_UV), (120, 2.5 * SLOW_UV), (60, SLOW_UV)]),
                              choices={"threshold_style": style})
    limit = s["drowsy_guard_t"][start:]
    assert np.ptp(limit) == 0.0, style
    # And it is the warm-up's level: the median of the 30 s average over the
    # warm-up's last minute.
    seed = np.median(s["theta_slow"][start - 60 * FS: start])
    assert limit[0] == pytest.approx(seed, rel=0.02), (limit[0], seed)


@pytest.mark.parametrize("backend", _backends())
def test_drowsiness_guard_off_changes_nothing_else(backend):
    # The same rise that the guard cuts: with the switch off its limit is out of
    # reach, nothing is cut, and the volume is the two scores' product throughout.
    block = _slow_block([(60, SLOW_UV), (150, 2.5 * SLOW_UV)])
    on, start, _ = _drowsy_run(block, backend=backend)
    off, _, _ = _drowsy_run(block, backend=backend, choices={"drowsy_guard": "off"})
    assert (on["output/audio_gain"][start:] == 0.0).any()
    assert not (off["drowsy_guard_level"] > off["drowsy_guard_t"]).any()
    assert off["drowsy_guard_t"][start] >= 1e8
    sl = slice(start + 2 * FS, None)
    g = off["output/audio_gain"][sl]
    want = (_sig(STEEPNESS * (off["up_smooth"] / off["up_t"] - 1))
            * _sig(STEEPNESS * (off["alpha_t"] / off["alpha_smooth"] - 1)))[sl]
    hb = (off["hbeta_guard_level"] > off["hbeta_guard_t"])[sl]
    assert not hb.any()
    np.testing.assert_allclose(g, want, rtol=1e-6, atol=1e-9)
    # Every stream the guard does not feed is identical on and off.
    for name in ("up_smooth", "alpha_smooth", "up_t", "alpha_t", "hbeta_guard_level"):
        np.testing.assert_array_equal(on[name], off[name], err_msg=name)


# --------------------------------------------------------------------------
# autopilot (1.4.0)
# --------------------------------------------------------------------------
@pytest.mark.parametrize("style,knobs", [
    ("adaptive", {"up_reward_pct": ("up", "harder"), "alpha_inhibit_rate": ("alpha", "easier")}),
    ("baseline", {"up_threshold_uv": ("up", "harder"), "alpha_threshold_uv": ("alpha", "easier")}),
])
def test_autopilot_moves_the_setting_that_is_live_in_each_style(style, knobs):
    # The rates only seed the lines in the baseline style, so there autopilot
    # moves the lines. 8-12 Hz is trained down: raising its line is easier.
    ir = _ir(Q21, {"threshold_style": style})
    got = {n: c.autopilot for n, c in ir.controls.items() if c.autopilot is not None}
    assert {n: (p.fixes, p.higher_is) for n, p in got.items()} == knobs
    assert {p.apply for p in got.values()} == {"auto"}


def test_autopilot_block_targets_the_design_rates_and_watches_every_guard():
    ap = _ir(Q21).autopilot
    assert ap.evidence == "exploratory"
    assert ap.reward_target == (0.40, 0.60)
    assert ap.balance_margin == pytest.approx(0.10)
    assert ap.phases is None
    assert ap.tighten_first == ("alpha", "up")
    assert {g.inhibit for g in ap.guards} == {"hbeta", "emg", "drowsy"}
    assert all(g.say for g in ap.guards)


def test_design_rates_are_80_and_60_and_autopilot_can_ease_from_them():
    # 1.6.0: 13-15 Hz above its line 80% of the time (stored as the 20th
    # percentile), 8-12 Hz below its own 60%; in the adaptive style each rate
    # keeps room to move both ways within its autopilot limits.
    j = ir_to_json_obj(_ir(Q21, {"threshold_style": "adaptive"}))
    c = j["controls"]
    assert c["up_reward_pct"]["default"]["value"] == 20
    assert c["alpha_inhibit_rate"]["default"]["value"] == 60
    lo, hi = c["up_reward_pct"]["autopilot"]["limits"]
    assert lo < 20 < hi
    lo, hi = c["alpha_inhibit_rate"]["autopilot"]["limits"]
    assert lo < 60 < hi
    # The baseline lines are seeded from exactly those rates.
    b = ir_to_json_obj(_ir(Q21))["controls"]
    assert b["up_threshold_uv"]["seed"]["target_pct"]["target"] == "control/up_reward_pct"
    assert b["alpha_threshold_uv"]["seed"]["target_pct"]["target"] == "control/alpha_inhibit_rate"
    assert ir_to_json_obj(_ir(Q21))["autopilot"]["balance_margin"] == 0.1
