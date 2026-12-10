"""Contract for delta_theta_alpha_soundscape: three bands, three water sounds, two gongs.

The signals below are authored to check the output arithmetic, the seeding and
the guards; none of them stands for a mental state, and nothing here shows
that the protocol does anything for a person.
"""

from pathlib import Path

import importlib.util
import re

import numpy as np
import pytest

from refrain import parse
from refrain.amp_profile import load_amp_profile
from refrain.eval_ import Evaluator
from refrain.ir_json import ir_to_json_obj
from refrain.resolver import resolve

from switches import assert_switch


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "protocols/eeg/delta_theta_alpha_soundscape.refrain"
AMP = load_amp_profile(
    str(Path(__import__("refrain").__file__).parent / "amp_profiles/q21.json")
)
FS = 250
# The host hands the engine every amp channel; a lone "Pz" column reads as zero.
CHANNELS = tuple(sorted(AMP.channel_names()))
PZ = [c.upper() for c in CHANNELS].index("PZ")
FLOOR = 0.15
BASELINE_S = 4
# The lines most tests set by hand once the baseline has seeded them.
LINES = {"alpha_threshold_uv": 8.0, "theta_threshold_uv": 4.0,
         "delta_threshold_uv": 2.0, "delta_ceiling_uv": 5.0}
A_T, T_T, D_T, D_C = LINES.values()
# Tone amplitudes (uV) that land where their names say against LINES. The
# Hilbert stage reads a 5 Hz tone about 3% low and a 2.5 Hz tone about 18% low.
QUIET = dict(alpha_uv=3.0, theta_uv=1.0, delta_uv=0.0)     # every band under its line
ALPHA_UP, THETA_UP = 14.0, 6.0
DELTA_IN, DELTA_OVER = 3.2, 8.0                            # read as about 2.6 and 6.6 uV
OUTPUTS = ("output/feedback_brook", "output/feedback_ocean", "output/feedback_deep")
PAIR, STACK = "feedback_pair_gong", "feedback_stack_gong"
# A recorder session runs the Rust engine whenever its wheel is installed, so
# every behaviour below is checked on both.
BACKENDS = ["python"] + (["rust"] if importlib.util.find_spec("refrain_core") else [])
NO_GUARDS = dict(delta_guard=False, artifact_guard=False, drift_guard=False)


def _ir(**settings):
    return resolve(parse(PROTOCOL.read_text()), amp=AMP, settings=settings or None)


def _short(baseline_s=BASELINE_S, window_s=2, **settings):
    """The protocol with a short baseline and short seed windows, switches as given."""
    source = PROTOCOL.read_text()
    for old, new in (
        ("duration = 2 min;     output_muted = true", f"duration = {baseline_s} s;     output_muted = true"),
        ("window = 110 s", f"window = {window_s} s"),
    ):
        assert old in source, old
        source = source.replace(old, new)
    return resolve(parse(source), amp=AMP, settings=settings or None)


def _tone(seconds, alpha_uv=0.0, theta_uv=0.0, delta_uv=0.0, start=0.0, hz=(10.0, 5.0, 2.5)):
    t = start + np.arange(int(seconds * FS)) / FS
    return sum(a * np.sin(2 * np.pi * f * t) for a, f in zip((alpha_uv, theta_uv, delta_uv), hz))


def _live(ir, backend="python"):
    ev = Evaluator.live(ir, sample_rate_hz=FS, channel_names=CHANNELS,
                        record_streams=True, backend=backend)
    ev.start()
    return ev


def _step(ev, x):
    """Step one second at a time; return the per-sample streams and the gongs as (name, time)."""
    streams: dict[str, list] = {}
    events = []
    for k in range(0, len(x), FS):
        chunk = np.zeros((len(x[k:k + FS]), len(CHANNELS)))
        chunk[:, PZ] = x[k:k + FS]
        events += [(e.channel, e.timestamp_s) for e in ev.step_chunk(chunk)
                   if e.channel.endswith("_gong")]
        for key, value in ev.last_streams().items():
            streams.setdefault(key, []).append(np.asarray(value, dtype=float))
    return {k: np.concatenate(v) for k, v in streams.items()}, events


def _names(events):
    return [name for name, _ in events]


def _ready(backend, lines=LINES, **settings):
    """A live session past its baseline, quiet, with the four lines set by hand.

    The seed is written on the first sample after the baseline, so the lines
    are set a second later or the seed would overwrite them.
    """
    ev = _live(_short(**settings), backend)
    _step(ev, _tone(BASELINE_S + 1, **QUIET))
    for name, value in lines.items():
        ev.set_control(name, value)
    return ev, BASELINE_S + 1


def _level(envelope, threshold):
    """The level curve: 15% at half the threshold or below, full at one and a half times it."""
    return FLOOR + 0.85 * np.clip(envelope / threshold - 0.5, 0.0, 1.0)


