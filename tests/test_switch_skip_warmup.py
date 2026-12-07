"""A switched-off guard's unfinished seed does not mute a skipped warm-up.

Since refrain 0.31 the on/off guards are run-time switches in ONE compiled
program, so a guard's seeded base level (`eye_guard_uv`, `drowsy_guard_uv`,
`emg_guard_uv`) is seeded whichever way its switch is set. A seed that cannot
finish (the warm-up was skipped) fails the session closed - but only while
the control it seeds is read. With the guard switched off nothing reads it,
so the session plays, exactly as the old "off" program (which had no such
seed at all) did. Switching the guard on then reads the unmeasured level, and
from that moment the session fails closed.

Only the SMR continuous family is affected: with every style adaptive and
the eye (and drowsiness) guard off, these are the files whose remaining seeds
all belong to switched-off guards. Every other protocol here keeps a seed
that is always read (a held guard limit or a baseline threshold), so a
skipped warm-up mutes it in either position, old and new alike.
"""
from __future__ import annotations

from pathlib import Path

import pytest

refrain = pytest.importorskip("refrain")
from refrain.resolver import resolve  # noqa: E402

from test_theta_down import BRAINBIT, FS, _backends, _run, _signal  # noqa: E402

EEG = Path(__file__).resolve().parents[1] / "protocols" / "eeg"
ADAPTIVE = {"threshold_style": "adaptive", "guard_style": "adaptive", "emg_guard_style": "adaptive"}
# eye_guard off; drowsy_guard off where the file has it (its default).
FILES = ["smr_consolidated", "smr_consolidated_weighted", "theta_down"]
FLIP_S = 20.0


def _ir(name: str):
    return resolve(refrain.parse_file(str(EEG / f"{name}.refrain")), BRAINBIT,
                   bindings=ADAPTIVE, settings={"eye_guard": False})


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("name", FILES)
def test_a_switched_off_guard_does_not_mute_a_skipped_warmup_and_switching_it_on_does(name, backend):
    ir = _ir(name)
    # The eye guard's level is seeded in this program even though it is off.
    assert ir.controls["eye_guard_uv"].seed is not None
    x = _signal([(40.0, 8.0, 1.5, 0.5)], seed=2)
    s = _run(ir, x, backend, skip_warmup=True, schedule={FLIP_S: {"eye_guard": 1.0}})
    flip = int(FLIP_S * FS)
    assert s["_state"][0] == "run"
    seed = s["_seeds"]["eye_guard_uv"]
    assert seed["status"] == "insufficient_samples", seed
    # Before the flip: the session plays (the guards' own mutes aside - their
    # rolling windows start empty after a skipped warm-up).
    assert (s["output/audio_gain"][:flip] > 0).mean() > 0.5
    # From the flip: the unmeasured level is now read, so the session fails
    # closed - the output is suppressed (a fail-closed seed silences the output;
    # it is not an inhibit, so it does not show in the `muted` tap).
    after = slice(flip + 25, None)  # the switch lands at the next chunk boundary
    assert (s["output/audio_gain"][after] == 0).all()


@pytest.mark.parametrize("name", FILES)
def test_the_same_combination_with_the_guard_on_fails_closed_from_the_start(name):
    ir = resolve(refrain.parse_file(str(EEG / f"{name}.refrain")), BRAINBIT, bindings=ADAPTIVE)
    s = _run(ir, _signal([(10.0, 8.0, 1.5, 0.5)], seed=2), "python", skip_warmup=True)
    assert s["_seeds"]["eye_guard_uv"]["status"] == "insufficient_samples"
    assert (s["output/audio_gain"] == 0).all()
