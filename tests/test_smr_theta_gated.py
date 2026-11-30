"""Behaviour gates for smr_theta_gated.refrain, run on BOTH evaluator backends.

The protocol is the classic gated SMR recipe - reward and tone only while SMR
is above its threshold AND theta is below its own AND high-beta is below its
own - on one-stage `band_envelope` derives with declared latencies. These
tests drive the real evaluator with authored synthetic EEG (sinusoids at
5.5 Hz, 14 Hz and 25 Hz plus low white noise, amplitudes switched per
segment) and read what it decided from the recorded per-sample streams.

Authored signals test code behaviour, not anything about a person: a
sinusoid's envelope is its amplitude, so each segment's answer is known
before the engine runs.

The structural fuzz gate cannot see this file for the reason
test_smr_spindle.py's docstring gives (a `band_envelope` reward has no SOS
for the fuzzer to classify), so these are the behavioural gates for it.
"""
from __future__ import annotations

import importlib.util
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
PATH = ROOT / "protocols" / "eeg" / "smr_theta_gated.refrain"
PROTOCOL_ID = "smr_theta_gated"
_PROFILES = Path(refrain.__file__).parent / "amp_profiles"
Q21 = load_amp_profile(str(_PROFILES / "q21.json"))
BRAINBIT = load_amp_profile(str(_PROFILES / "brainbit_flex.json"))
FS = 250
CHUNK = 25  # 100 ms, as the recorder pushes
CHANS = tuple(sorted(BRAINBIT.channel_names()))
SITE = [c.upper() for c in CHANS].index("CZ")

# What the dwell and the warm-up default to in the file. Read back from the IR
# in the tests that depend on them, so a changed default fails loudly there
# instead of silently shifting what a segment means.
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
    only. Low white noise (0.3 uV) keeps every band and the EMG band
    non-degenerate without moving any envelope much.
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


def _run(ir, x: np.ndarray, backend: str, *, skip_warmup: bool = False, controls=None) -> dict:
    """Push `x` on Cz in 100 ms chunks; return each recorded stream, concatenated."""
    ev = Evaluator.live(
        ir, sample_rate_hz=float(FS), channel_names=CHANS,
        backend=backend, record_streams=True,
    )
    for name, value in (controls or {}).items():
        ev.set_control(name, value)
    ev.start(skip_warmup=skip_warmup)
    X = np.zeros((len(x), len(CHANS)))
    X[:, SITE] = x
    out: dict[str, list] = {}
    states = []
    for k in range(0, len(x) - CHUNK + 1, CHUNK):
        states.append(ev.state)  # the state this chunk is processed in
        ev.step_chunk(X[k: k + CHUNK])
        for key, v in ev.last_streams().items():
            out.setdefault(key, []).append(np.asarray(v, dtype=float))
    streams = {k: np.concatenate(v) for k, v in out.items()}
    streams["_state_per_chunk"] = states
    return streams


def _window(streams: dict, start_s: float, end_s: float) -> dict:
    a, b = int(start_s * FS), int(end_s * FS)
    return {k: v[a:b] for k, v in streams.items() if isinstance(v, np.ndarray)}


def _longest_run(mask: np.ndarray) -> int:
    best = cur = 0
    for m in mask:
        cur = cur + 1 if m else 0
        best = max(best, cur)
    return best


# --------------------------------------------------------------------------
# the file builds, and it is the only protocol with this id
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


def test_does_not_change_existing_protocols():
    # The id is new: no existing file was renamed into it, and nothing else in
    # the library answers to it. (The catalog is finalised with the guide.)
    ids = [refrain.parse_file(str(p)).protocol.name for p in sorted((ROOT / "protocols").rglob("*.refrain"))]
    assert ids.count(PROTOCOL_ID) == 1, ids.count(PROTOCOL_ID)
    assert len(ids) == len(set(ids)), "duplicate protocol ids in the library"