def test_it_is_the_design_at_its_defaults():
    ir = _ir()
    assert ir.name == "delta_theta_alpha_soundscape"
    obj = ir_to_json_obj(ir)
    montage = (obj.get("inputs") or obj["input"])["raw"]["montage"]
    assert {a["name"]: a["value"]["value"] for a in montage["args"]}["active"] == "Pz"
    assert set(ir.inhibits) == {"delta_high", "artifact", "drift"}
    assert ir.autopilot is not None
    phases = obj["session"]["phases"]
    assert [(p["name"], p["duration_ms"], bool(p.get("output_muted"))) for p in phases] == [
        ("baseline", 120_000.0, True),
        ("training", 900_000.0, False),
    ]
    assert ir.controls["gong_hold"].default.value == 1.0
    # As in the alpha/theta file: no ratio target, so no review contract.
    assert not [k for k in ir.meta.fields if k.startswith("review_")]
    for name in ("gongs", "delta_guard", "artifact_guard"):
        assert_switch(ir, name, default=True)
    # Eyes closed at Pz against the mastoids: the slow-drift hold is offered, off.
    assert_switch(ir, "drift_guard", default=False)
    # It says what it is: an untested idea, attributed to no training study.
    meta = {k: v.value for k, v in ir.meta.fields.items() if hasattr(v, "value")}
    assert meta["evidence"] == "exploratory" and meta["status"] == "draft"
    assert meta["description"].startswith("Untested")
    assert "untested" in meta["summary"] and "untested" in meta["citation"]


def test_the_three_bands_are_a_peak_its_half_and_its_quarter_and_equally_wide():
    ir = _ir()
    c = ir.controls
    centres = ("alpha_peak_hz", "theta_center_hz", "delta_center_hz")
    assert [c[n].default.value for n in centres] == [10.0, 5.0, 2.5]
    # The language cannot halve a control for a band centre, so the ranges are
    # what keeps the three in step: the alpha range, halved and quartered.
    lo, hi = c["alpha_peak_hz"].range_low.value, c["alpha_peak_hz"].range_high.value
    assert (lo, hi) == (8.0, 12.0)
    for name, div in zip(centres, (1, 2, 4)):
        assert (c[name].range_low.value, c[name].range_high.value) == (lo / div, hi / div)
        assert not c[name].live_tunable        # the thresholds are seeded for the bands in use
    derives = ir_to_json_obj(ir)["derives"]
    for band, control in zip(("alpha", "theta", "delta"), centres):
        call = derives[f"{band}_envelope"]["expression"]
        while call["callee"] != "bandpass":
            call = call["args"][0]["value"]
        args = {a["name"]: a["value"] for a in call["args"] if a["name"]}
        assert args["center"]["target"] == f"control/{control}"
        # The same ratio for all three: each band is as wide as the others, in proportion.
        assert args["bandwidth"]["callee"] == "ratio"
        assert args["bandwidth"]["args"][0]["value"]["value"] == 1.25


def test_the_water_is_three_layers_and_the_gongs_are_two_events():
    ir = _ir()
    assert ir.feedback.external_background is False
    assert [(e.kind, e.role, e.output, e.asset_role) for e in ir.feedback.entries] == [
        ("layer", "alpha_water", "feedback_brook", "brook"),
        ("layer", "theta_water", "feedback_ocean", "ocean"),
        ("layer", "delta_water", "feedback_deep", "deep"),
        ("event", "pair_gong", "feedback_pair_gong", "gong_high"),
        ("event", "stack_gong", "feedback_stack_gong", "gong_low"),
    ]
    # The Recorder plays, of the layers above zero, the one with the highest
    # priority: the ladder's order.
    priorities = [e.priority for e in ir.feedback.entries]
    assert priorities == sorted(priorities) and len(set(priorities)) == 5
    gongs = [e for e in ir.feedback.entries if e.kind == "event"]
    assert [(e.rearm_ms, e.min_interval_ms) for e in gongs] == [(2000, 8000)] * 2
    assert ir.meta.fields["feedback_style"].value == "layered_texture"


