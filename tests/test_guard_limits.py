"""Guard limits held from the warm-up (`guard_style`), in smr_consolidated and theta_down.

Every cutting guard - high-beta (both files), theta (smr_consolidated) and the
muscle guard (both) - compares its envelope with a limit:

- `guard_style = "baseline"` (default): the MEDIAN of the guard's envelope over
  the warm-up, seeded once and then HELD, times a per-guard margin
  (`<guard>_guard_margin`: high-beta 2.0, theta 3.0, muscle 1.5). The margin
  divides the envelope (`<guard>_guard_level`), because the engine takes no
  expression as a limit. The muscle envelope is smoothed (200 ms) first.
- `guard_style = "adaptive"`: the guard's own 2-minute rolling percentile, as
  before.

`guard_style` governs high-beta and theta. The muscle guard has its own
`emg_guard_style` (default EMG_DEFAULT_STYLE below): held, it is median x
`emg_guard_margin`; rolling, the smoothed envelope against its
`artifact_strictness` percentile.

Since smr_consolidated 1.5.0 its 8-10 Hz guard (`low`) takes its limit the
same way (`guard_style`; margin 2.0), though it only flags: it is in the
structural and seeding checks below (LIMITS), not the tone-cutting ones
(FILES / CASES); its own behaviour is in test_smr_consolidated.py.

Both keep the `guard_debounce` hold. A held limit does not re-centre, which is
the point (sustained tension stays cut) and the risk (a guard that latches);
both are pinned here. Engine tests run on both backends; helpers are shared
with test_theta_down.py.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

refrain = pytest.importorskip("refrain")
from refrain.ir_json import ir_to_json_obj  # noqa: E402
from refrain.resolver import resolve  # noqa: E402

from test_declared_latency import _num  # noqa: E402
from test_theta_down import (  # noqa: E402
    BRAINBIT, FS, WARMUP_S, _backends, _debounce_samples, _longest_run, _one_style, _run,
    _signal, _window,
)
from switches import split  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
EEG = ROOT / "protocols" / "eeg"
FILES = {
    "theta_down": ["hbeta", "emg"],
    "smr_consolidated": ["hbeta", "theta", "emg"],
}
# Every guard whose limit follows a style control, flagging ones included.
LIMITS = {**FILES, "smr_consolidated": [*FILES["smr_consolidated"], "low"]}
ENVELOPE = {"hbeta": "high_beta_envelope", "theta": "theta_envelope", "emg": "emg_smooth",
            "low": "low_envelope"}
MARGIN = {"hbeta": 2.0, "theta": 3.0, "emg": None, "low": 2.0}  # emg: EMG_DEFAULT_MARGIN
WARMUP = (WARMUP_S, 5.0, 3.0, 1.5)
RUN = (60.0, 8.0, 1.5, 0.5)
CASES = [(f, g) for f, gs in FILES.items() for g in gs]
STYLE_KEY = {"hbeta": "guard_style", "theta": "guard_style", "emg": "emg_guard_style"}
ALL_HELD = {"guard_style": "baseline", "emg_guard_style": "baseline"}
ALL_ROLLING = {"guard_style": "adaptive", "emg_guard_style": "adaptive"}
EMG_DEFAULT_STYLE = "baseline"
EMG_DEFAULT_MARGIN = 1.5


def _ir(name: str, src: str | None = None, **choices):
    """Modes are bound; on/off switches (`artifact_guard`) are compile-time settings."""
    ast = refrain.parse(src) if src is not None else refrain.parse_file(str(EEG / f"{name}.refrain"))
    return resolve(ast, BRAINBIT, **split(choices))


def _add(x: np.ndarray, at_s: float, dur_s: float, hz: float, uv: float, *, hann: bool) -> None:
    t = np.arange(len(x)) / FS
    m = (t >= at_s) & (t < at_s + dur_s)
    w = np.hanning(m.sum()) if hann else 1.0
    x[m] += uv * w * np.sin(2 * np.pi * hz * t[m])


# --------------------------------------------------------------------------
# structure
# --------------------------------------------------------------------------
@pytest.mark.parametrize("name", FILES)
def test_guard_style_defaults_to_baseline_and_the_limits_are_live(name):
    ir = _ir(name)
    style = ir.controls["guard_style"]
    assert (style.choices, style.default_mode) == (("baseline", "adaptive"), "baseline")
    emg = ir.controls["emg_guard_style"]
    assert (sorted(emg.choices), emg.default_mode) == (["adaptive", "baseline"], EMG_DEFAULT_STYLE)
    j = ir_to_json_obj(ir)
    listed = {e["value"] for e in j["meta"]["advanced_controls"]["elements"]}
    for g in LIMITS[name]:
        c = ir.controls[f"{g}_guard_uv"]
        assert c.live_tunable is True, g
        assert c.seed is not None and c.seed.from_entity == f"derive/{ENVELOPE[g]}", g
        assert c.seed.target_pct.value == 50, f"{g}: the seed is not the warm-up median"
        m = ir.controls[f"{g}_guard_margin"]
        assert m.live_tunable is True, g
        assert _num(j["controls"][f"{g}_guard_margin"]["default"]) == (
            MARGIN[g] if g != "emg" else EMG_DEFAULT_MARGIN), g
        assert {f"{g}_guard_uv", f"{g}_guard_margin"} <= listed, g
    assert {"guard_style", "emg_guard_style"} <= listed
    assert "guard_seed_pct" not in ir.controls, "a dead control"


# --------------------------------------------------------------------------
# baseline: seeded from the warm-up, then held
# --------------------------------------------------------------------------
@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("name", FILES)
def test_guard_limits_come_from_the_warmup_and_hold(name, backend):
    ir = _ir(name, **ALL_HELD)
    j = ir_to_json_obj(ir)
    x = _signal([(WARMUP_S + 60, 5.0, 3.0, 1.5)], seed=5)
    x += np.random.default_rng(5).normal(0.0, 0.5, len(x))  # some 65-100 Hz content
    s = _run(ir, x, backend)
    run_at = s["_state"].index("run")
    assert run_at == WARMUP_S * FS
    seed_from = run_at - 60 * FS
    for g in LIMITS[name]:
        want = float(np.median(s[ENVELOPE[g]][seed_from:run_at]))
        got = float(s[f"{g}_guard_t"][run_at])
        default = _num(j["controls"][f"{g}_guard_uv"]["default"])
        assert got != pytest.approx(default), f"{g}: still the literal default"
        assert got == pytest.approx(want, rel=0.02), (g, got, want)
        held = s[f"{g}_guard_t"][run_at:]
        assert held.max() - held.min() < 1e-9, f"{g}: limit moved during the run"


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("name", FILES)
def test_a_warmup_transient_does_not_inflate_the_limits(name, backend):
    # The first held-limit design seeded at the warm-up's 99.5th percentile,
    # which measures the warm-up's worst moment: one electrode jump set every
    # limit far above anything that followed and the guards went silent. The
    # median does not care about one 0.5 s, 500 uV step.
    x = _signal([(WARMUP_S + 5, 5.0, 3.0, 1.5)], seed=6)
    x += np.random.default_rng(6).normal(0.0, 0.5, len(x))
    bumped = x.copy()
    a = int(90 * FS)
    bumped[a: a + int(0.5 * FS)] += 500.0
    ir = _ir(name, **ALL_HELD)
    clean = _run(ir, x, backend)
    hit = _run(ir, bumped, backend)
    run_at = WARMUP_S * FS + FS
    for g in LIMITS[name]:
        c, h = float(clean[f"{g}_guard_t"][run_at]), float(hit[f"{g}_guard_t"][run_at])
        assert h == pytest.approx(c, rel=0.10), (g, c, h)


# --------------------------------------------------------------------------
# held vs rolling: sustained activity past a held limit stays cut; a rolling
# limit re-centres and lets the tone back. Pinned per guard.
# --------------------------------------------------------------------------
STEP_AT = WARMUP_S + 5.0


def _elevated(guard: str) -> np.ndarray:
    """40 s from STEP_AT of one band lifted past its held margin; the rest unchanged.

    High-beta 1.5 -> 3.75 uV (2.5x, margin 2.0); theta 3 -> 10.5 uV (3.5x,
    margin 3.0); muscle-band noise lifted 2x (margin 1.5). With
    margins of 2 and 3, a 1.5-2x rise in high-beta or theta is NOT cut - by
    design.
    """
    after = STEP_AT + 40.0
    if guard == "hbeta":
        return _signal([WARMUP, (STEP_AT - WARMUP_S, 8.0, 1.5, 1.5), (40.0, 8.0, 1.5, 3.75),
                        (10.0, 8.0, 1.5, 1.5)])
    if guard == "theta":
        return _signal([WARMUP, (STEP_AT - WARMUP_S, 8.0, 3.0, 0.5), (40.0, 8.0, 10.5, 0.5),
                        (10.0, 8.0, 3.0, 0.5)])
    x = _signal([WARMUP, (after - WARMUP_S + 10.0, 8.0, 1.5, 0.5)])
    a, b = int(STEP_AT * FS), int(after * FS)
    x[a:b] += np.random.default_rng(11).normal(0.0, 0.3 * np.sqrt(2.0 ** 2 - 1), b - a)
    return x


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("name,guard", CASES)
def test_a_sustained_rise_stays_cut_held_and_returns_rolling(name, guard, backend):
    x = _elevated(guard)
    held = _run(_ir(name, artifact_guard="on" if guard == "emg" else "off",
                    **{STYLE_KEY[guard]: "baseline"}), x, backend)["output/audio_gain"]
    seg = held[int((STEP_AT + 1.0) * FS): int((STEP_AT + 31.0) * FS)]
    assert (seg == 0).mean() >= 0.99, (guard, "held", (seg == 0).mean())
    rolling = _run(_ir(name, artifact_guard="on" if guard == "emg" else "off",
                       **{STYLE_KEY[guard]: "adaptive"}), x, backend)["output/audio_gain"]
    last = rolling[int((STEP_AT + 30.0) * FS): int((STEP_AT + 40.0) * FS)]
    # Rolling: re-centred - mostly audible again by the last 10 s of the rise.
    assert (last > 0).mean() >= 0.5, (guard, "rolling", (last > 0).mean())


RELEASES = [("hbeta", "hbeta_guard_uv", 50.0), ("hbeta", "hbeta_guard_margin", 20.0),
            ("theta", "theta_guard_uv", 60.0), ("theta", "theta_guard_margin", 20.0),
            ("emg", "emg_guard_uv", 100.0), ("emg", "emg_guard_margin", 20.0)]


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("name,guard,control,value", [
    (n, g, c, v) for n, gs in FILES.items() for g, c, v in RELEASES if g in gs])
def test_raising_a_limit_or_margin_releases_a_latched_mute(name, guard, control, value, backend):
    # The remedies for a latch: the practitioner raises the held limit or the
    # margin at run time, and the tone comes back.
    x = _elevated(guard)
    release_at = STEP_AT + 15.0
    s = _run(_ir(name, artifact_guard="on" if guard == "emg" else "off",
                 **{STYLE_KEY[guard]: "baseline"}), x, backend,
             schedule={release_at: {control: value}})
    g = s["output/audio_gain"]
    assert (g[int((STEP_AT + 1) * FS): int(release_at * FS)] == 0).mean() >= 0.99, "not latched"
    after = g[int((release_at + 1.0) * FS): int((STEP_AT + 39.0) * FS)]
    assert (after > 0).all(), f"raising {control} did not release the mute"


# --------------------------------------------------------------------------
# the muscle guard: a 65-100 Hz envelope, smoothed, debounced, with its on/off
# --------------------------------------------------------------------------
BURST_AT = WARMUP_S + 5.0


# Sub-debounce crossings of a HELD limit are tested for the muscle guard only,
# at its 1.5 margin: for high-beta and theta (held at 2x and 3x the median) a
# crossing that short needs a contrived burst. Their debounce mechanics are
# tested in adaptive style (test_theta_down).
def _emg_burst(name, backend, dur_s, uv, **bindings):
    x = _signal([WARMUP, (10.0, 8.0, 1.5, 0.5)])
    _add(x, BURST_AT, dur_s, 75.0, uv, hann=True)
    ir = _ir(name, emg_guard_style="baseline", **bindings)
    s = _run(ir, x, backend, fine=(BURST_AT - 0.5, BURST_AT + 3.0),
             controls={"emg_guard_margin": 1.5})
    return _window(s, BURST_AT - 0.5, BURST_AT + 3.0), _debounce_samples(ir)


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("name", FILES)
def test_a_short_muscle_crossing_does_not_cut_the_tone(name, backend):
    # A 0.2 s, 0.5 uV Hann burst at 75 Hz barely past 1.5 x the held median:
    # it crosses for about 68 ms, less than the debounce.
    w, n = _emg_burst(name, backend, 0.2, 0.5)
    _, run = _longest_run(w["emg_guard_level"] > w["emg_guard_t"])
    assert 0 < run < n, run
    assert not w["inhibit/emg"].any()
    assert (w["output/audio_gain"] > 0).all()


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("name", FILES)
def test_a_long_muscle_crossing_cuts_after_the_debounce_and_stays_cut(name, backend):
    w, n = _emg_burst(name, backend, 1.0, 10.0)
    start, run = _longest_run(w["emg_guard_level"] > w["emg_guard_t"])
    assert run > 3 * n, run
    cut = np.flatnonzero(w["output/audio_gain"] == 0)[0]
    assert n - 2 <= cut - start <= n + 1, (cut - start, n)
    assert (w["output/audio_gain"][cut: start + run] == 0).all()


BURSTS = [WARMUP_S + 5.0 + 3.0 * i for i in range(3)]


def _burst_checks(s) -> list[bool]:
    """Per burst window: audible just before, guard rises inside, tone cut inside."""
    g, inh = s["output/audio_gain"], s["inhibit/emg"]
    out = []
    for t0 in BURSTS:
        a = int(t0 * FS)
        before = (g[a - int(0.1 * FS): a] > 0).all()
        rises = (inh[a: a + int(0.7 * FS)] > 0.5).any()
        cut = (g[a: a + int(0.7 * FS)] == 0).any()
        out.append(bool(before and rises and cut))
    return out


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("style,margin", [("adaptive", None), ("baseline", 1.5)])
@pytest.mark.parametrize("name", FILES)
def test_muscle_bursts_are_caught(name, style, margin, backend):
    # Three 0.5 s bursts of 75 Hz at 3 uV, 3 s apart, on the 0.3 uV floor. For
    # each: the tone was audible just before, the muscle guard rises inside
    # the burst window, and the tone is cut within 0.7 s. The control is the
    # same run without the bursts, on which the same check must FAIL - so the
    # test cannot pass on the floor's own trips. Baseline at 1.5, where the
    # synthetic floor is quiet.
    x = _signal([WARMUP, (20.0, 8.0, 1.5, 0.5)])
    clean = x.copy()
    for t0 in BURSTS:
        _add(x, t0, 0.5, 75.0, 3.0, hann=False)
    ir = _ir(name, emg_guard_style=style)
    ctl = {"emg_guard_margin": margin} if margin else None
    fine = (BURSTS[0] - 0.5, BURSTS[-1] + 1.0)
    assert all(_burst_checks(_run(ir, x, backend, fine=fine, controls=ctl)))
    assert not all(_burst_checks(_run(ir, clean, backend, fine=fine, controls=ctl)))


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("style", ["baseline", "adaptive"])
@pytest.mark.parametrize("name", FILES)
def test_artifact_guard_off_never_trips_the_muscle_guard(name, style, backend):
    # Sustained 20 uV at 75 Hz for 10 s. With the guard on it trips (so the
    # test is not vacuous); with it off it never does, in either style.
    x = _signal([WARMUP, (5.0, 8.0, 1.5, 0.5), (10.0, 8.0, 1.5, 0.5)])
    _add(x, WARMUP_S + 5.0, 10.0, 75.0, 20.0, hann=False)
    for guard, expect in (("on", True), ("off", False)):
        s = _run(_ir(name, artifact_guard=guard, emg_guard_style=style), x, backend,
                 fine=(WARMUP_S + 4.0, WARMUP_S + 15.0))
        fired = _window(s, WARMUP_S, WARMUP_S + 15.0)["inhibit/emg"].any()
        assert bool(fired) == expect, (guard, style)
    # The same switch thrown at run time, before start, on the default program.
    s = _run(_ir(name, emg_guard_style=style), x, backend, controls={"artifact_guard": 0.0},
             fine=(WARMUP_S + 4.0, WARMUP_S + 15.0))
    assert not _window(s, WARMUP_S, WARMUP_S + 15.0)["inhibit/emg"].any(), ("set_control off", style)


# A steady contact: the whole session one stationary signal (warm-up equal to
# the blocks). What the tone does there is the false-alarm cost of each muscle
# style, pinned as a band so a change either way is noticed.
STATIONARY_BANDS = {
    # (style, margin; None = default 1.5): ((on lo, on hi), (silent lo, hi)).
    # Measured on both backends: default 0.1% / 0.0%; adaptive 6.0% / 5.5%;
    # the old 1.1 margin 29.6% / 30.4%.
    ("baseline", None): ((0.0, 0.02), (0.0, 0.02)),
    ("adaptive", None): ((0.03, 0.09), (0.03, 0.08)),
    ("baseline", 1.1): ((0.20, 0.40), (0.20, 0.40)),
}


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("style,margin", list(STATIONARY_BANDS))
def test_muscle_guard_cost_on_a_steady_contact(style, margin, backend):
    x = _signal([(WARMUP_S + 120, 5.0, 3.0, 1.5)], seed=21)
    ir = _ir("theta_down", emg_guard_style=style)
    s = _run(ir, x, backend, controls={"emg_guard_margin": margin} if margin else None)
    r = slice(WARMUP_S * FS, None)
    on = (s["emg_guard_level"][r] > s["emg_guard_t"][r]).mean()
    silent = (s["output/audio_gain"][r] == 0).mean()
    (on_lo, on_hi), (sil_lo, sil_hi) = STATIONARY_BANDS[(style, margin)]
    assert on_lo <= on <= on_hi, (style, margin, on)
    assert sil_lo <= silent <= sil_hi, (style, margin, silent)


# --------------------------------------------------------------------------
# adaptive style is the arrangement before held limits
# --------------------------------------------------------------------------
@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("name", FILES)
def test_adaptive_style_is_the_rolling_percentile_arrangement(name, backend):
    # Same input, every stream sample for sample: the file in adaptive style
    # (both style controls) against the file with every limit hard-wired to its
    # rolling percentile (the R4 arrangement for high-beta and theta; the
    # muscle guard in its new envelope form - its old `bandpower` form is not
    # reproduced).
    x = _signal([WARMUP, (20.0, 8.0, 1.5, 1.5)])
    _add(x, WARMUP_S + 5.0, 1.0, 25.0, 10.0, hann=True)
    _add(x, WARMUP_S + 10.0, 1.0, 75.0, 10.0, hann=True)
    src = (EEG / f"{name}.refrain").read_text()
    a = _run(_ir(name, **ALL_ROLLING), x, backend)
    b = _run(_ir(name, src=_one_style(src, "adaptive")), x, backend)
    shared = (set(a) & set(b)) - {"_state", "_seeds"}
    assert {"output/audio_gain", "muted", "inhibit/hbeta", "inhibit/emg"} <= shared
    for key in sorted(shared):
        np.testing.assert_array_equal(a[key], b[key], err_msg=key)


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("name", FILES)
def test_mains_residue_does_not_move_the_muscle_reading(name, backend):
    # The muscle band is 65-100 Hz so it excludes the mains frequency. Live, a
    # 50-100 Hz detector latched on what the host's ~2 Hz-wide 60 Hz notch
    # leaves behind. Here: an un-notched 5 uV 50 Hz line (a 50 Hz region with
    # a 60 Hz notch) plus 2 uV of 60 Hz whose amplitude wobbles by half at
    # 0.5 Hz (sidebands a notch does not remove). The smoothed muscle reading
    # moves by under 10% (measured 3.4%), and the guard never trips on it. On
    # a 50-100 Hz band the same residue lifts it 49% and trips it 27% of the
    # time.
    # A realistic 65-100 Hz floor (about 2 uV, as on real recordings): on the
    # test signal's own 0.3 uV floor even a filter's far skirt would dominate.
    x = _signal([WARMUP, (30.0, 8.0, 1.5, 0.5)])
    x += np.random.default_rng(9).normal(0.0, 3.5, len(x))
    t = np.arange(len(x)) / FS
    hum = 5.0 * np.sin(2 * np.pi * 50.0 * t)
    hum += 2.0 * (1 + 0.5 * np.sin(2 * np.pi * 0.5 * t)) * np.sin(2 * np.pi * 60.0 * t)
    run = t >= WARMUP_S  # the warm-up stays clean, so a reading of hum shows
    ir = _ir(name)
    clean = _run(ir, x, backend)
    humm = x.copy()
    humm[run] += hum[run]
    noisy = _run(ir, humm, backend, fine=(WARMUP_S, WARMUP_S + 30.0))
    r = slice(int((WARMUP_S + 2) * FS), None)
    ratio = np.median(noisy["emg_smooth"][r]) / np.median(clean["emg_smooth"][r])
    assert ratio < 1.10, ratio
    assert not _window(noisy, WARMUP_S, WARMUP_S + 30.0)["inhibit/emg"].any()
