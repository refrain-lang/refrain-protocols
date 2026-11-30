"""smr_consolidated.refrain 1.2.0: the theta mute and the eye guard, on BOTH backends.

- Theta guard: a loose MUTE (95th percentile), arranged like the high-beta
  guard - it silences the tone on large theta excursions and leaves it alone
  at ordinary theta. Until 1.1.0 it was a credit-pausing `flag()`, which did
  nothing in a protocol with no duration criterion.
- Eye guard: the same self-contained block as theta_down.refrain
  (`derive "eye_level"`, `inhibit "eye"` with a fixed limit, `flag()`,
  `kind = "artifact"`, and the `eye_guard` / `eye_guard_uv` controls).
  Measured at 1.1.0: a 100 uV, 0.3 s blink moved the SMR envelope by at most
  +0.15 uV on ~8 uV and the tone by at most +0.011, so the eye guard does not
  need to mute. (At 1.2.0 a blink silences the tone anyway, through the theta
  mute.)

Helpers and the authored signal are shared with test_theta_down.py.
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pytest

refrain = pytest.importorskip("refrain")
from refrain.ir_json import ir_to_json_obj  # noqa: E402
from refrain.resolver import resolve  # noqa: E402

from test_theta_down import (  # noqa: E402
    BRAINBIT, FS, Q21, WARMUP_S, _backends, _run, _signal, _window,
)

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "protocols" / "eeg" / "smr_consolidated.refrain"
THETA_DOWN = ROOT / "protocols" / "eeg" / "theta_down.refrain"

BLINK_AT = WARMUP_S + 10.0
BLINK_WINDOW = (BLINK_AT - 0.5, BLINK_AT + 2.5)  # read sample by sample
# Middling warm-up, then SMR clearly above where it settled so the reward
# holds steadily. High-beta drops after the warm-up so its 95th-percentile
# mute never trips; the EMG guard is off (its percentile mute fires on about a
# quarter of white-noise samples, zeroing the tone for reasons not under test).
WARMUP = (WARMUP_S, 5.0, 3.0, 1.5)
RUN = (20.0, 8.0, 1.5, 0.5)


def _without(src: str, block: str) -> str:
    out, n = re.subn(r"\n  " + re.escape(block) + r" \{.*?\n  \}\n", "\n", src, flags=re.S)
    assert n == 1, block
    return out


def _source_without_guard() -> str:
    """The file with its eye-guard derive and inhibit removed.

    What `eye_guard = "off"` must be indistinguishable from. The two controls
    stay declared (they feed nothing once the inhibit is gone).
    """
    return _without(_without(PATH.read_text(), 'derive "eye_level"'), 'inhibit "eye"')


def _blink(blink_uv: float, backend: str, *, src: str | None = None, **bindings) -> dict:
    x = _signal([WARMUP, RUN])
    if blink_uv:
        n = int(0.3 * FS)
        at = int(BLINK_AT * FS)
        x[at: at + n] += blink_uv * np.sin(np.pi * np.arange(n) / n) ** 2
    ast = refrain.parse(src) if src is not None else refrain.parse_file(str(PATH))
    ir = resolve(ast, BRAINBIT, bindings={"artifact_guard": "off", **bindings})
    s = _run(ir, x, backend, fine=BLINK_WINDOW)
    assert s["_state"][int(BLINK_AT * FS)] == "run"
    return s


def _after_onset(s: dict, seconds: float) -> dict:
    return _window(s, BLINK_AT, BLINK_AT + seconds)


def test_version_is_1_2_0():
    ir = ir_to_json_obj(resolve(refrain.parse_file(str(PATH)), Q21))
    assert ir["meta"]["version"]["value"] == "1.2.0"


def test_eye_guard_block_is_the_same_as_theta_down():
    # One block, lifted between files: the derive, the inhibit and both
    # controls must resolve identically in both, so a retune of one is a
    # deliberate edit of both.
    def block(path):
        ir = ir_to_json_obj(resolve(refrain.parse_file(str(path)), Q21))
        return (
            ir["derives"]["eye_level"],
            ir["inhibits"]["eye"],
            ir["controls"]["eye_guard_uv"],
        )

    assert block(PATH) == block(THETA_DOWN)
    for path in (PATH, THETA_DOWN):
        ir = resolve(refrain.parse_file(str(path)), Q21)
        guard = ir.controls["eye_guard"]
        assert (guard.choices, guard.default_mode) == (("on", "off"), "on"), path.name
        listed = {e["value"] for e in ir_to_json_obj(ir)["meta"]["advanced_controls"]["elements"]}
        assert {"eye_guard", "eye_guard_uv"} <= listed, path.name


@pytest.mark.parametrize("backend", _backends())
def test_eye_guard_fires_on_a_blink_and_not_on_clean_signal(backend):
    blink = _after_onset(_blink(100.0, backend), 0.3)
    assert blink["inhibit/eye"].any(), "the guard missed a 100 uV blink"
    # The stationary end of the warm-up (where a rolling percentile would be
    # trained and fire on its top few percent), then the clean run.
    clean = _window(_blink(0.0, backend), WARMUP_S - 20.0, WARMUP_S + 20.0)
    assert not clean["inhibit/eye"].any(), "the guard fired on clean signal"
    small = _after_onset(_blink(30.0, backend), 2.0)
    assert not small["inhibit/eye"].any(), "a 30 uV bump tripped the guard"


@pytest.mark.parametrize("backend", _backends())
def test_a_blink_does_not_raise_the_tone_with_guard_on(backend):
    blink = _after_onset(_blink(100.0, backend), 2.0)["output/audio_gain"]
    clean = _after_onset(_blink(0.0, backend), 2.0)["output/audio_gain"]
    assert (blink - clean).max() < 0.02, (blink - clean).max()


# --------------------------------------------------------------------------
# the theta guard: a loose mute
# --------------------------------------------------------------------------
def _theta_run(theta_uv: float, backend: str, *, src: str | None = None) -> dict:
    # Warm-up at theta 3 uV fills the 2-minute percentile window; then 4 s at
    # `theta_uv` with SMR well above threshold. Four seconds is inside the 6 s
    # a 95th percentile needs to chase a step (5% of its window).
    x = _signal([WARMUP, (4.0, 8.0, theta_uv, 0.5)])
    ast = refrain.parse(src) if src is not None else refrain.parse_file(str(PATH))
    ir = resolve(ast, BRAINBIT, bindings={"artifact_guard": "off"})
    s = _run(ir, x, backend, fine=(WARMUP_S, WARMUP_S + 4.0))
    assert s["_state"][WARMUP_S * FS] == "run"
    return s


@pytest.mark.parametrize("backend", _backends())
def test_sustained_high_theta_silences_the_tone(backend):
    # 12 uV of theta, no transient, against a 3 uV warm-up: after one theta
    # latency the tone is off and the session reads as muted.
    s = _window(_theta_run(12.0, backend), WARMUP_S + 0.5, WARMUP_S + 4.0)
    assert (s["inhibit/eye"] < 0.5).all(), "this is a theta test, not a blink"
    assert (s["inhibit/theta"] > 0.5).mean() >= 0.95
    assert (s["output/audio_gain"] == 0).mean() >= 0.95
    assert (s["muted"] > 0.5).mean() >= 0.95


@pytest.mark.parametrize("backend", _backends())
def test_ordinary_theta_leaves_the_tone_alone(backend):
    # Theta below its warm-up level: the guard never trips, and the tone is
    # sample for sample what it would be with no theta guard at all.
    with_guard = _theta_run(1.5, backend)
    without = _theta_run(1.5, backend, src=_without(PATH.read_text(), 'inhibit "theta"'))
    run = _window(with_guard, WARMUP_S, WARMUP_S + 4.0)
    assert not run["inhibit/theta"].any()
    np.testing.assert_array_equal(
        with_guard["output/audio_gain"], without["output/audio_gain"]
    )


@pytest.mark.parametrize("backend", _backends())
def test_eye_guard_off_is_the_file_without_the_guard(backend):
    # Every recorded stream and every shared inhibit tap, sample for sample,
    # on an input with a blink in it.
    off = _blink(100.0, backend, eye_guard="off")
    without = _blink(100.0, backend, src=_source_without_guard())
    assert not off["inhibit/eye"].any()
    shared = (set(off) & set(without)) - {"_state", "eye_level"}
    assert {"output/audio_gain", "reward.event.holds", "smr_envelope", "smr_t"} <= shared
    for key in sorted(shared):
        np.testing.assert_array_equal(off[key], without[key], err_msg=key)
    assert off["_state"] == without["_state"]