@pytest.mark.parametrize("backend", BACKENDS)
def test_the_lines_are_seeded_from_the_baseline_and_then_held(backend):
    seeds = ir_to_json_obj(_ir())["controls"]
    for name in ("alpha_threshold_uv", "theta_threshold_uv", "delta_threshold_uv"):
        seed = seeds[name]["seed"]
        assert seed["target_pct"]["value"] == 55.0
        assert seed["window_samples"] == 110 * 256  # baked at the amp's 256 Hz
        assert "scale" not in seed
    ceiling = seeds["delta_ceiling_uv"]["seed"]
    assert (ceiling["target_pct"]["value"], ceiling["scale"]) == (50.0, 2.5)
    assert ceiling["window_samples"] == 110 * 256
    assert "autopilot" not in seeds["delta_ceiling_uv"]

    # A 14 s baseline, because the delta filter needs several seconds to settle.
    ev = _live(_short(baseline_s=14, window_s=4, **NO_GUARDS), backend)
    _step(ev, _tone(15, alpha_uv=10, theta_uv=6, delta_uv=4))
    report = ev.seed_report()
    assert all(r["status"] == "seeded" for r in report.values()), report
    assert report["alpha_threshold_uv"]["value"] == pytest.approx(10, rel=0.05)
    assert report["theta_threshold_uv"]["value"] == pytest.approx(6 * 0.97, rel=0.05)
    assert report["delta_threshold_uv"]["value"] == pytest.approx(4 * 0.82, rel=0.05)
    assert report["delta_ceiling_uv"]["value"] == pytest.approx(2.5 * 4 * 0.82, rel=0.05)
    seeded = {k: ev.last_taps()[k] for k in
              ("threshold/alpha_t", "threshold/theta_t", "threshold/delta_t", "threshold/delta_ceiling_t")}
    # Three times the signal does not move a held line.
    _step(ev, _tone(8, alpha_uv=30, theta_uv=18, delta_uv=12, start=15))
    assert {k: ev.last_taps()[k] for k in seeded} == seeded


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("band,half,ninety", [
    ("alpha", 0.7, 1.0),
    ("theta", 1.2, 1.6),
    ("delta", 2.2, 3.0),
])
def test_each_band_responds_as_slowly_as_the_header_says(band, half, ninety, backend):
    """Seconds for a tone switched on at the band centre to reach 50% and 90% of its level."""
    ev = _live(_short(**NO_GUARDS), backend)
    _step(ev, np.zeros(10 * FS))
    out, _ = _step(ev, _tone(20, **{f"{band}_uv": 10.0}))
    env = out[f"{band}_envelope"]
    level = env[-5 * FS:].mean()
    assert np.argmax(env >= 0.5 * level) / FS == pytest.approx(half, abs=0.1)
    assert np.argmax(env >= 0.9 * level) / FS == pytest.approx(ninety, abs=0.15)


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("alpha_uv,theta_uv,delta_uv,current", [
    (3.0, 1.0, 0.0, "brook"),                  # nothing up: the brook, at its floor
    (8.0, 1.0, 0.0, "brook"),                  # alpha at its threshold: the brook half way
    (ALPHA_UP, 1.0, 0.0, "brook"),             # alpha well over: the brook full
    (ALPHA_UP, 1.0, DELTA_IN, "brook"),        # delta in its window without theta: still the brook
    (ALPHA_UP, THETA_UP, 0.0, "ocean"),        # theta over, no delta: the ocean
    (3.0, 8.0, 0.0, "ocean"),                  # the ocean does not need alpha
    (ALPHA_UP, THETA_UP, DELTA_OVER, "ocean"),  # delta over its ceiling is out of the window
    (ALPHA_UP, THETA_UP, DELTA_IN, "deep"),    # theta over and delta in its window: the deep sound
    (3.0, THETA_UP, DELTA_IN, "deep"),         # the deep sound does not need alpha either
])
def test_the_deepest_stage_reached_is_the_current_sound(alpha_uv, theta_uv, delta_uv, current, backend):
    ev, t0 = _ready(backend, **NO_GUARDS)
    out, _ = _step(ev, _tone(10, alpha_uv, theta_uv, delta_uv, start=t0))
    last = slice(-FS, None)
    alpha, theta, delta = (out[f"{b}_envelope"][last] for b in ("alpha", "theta", "delta"))
    follows = {"brook": _level(alpha, A_T), "ocean": _level(theta, T_T), "deep": _level(delta, D_T)}
    for name in ("brook", "ocean", "deep"):
        level = out[f"output/feedback_{name}"][last]
        if name == current:
            # The current sound follows its own band on the shared level curve.
            np.testing.assert_allclose(level, follows[name], atol=1e-6)
            assert level.min() >= FLOOR - 1e-9
        else:
            assert (level == 0).all(), name
    if (alpha_uv, current) == (3.0, "brook"):
        assert out["output/feedback_brook"][last].max() == pytest.approx(FLOOR)
    if (alpha_uv, current) == (ALPHA_UP, "brook"):
        assert out["output/feedback_brook"][last].min() == pytest.approx(1.0)


@pytest.mark.parametrize("backend", BACKENDS)
def test_energy_off_the_harmonic_does_not_count(backend):
    """12 uV at 6.5 Hz is not theta here, and at 3.5 Hz is not delta; at 5 and 2.5 Hz it is."""
    ev, t0 = _ready(backend, **NO_GUARDS)
    off, _ = _step(ev, _tone(10, 3.0, 12.0, 12.0, start=t0, hz=(10.0, 6.5, 3.5)))
    assert off["theta_envelope"][-FS:].max() < 0.25 * T_T
    assert off["delta_envelope"][-FS:].max() < 0.25 * D_T
    assert (off["output/feedback_ocean"][FS:] == 0).all() and (off["output/feedback_deep"][FS:] == 0).all()
    assert (off["output/feedback_brook"][FS:] > 0).all()
    on, _ = _step(ev, _tone(10, 3.0, 12.0, 0.0, start=t0 + 10))
    assert on["theta_envelope"][-FS:].min() > 2 * T_T
    assert (on["output/feedback_ocean"][-FS:] > 0).all()


