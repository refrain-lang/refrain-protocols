"""The drowsiness guard in smr_consolidated.refrain, on BOTH backends.

A held limit on the SLOW theta trend: `theta_slow` = `theta_envelope` through
a `drowsy_window` (30 s) exponential average, against the warm-up median of
that average x `drowsy_margin` (1.4), debounced, muting the tone. OFF by
default (`drowsy_guard`, a run-time switch since 1.7.0): it is tuned on one
drowsy block from one person.

The real-recording separation figures (the drowsy block's thirds against two
ordinary recordings) are in the protocol header and cannot be pinned here -
recordings are never committed. These tests pin the synthetic properties the
choice rests on, and the known limitation (a warm-up transient loosens the
limit).
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pytest

refrain = pytest.importorskip("refrain")
from refrain.ir_json import ir_to_json_obj  # noqa: E402
from refrain.resolver import resolve  # noqa: E402

from test_declared_latency import _num  # noqa: E402
from test_theta_down import (  # noqa: E402
    BRAINBIT, FS, WARMUP_S, _backends, _run, _signal, _window, eye_floor,
)
from switches import assert_switch, split  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "protocols" / "eeg" / "smr_consolidated.refrain"
RISE_AT = WARMUP_S + 10.0
ON = {"drowsy_guard": "on"}


def _ir(src: str | None = None, **choices):
    """Modes are bound; `drowsy_guard` and the other switches are settings."""
    ast = refrain.parse(src) if src is not None else refrain.parse_file(str(PATH))
    return resolve(ast, BRAINBIT, **split(choices))


def _theta_step(factor: float, seconds: float = 90.0) -> np.ndarray:
    """Warm-up at 3 uV theta, then theta x `factor` for `seconds`, then back."""
    return _signal([(WARMUP_S, 8.0, 3.0, 0.5), (RISE_AT - WARMUP_S, 8.0, 3.0, 0.5),
                    (seconds, 8.0, 3.0 * factor, 0.5), (10.0, 8.0, 3.0, 0.5)])


def _without_guard(src: str) -> str:
    for block in ('derive "theta_slow"', 'derive "drowsy_guard_level"',
                  'threshold "drowsy_guard_t"', 'inhibit "drowsy"'):
        src, n = re.subn(r"\n  " + re.escape(block) + r" \{.*?\n  \}\n", "\n", src, flags=re.S)
        assert n == 1, block
    src, n = re.subn(r'\n      seed = percentile \{\n        from       = "theta_slow"\n.*?\n      \}',
                     "", src, flags=re.S)
    assert n == 1
    # ...and its autopilot guard entry (1.4.0), which names the inhibit.
    src, n = re.subn(r"\n    drowsy +=\s*guard \{[^\n]*\}", "", src)
    assert n == 1
    return src


def test_off_by_default_with_its_settings():
    ir = _ir()
    assert_switch(ir, "drowsy_guard", False)
    j = ir_to_json_obj(ir)
    assert _num(j["controls"]["drowsy_window"]["default"]) == 30.0
    assert ir.controls["drowsy_window"].live_tunable is False
    assert _num(j["controls"]["drowsy_margin"]["default"]) == 1.4
    assert ir.controls["drowsy_margin"].live_tunable is True
    # Until 1.7.0 the guard was a mode and the seed existed only in the "on"
    # program (off, the limit was folded out and the engine dropped the
    # unreferenced control's seed). A switch keeps both positions in one
    # program, so the base level is seeded either way - which is what lets a
    # practitioner switch the guard on mid-session against a measured limit.
    for ir_ in (ir, _ir(**ON)):
        seed = ir_.controls["drowsy_guard_uv"].seed
        assert seed is not None
        assert seed.from_entity == "derive/theta_slow" and seed.target_pct.value == 50
    listed = {e["value"] for e in j["meta"]["advanced_controls"]["elements"]}
    assert {"drowsy_guard", "drowsy_window", "drowsy_margin", "drowsy_guard_uv"} <= listed


@pytest.mark.parametrize("backend", _backends())
def test_off_is_the_file_without_the_guard(backend):
    # The default: every shared stream identical, sample for sample, on an
    # input with a sustained theta rise the guard would otherwise cut.
    x = _theta_step(1.6)
    a = _run(_ir(), x, backend)
    b = _run(_ir(src=_without_guard(PATH.read_text())), x, backend)
    shared = (set(a) & set(b)) - {"_state", "_seeds"}
    assert {"output/audio_gain", "muted", "inhibit/theta"} <= shared
    for key in sorted(shared):
        np.testing.assert_array_equal(a[key], b[key], err_msg=key)


@pytest.mark.parametrize("backend", _backends())
def test_a_sustained_rise_past_the_margin_is_cut_and_stays_cut(backend):
    # +60% theta for 300 s (past the 1.4 margin): cut within about one 30 s
    # window of the rise, then held cut - no re-centring. 300 s because a
    # 30 s average keeps creeping up for about five time constants, staying
    # above any rolling percentile of its own past; only once it is flat
    # (the last ~150 s here) would a rolling limit catch up and let the tone
    # back.
    g = _run(_ir(**ON), _theta_step(1.6, seconds=300.0), backend)["output/audio_gain"]
    rise, end = int(RISE_AT * FS), int((RISE_AT + 300.0) * FS)
    cut = rise + np.flatnonzero(g[rise:end] == 0)[0]
    assert (cut - rise) / FS <= 40.0, (cut - rise) / FS
    assert (g[cut:end] == 0).mean() >= 0.99


@pytest.mark.parametrize("backend", _backends())
def test_a_rise_below_the_margin_is_not_cut(backend):
    s = _run(_ir(**ON), _theta_step(1.2), backend)
    assert not _window(s, WARMUP_S, RISE_AT + 100.0)["inhibit/drowsy"].any()


@pytest.mark.parametrize("backend", _backends())
def test_a_blink_train_does_not_trip_it(backend):
    # One 100 uV / 0.3 s blink every 3 s for a minute, on a realistic eye-band
    # floor: the slow trend peaks at about 0.90 of the limit (pinned as a
    # band) and never trips.
    x = _signal([(WARMUP_S, 5.0, 3.0, 1.5), (90.0, 8.0, 3.0, 0.5)])
    x += eye_floor(len(x))
    for t0 in np.arange(WARMUP_S + 10, WARMUP_S + 70, 3.0):
        n = int(0.3 * FS)
        a = int(t0 * FS)
        x[a: a + n] += 100.0 * np.sin(np.pi * np.arange(n) / n) ** 2
    s = _run(_ir(**ON), x, backend)
    run = _window(s, WARMUP_S, WARMUP_S + 90.0)
    assert not run["inhibit/drowsy"].any()
    peak = (run["drowsy_guard_level"] / run["drowsy_guard_t"]).max()
    assert 0.80 <= peak <= 0.97, peak


@pytest.mark.parametrize("backend", _backends())
def test_a_short_theta_burst_does_not_trip_it(backend):
    x = _theta_step(1.0, seconds=30.0)
    t = np.arange(len(x)) / FS
    m = (t >= RISE_AT + 5.0) & (t < RISE_AT + 5.5)
    x[m] += 20.0 * np.sin(2 * np.pi * 5.5 * t[m])
    s = _run(_ir(**ON), x, backend)
    assert not _window(s, WARMUP_S, RISE_AT + 40.0)["inhibit/drowsy"].any()


@pytest.mark.parametrize("backend", _backends())
def test_raising_the_margin_releases_a_latched_cut(backend):
    release_at = RISE_AT + 60.0
    s = _run(_ir(**ON), _theta_step(1.6), backend,
             schedule={release_at: {"drowsy_margin": 2.0}})
    g = s["output/audio_gain"]
    assert (g[int((release_at - 5.0) * FS): int(release_at * FS)] == 0).all(), "not latched"
    assert (g[int((release_at + 1.0) * FS): int((RISE_AT + 89.0) * FS)] > 0).all()


@pytest.mark.parametrize("backend", _backends())
def test_known_limitation_a_warmup_transient_loosens_the_limit(backend):
    # NOT a pass against a 10% bar - a pinned, known limitation. The 30 s
    # average carries a 0.5 s, 500 uV warm-up step for tens of seconds; landing
    # early in the 60 s seed window it lifts most of the window, and the
    # seeded median rises by about 27% (measured). Late in the window it does
    # not move the median. A transient only LOOSENS the limit: the guard fires
    # less, it never silences a good session.
    x = _signal([(WARMUP_S + 5, 8.0, 3.0, 0.5)], seed=6)
    x += np.random.default_rng(6).normal(0.0, 0.5, len(x))
    ir = _ir(**ON)
    clean = _run(ir, x, backend)["_seeds"]["drowsy_guard_uv"]["value"]

    def seeded(at_s):
        y = x.copy()
        a = int(at_s * FS)
        y[a: a + int(0.5 * FS)] += 500.0
        return _run(ir, y, backend)["_seeds"]["drowsy_guard_uv"]["value"]

    early, late = seeded(70) / clean - 1, seeded(110) / clean - 1
    assert 0.20 <= early <= 0.35, early
    assert abs(late) <= 0.02, late
