# Copyright 2026 Refrain Protocols Authors.
"""Gates for lowbeta_up_alpha_down.refrain: a plain three-band gate, measured.

The protocol plays a tone only while 13-15 Hz is above its threshold AND 8-12 Hz
is below its threshold AND 20-30 Hz is below its threshold. Nothing else is
checked. These tests pin three kinds of thing:

- the wiring (which envelope, which design, which latency, which session);
- the rule, on synthetic signals whose answer is known by construction, on
  BOTH evaluator backends, plus the claim that the thresholds are held in the
  default style and move in the other;
- the figures the header states: the realised delay of each envelope and how
  much a neighbouring frequency leaks into it.

They say nothing about EEG. The header's reward-time and interruption figures
come from replaying recordings that do not ship here.

A note on how the engine is driven. The protocol's thresholds are seeded from
the muted warm-up, and a seeded control that never gets its seed FAILS CLOSED:
the evaluator mutes the output for the rest of the session. `start(skip_warmup=True)`
therefore silences this protocol for good, so every test here runs the real
two-minute warm-up and then the block. Both backends do that in well under a
second per run. Where a test needs known thresholds it pins them with
`set_control` right after the seed has fired, which is what a practitioner's
live adjustment does.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

refrain = pytest.importorskip("refrain")
pytest.importorskip("scipy")
from refrain.amp_profile import load_amp_profile  # noqa: E402
from refrain.eval_ import Evaluator  # noqa: E402
from refrain.ir_json import ir_to_json_obj  # noqa: E402
from refrain.resolver import resolve  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from measure_envelopes import lag_and_r, reference_envelope  # noqa: E402

PATH = ROOT / "protocols" / "eeg" / "lowbeta_up_alpha_down.refrain"
_PROFILES = Path(refrain.__file__).parent / "amp_profiles"
Q21 = load_amp_profile(str(_PROFILES / "q21.json"))
BRAINBIT = load_amp_profile(str(_PROFILES / "brainbit_flex.json"))
FS = 250
WARMUP_S = 120

# What the header states. A change to either side has to change both.
#   declared latency (ms), and the delay realised on real recordings (ms).
HEADER = {
    "up_envelope": {"band": (13.0, 15.0), "declared": 256.0, "realised": 296},
    "alpha_envelope": {"band": (8.0, 12.0), "declared": 256.0, "realised": 256},
    "high_beta_envelope": {"band": (20.0, 30.0), "declared": 100.0, "realised": 100},
}
# Steady-tone leakage, dB relative to the same tone at the band's own centre,
# as stated in the header: (tone Hz, envelope that reads it, dB).
LEAKS = [
    (10.0, "up_envelope", -27.5),
    (12.0, "up_envelope", -20.0),
    (13.0, "alpha_envelope", -23.0),
    (14.0, "alpha_envelope", -30.0),
]

# Thresholds pinned for the rule tests, in microvolts.
UP_T, ALPHA_T, HBETA_T = 2.0, 6.0, 3.0


def _backends() -> list[str]:
    return ["python"] + (["rust"] if importlib.util.find_spec("refrain_core") else [])


def _ir(amp=BRAINBIT, bindings=None):
    return resolve(refrain.parse_file(str(PATH)), amp, bindings=bindings)


def _json(amp=Q21) -> dict:
    return ir_to_json_obj(_ir(amp))


def _named(call: dict) -> dict:
    return {a["name"]: a["value"] for a in call["args"] if a.get("name")}


def _ms(node: dict) -> float:
    v = float(node["value"] if node["node"] == "number" else node["default"])
    return v * 1000.0 if node.get("unit") == "s" else v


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


def _warmup(seed=1):
    # Something for the seeds to read: a little of every band.
    return _signal(WARMUP_S, [(14.0, 1.5), (10.0, 4.0), (25.0, 1.5)], seed=seed)


def _run(block, *, backend="rust", warm=None, bindings=None, pin=True, pins=None, amp=BRAINBIT):
    """Warm-up then block, stepped like a host. Returns (streams, block_start_sample)."""
    ir = _ir(amp, bindings)
    chans = tuple(sorted(amp.channel_names()))
    ev = Evaluator.live(ir, sample_rate_hz=float(FS), channel_names=chans,
                        backend=backend, record_streams=True)
    ev.start()
    col = [c.upper() for c in chans].index("FZ")
    x = np.concatenate([_warmup() if warm is None else warm, block])
    X = np.zeros((len(x), len(chans)))
    X[:, col] = x
    out: dict[str, list[np.ndarray]] = {}
    step, start = FS // 10, WARMUP_S * FS
    for k in range(0, len(x) - step + 1, step):
        ev.step_chunk(X[k: k + step])
        for name, v in ev.last_streams().items():
            out.setdefault(name, []).append(np.asarray(v, dtype=float))
        if pin and k + step == start + step:
            # The seed has fired by now. Pin the thresholds so the rule is tested
            # against known numbers rather than whatever the warm-up produced.
            for name, uv in (pins or {"up_threshold_uv": UP_T, "alpha_threshold_uv": ALPHA_T,
                                    "hbeta_threshold_uv": HBETA_T}).items():
                ev.set_control(name, uv)
    return {k: np.concatenate(v) for k, v in out.items()}, start


def _tone_on(block, **kw) -> float:
    """Share of the settled second half of the block during which the tone sounds."""
    s, start = _run(block, **kw)
    g = s["output/audio_gain"][start:]
    return float((g[len(g) // 2:] > 0).mean())


# --------------------------------------------------------------------------
# wiring
# --------------------------------------------------------------------------
def test_resolves_and_runs_at_250_hz_on_both_backends_with_the_default_site():
    for amp in (Q21, BRAINBIT):
        ir = _ir(amp)
        j = ir_to_json_obj(ir)
        assert _named(j["inputs"]["raw"]["montage"])["active"]["value"] == "Fz"
    for backend in _backends():
        s, start = _run(_signal(10.0), backend=backend)
        assert len(s["raw"]) == start + 10 * FS


def test_the_two_backends_agree_on_every_stream_that_matters():
    block = _signal(20.0, [(14.0, 4.0), (10.0, 2.0)], seed=3)
    runs = {b: _run(block, backend=b)[0] for b in _backends()}
    if len(runs) < 2:
        pytest.skip("refrain_core wheel not built in this environment")
    py, rs = runs["python"], runs["rust"]
    for name in ("up_envelope", "alpha_envelope", "high_beta_envelope", "up_t", "alpha_t", "hbeta_t"):
        np.testing.assert_allclose(py[name], rs[name], rtol=1e-6, atol=1e-9, err_msg=name)
    assert np.array_equal(py["output/audio_gain"] > 0, rs["output/audio_gain"] > 0)
    assert (py["output/audio_gain"] > 0).any(), "the agreement is vacuous if neither backend sounds"


def test_three_weighted_envelopes_with_the_declared_latencies():
    ir = _json()
    for name, want in HEADER.items():
        args = _named(ir["derives"][name]["expression"])
        assert args["kind"]["value"] == "weighted", name
        assert _ms(args["latency"]) == want["declared"], name
        assert [e["default"] for e in args["band"]["elements"]] == list(want["band"]), name


def test_the_rule_is_one_up_and_two_downs_and_nothing_else():
    ir = _json()
    ev = ir["reward"]["event"]
    assert ev["callee"] == "dwell"
    cond = _named(ev)["condition"]
    assert cond["callee"] == "all_of"
    terms = cond["args"][0]["value"]["elements"]
    assert [(t["callee"], t["args"][0]["value"]["target"]) for t in terms] == [
        ("above", "derive/up_envelope"),
        ("below", "derive/alpha_envelope"),
        ("below", "derive/high_beta_envelope"),
    ]
    assert not ir["inhibits"], "no eye, drowsiness or muscle guard: the gate is the whole rule"
    assert set(ir["derives"]) == set(HEADER), "no band beyond the three"
    assert set(ir["output"]) == {"audio_gain"}, "tone only, no chime"


def test_start_requirement_and_forgiveness_are_what_the_header_states():
    ev = _named(_json()["reward"]["event"])
    assert _ms(ev["duration"]) == 304.0
    assert _ms(ev["tolerance"]) == 300.0
    text = PATH.read_text()
    assert "304 ms" in text and "300 ms" in text


def test_session_is_two_minutes_muted_one_twenty_minute_block_and_a_cooldown():
    ph = _json()["session"]["phases"]
    assert [(p["name"], p["duration_ms"], p["output_muted"]) for p in ph] == [
        ("warmup", 120_000.0, True),
        ("block", 1_200_000.0, False),
        ("cooldown", 30_000.0, True),
    ]


def test_visible_settings_are_site_threshold_style_and_one_rate_per_band():
    text = PATH.read_text()
    adv = text.split("advanced_controls", 1)[1].split("]", 1)[0]
    declared = {
        line.split("=")[0].strip()
        for line in text.split("controls {", 1)[1].split("session {", 1)[0].splitlines()
        if "= " in line and line.startswith("    ") and not line.startswith("     ")
    }
    visible = {c for c in declared if f'"{c}"' not in adv}
    assert visible >= {"threshold_style", "up_reward_pct", "alpha_inhibit_rate", "hbeta_inhibit_rate"}
    assert "site" not in visible and '"site"' in adv
    assert len(visible) == 4, sorted(visible)


# --------------------------------------------------------------------------
# the rule
# --------------------------------------------------------------------------
ON = [(14.0, 4.0), (10.0, 2.0)]


@pytest.mark.parametrize("backend", _backends())
def test_tone_is_on_when_the_low_beta_is_high_and_alpha_and_high_beta_are_low(backend):
    assert _tone_on(_signal(30.0, ON), backend=backend) > 0.95


@pytest.mark.parametrize("backend", _backends())
def test_tone_is_off_when_alpha_is_raised_alone(backend):
    assert _tone_on(_signal(30.0, ON + [(10.0, 12.0)]), backend=backend) == 0.0


@pytest.mark.parametrize("backend", _backends())
def test_tone_is_off_when_high_beta_is_raised_alone(backend):
    assert _tone_on(_signal(30.0, ON + [(25.0, 6.0)]), backend=backend) == 0.0


@pytest.mark.parametrize("backend", _backends())
def test_tone_is_off_when_the_low_beta_is_lowered_alone(backend):
    assert _tone_on(_signal(30.0, [(14.0, 0.5), (10.0, 2.0)]), backend=backend) == 0.0


def _dips(rule, tone, first=3 * FS):
    """(length in samples, tone sounded through all of it) for each stretch the rule is false."""
    out, i = [], first
    while i < len(rule):
        if rule[i]:
            i += 1
            continue
        j = i
        while j < len(rule) and not rule[j]:
            j += 1
        out.append((j - i, bool(tone[i:j].all())))
        i = j
    return out


def test_the_tone_starts_after_the_start_requirement():
    block = np.concatenate([_signal(10.0, [(14.0, 0.5), (10.0, 2.0)], seed=1),
                            _signal(10.0, ON, seed=2)])
    s, start = _run(block)
    rule = ((s["up_envelope"] > s["up_t"]) & (s["alpha_envelope"] < s["alpha_t"])
            & (s["high_beta_envelope"] < s["hbeta_t"]))[start:]
    tone = (s["output/audio_gain"] > 0)[start:]
    came_true = 10 * FS + int(np.argmax(rule[10 * FS:]))
    first_sound = came_true + int(np.argmax(tone[came_true:]))
    assert 75 <= first_sound - came_true <= 77, "304 ms before the tone starts"


def test_a_dip_shorter_than_the_forgiveness_does_not_stop_the_tone_and_a_longer_one_does():
    # Bursts of alpha, 40-300 ms long, each opens a stretch where the rule is false (the
    # envelope's memory makes it longer than the burst). Read the stretch straight off the
    # engine's own streams and ask whether the tone sounded through it: 300 ms is 75 samples.
    block = _signal(80.0, ON, seed=2)
    for k, d in enumerate((0.04, 0.06, 0.08, 0.10, 0.12, 0.15, 0.20, 0.25, 0.30)):
        a, m = int((5 + 8 * k) * FS), int(d * FS)
        block[a: a + m] += 14.0 * np.sin(2 * np.pi * 10.0 * np.arange(m) / FS)
    s, start = _run(block)
    rule = ((s["up_envelope"] > s["up_t"]) & (s["alpha_envelope"] < s["alpha_t"])
            & (s["high_beta_envelope"] < s["hbeta_t"]))[start:]
    tone = (s["output/audio_gain"] > 0)[start:]
    dips = _dips(rule, tone)
    short = [through for n, through in dips if n <= 75]
    long_ = [through for n, through in dips if n >= 77]
    assert len(short) >= 2 and len(long_) >= 2, dips  # the signal must exercise both sides
    assert all(short), dips
    assert not any(long_), dips


# --------------------------------------------------------------------------
# thresholds: held in the default style, moving in the other
# --------------------------------------------------------------------------
def _sustained_rise(style):
    """Warm-up as usual, then 13-15 Hz at four times its warm-up level for four minutes."""
    block = _signal(240.0, [(14.0, 6.0), (10.0, 4.0), (25.0, 1.5)], seed=5)
    return _run(block, warm=_signal(WARMUP_S, [(14.0, 1.5), (10.0, 4.0), (25.0, 1.5)], seed=4),
                bindings={"threshold_style": style}, pin=False)


def test_default_style_holds_the_threshold_so_a_sustained_rise_keeps_the_tone_on():
    s, start = _sustained_rise("baseline")
    up_t = s["up_t"][start + FS:]
    assert np.ptp(up_t) == 0.0, "the bar must not move after the warm-up"
    assert 0.5 < up_t[0] < 2.0, "and it is the warm-up's 20th percentile, not a default"
    above = s["up_envelope"][-60 * FS:] > s["up_t"][-60 * FS:]
    assert above.mean() > 0.99


def test_adaptive_style_follows_the_signal_so_the_bar_climbs_to_meet_the_rise():
    s, start = _sustained_rise("adaptive")
    assert s["up_t"][-1] > 2.5 * s["up_t"][start + FS]
    above = s["up_envelope"][-60 * FS:] > s["up_t"][-60 * FS:]
    assert above.mean() < 0.95


def test_the_default_style_is_baseline():
    ctrl = _json()["controls"]
    assert "threshold_style" not in ctrl  # mode controls fold at resolve time
    text = PATH.read_text()
    assert 'default = "baseline"' in text.split("threshold_style = mode", 1)[1].split("}", 1)[0]


# --------------------------------------------------------------------------
# the figures the header states
# --------------------------------------------------------------------------
def _burst_signal(seconds, hz, seed):
    """A carrier switched on in random half-second bursts, over weak noise."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * FS)) / FS
    gate = np.zeros_like(t)
    for onset in rng.uniform(0, seconds - 0.5, size=int(seconds)):
        gate[(t >= onset) & (t < onset + 0.5)] = 1.0
    return 5.0 * gate * np.sin(2 * np.pi * hz * t) + 0.3 * rng.standard_normal(t.size)


