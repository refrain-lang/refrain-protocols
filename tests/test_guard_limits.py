"""Guard limits held from the warm-up (`guard_style`), in smr_consolidated and theta_down.

Every cutting guard - high-beta (both files), theta (smr_consolidated) and the
muscle guard (both) - compares its envelope with a limit:

- `guard_style = "baseline"` (default): a microvolt level seeded from the
  warm-up at the `guard_seed_pct` percentile of the guard's own envelope, then
  HELD for the session, like the reward's `threshold_style = "baseline"`.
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
ENVELOPE = {"hbeta": "high_beta_envelope", "theta": "theta_envelope", "emg": "emg_envelope"}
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
        assert c.seed.target_pct.target == "control/guard_seed_pct", g
        assert f"{g}_guard_uv" in listed, g
    assert {"guard_style", "guard_seed_pct"} <= listed
    assert _num(j["controls"]["guard_seed_pct"]["default"]) == 99.5


# --------------------------------------------------------------------------
# baseline: seeded from the warm-up, then held
# --------------------------------------------------------------------------
@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("name", FILES)
def test_guard_limits_come_from_the_warmup_and_hold(name, backend):
    ir = _ir(name)
    j = ir_to_json_obj(ir)
    pct = _num(j["controls"]["guard_seed_pct"]["default"])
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


def _emg_burst(name, backend, dur_s, uv, **bindings):
    x = _signal([WARMUP, (10.0, 8.0, 1.5, 0.5)])
    _add(x, BURST_AT, dur_s, 75.0, uv, hann=True)
    ir = _ir(name, **bindings)
    s = _run(ir, x, backend, fine=(BURST_AT - 0.5, BURST_AT + 3.0))
    return _window(s, BURST_AT - 0.5, BURST_AT + 3.0), _debounce_samples(ir)


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("name", FILES)
def test_a_short_muscle_crossing_does_not_cut_the_tone(name, backend):
    # 0.15 s, 1 uV at 75 Hz: crosses the held limit for about 72 ms.
    w, n = _emg_burst(name, backend, 0.15, 1.0)
    _, run = _longest_run(w["emg_envelope"] > w["emg_guard_t"])
    assert 0 < run < n, run
    assert not w["inhibit/emg"].any()
    assert (w["output/audio_gain"] > 0).all()


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("name", FILES)
def test_a_long_muscle_crossing_cuts_after_the_debounce_and_stays_cut(name, backend):
    w, n = _emg_burst(name, backend, 1.0, 10.0)
    start, run = _longest_run(w["emg_envelope"] > w["emg_guard_t"])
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