@pytest.mark.parametrize("backend", BACKENDS)
def test_exactly_one_of_the_three_sounds_is_up_at_any_moment(backend):
    """The Recorder's mixer has one active layer."""
    ev, t0 = _ready(backend, **NO_GUARDS)
    t = t0 + np.arange(80 * FS) / FS
    theta = 4.6 + 3.0 * np.sin(2 * np.pi * t / 20)        # swings across its threshold
    delta = 3.5 + 3.5 * np.sin(2 * np.pi * t / 13)        # under, inside and over its window
    x = (10 * np.sin(2 * np.pi * 10 * t) + theta * np.sin(2 * np.pi * 5 * t)
         + delta * np.sin(2 * np.pi * 2.5 * t))
    out, events = _step(ev, x)
    brook, ocean, deep = (out[k][FS:] for k in OUTPUTS)
    up = (brook > 0).astype(int) + (ocean > 0) + (deep > 0)
    assert (up == 1).all()
    assert (brook > 0).any() and (ocean > 0).any() and (deep > 0).any()
    # Which one follows the ladder's rule, sample for sample.
    theta_over = out["theta_envelope"][FS:] >= T_T
    in_window = (out["delta_envelope"][FS:] >= D_T) & (out["delta_envelope"][FS:] < D_C)
    assert (out["delta_envelope"][FS:] >= D_C).any()      # the ceiling was reached
    np.testing.assert_array_equal(brook > 0, ~theta_over)
    np.testing.assert_array_equal(ocean > 0, theta_over & ~in_window)
    np.testing.assert_array_equal(deep > 0, theta_over & in_window)
    assert brook[brook > 0].min() >= FLOOR - 1e-9
    # The ocean and the deep sound are current only at or over a threshold.
    assert ocean[ocean > 0].min() >= FLOOR + 0.85 * 0.5 - 1e-6
    assert deep[deep > 0].min() >= FLOOR + 0.85 * 0.5 - 1e-6
    # Both gongs sounded, and never closer together than `gong_hold`.
    assert {PAIR, STACK} <= set(_names(events))
    times = [when for _, when in events]
    assert np.diff(times).min() >= 1.0 - 1e-9


@pytest.mark.parametrize("backend", BACKENDS)
def test_delta_over_its_ceiling_leaves_the_window_at_once_and_mutes_after_five_seconds(backend):
    ev, t0 = _ready(backend, artifact_guard=False, drift_guard=False)
    steady, _ = _step(ev, _tone(10, 3.0, THETA_UP, DELTA_IN, start=t0))
    assert (steady["output/feedback_deep"][-FS:] > 0).all()

    high, events = _step(ev, _tone(18, 3.0, THETA_UP, DELTA_OVER, start=t0 + 10))
    over = high["delta_envelope"] >= D_C
    first = int(np.argmax(over))
    assert over[first:].all()
    # Out of the window the moment it crosses: the ocean, not the deep sound.
    assert (high["output/feedback_deep"][first:] == 0).all()
    assert (high["output/feedback_ocean"][first:first + 4 * FS] > 0).all()
    # Muted once it has stayed over for 5 s, and for as long as it stays.
    muted_from = first + int(5.5 * FS)
    assert muted_from < len(over) - 4 * FS
    for key in OUTPUTS:
        assert (high[key][muted_from:] == 0).all(), key
    assert ev.last_taps()["inhibit/delta_high"]
    assert events == []
    # It comes back on its own once delta is back in its window.
    later, _ = _step(ev, _tone(12, 3.0, THETA_UP, DELTA_IN, start=t0 + 28))
    assert (later["output/feedback_deep"][-FS:] > 0).all()
    assert not ev.last_taps()["inhibit/delta_high"]


@pytest.mark.parametrize("backend", BACKENDS)
def test_switching_the_delta_guard_off_keeps_the_window_and_drops_the_mute(backend):
    ev, t0 = _ready(backend, **NO_GUARDS)
    high, _ = _step(ev, _tone(18, 3.0, THETA_UP, DELTA_OVER, start=t0))
    assert (high["delta_envelope"][-10 * FS:] >= D_C).all()
    assert (high["output/feedback_ocean"][-10 * FS:] > 0).all()      # never silent
    assert (high["output/feedback_deep"][-10 * FS:] == 0).all()      # and still out of the window


