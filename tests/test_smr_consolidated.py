"""smr_consolidated.refrain: the theta mute, the eye guard and the 8-10 Hz guard, on BOTH backends.

- Theta guard: a loose MUTE, arranged like the high-beta guard - by default
  3x the warm-up median, held ("adaptive" style: a 95th percentile) - it
  silences the tone on large theta excursions and leaves it alone at
  ordinary theta. Until 1.1.0 it was a credit-pausing `flag()`, which did
  nothing in a protocol with no duration criterion.
- Eye guard: the same self-contained block as theta_down.refrain
  (`derive "eye_level"`, `inhibit "eye"` with a limit of 2x its warm-up
  median, `flag()`, `kind = "artifact"`, and the `eye_guard`,
  `eye_guard_margin` and `eye_guard_uv` controls).
  Measured at 1.1.0: a 100 uV, 0.3 s blink moved the SMR envelope by at most
  +0.15 uV on ~8 uV and the tone by at most +0.011, so the eye guard does not
  need to mute. (At 1.2.0 a blink silences the tone anyway, through the theta
  mute.)
- 8-10 Hz guard (1.5.0): band 8-10 Hz (was 8-12 Hz, which SMR bursts leaked
  into), and in baseline guard style a limit held from the warm-up (median x
  `low_guard_margin`) instead of a rolling 85th percentile in every style.
  Still a `flag()` with `kind = "artifact"`: it never touches the tone.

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

from test_declared_latency import _chain, _num  # noqa: E402
from test_theta_down import (  # noqa: E402
    BRAINBIT, FS, Q21, WARMUP_S, _backends, _debounce_samples, _longest_run, _run, _signal,
    _undebounced, _window, assert_eye_guard_fires_on_a_blink_and_stays_quiet_on_the_floor,
    assert_eye_limit_is_the_warmup_median, assert_eye_margin_scales_the_limit,
    assert_long_hbeta_crossing_cuts_and_stays_cut,
    assert_rate_moves_guard_threshold, assert_reward_setting_sets_the_seeded_threshold,
    assert_short_hbeta_crossing_does_not_cut,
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
    if block.startswith("inhibit "):
        # Its autopilot guard entry (1.4.0) names it, so it goes too.
        name = block.split('"')[1]
        out, n = re.subn(r"\n    " + re.escape(name) + r" +=\s*guard \{[^\n]*\}", "", out)
        assert n == 1, name
    return out


def _source_without_guard() -> str:
    """The file with its eye-guard derive and inhibit removed.

    What `eye_guard = "off"` must be indistinguishable from. The two controls
    stay declared (they feed nothing once the inhibit is gone).
    """
    src = PATH.read_text()
    for block in ('derive "eye_level"', 'derive "eye_guard_level"', 'inhibit "eye"'):
        src = _without(src, block)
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


def test_version_is_1_5_0():
    ir = ir_to_json_obj(resolve(refrain.parse_file(str(PATH)), Q21))
    assert ir["meta"]["version"]["value"] == "1.5.0"


def test_the_threshold_is_held_from_the_warm_up_by_default():
    # 1.3.0: an adaptive percentile keeps the reward rate whatever the brain
    # does, so it rewards without learning; held is the default, adaptive a choice.
    held = ir_to_json_obj(resolve(refrain.parse_file(str(PATH)), Q21))
    assert held["thresholds"]["smr_t"]["threshold_call"]["callee"] == "absolute"
    adaptive = ir_to_json_obj(
        resolve(refrain.parse_file(str(PATH)), Q21, bindings={"threshold_style": "adaptive"})
    )
    assert adaptive["thresholds"]["smr_t"]["threshold_call"]["callee"] == "percentile"


def test_the_one_discrete_reward_is_an_smr_burst_held_half_a_second():
    ir = ir_to_json_obj(resolve(refrain.parse_file(str(PATH)), Q21))
    chime = ir["output"]["audio_chime"]
    assert chime["callee"] == "dwell"
    args = {a["name"]: a["value"] for a in chime["args"]}
    cond = args["condition"]
    assert cond["callee"] == "above"
    assert [a["value"]["target"] for a in cond["args"]] == ["derive/smr_envelope", "threshold/smr_t"]
    assert args["duration"]["value"] == 500.0 and args["duration"]["unit"] == "ms"
    assert args["tolerance"]["value"] == 120.0
    # Refrain has no refractory period, so the host spaces the chimes.
    assert ir["meta"]["chime_min_interval_s"]["value"] == 10.0


@pytest.mark.parametrize("backend", _backends())
def test_each_sustained_burst_chimes_once(backend):
    # SMR above its held threshold for 20 s, down for 5 s, up again: one chime
    # for each stretch, not one per crossing and not a stream through the hold.
    x = _signal([WARMUP, RUN, (5.0, 1.0, 1.5, 0.5), RUN])
    ir = resolve(refrain.parse_file(str(PATH)), BRAINBIT, bindings={"artifact_guard": "off"})
    s = _run(ir, x, backend)
    chime = np.asarray(s["output/audio_chime"], dtype=float) > 0
    onsets = np.flatnonzero(np.diff(chime.astype(int)) == 1) / FS
    assert len(onsets) == 2, onsets
    assert WARMUP_S < onsets[0] < WARMUP_S + 20.0
    assert WARMUP_S + 25.0 < onsets[1] < WARMUP_S + 45.0


def test_eye_guard_block_is_the_same_as_theta_down():
    # One detector, lifted between files: the two derives and both seeded
    # controls must resolve identically, so a retune of one is a deliberate
    # edit of both. The INHIBIT differs on purpose. theta_down 1.1.0 holds the
    # tone (`hold(release: 200 ms)`) and, because a hold that latches freezes
    # the feedback, puts an absolute floor under the limit (an `all_of` of the
    # relative limit and `eye_guard_floor_uv`). This file still flags against
    # the relative limit alone: here a large blink is silenced by the theta
    # mute, which wins over a hold, and a flag that stays up costs only credit.
    def block(path):
        ir = ir_to_json_obj(resolve(refrain.parse_file(str(path)), Q21))
        eye = ir["inhibits"]["eye"]
        got = (eye["action_kind"], eye.get("action_release_ms"), eye["metric"]["callee"], eye["kind"])
        want = ("hold", 200.0, "all_of", "artifact") if path == THETA_DOWN else (
            "flag", None, "linear", "artifact")
        assert got == want, (path.name, got)
        return (
            ir["derives"]["eye_level"],
            ir["derives"]["eye_guard_level"],
            ir["controls"]["eye_guard_uv"],
            ir["controls"]["eye_guard_margin"],
        )

    assert block(PATH) == block(THETA_DOWN)
    for path in (PATH, THETA_DOWN):
        ir = resolve(refrain.parse_file(str(path)), Q21)
        guard = ir.controls["eye_guard"]
        assert (guard.choices, guard.default_mode) == (("on", "off"), "on"), path.name
        listed = {e["value"] for e in ir_to_json_obj(ir)["meta"]["advanced_controls"]["elements"]}
        assert {"eye_guard", "eye_guard_margin", "eye_guard_uv"} <= listed, path.name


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
    no_theta = _without(PATH.read_text(), 'inhibit "theta"')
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
    # differs from the live one briefly, with at most two reward onsets more
    # or fewer. Measured 116 ms of 2 s and one onset at 1.4.0; 144 ms and two
    # onsets (1 with the guard, 3 without) since 1.5.0, on both backends: on
    # this input the 8-10 Hz band is nearly silent, so its held limit is low
    # and the blink trips that guard too, which pauses the reward on its own
    # pattern when the eye guard is off.
    on, off = _blink_holds(5.0, backend, "on"), _blink_holds(5.0, backend, "off")
    assert 0 < (on != off).sum() <= 0.2 * FS, (on != off).sum()

    def onsets(h):
        return int(np.sum(np.diff(h.astype(int)) == 1))

    assert abs(onsets(on) - onsets(off)) <= 2


@pytest.mark.parametrize("backend", _backends())
def test_a_large_blink_silences_the_tone_through_the_theta_mute(backend):
    # Since 1.2.0: the blink's 4-7 Hz content lifts the theta envelope over
    # its held limit, so the theta mute cuts the tone, then it comes back.
    # Measured 408-888 ms after onset with the held theta limit (3 x the
    # warm-up median): the blink's theta level crosses it from 312 ms and the
    # 100 ms guard debounce holds the cut off until 408 ms. (292-992 ms with
    # the rolling 95th-percentile limit; 196-992 ms before the debounce.) The
    # reward is not cut.
    s = _blink(100.0, backend)
    during = _window(s, BLINK_AT + 0.45, BLINK_AT + 0.85)
    after = _window(s, BLINK_AT + 1.2, BLINK_AT + 2.0)
    assert (during["inhibit/theta"] > 0.5).any()
    assert (during["output/audio_gain"] == 0).mean() >= 0.95
    assert (during["muted"] > 0.5).mean() >= 0.95
    assert (after["output/audio_gain"] > 0).all(), "the tone did not come back"
    assert (_after_onset(s, 2.0)["reward.event.holds"] > 0.5).all()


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
    # (The eye guard may flag here too: on this near-silent synthetic eye band
    # its relative limit is ~1.3 uV, which 12 uV of theta leaks past. It is a
    # flag and does not touch the tone.)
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
    undeb = _undebounced(PATH.read_text(), style)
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
                "inhibit/low", "muted"} <= shared
        for key in sorted(shared):
            np.testing.assert_array_equal(a[key], b[key], err_msg=f"{key} theta={theta_uv}")


@pytest.mark.parametrize("backend", _backends())
def test_reward_rate_sets_the_seeded_threshold(backend):
    ir = resolve(refrain.parse_file(str(PATH)), BRAINBIT, bindings={"threshold_style": "baseline"})
    assert_reward_setting_sets_the_seeded_threshold(
        ir, "smr_envelope", "smr_t", "smr_reward_pct", backend)


@pytest.mark.parametrize("style,knob", [("adaptive", "smr_reward_pct"),
                                        ("baseline", "smr_threshold_uv")])
def test_autopilot_moves_the_setting_that_is_live_in_each_style(style, knob):
    # 1.4.0. The rate only seeds the line in the baseline style, so there
    # autopilot moves the line. Suggest-only. Every guard's ceiling is 15%
    # since 1.5.0: the 8-10 Hz guard's 25% was for a rolling percentile that
    # kept it on about 15% of the time by construction.
    ir = resolve(refrain.parse_file(str(PATH)), BRAINBIT, bindings={"threshold_style": style})
    got = {n: c.autopilot for n, c in ir.controls.items() if c.autopilot is not None}
    assert list(got) == [knob]
    assert (got[knob].fixes, got[knob].higher_is, got[knob].apply) == ("smr", "harder", "suggest")
    ap = ir.autopilot
    assert ap.reward_target == (0.50, 0.75) and ap.phases is None
    guards = {g.inhibit: g.max_frac for g in ap.guards}
    assert guards == {"emg": 0.15, "hbeta": 0.15, "theta": 0.15, "drowsy": 0.15,
                      "low": 0.15, "eye": 0.15}


# --------------------------------------------------------------------------
# the 8-10 Hz guard (1.5.0)
# --------------------------------------------------------------------------
def _low_ir(**bindings) -> dict:
    return ir_to_json_obj(resolve(refrain.parse_file(str(PATH)), BRAINBIT,
                                  bindings=bindings or None))


def test_the_low_guard_band_ends_2_hz_below_smr():
    # 8-12 Hz ended exactly where SMR (12-16 Hz) starts, so part of a strong
    # SMR burst leaked into it and the guard tripped on the best bursts.
    ir = _low_ir()
    edge = {n: _num(ir["controls"][n]["default"]) for n in
            ("low_lo_hz", "low_hi_hz", "smr_lo_hz")}
    assert edge == {"low_lo_hz": 8.0, "low_hi_hz": 10.0, "smr_lo_hz": 12.0}
    names, call = _chain(ir["derives"]["low_envelope"]["expression"])
    assert names == ["band_envelope"]
    band = {a["name"]: a["value"] for a in call["args"] if a["name"]}["band"]
    assert [e["target"] for e in band["elements"]] == ["control/low_lo_hz", "control/low_hi_hz"]


def test_the_low_guard_flags_and_never_mutes():
    # It pauses credit and the chime (`kind = "artifact"`), never the tone.
    for style in ("baseline", "adaptive"):
        inh = _low_ir(guard_style=style)["inhibits"]["low"]
        assert (inh["action_kind"], inh["kind"], inh["action_release_ms"]) == (
            "flag", "artifact", None), style


def test_the_low_guard_is_debounced_on_its_own_level_and_limit():
    m = _low_ir()["inhibits"]["low"]["metric"]
    assert m["callee"] == "hold_for"
    args = {a["name"]: a["value"] for a in m["args"]}
    cond = args["condition"]
    assert cond["callee"] == "above"
    assert [a["value"]["target"] for a in cond["args"]] == [
        "derive/low_guard_level", "threshold/low_guard_t"]
    assert args["duration"]["target"] == "control/guard_debounce"


def test_low_guard_limit_is_the_held_warmup_median_x_margin_in_baseline_style():
    held = _low_ir(guard_style="baseline")
    t = held["thresholds"]["low_guard_t"]["threshold_call"]
    assert t["callee"] == "absolute"
    assert [a["value"].get("target") for a in t["args"]] == ["control/low_guard_uv"]
    seed = held["controls"]["low_guard_uv"]["seed"]
    assert seed is not None
    # The margin divides the envelope (the engine takes no expression as a
    # limit), so "envelope over margin x median" is "level over median".
    level = held["derives"]["low_guard_level"]["expression"]
    assert "control/low_guard_margin" in str(level) and "derive/low_envelope" in str(level)
    # In adaptive style: the old rolling percentile on `low_inhibit_rate`,
    # and the envelope is divided by exactly 1.
    rolling = _low_ir(guard_style="adaptive")
    t = rolling["thresholds"]["low_guard_t"]["threshold_call"]
    assert t["callee"] == "percentile"
    args = {a["name"]: a["value"] for a in t["args"]}
    assert args["target_pct"]["target"] == "control/low_inhibit_rate"
    assert (args["window"]["value"], args["window"]["unit"]) == (2.0, "min")
    assert "control/low_guard_margin" not in str(rolling["derives"]["low_guard_level"])
    assert _num(rolling["controls"]["low_inhibit_rate"]["default"]) == 85.0


def test_the_low_guard_controls():
    ir = resolve(refrain.parse_file(str(PATH)), BRAINBIT)
    j = ir_to_json_obj(ir)
    margin, base = ir.controls["low_guard_margin"], ir.controls["low_guard_uv"]
    assert margin.live_tunable and base.live_tunable
    assert _num(j["controls"]["low_guard_margin"]["default"]) == 2.0
    assert (j["controls"]["low_guard_margin"]["range_low"]["value"],
            j["controls"]["low_guard_margin"]["range_high"]["value"]) == (1.0, 20.0)
    assert _num(j["controls"]["low_guard_uv"]["default"]) == 6.0
    assert (j["controls"]["low_guard_uv"]["range_low"]["value"],
            j["controls"]["low_guard_uv"]["range_high"]["value"]) == (0.5, 60.0)
    assert base.seed.from_entity == "derive/low_envelope"
    assert base.seed.target_pct.value == 50
    listed = {e["value"] for e in j["meta"]["advanced_controls"]["elements"]}
    assert {"low_guard_margin", "low_guard_uv"} <= listed