@pytest.mark.parametrize("name,hz", [("up_envelope", 14.0), ("alpha_envelope", 10.0),
                                      ("high_beta_envelope", 25.0)])
def test_realised_delay_is_what_the_header_states(name, hz):
    # 90 s of bursts after the warm-up, scored against the zero-phase reference on
    # the stream the envelope reads. The tolerance is the spread seen across real
    # recordings (4-8 ms) plus the difference between a synthetic and a real signal.
    s, start = _run(_burst_signal(90.0, hz, seed=7), pin=False)
    est = s[name][start + 10 * FS:]
    ref = reference_envelope(s["raw"], FS, HEADER[name]["band"])[start + 10 * FS:]
    lag, r = lag_and_r(est[:-6 * FS], ref[:-6 * FS], FS, max_lag_ms=800.0)
    assert abs(lag - HEADER[name]["realised"]) <= 32.0, (name, lag)
    assert lag >= HEADER[name]["declared"] - 16.0
    assert r > 0.85, (name, r)


def _steady_reading(hz, envelope, uv=10.0):
    s, start = _run(_signal(20.0, [(hz, uv)]), pin=False)
    return float(np.mean(s[envelope][-5 * FS:]))


def _centre_reading(envelope):
    centre = {"up_envelope": 14.0, "alpha_envelope": 10.0}[envelope]
    return _steady_reading(centre, envelope)


@pytest.mark.parametrize("hz,envelope,db", LEAKS)
def test_cross_leak_between_neighbouring_bands_sits_in_the_stated_band(hz, envelope, db):
    got = 20 * np.log10(_steady_reading(hz, envelope) / _centre_reading(envelope))
    assert abs(got - db) <= 2.0, (hz, envelope, got)


def test_an_alpha_peak_as_large_as_the_alpha_bar_does_not_sound_the_tone_via_the_low_beta_reading():
    # The alpha bar the warm-up set on real recordings was 5-16 uV. A 10 Hz tone of
    # 16 uV reads about 0.7 uV in the 13-15 Hz envelope, under the lowest held 13-15 Hz
    # bar seen (0.9 uV). Open the alpha and high-beta gates wide, so the low-beta
    # reading is the only thing that could sound the tone.
    s, start = _run(_signal(30.0, [(10.0, 16.0)]), pins={
        "up_threshold_uv": 0.9, "alpha_threshold_uv": 60.0, "hbeta_threshold_uv": 30.0})
    assert s["up_envelope"][start + 10 * FS:].max() < 0.9
    assert (s["output/audio_gain"][start + 10 * FS:] > 0).sum() == 0