@pytest.mark.parametrize("backend", BACKENDS)
def test_the_operator_can_move_the_ceiling_and_the_window_moves_with_it(backend):
    ev, t0 = _ready(backend, artifact_guard=False, drift_guard=False)
    high, _ = _step(ev, _tone(10, 3.0, THETA_UP, DELTA_OVER, start=t0))
    assert (high["output/feedback_deep"][-FS:] == 0).all()          # over the 5 uV ceiling
    ev.set_control("delta_ceiling_uv", 10.0)
    raised, _ = _step(ev, _tone(10, 3.0, THETA_UP, DELTA_OVER, start=t0 + 10))
    assert ev.last_taps()["threshold/delta_ceiling_t"] == 10.0
    assert ev.last_taps()["threshold/delta_high_t"] == 10.0         # the mute follows the same line
    assert (raised["output/feedback_deep"][-FS:] > 0).all()         # the same delta is now inside
    assert not ev.last_taps()["inhibit/delta_high"]


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("alpha_uv,theta_uv,delta_uv,gongs", [
    (ALPHA_UP, THETA_UP, 0.0, [PAIR]),            # the top pair: the high gong, once
    (ALPHA_UP, THETA_UP, DELTA_OVER, [PAIR]),     # delta over its ceiling is outside the window
    (ALPHA_UP, 1.0, 0.0, []),                     # alpha alone
    (3.0, THETA_UP, 0.0, []),                     # theta alone
    (3.0, THETA_UP, DELTA_IN, []),                # the deep sound without alpha: no gong
])
def test_the_high_gong_marks_alpha_and_theta_together(alpha_uv, theta_uv, delta_uv, gongs, backend):
    ev, t0 = _ready(backend, **NO_GUARDS)
    _, events = _step(ev, _tone(12, alpha_uv, theta_uv, delta_uv, start=t0))
    if delta_uv == DELTA_OVER:
        # Delta passes through its window on the way up, for under `gong_hold`.
        assert STACK not in _names(events)
    assert _names(events) == gongs


@pytest.mark.parametrize("backend", BACKENDS)
def test_the_low_gong_marks_all_three_together(backend):
    ev, t0 = _ready(backend, **NO_GUARDS)
    # Delta in its window on its own sounds nothing.
    _, events = _step(ev, _tone(10, 3.0, 1.0, DELTA_IN, start=t0))
    assert events == []
    # Alpha and theta join it: the full stack, the low gong, once, and no high gong.
    _, events = _step(ev, _tone(10, ALPHA_UP, THETA_UP, DELTA_IN, start=t0 + 10))
    assert _names(events) == [STACK]


@pytest.mark.parametrize("backend", BACKENDS)
def test_the_low_gong_replaces_the_high_one_as_delta_comes_in(backend):
    ev, t0 = _ready(backend, **NO_GUARDS)
    x = np.concatenate([_tone(4, ALPHA_UP, THETA_UP, 0.0, start=t0),
                        _tone(10, ALPHA_UP, THETA_UP, DELTA_IN, start=t0 + 4)])
    _, events = _step(ev, x)
    assert _names(events) == [PAIR, STACK]
    assert events[1][1] - events[0][1] >= 1.0          # never closer than `gong_hold`


@pytest.mark.parametrize("backend", BACKENDS)
def test_a_longer_gong_hold_asks_for_a_longer_stretch(backend):
    ev, t0 = _ready(backend, **NO_GUARDS)
    ev.set_control("gong_hold", 3000.0)                # the engine takes milliseconds
    x = np.concatenate([_tone(3, ALPHA_UP, THETA_UP, 0.0, start=t0), _tone(6, **QUIET, start=t0 + 3)])
    _, events = _step(ev, x)                           # over together for about 2 s: not enough
    assert events == []
    _, events = _step(ev, _tone(8, ALPHA_UP, THETA_UP, 0.0, start=t0 + 9))
    assert _names(events) == [PAIR]


@pytest.mark.parametrize("backend", BACKENDS)
def test_switching_the_gongs_off_leaves_the_water_alone(backend):
    out = {}
    for gongs in (True, False):
        ev, t0 = _ready(backend, gongs=gongs, **NO_GUARDS)
        x = np.concatenate([_tone(4, ALPHA_UP, THETA_UP, 0.0, start=t0),
                            _tone(10, ALPHA_UP, THETA_UP, DELTA_IN, start=t0 + 4)])
        out[gongs] = _step(ev, x)
    assert _names(out[True][1]) == [PAIR, STACK]
    assert out[False][1] == []
    for channel in OUTPUTS:
        np.testing.assert_array_equal(out[True][0][channel], out[False][0][channel])


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("moved", ["alpha_peak_hz", "theta_center_hz", "delta_center_hz", "all"])
def test_each_centre_control_moves_its_own_band(moved, backend):
    """Tones at 10 / 5 / 2.5 Hz and at 12 / 6 / 3 Hz, against the default and the moved centres."""
    names = {"alpha_peak_hz": "alpha", "theta_center_hz": "theta", "delta_center_hz": "delta"}
    high = {"alpha_peak_hz": 12.0, "theta_center_hz": 6.0, "delta_center_hz": 3.0}
    settings = high if moved == "all" else {moved: high[moved]}
    ev = _live(_short(**settings, **NO_GUARDS), backend)
    at_default, _ = _step(ev, _tone(12, 10.0, 10.0, 10.0))
    at_high, _ = _step(ev, _tone(12, 10.0, 10.0, 10.0, start=12, hz=(12.0, 6.0, 3.0)))
    for control, band in names.items():
        default_hz = at_default[f"{band}_envelope"][-FS:].mean()
        high_hz = at_high[f"{band}_envelope"][-FS:].mean()
        if control in settings:
            assert high_hz > 7.5 and default_hz < 2.5, (band, default_hz, high_hz)
        else:
            assert default_hz > 7.5 and high_hz < 2.5, (band, default_hz, high_hz)


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("alpha_uv,theta_uv,delta_uv,checks", [
    (ALPHA_UP, THETA_UP, DELTA_IN, (True, True, True, True)),
    (3.0, THETA_UP, DELTA_IN, (False, True, True, True)),
    (ALPHA_UP, 1.0, DELTA_IN, (True, False, True, True)),
    (ALPHA_UP, THETA_UP, 0.0, (True, True, False, True)),        # delta under its threshold
    (ALPHA_UP, THETA_UP, DELTA_OVER, (True, True, True, False)),  # delta over its ceiling
])
def test_the_reward_is_all_three_together_as_four_named_checks(alpha_uv, theta_uv, delta_uv, checks, backend):
    ir = _short(**NO_GUARDS)
    assert tuple(ir.reward.check_names) == ("alpha", "theta", "delta", "delta_ceiling")
    ev, t0 = _ready(backend, **NO_GUARDS)
    _step(ev, _tone(10, alpha_uv, theta_uv, delta_uv, start=t0))
    taps = ev.last_taps()
    assert tuple(bool(taps[f"reward/condition[{i}]"]) for i in range(4)) == checks
    assert bool(taps["reward/event.holds"]) is all(checks)