def test_declared_latencies_meet_floors():
    # Every envelope is one band_envelope stage, at the decided latency, at or
    # above its band's 1000 / bandwidth ms floor at the declared default edges.
    ir = ir_to_json_obj(_ir(Q21))
    want = {"smr_envelope": 320.0, "theta_envelope": 340.0, "high_beta_envelope": 320.0}
    assert sorted(ir["derives"]) == sorted(want)
    for derive, ms in want.items():
        names, call = _chain(ir["derives"][derive]["expression"])
        assert names == ["band_envelope"], f"{derive} is {names}"
        args = {a["name"]: a["value"] for a in call["args"] if a["name"]}
        assert _num(args["latency"]) == ms, derive
        lo, hi = (_num(e) for e in args["band"]["elements"])
        assert _num(args["latency"]) >= 1000.0 / (hi - lo), derive
        assert _floor_violation(call) is None, derive


# --------------------------------------------------------------------------
# the gate, adaptive thresholds, after the declared warm-up
# --------------------------------------------------------------------------
# Warm-up and the first minute of run at a middling level, so each adaptive
# percentile window is full of it; then a 5 s test segment. Five seconds is
# inside the time a 2-minute percentile takes to chase a step - the 95th
# percentile high-beta threshold moves after 6 s of a new level (5% of the
# window), theta's 80th after 24 s - so the segment sees the thresholds the
# settling period set.
#
# The EMG guard is switched off here: on white noise its 95th-percentile mute
# fires on about a quarter of samples (measured), zeroing the recorded tone
# for a reason unrelated to the gate under test.
SETTLE = (WARMUP_S + 60, 3.0, 3.0, 1.5)
SEG_S = 5.0
SEG_START = WARMUP_S + 60


def _adaptive(segment, backend):
    ir = _ir(threshold_style="adaptive", artifact_guard="off")
    streams = _run(ir, _signal([SETTLE, (SEG_S, *segment)]), backend)
    assert streams["_state_per_chunk"][-1] == "run"
    return streams


@pytest.mark.parametrize("backend", _backends())
def test_reward_holds_when_smr_high_theta_low(backend):
    # SMR well above where it settled, theta and high-beta below: all three
    # terms are met, so after the envelope has caught up the reward holds and
    # the tone sounds.
    s = _window(_adaptive((8.0, 1.0, 0.5), backend), SEG_START + 1.0, SEG_START + SEG_S)
    holds = s["reward.event.holds"] > 0.5
    assert holds.mean() >= 0.80, holds.mean()
    gain = s["output/audio_gain"]
    assert (gain[holds] > 0).all(), "the tone is silent while the reward holds"


@pytest.mark.parametrize("backend", _backends())
def test_theta_above_threshold_blocks_reward_and_silences_tone(backend):
    # Same SMR as the rewarded segment; theta stepped far above its threshold.
    # Theta is a term of the reward, so the reward never holds - and the tone
    # is gated on the hold, so the trainee hears nothing either.
    streams = _adaptive((8.0, 15.0, 0.5), backend)
    s = _window(streams, SEG_START + 0.34, SEG_START + SEG_S)  # one theta latency
    assert (s["theta_envelope"] > s["theta_t"]).mean() >= 0.95, "theta did not clear its threshold"
    assert (s["smr_envelope"] > s["smr_t"]).mean() >= 0.80, "SMR was not rewarded-level"
    assert (s["reward.event.holds"] < 0.5).mean() >= 0.95
    assert (s["output/audio_gain"] == 0).mean() >= 0.95


@pytest.mark.parametrize("backend", _backends())
def test_high_beta_above_threshold_blocks_reward(backend):
    streams = _adaptive((8.0, 1.0, 10.0), backend)
    s = _window(streams, SEG_START + 0.32, SEG_START + SEG_S)  # one high-beta latency
    assert (s["high_beta_envelope"] > s["hbeta_t"]).mean() >= 0.95
    assert (s["smr_envelope"] > s["smr_t"]).mean() >= 0.80
    assert (s["reward.event.holds"] < 0.5).mean() >= 0.95
    assert (s["output/audio_gain"] == 0).mean() >= 0.95


