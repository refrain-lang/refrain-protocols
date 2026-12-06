"""No protocol declares the same name twice.

refrain (at v0.28.0) resolves a file with two `inhibit "theta"` blocks, or two
controls of the same name, without complaint, and the later one silently wins.
A misplaced edit that duplicated half of smr_consolidated.refrain still
resolved, and quietly undid the change it was making. This gate refuses it:
every top-level `input` / `derive` / `threshold` / `inhibit` name, and every
control name, is unique within its file.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest

refrain = pytest.importorskip("refrain")

ROOT = Path(__file__).resolve().parents[1]
ALL = sorted((ROOT / "protocols").rglob("*.refrain"))
KINDS = ("input", "derive", "threshold", "inhibit")

# file name -> why it is allowed a duplicate. Empty: no protocol has one.
EXCLUDED: dict[str, str] = {}


def _duplicates(src: str) -> list[str]:
    body = refrain.parse(src).protocol.body
    names = Counter(
        f"{d.keyword} {d.name}" for d in body
        if type(d).__name__ == "NamedDecl" and d.keyword in KINDS
    )
    controls = Counter(
        f"control {a.target}"
        for sec in body if getattr(sec, "keyword", None) == "controls"
        for a in sec.body if hasattr(a, "target")
    )
    return sorted(k for k, n in (names + controls).items() if n > 1)


@pytest.mark.parametrize("path", ALL, ids=lambda p: str(p.relative_to(ROOT / "protocols")))
def test_no_duplicate_names(path: Path):
    if path.name in EXCLUDED:
        pytest.skip(EXCLUDED[path.name])
    assert _duplicates(path.read_text()) == []


def test_the_check_sees_a_duplicate():
    # Guard against the gate passing vacuously: a duplicated inhibit and a
    # duplicated control are both reported.
    src = (ROOT / "protocols" / "eeg" / "theta_down.refrain").read_text()
    start = src.index('  inhibit "emg" {')
    end = src.index("  }\n", start) + 4
    doubled = src[:end] + src[start:end] + src[end:]
    ctl = "    eye_guard = boolean {"
    assert ctl in doubled
    doubled = doubled.replace(ctl, '    eye_guard_uv = voltage { default = 9 uV; range = (5 uV, 200 uV); label = "x" }\n' + ctl, 1)
    assert _duplicates(doubled) == ["control eye_guard_uv", "inhibit emg"]
