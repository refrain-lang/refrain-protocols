"""smr_consolidated.refrain 1.3.0: the theta mute and the eye guard, on BOTH backends.

- Theta guard: a loose MUTE, arranged like the high-beta guard - by default
  3x the warm-up median, held ("adaptive" style: a 95th percentile) - it
  silences the tone on large theta excursions and leaves it alone at
  ordinary theta. Until 1.1.0 it was a credit-pausing `flag()`, which did
  nothing in a protocol with no duration criterion.
- Eye guard: theta_down.refrain's detector and limit (`derive "eye_level"`,
  a limit of 2x its warm-up median with a 7 uV floor under it,
  `kind = "artifact"`). Since 1.3.0 it HOLDS the tone
  (`hold(release: 200 ms)`; it was `flag()`), and the theta mute STANDS DOWN
  while it is up, so a blink no longer cuts the tone (until 1.2.0 a 100 uV
  blink silenced it from about 0.4 to 0.9 s after onset, through the theta
  mute). One eye event is capped at `eye_guard_max` (2 s), so a guard that
  stays up cannot switch the theta mute off or freeze the tone for long.
  smr_consolidated_weighted carries the same blocks; the tests that depend on
  them run on both files.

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
    BRAINBIT, FS, Q21, WARMUP_S, _backends, _debounce_samples, _longest_run, _run, _signal,
    _undebounced, _window, assert_eye_guard_fires_on_a_blink_and_stays_quiet_on_the_floor,
    assert_eye_limit_is_the_warmup_median, assert_eye_margin_scales_the_limit,
    assert_a_blink_does_not_move_the_tone, assert_a_muscle_mute_during_a_hold_still_silences,
    assert_held_is_up_through_a_blink_and_muted_is_not,
    assert_long_hbeta_crossing_cuts_and_stays_cut,
    assert_rate_moves_guard_threshold, assert_reward_setting_sets_the_seeded_threshold,
    assert_scoring_through_a_blink_is_unchanged, assert_short_hbeta_crossing_does_not_cut,
    eye_floor, flag_copy, hold_blink,
)

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "protocols" / "eeg" / "smr_consolidated.refrain"
THETA_DOWN = ROOT / "protocols" / "eeg" / "theta_down.refrain"
WEIGHTED = ROOT / "protocols" / "eeg" / "smr_consolidated_weighted.refrain"
BOTH = [PATH, WEIGHTED]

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


_PLAIN_THETA = ('    metric    = hold_for(condition: above("theta_guard_level", "theta_guard_t"), '
                'duration: guard_debounce)')
_THETA_METRIC = re.compile(
    r'(  inhibit "theta" \{\n)    metric    = hold_for\(\n.*?\n                \)\n', re.S)


def _source_without_guard() -> str:
    """The file with its eye guard removed: derives, limits, inhibit, and the stand-down.

    What `eye_guard = "off"` must be indistinguishable from: the theta mute
    is then the plain debounced mute it was at 1.2.0. The eye controls stay
    declared (they feed nothing once the guard is gone).
    """
    src = PATH.read_text()
    for block in ('derive "eye_level"', 'derive "eye_guard_level"', 'threshold "eye_guard_t"',
                  'threshold "eye_floor_t"', 'inhibit "eye"'):
        src = _without(src, block)
    src, n = _THETA_METRIC.subn(lambda m: m.group(1) + _PLAIN_THETA + "\n", src)
    assert n == 1
    # ...and the seed that reads the removed derive (the controls stay).
    src, n = re.subn(r'\n      seed = percentile \{\n        from       = "eye_level"\n.*?\n      \}', "",
                     src, flags=re.S)
    assert n == 1
    return src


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


def test_version_is_1_3_0():
    ir = ir_to_json_obj(resolve(refrain.parse_file(str(PATH)), Q21))
    assert ir["meta"]["version"]["value"] == "1.3.0"
    # The eye guard's `hold` is what needs Refrain 0.29: it moves the wire
    # version, so an engine that does not know it refuses the file at load.
    eye = ir["inhibits"]["eye"]
    assert (eye["action_kind"], eye["action_release_ms"], eye["kind"]) == ("hold", 200.0, "artifact")
    assert ir["refrain_ir_version"] == "0.9"
    w = ir_to_json_obj(resolve(refrain.parse_file(str(WEIGHTED)), Q21))
    assert w["meta"]["version"]["value"] == "1.1.0"


def test_eye_guard_block_is_the_same_as_theta_down():
    # One detector and one limit, lifted between files: the two derives, the
    # two limit thresholds and the three limit controls must resolve
    # identically, so a retune of one is a deliberate edit of both, and both
    # hold the tone for the guard's on-time plus 200 ms. The inhibit's metric
    # differs in one thing: this file adds a third condition, the cap on one
    # event (`eye_guard_max`), because here the guard also stands the theta
    # mute down.
    def block(path):
        ir = ir_to_json_obj(resolve(refrain.parse_file(str(path)), Q21))
        eye = ir["inhibits"]["eye"]
        conditions = eye["metric"]["args"][0]["value"]["elements"]
        got = (eye["action_kind"], eye.get("action_release_ms"), eye["metric"]["callee"],
               eye["kind"], len(conditions))
        assert got == ("hold", 200.0, "all_of", "artifact", 2 if path == THETA_DOWN else 3), (
            path.name, got)
        return (
            ir["derives"]["eye_level"],
            ir["derives"]["eye_guard_level"],
            ir["thresholds"]["eye_guard_t"],
            ir["thresholds"]["eye_floor_t"],
            conditions[:2],
            ir["controls"]["eye_guard_uv"],
            ir["controls"]["eye_guard_margin"],
            ir["controls"]["eye_guard_floor_uv"],
        )

    assert block(PATH) == block(THETA_DOWN)
    for path in (PATH, THETA_DOWN):
        ir = resolve(refrain.parse_file(str(path)), Q21)
        guard = ir.controls["eye_guard"]
        assert (guard.choices, guard.default_mode) == (("on", "off"), "on"), path.name
        listed = {e["value"] for e in ir_to_json_obj(ir)["meta"]["advanced_controls"]["elements"]}
        assert {"eye_guard", "eye_guard_margin", "eye_guard_uv", "eye_guard_floor_uv"} <= listed, (
            path.name)


@pytest.mark.parametrize("backend", _backends())
def test_eye_guard_fires_on_a_blink_and_stays_quiet_on_the_floor(backend):
    # Same block as theta_down, same realistic eye-band floor and pins.
    assert_eye_guard_fires_on_a_blink_and_stays_quiet_on_the_floor(backend, PATH)


@pytest.mark.parametrize("backend", _backends())
def test_eye_guard_limit_is_the_warmup_median(backend):
    assert_eye_limit_is_the_warmup_median(backend, PATH)


@pytest.mark.parametrize("backend", _backends())
def test_eye_margin_scales_the_limit(backend):
    assert_eye_margin_scales_the_limit(backend, PATH)


def test_muscle_and_high_beta_blocks_are_the_same_as_theta_down():
    # Like the eye block: the shared guard blocks resolve identically in both
    # files, so a retune of one is a deliberate edit of both.
    def blocks(path):
        ir = ir_to_json_obj(resolve(refrain.parse_file(str(path)), Q21))
        return (
            [ir["derives"][d] for d in ("emg_envelope", "emg_smooth", "emg_guard_level",
                                        "high_beta_envelope", "hbeta_guard_level")],
            [ir["thresholds"][t] for t in ("emg_guard_t", "hbeta_guard_t")],
            [ir["inhibits"][i] for i in ("emg", "hbeta")],
            [ir["controls"][c] for c in ("emg_guard_margin", "emg_guard_uv", "hbeta_guard_margin",
                                         "hbeta_guard_uv", "hbeta_inhibit_rate",
                                         "artifact_strictness", "guard_debounce")],
        )

    assert blocks(PATH) == blocks(THETA_DOWN)


@pytest.mark.parametrize("backend", _backends())
def test_a_blink_does_not_swell_the_smr_tone(backend):
    # Why the eye guard is a flag and not a mute here: on the SMR tone path
    # alone - the file with its theta mute removed, which is the 1.1.0 path -
    # a 100 uV blink lifts the tone by at most ~0.011, so there is no
    # blink-driven swell for the eye guard to silence.
    no_theta = _without(flag_copy(PATH), 'inhibit "theta"')
    blink = _after_onset(_blink(100.0, backend, src=no_theta), 2.0)["output/audio_gain"]
    clean = _after_onset(_blink(0.0, backend, src=no_theta), 2.0)["output/audio_gain"]
    assert (blink > 0).all(), "something else silenced the tone - the swell is unmeasured"
    assert (blink - clean).max() < 0.02, (blink - clean).max()


def _blink_holds(smr_uv: float, backend: str, eye_guard: str) -> np.ndarray:
    x = _signal([WARMUP, (20.0, smr_uv, 1.5, 0.5)])
    n = int(0.3 * FS)
    at = int(BLINK_AT * FS)
    x[at: at + n] += 100.0 * np.sin(np.pi * np.arange(n) / n) ** 2
    ir = resolve(
        refrain.parse_file(str(PATH)), BRAINBIT,
        bindings={"artifact_guard": "off", "eye_guard": eye_guard},
    )
    s = _run(ir, x, backend, fine=BLINK_WINDOW)
    return _after_onset(s, 2.0)["reward.event.holds"] > 0.5


@pytest.mark.parametrize("backend", _backends())
def test_the_eye_guard_barely_changes_the_reward_at_the_default_debounce(backend):
    # Pinned so the header's "adds little here" stays true or gets rewritten.
    # With a 4 ms de-bounce and no tolerance there is no streak to protect:
    # the guard's freeze only holds `holds` at its pre-blink value.
    # SMR steady above threshold: the same, sample for sample.
    np.testing.assert_array_equal(
        _blink_holds(8.0, backend, "on"), _blink_holds(8.0, backend, "off")
    )
    # SMR sitting on its threshold, the reward chattering: the frozen value
    # differs from the live one briefly (measured 116 ms of 2 s with the
    # relative eye limit), with at most one reward onset more or fewer.
    on, off = _blink_holds(5.0, backend, "on"), _blink_holds(5.0, backend, "off")
    assert 0 < (on != off).sum() <= 0.2 * FS, (on != off).sum()

    def onsets(h):
        return int(np.sum(np.diff(h.astype(int)) == 1))

    assert abs(onsets(on) - onsets(off)) <= 1


# --------------------------------------------------------------------------
# the eye guard holds the tone and the theta mute stands down (since 1.3.0)
# --------------------------------------------------------------------------
# Helpers are theta_down's. Until 1.2.0 a 100 uV blink silenced the tone from
# 408 to 892 ms after onset through the theta mute (616 ms of silence at 200
# uV). `within` is how far the audible tone may sit from its pre-blink value:
# the weighted file's fast SMR reading reacts to the blink's edge from about
# 52 ms after onset, before the eye guard rises, and the hold keeps that
# (measured 0.035 at 100 uV, 0.086 at 200 uV; 0.008 in the 320 ms file).
WITHIN = {(PATH, 100.0): 0.03, (PATH, 200.0): 0.03, (WEIGHTED, 100.0): 0.06, (WEIGHTED, 200.0): 0.12}


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("blink_uv", [100.0, 200.0])
@pytest.mark.parametrize("path", BOTH, ids=lambda p: p.stem)
def test_the_tone_is_steady_through_a_blink_with_no_silence(path, blink_uv, backend):
    assert_a_blink_does_not_move_the_tone(
        backend, path, flag_moves=0.0, within=WITHIN[path, blink_uv], blink_uv=blink_uv)
    w = _after_onset(hold_blink(path, backend, blink_uv=blink_uv), 1.8)
    assert (w["output/audio_gain"] > 0).all(), "the blink silenced the tone"
    assert not w["muted"].any()
    assert not w["inhibit/theta"].any(), "the theta mute did not stand down"
    # ...and with the stand-down taken out the same blink is cut, so this
    # tests the stand-down and not a blink too small to trip the theta mute.
    plain, n = _THETA_METRIC.subn(lambda m: m.group(1) + _PLAIN_THETA + "\n", path.read_text())
    assert n == 1
    cut = _after_onset(hold_blink(path, backend, blink_uv=blink_uv, src=plain), 1.8)
    assert (cut["output/audio_gain"] == 0).sum() >= 0.4 * FS


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("path", BOTH, ids=lambda p: p.stem)
def test_held_is_up_through_a_blink_and_muted_is_not(path, backend):
    assert_held_is_up_through_a_blink_and_muted_is_not(backend, path)
    assert not _window(hold_blink(path, backend), *BLINK_WINDOW)["muted"].any()


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("guard", ["emg", "hbeta"])
@pytest.mark.parametrize("path", BOTH, ids=lambda p: p.stem)
def test_a_muscle_or_high_beta_mute_during_a_hold_still_silences(path, guard, backend):
    assert_a_muscle_mute_during_a_hold_still_silences(backend, path, guard)


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("path", BOTH, ids=lambda p: p.stem)
def test_scoring_through_a_blink_is_unchanged_by_the_hold(path, backend):
    # SMR sitting on its threshold, so the reward is changing state.
    assert_scoring_through_a_blink_is_unchanged(backend, path, run=(20.0, 5.0, 1.5, 0.5))


def _raised_theta(path, theta_uv, backend, *, slow_uv=0.0, seconds=10.0):
    x = _signal([WARMUP, (seconds, 8.0, theta_uv, 0.5)])
    if slow_uv:
        x += eye_floor(len(x), rms=slow_uv)
    ir = resolve(refrain.parse_file(str(path)), BRAINBIT, bindings={"artifact_guard": "off"})
    s = _run(ir, x, backend, fine=(WARMUP_S, WARMUP_S + seconds))
    return _window(s, WARMUP_S + 1.0, WARMUP_S + seconds)


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("path", BOTH, ids=lambda p: p.stem)
def test_a_real_theta_rise_still_mutes(path, backend):
    # The stand-down must not cost the theta guard its job. On the bare signal
    # (almost no slow activity: the 7 uV floor decides the eye limit, and
    # without it theta's own leak into 1.3-4 Hz kept the eye guard up and the
    # theta mute off) and on the realistic floor, theta raised to 20 uV keeps
    # the tone cut. Measured: mute on 100% / 91%, tone silent 100% / 99%, as
    # against 100% / 97% and 100% / 100% with no stand-down.
    bare = _raised_theta(path, 20.0, backend)
    assert not bare["inhibit/eye"].any() and not bare["held"].any()
    assert (bare["inhibit/theta"] > 0.5).mean() >= 0.95
    assert (bare["output/audio_gain"] == 0).mean() >= 0.95
    busy = _raised_theta(path, 20.0, backend, slow_uv=8.0)
    assert (busy["inhibit/theta"] > 0.5).mean() >= 0.80
    assert (busy["output/audio_gain"] == 0).mean() >= 0.95


def _eye_runs(tap: np.ndarray) -> list[int]:
    """Lengths, in samples, of the runs of a tap being up."""
    edges = np.flatnonzero(np.diff(np.r_[0, (tap > 0.5).astype(int), 0]))
    return list(edges[1::2] - edges[::2])


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("path", BOTH, ids=lambda p: p.stem)
def test_one_eye_event_is_capped(path, backend):
    # A 300 uV blink keeps the slow level over its limit for about 1.2 s on
    # this signal. At the 2 s default the guard covers all of it; with
    # `eye_guard_max` set to 1 s the guard lets go after 1 s, and the hold 200
    # ms later, while the level is still over the limit.
    full = _after_onset(hold_blink(path, backend, blink_uv=300.0), 2.5)
    capped = _after_onset(
        hold_blink(path, backend, blink_uv=300.0, settings={"eye_guard_max": 1.0}), 2.5)
    (whole,) = _eye_runs(full["inhibit/eye"])
    assert whole > 1.1 * FS, whole
    runs = _eye_runs(capped["inhibit/eye"])
    assert FS - 2 <= runs[0] <= FS + 1, runs
    assert sum(runs) < whole - 0.1 * FS
    (hold,) = _eye_runs(capped["held"])
    assert hold == runs[0] + int(0.2 * FS)
    over = (capped["eye_guard_level"] > capped["eye_guard_t"]) & (
        capped["eye_level"] > capped["eye_floor_t"])
    assert (over & (capped["inhibit/eye"] < 0.5)).sum() >= 0.1 * FS


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("path", BOTH, ids=lambda p: p.stem)
def test_a_guard_that_stays_up_neither_freezes_the_tone_nor_disables_the_theta_mute(path, backend):
    # THE FAILURE CASE THE CAP IS FOR. Slow activity steps up fivefold after
    # the warm-up and stays (what a frontal placement or a shifted contact
    # does): the slow level sits over the eye limit almost all the time.
    # Uncapped, the tone was held 99% of the next minute and the theta mute
    # fired 0.4% of it (against 52% with no stand-down). Capped: measured held
    # 10%, theta mute 47%. No single hold outlasts the cap plus its release.
    seconds = 30.0
    x = _signal([WARMUP, (seconds, 8.0, 1.5, 0.5)])
    slow = eye_floor(len(x))
    x += slow
    x[WARMUP_S * FS:] += 4.0 * slow[WARMUP_S * FS:]
    ir = resolve(refrain.parse_file(str(path)), BRAINBIT, bindings={"artifact_guard": "off"})
    s = _window(_run(ir, x, backend, fine=(WARMUP_S, WARMUP_S + seconds)),
                WARMUP_S + 1.0, WARMUP_S + seconds)
    over = (s["eye_guard_level"] > s["eye_guard_t"]) & (s["eye_level"] > s["eye_floor_t"])
    assert over.mean() >= 0.9, "the slow level is not over the limit - this run tests nothing"
    assert (s["held"] > 0.5).mean() <= 0.25, (s["held"] > 0.5).mean()
    assert (s["inhibit/theta"] > 0.5).mean() >= 0.30, (s["inhibit/theta"] > 0.5).mean()
    assert max(_eye_runs(s["held"])) <= int(2.2 * FS) + 1


# --------------------------------------------------------------------------
# the theta guard: a loose mute
# --------------------------------------------------------------------------
def _theta_run(theta_uv: float, backend: str, *, src: str | None = None) -> dict:
    # Warm-up at theta 3 uV seeds the held theta limit (3x its median); then
    # 4 s at `theta_uv` with SMR well above threshold. Four seconds is also
    # inside the ~6 s an adaptive 95th percentile needs to chase a step.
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
    # (The eye guard stays down here: on this near-silent synthetic eye band
    # its relative limit is ~1.3 uV, which 12 uV of theta leaks past, but the
    # 7 uV floor under the limit decides. Without the floor the eye guard
    # would rise and stand the theta mute down.)
    assert not s["inhibit/eye"].any()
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
    shared = (set(off) & set(without)) - {"_state", "_seeds", "eye_level", "eye_guard_level"}
    assert {"output/audio_gain", "reward.event.holds", "smr_envelope", "smr_t"} <= shared
    for key in sorted(shared):
        np.testing.assert_array_equal(off[key], without[key], err_msg=key)
    assert off["_state"] == without["_state"]


@pytest.mark.parametrize("backend", _backends())
def test_the_theta_mute_waits_for_the_debounce(backend):
    s = _window(_theta_run(12.0, backend), WARMUP_S, WARMUP_S + 4.0)
    start, _ = _longest_run(s["theta_guard_level"] > s["theta_guard_t"])
    cut = np.flatnonzero(s["output/audio_gain"] == 0)[0]
    n = _debounce_samples(resolve(refrain.parse_file(str(PATH)), BRAINBIT))
    assert n - 2 <= cut - start <= n + 1, (cut - start, n)
    # ...and once cut, unbroken while theta stays high (the 4 s segment ends
    # before the percentile can re-centre, about 6 s).
    assert (s["output/audio_gain"][cut:] == 0).all()


@pytest.mark.parametrize("backend", _backends())
def test_a_theta_crossing_shorter_than_the_debounce_does_not_cut_the_tone(backend):
    # A 0.4 s, 2.8 uV burst at 5.5 Hz on 1.5 uV theta, against a 3 uV warm-up:
    # the theta envelope crosses its guard threshold for under the debounce
    # (measured 92 ms against 100 ms), so the theta mute never fires.
    at = WARMUP_S + 5.0
    x = _signal([WARMUP, (10.0, 8.0, 1.5, 0.5)])
    t = np.arange(len(x)) / FS
    m = (t >= at) & (t < at + 0.4)
    x[m] += 2.8 * np.hanning(m.sum()) * np.sin(2 * np.pi * 5.5 * t[m])
    # Adaptive guard style: the debounce mechanics against the rolling limit
    # (see test_theta_down's note on _ADAPTIVE).
    ir = resolve(refrain.parse_file(str(PATH)), BRAINBIT,
                 bindings={"artifact_guard": "off", "guard_style": "adaptive"})
    s = _window(_run(ir, x, backend, fine=(at - 0.5, at + 3.0)), at - 0.5, at + 3.0)
    _, run = _longest_run(s["theta_guard_level"] > s["theta_guard_t"])
    assert 0 < run < _debounce_samples(ir), run
    assert not s["inhibit/theta"].any()
    assert not s["inhibit/eye"].any(), "this is a theta test, not a blink"
    assert (s["output/audio_gain"] > 0).all()


@pytest.mark.parametrize("backend", _backends())
def test_a_short_high_beta_crossing_does_not_cut_the_tone(backend):
    assert_short_hbeta_crossing_does_not_cut(backend, PATH)


@pytest.mark.parametrize("backend", _backends())
def test_a_long_high_beta_crossing_cuts_after_the_debounce_and_stays_cut(backend):
    assert_long_hbeta_crossing_cuts_and_stays_cut(backend, PATH)


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize(
    "control,threshold",
    [("hbeta_inhibit_rate", "hbeta_guard_t"), ("theta_inhibit_rate", "theta_guard_t")],
)
def test_the_guard_rates_are_live(backend, control, threshold):
    assert_rate_moves_guard_threshold(backend, PATH, control, threshold)


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("style", ["baseline", "adaptive"])
def test_minimum_debounce_is_the_undebounced_file(backend, style):
    # Every guard at the 4 ms floor reproduces the un-debounced arrangement,
    # sample for sample, through a theta step and through a blink, in either
    # guard style.
    # The theta mute's condition is compound (it stands down while the eye
    # guard is up), so the shared helper does not see it: its un-debounced
    # form is the same condition with the debounce `hold_for` taken off.
    undeb, n = re.subn(
        r'(  inhibit "theta" \{\n)    metric    = hold_for\(\n\s+condition: (all_of\(\[.*?\n                  \]\)),\n\s+duration: guard_debounce\n\s+\)\n',
        lambda m: m.group(1) + "    metric    = " + m.group(2) + "\n",
        _undebounced(PATH.read_text(), style), flags=re.S)
    assert n == 1
    assert "metric    = hold_for(" not in undeb
    for theta_uv, blink_uv in ((12.0, 0.0), (1.5, 100.0)):
        def run(src, settings, styles=("guard_style", "emg_guard_style")):
            x = _signal([WARMUP, (20.0, 8.0, theta_uv, 0.5)])
            if blink_uv:
                n = int(0.3 * FS)
                at = int(BLINK_AT * FS)
                x[at: at + n] += blink_uv * np.sin(np.pi * np.arange(n) / n) ** 2
            ast = refrain.parse(src)
            ir = resolve(ast, BRAINBIT,
                         bindings={"artifact_guard": "off", **{k: style for k in styles}},
                         settings=settings)
            return _run(ir, x, backend, fine=BLINK_WINDOW)

        a = run(PATH.read_text(), {"guard_debounce": 0.004})
        # The un-debounced copy has both guard styles folded in by hand, so
        # nothing in it reads those controls and Refrain >= 0.29 refuses a
        # binding for either.
        b = run(undeb, None, styles=())
        shared = (set(a) & set(b)) - {"_state", "_seeds"}
        assert {"output/audio_gain", "inhibit/theta", "inhibit/hbeta", "inhibit/emg",
                "muted"} <= shared
        for key in sorted(shared):
            np.testing.assert_array_equal(a[key], b[key], err_msg=f"{key} theta={theta_uv}")


@pytest.mark.parametrize("backend", _backends())
def test_reward_rate_sets_the_seeded_threshold(backend):
    ir = resolve(refrain.parse_file(str(PATH)), BRAINBIT, bindings={"threshold_style": "baseline"})
    assert_reward_setting_sets_the_seeded_threshold(
        ir, "smr_envelope", "smr_t", "smr_reward_pct", backend)