def _jolt(start):
    """Two seconds whose first half-second carries a 400 uV, 15 Hz burst."""
    x = _tone(2, 3.0, THETA_UP, 0.0, start=start)
    x[:FS // 2] += 400.0 * np.sin(2 * np.pi * 15 * np.arange(FS // 2) / FS)
    return x


@pytest.mark.parametrize("backend", BACKENDS)
def test_a_jolt_holds_the_water_where_it_was(backend):
    ev = _live(_short(delta_guard=False, drift_guard=False), backend)
    _step(ev, _tone(BASELINE_S + 1, 10.0, 4.0, 0.0))
    assert ev.seed_report()["artifact_limit_uv"]["status"] == "seeded"
    steady, _ = _step(ev, _tone(6, 3.0, THETA_UP, 0.0, start=BASELINE_S + 1))
    before = steady["output/feedback_ocean"][-1]
    assert before > FLOOR

    held, events = _step(ev, _jolt(BASELINE_S + 7))
    during = held["output/feedback_ocean"][FS // 5:FS // 2]
    assert np.ptp(during) == 0
    assert during[0] == pytest.approx(before, abs=0.05)
    assert events == []


def _slow_event(seconds, at_s, kind):
    """A slow transient of the kind an eye makes: a 60 uV half-second bump, or a
    shift of gaze out and back 1.5 s later with 80 ms edges."""
    x = np.zeros(int(seconds * FS))
    k = int(at_s * FS)
    if kind == "bump":
        m = FS // 2
        x[k:k + m] = 60.0 * 0.5 * (1 - np.cos(2 * np.pi * np.arange(m) / m))
        return x
    uv = float(kind)
    edge, hold = int(0.08 * FS), int(1.5 * FS)
    x[k:k + edge] = uv * np.linspace(0, 1, edge)
    x[k + edge:k + edge + hold] = uv
    x[k + edge + hold:k + 2 * edge + hold] = uv * np.linspace(1, 0, edge)
    return x


def _with_slow_event(backend, kind, drift_guard):
    """Alpha and theta up and steady, no delta rhythm at all, then one slow event."""
    ev, t0 = _ready(backend, lines={**LINES, "drift_limit_uv": 16.0},
                    delta_guard=False, artifact_guard=False, drift_guard=drift_guard)
    steady, _ = _step(ev, _tone(8, ALPHA_UP, THETA_UP, 0.0, start=t0))
    assert (steady["output/feedback_ocean"][-FS:] > 0).all()
    out, events = _step(ev, _tone(12, ALPHA_UP, THETA_UP, 0.0, start=t0 + 8) + _slow_event(12, 1.0, kind))
    return out, _names(events)


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("kind", ["bump", "100"])
def test_a_slow_eye_movement_counts_as_delta_unless_the_drift_guard_holds_it(kind, backend):
    """Authored events. This is the weakness the guard is there for, not proof it finds real ones."""
    out, gongs = _with_slow_event(backend, kind, drift_guard=False)
    # No delta rhythm was ever present, and yet the deep sound came on.
    assert (out["output/feedback_deep"] > 0).any()
    if kind == "bump":
        assert gongs[0] == STACK                      # and the full-stack gong sounded

    out, gongs = _with_slow_event(backend, kind, drift_guard=True)
    assert out["drift_level"].max() > 16.0
    assert (out["output/feedback_deep"] == 0).all()
    assert gongs == []
    # The ocean stood still from before the delta envelope reacted until after it settled.
    over = np.flatnonzero(out["delta_envelope"] >= D_T)
    held = out["output/feedback_ocean"][over[0] - FS // 4:over[-1] + FS // 4]
    assert np.ptp(held) == 0 and held[0] > 0


@pytest.mark.parametrize("backend", BACKENDS)
def test_a_smaller_shift_of_gaze_gets_past_the_drift_guard(backend):
    """A known gap, pinned so the guide cannot overstate the guard: 50 uV is under its limit."""
    out, _ = _with_slow_event(backend, "50", drift_guard=True)
    assert out["drift_level"].max() < 16.0
    assert (out["output/feedback_deep"] > 0).any()


def test_autopilot_is_offered_for_the_three_thresholds_and_never_for_the_ceiling():
    ir = _ir()
    policy = _live(ir).autopilot_policy()
    # Chosen to contain where baseline-seeded lines start (5-11% at rest).
    assert policy["reward_target"] == [0.05, 0.25]
    # In range, a band over its own line more than 45% + 20 points is raised.
    assert policy["balance_margin"] == 0.2
    assert (policy["watch_s"], policy["between_moves_s"]) == (120.0, 120.0)
    assert set(policy["controls"]) == {"alpha_threshold_uv", "theta_threshold_uv", "delta_threshold_uv"}
    for control, check in (("alpha_threshold_uv", "alpha"), ("theta_threshold_uv", "theta"),
                           ("delta_threshold_uv", "delta")):
        knob = policy["controls"][control]
        assert (knob["fixes"], knob["strategy"], knob["step"], knob["higher_is"], knob["apply"]) == (
            check, "proportional_step", 0.1, "harder", "auto")
    # The check that passes most often is the ceiling, which has no knob.
    assert policy["tighten_first"] == ["alpha", "theta", "delta"]
    assert set(policy["limiters"]) == {"delta_ceiling"}
    assert set(policy["guards"]) == {"delta_high", "artifact", "drift"}
    provenance = policy["provenance"]
    assert provenance["evidence"] == "exploratory"
    # Our own starting points: attributed to no paper.
    text = " ".join(provenance["citation"]) + provenance["rationale"]
    assert "Untested" in text
    assert not re.search(r"Klimesch|Egner|Gruzelier|Ros\b|et al|\b(19|20)\d\d\b(?<!2026)", text)


# Baseline tones for the autopilot runs, and what each seeded line comes to.
_BASE = dict(alpha_uv=10.0, theta_uv=6.0, delta_uv=4.0)
_ALL_UP = dict(alpha_uv=13.0, theta_uv=7.8, delta_uv=5.2)      # every band 1.3 times its baseline


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("training,control,direction,factor", [
    # Theta never over its threshold: the stack never holds, and theta is the limiter.
    ({**_ALL_UP, "theta_uv": 2.0}, "theta_threshold_uv", "easier", 0.9),
    # Delta never over its threshold: the delta threshold is the one lowered.
    ({**_ALL_UP, "delta_uv": 1.0}, "delta_threshold_uv", "easier", 0.9),
    # All three over all the time, delta inside its window: too easy, and alpha is tightened first.
    (_ALL_UP, "alpha_threshold_uv", "harder", 1.1),
])
def test_autopilot_moves_the_limiting_threshold_ten_percent(training, control, direction, factor, backend):
    ev = _live(_short(baseline_s=14, window_s=4, **NO_GUARDS), backend)
    _step(ev, _tone(15, **_BASE))
    seeded = ev.seed_report()[control]["value"]
    # Nothing is proposed before two clean minutes of training.
    _step(ev, _tone(60, **training, start=15))
    assert ev.advice()["state"] == "collecting"
    _step(ev, _tone(90, **training, start=75))
    advice = ev.advice()
    assert advice["state"] == "adjust", advice["message"]
    proposal = advice["control"]
    assert (proposal["name"], proposal["direction"]) == (control, direction)
    assert proposal["proposed"] == pytest.approx(round(seeded * factor, 2), abs=0.011)
    assert proposal["auto_allowed"] is True
    ev.apply_advice(advice["id"], by="autopilot")
    _step(ev, _tone(1, **training, start=165))
    tap = "threshold/" + control.replace("threshold_uv", "t")
    assert ev.last_taps()[tap] == pytest.approx(proposal["proposed"])


@pytest.mark.parametrize("backend", BACKENDS)
def test_autopilot_names_the_ceiling_and_leaves_it_alone(backend):
    """Delta over its ceiling all the time: no threshold would help, and the ceiling is the operator's."""
    ev = _live(_short(baseline_s=14, window_s=4, **NO_GUARDS), backend)
    _step(ev, _tone(15, **_BASE))
    ceiling = ev.last_taps()["threshold/delta_ceiling_t"]
    _step(ev, _tone(150, **{**_ALL_UP, "delta_uv": 14.0}, start=15))
    advice = ev.advice()
    assert (advice["state"], advice["reason"]) == ("hold", "no_knob")
    assert advice["limiter"]["check"] == "delta_ceiling"
    assert advice["control"] is None
    assert "not moved automatically" in advice["message"]
    assert ev.last_taps()["threshold/delta_ceiling_t"] == ceiling


@pytest.mark.parametrize("backend", BACKENDS)
def test_autopilot_holds_with_a_message_while_the_delta_mute_keeps_tripping(backend):
    """The same signal with the mute on: the guard's message comes first, and nothing is proposed."""
    ev = _live(_short(baseline_s=14, window_s=4, artifact_guard=False, drift_guard=False), backend)
    _step(ev, _tone(15, **_BASE))
    _step(ev, _tone(150, **{**_ALL_UP, "delta_uv": 14.0}, start=15))
    advice = ev.advice()
    assert (advice["state"], advice["reason"]) == ("hold", "guard")
    assert advice["message"].startswith("Delta keeps staying over its ceiling")
    assert advice["control"] is None


# --- Autopilot on signals whose pass rates are graded, not all-or-nothing ---
# Each band's amplitude swells and fades on its own slow cycle, so a band is
# over a line for a share of the time that moves smoothly with the line.

def _wobble(seconds, start, gain=(1.0, 1.0, 1.0)):
    t = start + np.arange(int(seconds * FS)) / FS
    x = 0.0
    for uv, hz, period, g in zip((10.0, 6.0, 4.0), (10.0, 5.0, 2.5), (9.0, 13.0, 17.0), gain):
        x = x + g * uv * (1 + 0.6 * np.sin(2 * np.pi * t / period)) * np.sin(2 * np.pi * hz * t)
    return x


def _autopilot_run(backend, gain, minutes, balance=True):
    """A one-minute baseline of the wobble, then training at `gain` with every
    proposal applied as autopilot would. Returns the moves and the last advice."""
    source = PROTOCOL.read_text()
    for old, new in (
        ("duration = 2 min;     output_muted = true", "duration = 60 s;     output_muted = true"),
        ("window = 110 s", "window = 55 s"),
        ("    balance_margin = 20%\n", "    balance_margin = 20%\n" if balance else ""),
    ):
        assert old in source, old
        source = source.replace(old, new)
    # A 30-minute block, so a run can outlast several two-minute waits.
    ev = _live(resolve(parse(source), amp=AMP, settings={**NO_GUARDS, "block_len": 1800}), backend)
    _step(ev, _wobble(61, 0))
    assert all(r["status"] == "seeded" for r in ev.seed_report().values())
    moves, advice = [], None
    for k in range(minutes * 6):
        _step(ev, _wobble(10, 61 + 10 * k, gain))
        advice = ev.advice()
        if advice["state"] == "adjust":
            assert advice["control"]["auto_allowed"] is True
            moves.append((advice["reason"], advice["control"]["name"], advice["control"]["direction"]))
            ev.apply_advice(advice["id"], by="autopilot")
    return moves, advice


@pytest.mark.parametrize("backend", BACKENDS)
def test_autopilot_leaves_baseline_seeded_lines_alone(backend):
    """Training that looks like the baseline: the stack holds inside 5-25%, and nothing moves."""
    moves, advice = _autopilot_run(backend, (1.0, 1.0, 1.0), minutes=6)
    assert moves == []
    assert (advice["state"], advice["reason"]) == ("hold", "on_track")
    assert 0.05 <= advice["evidence"]["reward_rate"] <= 0.25
    # Each band is near the 45% its line was drawn for.
    for band in ("alpha", "theta", "delta"):
        assert advice["evidence"]["checks"][band] == pytest.approx(0.45, abs=0.08)


@pytest.mark.parametrize("backend", BACKENDS)
def test_one_band_over_its_line_most_of_the_time_is_raised_while_the_stack_is_on_target(backend):
    """Theta alone far over its line: the stack stays in range, and theta, not alpha, is tightened."""
    moves, _ = _autopilot_run(backend, (1.0, 2.5, 1.0), minutes=5)
    assert moves[0] == ("rebalance", "theta_threshold_uv", "harder")
    assert {name for _, name, _ in moves} == {"theta_threshold_uv"}


@pytest.mark.parametrize("backend", BACKENDS)
def test_successive_harder_moves_do_not_all_land_on_alpha(backend):
    """Alpha and theta both well over their lines, so the stack starts too easy.

    Over 25% the tightening order raises alpha. Once the stack is back in
    range the balance margin raises theta, which is still over its line about
    70% of the time. Without the margin every move is alpha's and theta is
    left there.
    """
    gain = (1.8, 1.8, 1.3)
    moves, advice = _autopilot_run(backend, gain, minutes=13)
    assert all(direction == "harder" for _, _, direction in moves)
    assert moves[0] == ("too_easy", "alpha_threshold_uv", "harder")
    assert ("rebalance", "theta_threshold_uv", "harder") in moves
    # Alpha's moves all come first, while the stack is over 25%.
    names = [name for _, name, _ in moves]
    assert names == sorted(names, key=lambda n: n != "alpha_threshold_uv")
    assert (advice["state"], advice["reason"]) == ("hold", "on_track")
    assert advice["evidence"]["checks"]["theta"] <= 0.66

    without, advice = _autopilot_run(backend, gain, minutes=13, balance=False)
    assert without and {name for _, name, _ in without} == {"alpha_threshold_uv"}
    assert advice["evidence"]["checks"]["theta"] > 0.66
