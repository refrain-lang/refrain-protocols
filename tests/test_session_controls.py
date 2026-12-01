# Copyright 2026 Refrain Language Authors. Apache-2.0.
"""Session length as a setting: `block_len` / `block_count` with `repeat`.

A protocol whose blocks are written with `repeat { }` must compile, at its
default settings, to exactly the phase list it had when every phase was
written out by hand. The frozen lists are in
`fixtures/session_phases_before_repeat.json`, captured from the hand-written
files before they were converted.

Only protocols the visual editor already cannot open are converted. The
editor does not yet read `duration` controls or `repeat`, so converting a
protocol it can open today would take it out of the editor.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

refrain = pytest.importorskip("refrain")
from refrain.ir_json import ir_to_json_obj  # noqa: E402
from refrain.resolver import resolve  # noqa: E402

from test_corpus_roundtrip import _EEG_AMP  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
EEG = ROOT / "protocols" / "eeg"
BEFORE = json.loads((Path(__file__).parent / "fixtures" / "session_phases_before_repeat.json").read_text())

ALPHA_THETA = [
    "alpha_theta", "alpha_theta_narrowband",
    "alpha_theta_narrowband_melodic", "alpha_theta_narrowband_theta_rise",
]
SMR = ["smr_spindle", "smr_consolidated", "smr_burst"]
CONVERTED = ALPHA_THETA + SMR

# Written with `repeat` from the start, so there is no hand-written phase list
# to freeze. Each copies another protocol's session, and its default session is
# pinned to that protocol's frozen list instead.
BORN_WITH_REPEAT = {"theta_down": "smr_consolidated", "smr_consolidated_weighted": "smr_consolidated"}
FIVE_MIN_BLOCKS = SMR + list(BORN_WITH_REPEAT)
WITH_REPEAT = CONVERTED + list(BORN_WITH_REPEAT)

# alpha_theta and alpha_theta_narrowband_melodic name `deep1`/`deep2` in
# `autopilot.phases`, and refrain cannot name "every repeated block", so their
# block count stays a literal 2. Only their block length is a setting.
FIXED_COUNT = {"alpha_theta", "alpha_theta_narrowband_melodic"}

# Expected session controls: (default, low, high) in the unit the source uses.
SESSION_CONTROLS = {
    **{n: {"block_len": (15, 10, 20, "min"), "block_count": (2, 1, 8, None)} for n in ALPHA_THETA},
    **{n: {"block_len": (5, 2, 10, "min"), "block_count": (4, 1, 8, None)} for n in FIVE_MIN_BLOCKS},
}
for _n in FIXED_COUNT:
    del SESSION_CONTROLS[_n]["block_count"]


def _ir(name: str, settings: dict | None = None) -> dict:
    src = (EEG / f"{name}.refrain").read_text()
    return ir_to_json_obj(resolve(refrain.parse(src), _EEG_AMP, settings=settings))


def test_fixture_covers_every_converted_protocol():
    assert sorted(BEFORE) == sorted(CONVERTED)


@pytest.mark.parametrize("name", CONVERTED)
def test_default_session_unchanged_after_repeat(name):
    # Whole session object, every field of every phase, not only name and length.
    got = json.dumps(_ir(name)["session"], sort_keys=True)
    want = json.dumps(BEFORE[name], sort_keys=True)
    assert got == want


@pytest.mark.parametrize("name", sorted(BORN_WITH_REPEAT))
def test_default_session_matches_the_one_it_copies(name):
    got = json.dumps(_ir(name)["session"], sort_keys=True)
    want = json.dumps(BEFORE[BORN_WITH_REPEAT[name]], sort_keys=True)
    assert got == want


@pytest.mark.parametrize("name", WITH_REPEAT)
def test_protocol_uses_repeat(name):
    src = (EEG / f"{name}.refrain").read_text()
    assert "repeat {" in src and "duration = block_len" in src
    count = "count = 2" if name in FIXED_COUNT else "count = block_count"
    assert count in src


@pytest.mark.parametrize("name", WITH_REPEAT)
def test_session_controls_declared_and_not_live(name):
    controls = _ir(name)["controls"]
    for cname, (default, lo, hi, unit) in SESSION_CONTROLS[name].items():
        c = controls[cname]
        assert c["live_tunable"] is False, f"{name}.{cname} must be compile-time only"
        assert (c["default"]["value"], c["range_low"]["value"], c["range_high"]["value"]) == (default, lo, hi)
        assert c["default"]["unit"] == unit
    if name in FIXED_COUNT:
        assert "block_count" not in controls


@pytest.mark.parametrize("name", FIVE_MIN_BLOCKS)
def test_fewer_shorter_blocks_by_setting(name):
    # Settings for duration controls are in seconds.
    phases = _ir(name, settings={"block_count": 2, "block_len": 180})["session"]["phases"]
    assert [p["name"] for p in phases] == ["warmup", "block1", "rest1", "block2", "cooldown"]
    assert [p["duration_ms"] for p in phases if p["name"].startswith("block")] == [180000, 180000]


@pytest.mark.parametrize("name", sorted(set(ALPHA_THETA) - FIXED_COUNT))
def test_one_deep_block_by_setting(name):
    phases = _ir(name, settings={"block_count": 1})["session"]["phases"]
    assert [p["name"] for p in phases] == ["settle", "deep1", "cooldown"]


@pytest.mark.parametrize("name", ALPHA_THETA)
def test_alpha_theta_block_len_out_of_range_refused(name):
    from refrain.resolver import CompileSettingError
    with pytest.raises(CompileSettingError) as e:
        _ir(name, settings={"block_len": 25 * 60})
    assert [(i.setting, i.reason) for i in e.value.issues] == [("block_len", "out_of_range")]


@pytest.mark.parametrize("name", ALPHA_THETA)
def test_longer_deep_blocks_by_setting(name):
    phases = _ir(name, settings={"block_len": 20 * 60})["session"]["phases"]
    assert [p["duration_ms"] for p in phases if p["name"].startswith("deep")] == [1200000, 1200000]