# --------------------------------------------------------------------------
# the dwell
# --------------------------------------------------------------------------
@pytest.mark.parametrize("backend", _backends())
def test_reward_needs_the_dwell(backend):
    # Thresholds pinned by the operator (baseline style, written before start,
    # which disarms the warm-up seed) so SMR alone decides the condition:
    # theta and high-beta thresholds far above anything in the signal. Then
    # one SMR burst that keeps the envelope over threshold for about 100 ms,
    # and - so the test cannot pass by the reward never firing at all - one
    # that keeps it there for over a second.
    ir = _ir(threshold_style="baseline")
    dwell_ms = _num(ir_to_json_obj(ir)["controls"]["reward_dwell"]["default"])
    assert dwell_ms == 250.0
    controls = {"smr_threshold_uv": 4.0, "theta_threshold_uv": 30.0, "hbeta_threshold_uv": 30.0}
    x = _signal([(20.0, 1.0, 1.0, 0.5)])
    t = np.arange(len(x)) / FS

    def burst(at_s, dur_s, uv):
        m = (t >= at_s) & (t < at_s + dur_s)
        x[m] += uv * np.hanning(m.sum()) * np.sin(2 * np.pi * 14.0 * t[m])

    burst(5.0, 0.3, 5.5)    # short: envelope over 4 uV for ~100 ms
    burst(12.0, 2.0, 8.0)   # long: envelope over 4 uV for > 1 s
    s = _run(ir, x, backend, skip_warmup=True, controls=controls)
    cond = s["smr_envelope"] > s["smr_t"]
    holds = s["reward.event.holds"] > 0.5

    short = slice(int(3 * FS), int(9 * FS))
    run = _longest_run(cond[short])
    assert 0 < run, "the short burst never crossed threshold - it tests nothing"
    assert run * 1000 / FS <= 150, f"short burst held the condition {run * 1000 / FS:.0f} ms"
    assert not holds[short].any(), "a sub-dwell burst set the reward"

    long_ = slice(int(10 * FS), int(18 * FS))
    assert _longest_run(cond[long_]) * 1000 / FS > dwell_ms * 2
    assert holds[long_].any(), "a burst well past the dwell never set the reward"


# --------------------------------------------------------------------------
# baseline style: thresholds come from the warm-up and then stay put
# --------------------------------------------------------------------------
@pytest.mark.parametrize("backend", _backends())
def test_baseline_thresholds_come_from_the_warmup(backend):
    ir = _ir(threshold_style="baseline")
    j = ir_to_json_obj(ir)
    assert j["session"]["phases"][0]["name"] == "warmup"
    assert j["session"]["phases"][0]["duration_ms"] == WARMUP_S * 1000
    defaults = {
        name: _num(j["controls"][name]["default"])
        for name in ("smr_threshold_uv", "theta_threshold_uv", "hbeta_threshold_uv")
    }
    pcts = {
        name: _num(j["controls"][rate]["default"])
        for name, rate in (
            ("smr_threshold_uv", "smr_reward_pct"),
            ("theta_threshold_uv", "theta_inhibit_rate"),
            ("hbeta_threshold_uv", "hbeta_inhibit_rate"),
        )
    }
    # SMR envelope about 5 uV through the warm-up, then the same signal for a
    # minute of run - long enough that a rolling threshold would have moved.
    x = _signal([(WARMUP_S + 60, 5.0, 3.0, 1.5)], seed=3)
    s = _run(ir, x, backend)
    states = s["_state_per_chunk"]
    first_run = states.index("run")
    assert first_run * CHUNK == WARMUP_S * FS, "warm-up did not end where declared"
    run_at = first_run * CHUNK
    seed_from = run_at - SEED_WINDOW_S * FS

    for tap, derive, control in (
        ("smr_t", "smr_envelope", "smr_threshold_uv"),
        ("theta_t", "theta_envelope", "theta_threshold_uv"),
        ("hbeta_t", "high_beta_envelope", "hbeta_threshold_uv"),
    ):
        want = float(np.percentile(s[derive][seed_from:run_at], pcts[control]))
        got = float(s[tap][run_at])
        assert got != pytest.approx(defaults[control]), f"{tap} is still the literal default"
        assert got == pytest.approx(want, rel=0.30), (tap, got, want)
        held = s[tap][run_at:]
        assert len(held) == 60 * FS
        assert held.max() - held.min() < 1e-9, f"{tap} moved during the run phase"
