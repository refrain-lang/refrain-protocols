"""Guard limits held from the warm-up (`guard_style`), in smr_consolidated and theta_down.

Every cutting guard - high-beta (both files), theta (smr_consolidated) and the
muscle guard (both) - compares its envelope with a limit:

- `guard_style = "baseline"` (default): the MEDIAN of the guard's envelope over
  the warm-up, seeded once and then HELD, times a per-guard margin
  (`<guard>_guard_margin`: high-beta 2.0, theta 3.0, muscle 1.1). The margin
  divides the envelope (`<guard>_guard_level`), because the engine takes no
  expression as a limit. The muscle envelope is smoothed (200 ms) first.
- `guard_style = "adaptive"`: the guard's own 2-minute rolling percentile, as
  before.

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

ROOT = Path(__file__).resolve().parents[1]
EEG = ROOT / "protocols" / "eeg"
FILES = {
    "theta_down": ["hbeta", "emg"],
    "smr_consolidated": ["hbeta", "theta", "emg"],
}
ENVELOPE = {"hbeta": "high_beta_envelope", "theta": "theta_envelope", "emg": "emg_smooth"}
MARGIN = {"hbeta": 2.0, "theta": 3.0, "emg": 1.1}
WARMUP = (WARMUP_S, 5.0, 3.0, 1.5)
RUN = (60.0, 8.0, 1.5, 0.5)
CASES = [(f, g) for f, gs in FILES.items() for g in gs]


def _ir(name: str, src: str | None = None, **bindings):
    ast = refrain.parse(src) if src is not None else refrain.parse_file(str(EEG / f"{name}.refrain"))
    return resolve(ast, BRAINBIT, bindings=bindings or None)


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
    j = ir_to_json_obj(ir)
    listed = {e["value"] for e in j["meta"]["advanced_controls"]["elements"]}
    for g in FILES[name]:
        c = ir.controls[f"{g}_guard_uv"]
        assert c.live_tunable is True, g
        assert c.seed is not None and c.seed.from_entity == f"derive/{ENVELOPE[g]}", g
        assert c.seed.target_pct.value == 50, f"{g}: the seed is not the warm-up median"
        m = ir.controls[f"{g}_guard_margin"]
        assert m.live_tunable is True, g
        assert _num(j["controls"][f"{g}_guard_margin"]["default"]) == MARGIN[g], g
        assert {f"{g}_guard_uv", f"{g}_guard_margin"} <= listed, g
    assert "guard_style" in listed
    assert "guard_seed_pct" not in ir.controls, "a dead control"


# --------------------------------------------------------------------------
# baseline: seeded from the warm-up, then held
# --------------------------------------------------------------------------
@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("name", FILES)
def test_guard_limits_come_from_the_warmup_and_hold(name, backend):
    ir = _ir(name)
    j = ir_to_json_obj(ir)
    pct = 50
    x = _signal([(WARMUP_S + 60, 5.0, 3.0, 1.5)], seed=5)
    x += np.random.default_rng(5).normal(0.0, 0.5, len(x))  # some 50-100 Hz content
    s = _run(ir, x, backend)
    run_at = s["_state"].index("run")
    assert run_at == WARMUP_S * FS
    seed_from = run_at - 60 * FS
    for g in FILES[name]:
        want = float(np.percentile(s[ENVELOPE[g]][seed_from:run_at], pct))
        got = float(s[f"{g}_guard_t"][run_at])
        default = _num(j["controls"][f"{g}_guard_uv"]["default"])
        assert got != pytest.approx(default), f"{g}: still the literal default"
        assert got == pytest.approx(want, rel=0.02), (g, got, want)
        held = s[f"{g}_guard_t"][run_at:]
        assert held.max() - held.min() < 1e-9, f"{g}: limit moved during the run"


# --------------------------------------------------------------------------
# the latch: what baseline style is for, and what it risks
# --------------------------------------------------------------------------
# Sustained high-beta (as from held facial or jaw tension) well above the
# warm-up: 1.5 -> 8 uV for 40 s. A held limit keeps cutting the tone; a
# rolling percentile re-centres and lets it back within seconds.
STEP_AT = WARMUP_S + 5.0


def _step_signal() -> np.ndarray:
    x = _signal([WARMUP, (STEP_AT - WARMUP_S, 8.0, 1.5, 1.5), (40.0, 8.0, 1.5, 8.0),
                 (10.0, 8.0, 1.5, 1.5)])
    return x


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("name", FILES)
def test_sustained_high_beta_stays_cut_in_baseline_and_returns_in_adaptive(name, backend):
    x = _step_signal()
    base = _run(_ir(name, artifact_guard="off"), x, backend)["output/audio_gain"]
    adapt = _run(_ir(name, artifact_guard="off", guard_style="adaptive"), x, backend)[
        "output/audio_gain"]
    a, b = int((STEP_AT + 1.0) * FS), int((STEP_AT + 31.0) * FS)
    assert (base[a:b] == 0).all(), "baseline style let the tone back during sustained tension"
    cut = int(STEP_AT * FS) + np.flatnonzero(adapt[int(STEP_AT * FS):] == 0)[0]
    back = cut + np.flatnonzero(adapt[cut:] > 0)[0]
    assert (back - int(STEP_AT * FS)) / FS <= 10.0, "adaptive style did not re-centre"


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("name", FILES)
def test_raising_the_limit_releases_a_latched_mute(name, backend):
    # The remedy for a latch: the practitioner raises the held limit.
    x = _step_signal()
    release_at = STEP_AT + 15.0
    s = _run(_ir(name, artifact_guard="off"), x, backend,
             schedule={release_at: {"hbeta_guard_uv": 50.0}})
    g = s["output/audio_gain"]
    assert (g[int((STEP_AT + 1) * FS): int(release_at * FS)] == 0).all(), "not latched"
    # Back within the debounce release (200 ms) and the envelope's own delay.
    after = g[int((release_at + 1.0) * FS): int((STEP_AT + 39.0) * FS)]
    assert (after > 0).all(), "raising the limit did not release the mute"


# --------------------------------------------------------------------------
# the muscle guard: a 50-100 Hz envelope, debounced, with its on/off
# --------------------------------------------------------------------------
BURST_AT = WARMUP_S + 5.0


# The muscle debounce mechanics are tested at a raised margin (1.5): at the
# 1.1 default the synthetic white-noise floor itself crosses the limit (on
# about 9.5% of samples - see the header), which would muddle a crossing test.
def _emg_burst(name, backend, dur_s, uv, **bindings):
    x = _signal([WARMUP, (10.0, 8.0, 1.5, 0.5)])
    _add(x, BURST_AT, dur_s, 75.0, uv, hann=True)
    ir = _ir(name, **bindings)
    s = _run(ir, x, backend, fine=(BURST_AT - 0.5, BURST_AT + 3.0),
             controls={"emg_guard_margin": 1.5})
    return _window(s, BURST_AT - 0.5, BURST_AT + 3.0), _debounce_samples(ir)


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("name", FILES)
def test_a_short_muscle_crossing_does_not_cut_the_tone(name, backend):
    # 0.2 s, 0.5 uV at 75 Hz: crosses 1.5 x the held median for about 60 ms.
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


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("style", ["baseline", "adaptive"])
@pytest.mark.parametrize("name", FILES)
def test_artifact_guard_off_never_trips_the_muscle_guard(name, style, backend):
    # Sustained 20 uV at 75 Hz for 10 s. With the guard on it trips (so the
    # test is not vacuous); with it off it never does, in either style.
    x = _signal([WARMUP, (5.0, 8.0, 1.5, 0.5), (10.0, 8.0, 1.5, 0.5)])
    _add(x, WARMUP_S + 5.0, 10.0, 75.0, 20.0, hann=False)
    for guard, expect in (("on", True), ("off", False)):
        s = _run(_ir(name, artifact_guard=guard, guard_style=style), x, backend,
                 fine=(WARMUP_S + 4.0, WARMUP_S + 15.0))
        fired = _window(s, WARMUP_S, WARMUP_S + 15.0)["inhibit/emg"].any()
        assert bool(fired) == expect, (guard, style)


# --------------------------------------------------------------------------
# adaptive style is the arrangement before held limits
# --------------------------------------------------------------------------
@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("name", FILES)
def test_adaptive_style_is_the_rolling_percentile_arrangement(name, backend):
    # Same input, every stream sample for sample: the file in adaptive style
    # against the file with every limit hard-wired to its rolling percentile
    # (the R4 arrangement for high-beta and theta; the muscle guard in its new
    # envelope form - its old `bandpower` form is not reproduced).
    x = _signal([WARMUP, (20.0, 8.0, 1.5, 1.5)])
    _add(x, WARMUP_S + 5.0, 1.0, 25.0, 10.0, hann=True)
    _add(x, WARMUP_S + 10.0, 1.0, 75.0, 10.0, hann=True)
    src = (EEG / f"{name}.refrain").read_text()
    a = _run(_ir(name, guard_style="adaptive"), x, backend)
    b = _run(_ir(name, src=_one_style(src, "adaptive")), x, backend)
    shared = (set(a) & set(b)) - {"_state"}
    assert {"output/audio_gain", "muted", "inhibit/hbeta", "inhibit/emg"} <= shared
    for key in sorted(shared):
        np.testing.assert_array_equal(a[key], b[key], err_msg=key)


# --------------------------------------------------------------------------
# a robust base: one large transient in the warm-up does not move the limit
# --------------------------------------------------------------------------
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
    ir = _ir(name)
    clean = _run(ir, x, backend)
    hit = _run(ir, bumped, backend)
    run_at = WARMUP_S * FS + FS
    for g in FILES[name]:
        c, h = float(clean[f"{g}_guard_t"][run_at]), float(hit[f"{g}_guard_t"][run_at])
        assert h == pytest.approx(c, rel=0.10), (g, c, h)


# --------------------------------------------------------------------------
# detection in baseline style: a sustained rise past each guard's margin stays
# cut; bursts are caught
# --------------------------------------------------------------------------
def _elevated(guard: str) -> np.ndarray:
    """40 s from STEP_AT of one band lifted past its margin; the rest unchanged.

    High-beta 1.5 -> 3.75 uV (2.5x, margin 2.0); theta 3 -> 10.5 uV (3.5x,
    margin 3.0); muscle-band noise lifted 1.5x (margin 1.1). With margins of 2
    and 3, a 1.5-2x rise in high-beta or theta is NOT cut - by design.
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
    x[a:b] += np.random.default_rng(11).normal(0.0, 0.3 * np.sqrt(1.5 ** 2 - 1), b - a)
    return x


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("name,guard", CASES)
def test_a_sustained_rise_past_the_margin_stays_cut(name, guard, backend):
    x = _elevated(guard)
    g = _run(_ir(name), x, backend)["output/audio_gain"]
    seg = g[int((STEP_AT + 1.0) * FS): int((STEP_AT + 31.0) * FS)]
    assert (seg == 0).mean() >= 0.99, (guard, (seg == 0).mean())


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("name", FILES)
def test_muscle_bursts_are_caught_at_the_default_margin(name, backend):
    # Five 0.5 s bursts of 75 Hz at 3 uV, 10 s apart, on a 0.3 uV floor: each
    # cuts the tone within 0.7 s of its start (smoothing + debounce + release
    # of the envelope; ~250-290 ms on the real recordings).
    x = _signal([WARMUP, (60.0, 8.0, 1.5, 0.5)])
    starts = [WARMUP_S + 5.0 + 10.0 * i for i in range(5)]
    for t0 in starts:
        _add(x, t0, 0.5, 75.0, 3.0, hann=False)
    g = _run(_ir(name), x, backend)["output/audio_gain"]
    for t0 in starts:
        a = int(t0 * FS)
        assert (g[a: a + int(0.7 * FS)] == 0).any(), t0
