"""A host compiles each combination of a protocol's modes: keep it at 8 or fewer.

A `mode` control is a compile-time choice, so a host compiles a protocol once
per combination of its modes and refuses more than 8. Until refrain 0.31 the
library's on/off guards were modes too (`artifact_guard`, `eye_guard`,
`drowsy_guard`, `chime`, `delta_guard`, `slow_guard`, `fast_guard`), which
put `smr_consolidated` and `smr_consolidated_weighted` at 64 combinations,
`theta_down` at 32 and `lowbeta_up_alpha_down_volume` at 16. They are
`boolean` switches now, chosen at run time inside one compiled program, and
this file pins both halves of that:

- every non-legacy protocol (``protocols/`` outside ``legacy/``, and
  ``drafts/``) has at most 8 mode combinations;
- none declares a mode whose choices are exactly on/off. Such a mode can
  only ever choose a value, which a switch does without a second program.

``legacy/`` is frozen and not checked (each file there has one two-way
``threshold_style``).
"""
from __future__ import annotations

import math
from pathlib import Path

import pytest

refrain = pytest.importorskip("refrain")
from refrain.resolver import resolve  # noqa: E402

from switches import assert_switch  # noqa: E402
from test_corpus_roundtrip import _amp_for  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MAX_COMBINATIONS = 8
NON_LEGACY = sorted(p for p in (ROOT / "protocols").rglob("*.refrain") if "legacy" not in p.parts) + sorted(
    (ROOT / "drafts").rglob("*.refrain"))


def _modes(path: Path) -> dict[str, tuple[str, ...]]:
    ir = resolve(refrain.parse_file(str(path)), _amp_for(path))
    return {name: tuple(c.choices) for name, c in ir.controls.items() if c.type_kind == "mode"}


def _id(p: Path) -> str:
    return str(p.relative_to(ROOT))


@pytest.mark.parametrize("path", NON_LEGACY, ids=_id)
def test_at_most_eight_mode_combinations(path):
    modes = _modes(path)
    n = math.prod(len(c) for c in modes.values())
    assert n <= MAX_COMBINATIONS, f"{_id(path)}: {n} mode combinations {modes}"


@pytest.mark.parametrize("path", NON_LEGACY, ids=_id)
def test_no_on_off_mode(path):
    on_off = {name for name, c in _modes(path).items() if sorted(c) == ["off", "on"]}
    assert not on_off, f"{_id(path)}: on/off modes {sorted(on_off)} should be boolean switches"


# The conversion itself: every former on/off mode is a live switch with the
# default its mode had ("on" -> True, "off" -> False), and the modes left
# make exactly this many programs.
CONVERTED = {
    "alpha_theta": ({"delta_guard": True, "artifact_guard": True}, 2),
    "alpha_theta_narrowband": ({"slow_guard": True, "fast_guard": True}, 1),
    "alpha_theta_narrowband_melodic": ({"slow_guard": True, "fast_guard": True}, 1),
    "alpha_theta_narrowband_theta_rise": ({"slow_guard": True, "fast_guard": True}, 1),
    "alpha_up": ({"artifact_guard": True}, 2),
    "beta_attention": ({"artifact_guard": True}, 2),
    "high_beta_down": ({"artifact_guard": True}, 2),
    "lowbeta_up_alpha_down_volume": ({"artifact_guard": False, "drowsy_guard": True, "chime": True}, 2),
    "smr": ({"artifact_guard": True}, 2),
    "smr_burst": ({"artifact_guard": True}, 2),
    "smr_consolidated": ({"artifact_guard": True, "drowsy_guard": False, "eye_guard": True}, 8),
    "smr_consolidated_weighted": ({"artifact_guard": True, "drowsy_guard": False, "eye_guard": True}, 8),
    "smr_spindle": ({"artifact_guard": True}, 2),
    "theta_down": ({"artifact_guard": True, "eye_guard": True}, 8),
}


@pytest.mark.parametrize("name", sorted(CONVERTED))
def test_former_on_off_modes_are_live_switches(name):
    path = ROOT / "protocols" / "eeg" / f"{name}.refrain"
    ir = resolve(refrain.parse_file(str(path)), _amp_for(path))
    switches, combinations = CONVERTED[name]
    for control, default in switches.items():
        assert_switch(ir, control, default)
    modes = {n: c.choices for n, c in ir.controls.items() if c.type_kind == "mode"}
    assert math.prod(len(c) for c in modes.values()) == combinations, modes
