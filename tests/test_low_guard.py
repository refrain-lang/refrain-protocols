"""The 8-10 Hz ("low") guard in the SMR files, run on BOTH backends.

Until smr_consolidated 1.5.0 (smr_consolidated_weighted 1.3.0, smr_burst and
smr_spindle 1.2.0) this guard read 8-12 Hz against a rolling 85th percentile.
Its band ended where SMR (12-16 Hz) starts, so part of a strong SMR burst leaked
into it and it paused credit on the trainee's best bursts; and a rolling
percentile is crossed a fixed share of the time whatever the trainee does. Now
it reads 8-10 Hz against its warm-up median x `low_guard_margin`, held
(smr_consolidated: in baseline guard style; smr_burst and smr_spindle, which
have no guard-style switch: always).

On synthetic input whose answer is known by construction: a strong SMR burst
at 12.5 Hz (3x the SMR background) must not trip the guard, while 9 Hz alpha
at 3x its warm-up level must, and the tone must play throughout (the guard is
a flag). A control shows the burst is strong enough to trip the old
arrangement (8-12 Hz, rolling percentile), so the first check is not vacuous.
smr_consolidated_weighted's guard is held identical to smr_consolidated's by
tests/test_smr_consolidated_weighted.py, so it is not run again here.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

refrain = pytest.importorskip("refrain")
from refrain.resolver import resolve  # noqa: E402

from test_theta_down import BRAINBIT, FS, WARMUP_S, _backends, _run, _signal  # noqa: E402
from switches import split  # noqa: E402

EEG = Path(__file__).resolve().parents[1] / "protocols" / "eeg"
FILES = ["smr_consolidated", "smr_burst", "smr_spindle"]

ALPHA_UV = 3.0          # 9 Hz alpha throughout the warm-up and the bursts
BURST_UV = 15.0         # 3x the 5 uV SMR background
BURSTS = [WARMUP_S + 5.0 + 5.0 * i for i in range(4)]   # 1 s each, 50 ms ramps
ALPHA_STEP = WARMUP_S + 25.0                            # alpha 3x from here
END = ALPHA_STEP + 10.0


def _input() -> np.ndarray:
    x = _signal([(WARMUP_S, 5.0, 3.0, 1.5), (END - WARMUP_S, 5.0, 1.5, 0.5)])
    t = np.arange(len(x)) / FS
    alpha = np.where(t < ALPHA_STEP, ALPHA_UV, 3 * ALPHA_UV)
    x += alpha * np.sin(2 * np.pi * 9.0 * t)
    for t0 in BURSTS:
        m = (t >= t0) & (t < t0 + 1.0)
        tt = t[m] - t0
        ramp = np.clip(np.minimum(tt, 1.0 - tt) / 0.05, 0.0, 1.0)
        x[m] += BURST_UV * ramp * np.sin(2 * np.pi * 12.5 * t[m])
    return x


def _session(name: str, backend: str, bindings=None, settings=None) -> dict:
    ir = resolve(refrain.parse_file(str(EEG / f"{name}.refrain")), BRAINBIT,
                 **split({"artifact_guard": "off", **(bindings or {})}, settings))
    s = _run(ir, _input(), backend, fine=(BURSTS[0] - 0.5, END))
    assert s["_state"][WARMUP_S * FS] == "run"
    return s


def _span(s: dict, a: float, b: float, key: str) -> np.ndarray:
    return np.asarray(s[key][int(a * FS): int(b * FS)])


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("name", FILES)
def test_an_smr_burst_does_not_trip_the_guard_and_alpha_does(name, backend):
    s = _session(name, backend)
    # The base level is the warm-up median of the 8-10 Hz envelope, seeded
    # once at the end of the warm-up.
    seed = s["_seeds"]["low_guard_uv"]
    assert (seed["status"], seed["source"], seed["at_time_s"]) == (
        "seeded", "derive/low_envelope", float(WARMUP_S))
    want = float(np.median(_span(s, WARMUP_S - 60, WARMUP_S, "low_envelope")))
    assert seed["value"] == pytest.approx(want, rel=0.02)
    # Four 12.5 Hz bursts at 3x the SMR background: the guard stays off.
    bursts = _span(s, BURSTS[0], BURSTS[-1] + 2.0, "inhibit/low")
    assert not bursts.any(), bursts.mean()
    # 9 Hz alpha at 3x its warm-up level (over the 2x margin): the guard is on
    # through the step, once its envelope has caught up (under 1 s)...
    alpha = _span(s, ALPHA_STEP + 1.0, END, "inhibit/low")
    assert alpha.mean() >= 0.95, alpha.mean()
    # ...and it only flags: the tone plays and nothing is muted.
    assert (_span(s, ALPHA_STEP + 1.0, END, "output/audio_gain") > 0).all()
    assert not _span(s, ALPHA_STEP + 1.0, END, "muted").any()


@pytest.mark.parametrize("backend", _backends())
def test_the_burst_trips_the_old_arrangement(backend):
    # The control: the same input through the old arrangement - 8-12 Hz
    # against the rolling 85th percentile (smr_consolidated's adaptive guard
    # style with the old band edge) - flags during the bursts. So the
    # previous test passes because of the fix, not because the burst is weak.
    s = _session("smr_consolidated", backend, bindings={"guard_style": "adaptive"},
                 settings={"low_hi_hz": 12.0})
    caught = [_span(s, t0, t0 + 1.5, "inhibit/low").any() for t0 in BURSTS]
    assert sum(caught) >= 3, caught
