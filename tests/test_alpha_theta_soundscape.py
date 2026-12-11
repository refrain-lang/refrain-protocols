"""Contract for alpha_theta_soundscape: brook and ocean levels, per-band gongs.

The signals below are authored to check the output arithmetic and the seeding;
none of them stands for a mental state.
"""

from pathlib import Path

import importlib.util

import numpy as np
import pytest

from refrain import parse
from refrain.amp_profile import load_amp_profile
from refrain.eval_ import Evaluator
from refrain.ir_json import ir_to_json_obj
from refrain.resolver import resolve

from switches import assert_switch


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "protocols/eeg/alpha_theta_soundscape.refrain"
AMP = load_amp_profile(
    str(Path(__import__("refrain").__file__).parent / "amp_profiles/q21.json")
)
FS = 250
# The host hands the engine every amp channel; a lone "Pz" column reads as zero.
CHANNELS = tuple(sorted(AMP.channel_names()))
PZ = [c.upper() for c in CHANNELS].index("PZ")
FLOOR = 0.15
# A recorder session runs the Rust engine whenever its wheel is installed, so
# every behaviour below is checked on both.
BACKENDS = ["python"] + (["rust"] if importlib.util.find_spec("refrain_core") else [])


def _ir(**settings):
    return resolve(parse(PROTOCOL.read_text()), amp=AMP, settings=settings or None)


def _short(**settings):
    """The protocol with a 4 s baseline and 2 s seed windows, guards as given."""
    source = PROTOCOL.read_text()
    for old, new in (
        ("duration = 2 min;     output_muted = true", "duration = 4 s;     output_muted = true"),
        ("window = 110 s", "window = 2 s"),
    ):
        assert old in source, old
        source = source.replace(old, new)
    return resolve(parse(source), amp=AMP, settings=settings or None)


def _tone(seconds, theta_uv, alpha_uv, start=0.0):
    t = start + np.arange(int(seconds * FS)) / FS
    return theta_uv * np.sin(2 * np.pi * 6.5 * t) + alpha_uv * np.sin(2 * np.pi * 9.5 * t)


def _live(ir, backend="python"):
    ev = Evaluator.live(ir, sample_rate_hz=FS, channel_names=CHANNELS,
                        record_streams=True, backend=backend)
    ev.start()
    return ev


def _step(ev, x):
    """Step one second at a time; return the per-sample streams and the events."""
    streams: dict[str, list] = {}
    events = []
    for k in range(0, len(x), FS):
        chunk = np.zeros((len(x[k:k + FS]), len(CHANNELS)))
        chunk[:, PZ] = x[k:k + FS]
        events += [e.channel for e in ev.step_chunk(chunk)
                   if e.channel.endswith("_gong")]
        for key, value in ev.last_streams().items():
            streams.setdefault(key, []).append(np.asarray(value, dtype=float))
    return {k: np.concatenate(v) for k, v in streams.items()}, events


def test_it_is_the_published_design_at_its_defaults():
    ir = _ir()
    assert ir.name == "alpha_theta_soundscape"
    c = ir.controls
    assert (c["theta_lo_hz"].default.value, c["theta_hi_hz"].default.value) == (5.0, 8.0)
    assert (c["alpha_lo_hz"].default.value, c["alpha_hi_hz"].default.value) == (8.0, 11.0)
    obj = ir_to_json_obj(ir)
    montage = (obj.get("inputs") or obj["input"])["raw"]["montage"]
    assert {a["name"]: a["value"]["value"] for a in montage["args"]}["active"] == "Pz"
    assert set(ir.inhibits) == {"delta", "artifact"}
    assert ir.autopilot is not None
    phases = obj["session"]["phases"]
    assert [(p["name"], p["duration_ms"], bool(p.get("output_muted"))) for p in phases] == [
        ("baseline", 120_000.0, True),
        ("training", 900_000.0, False),
    ]
    # The Recorder refuses a review contract with no ratio target control, and
    # this protocol has no ratio target: it must declare none of it.
    assert not [k for k in ir.meta.fields if k.startswith("review_")]
    for name in ("gongs", "delta_guard", "artifact_guard"):
        assert_switch(ir, name, default=True)


def test_the_water_is_two_layers_and_the_gongs_are_two_events():
    ir = _ir()
    assert ir.feedback.external_background is False
    assert [(e.kind, e.role, e.output, e.asset_role) for e in ir.feedback.entries] == [
        ("layer", "alpha_water", "feedback_brook", "brook"),
        ("layer", "theta_water", "feedback_ocean", "ocean"),
        ("event", "alpha_gong", "feedback_alpha_gong", "gong_high"),
        ("event", "theta_gong", "feedback_theta_gong", "gong_low"),
    ]
    gongs = [e for e in ir.feedback.entries if e.kind == "event"]
    assert [(e.rearm_ms, e.min_interval_ms) for e in gongs] == [(2000, 8000)] * 2
    assert ir.meta.fields["feedback_style"].value == "layered_texture"


@pytest.mark.parametrize("backend", BACKENDS)
def test_thresholds_are_seeded_from_the_baseline_and_then_held(backend):
    ir = _ir()
    seeds = ir_to_json_obj(ir)["controls"]
    for name in ("alpha_threshold_uv", "theta_threshold_uv"):
        seed = seeds[name]["seed"]
        assert seed["target_pct"]["value"] == 55.0
        assert seed["window_samples"] == 110 * 256  # baked at the amp's 256 Hz
        assert "scale" not in seed

    ev = _live(_short(delta_guard=False, artifact_guard=False), backend)
    # The seed is written on the first sample after the baseline, so step past it.
    _step(ev, _tone(5, theta_uv=6, alpha_uv=10))
    report = ev.seed_report()
    assert report["alpha_threshold_uv"]["status"] == "seeded"
    assert report["alpha_threshold_uv"]["value"] == pytest.approx(10, rel=0.1)
    assert report["theta_threshold_uv"]["value"] == pytest.approx(6, rel=0.1)
    seeded = ev.last_taps()["threshold/alpha_t"]
    # Three times the alpha does not move a held threshold.
    _step(ev, _tone(6, theta_uv=6, alpha_uv=30, start=5))
    assert ev.last_taps()["threshold/alpha_t"] == seeded


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("theta_uv,alpha_uv,brook,ocean", [
    (2.0, 4.0, FLOOR, 0.0),                    # neither band up: the brook at its floor
    (2.0, 10.0, FLOOR + 0.85 * 0.5, 0.0),      # alpha at its threshold: brook half way
    (2.0, 16.0, 1.0, 0.0),                     # alpha at 1.6x: brook full
    (6.6, 16.0, 0.0, FLOOR + 0.85 * 0.6),      # theta just over threshold: ocean takes over
    (9.5, 4.0, 0.0, 1.0),                      # theta at 1.6x: ocean full
])
def test_levels_follow_each_band_and_the_ocean_has_priority(theta_uv, alpha_uv, brook, ocean, backend):
    ev = _live(_short(delta_guard=False, artifact_guard=False), backend)
    _step(ev, _tone(4, theta_uv=6, alpha_uv=10))
    ev.set_control("alpha_threshold_uv", 10.0)
    ev.set_control("theta_threshold_uv", 6.0)
    streams, _ = _step(ev, _tone(8, theta_uv, alpha_uv, start=4))
    assert streams["output/feedback_brook"][-FS:].mean() == pytest.approx(brook, abs=0.06)
    assert streams["output/feedback_ocean"][-FS:].mean() == pytest.approx(ocean, abs=0.06)


@pytest.mark.parametrize("backend", BACKENDS)
def test_a_band_that_stays_over_threshold_sounds_its_gong_once(backend):
    ev = _live(_short(delta_guard=False, artifact_guard=False), backend)
    _step(ev, _tone(4, theta_uv=6, alpha_uv=10))
    ev.set_control("alpha_threshold_uv", 10.0)
    ev.set_control("theta_threshold_uv", 6.0)
    # Ten seconds with theta well over and alpha well under.
    _, events = _step(ev, _tone(10, theta_uv=12, alpha_uv=3, start=4))
    assert events == ["feedback_theta_gong"]
    # Then alpha over and theta under: the other gong, once.
    _, events = _step(ev, _tone(10, theta_uv=2, alpha_uv=20, start=14))
    assert events == ["feedback_alpha_gong"]


@pytest.mark.parametrize("backend", BACKENDS)
def test_the_high_gong_waits_for_the_brook_to_be_the_current_sound(backend):
    ev = _live(_short(delta_guard=False, artifact_guard=False), backend)
    _step(ev, _tone(4, theta_uv=6, alpha_uv=10))
    ev.set_control("alpha_threshold_uv", 10.0)
    ev.set_control("theta_threshold_uv", 6.0)
    # Both bands well over: the ocean is current, so only the low gong.
    _, events = _step(ev, _tone(10, theta_uv=12, alpha_uv=20, start=4))
    assert events == ["feedback_theta_gong"]


@pytest.mark.parametrize("backend", BACKENDS)
def test_switching_the_gongs_off_leaves_the_water_alone(backend):
    x = np.concatenate([_tone(4, 6, 10), _tone(10, 12, 3, start=4), _tone(10, 2, 20, start=14)])
    out = {}
    for gongs in (True, False):
        ev = _live(_short(delta_guard=False, artifact_guard=False, gongs=gongs), backend)
        out[gongs] = _step(ev, x)
    assert sorted(out[True][1]) == ["feedback_alpha_gong", "feedback_theta_gong"]
    assert out[False][1] == []
    for channel in ("output/feedback_brook", "output/feedback_ocean"):
        np.testing.assert_array_equal(out[True][0][channel], out[False][0][channel])


def _jolt(start):
    """Two seconds whose first half-second carries a 400 uV, 15 Hz burst."""
    x = _tone(2, theta_uv=7, alpha_uv=4, start=start)
    x[:FS // 2] += 400.0 * np.sin(2 * np.pi * 15 * np.arange(FS // 2) / FS)
    return x


@pytest.mark.parametrize("backend", BACKENDS)
def test_a_jolt_holds_the_water_where_it_was(backend):
    ev = _live(_short(delta_guard=False), backend)
    _step(ev, _tone(4, theta_uv=6, alpha_uv=10))
    steady, _ = _step(ev, _tone(4, theta_uv=7, alpha_uv=4, start=4))
    before = steady["output/feedback_ocean"][-1]
    assert before > FLOOR

    held, events = _step(ev, _jolt(8))
    assert ev.seed_report()["artifact_limit_uv"]["status"] == "seeded"
    # Once the guard is up the level stands still, close to where it was.
    during = held["output/feedback_ocean"][FS // 5:FS // 2]
    assert np.ptp(during) == 0
    assert during[0] == pytest.approx(before, abs=0.05)
    assert events == []


def _slow(seconds, start):
    """Theta and alpha as in the baseline, plus a large 2 Hz wave."""
    t = start + np.arange(int(seconds * FS)) / FS
    return _tone(seconds, theta_uv=7, alpha_uv=4, start=start) + 60.0 * np.sin(2 * np.pi * 2.0 * t)


@pytest.mark.parametrize("backend", BACKENDS)
def test_slow_activity_mutes_the_water_after_five_seconds_and_keeps_it_muted(backend):
    ev = _live(_short(artifact_guard=False), backend)
    _step(ev, _tone(4, theta_uv=6, alpha_uv=10))
    _step(ev, _tone(4, theta_uv=7, alpha_uv=4, start=4))
    out, events = _step(ev, _slow(16, start=8))
    ocean, brook = out["output/feedback_ocean"], out["output/feedback_brook"]
    assert (ocean[: 4 * FS] > 0).all()            # still sounding inside the 5 s
    assert (ocean[7 * FS:] == 0).all()            # then silent, without flicker
    assert (brook[7 * FS:] == 0).all()
    # It comes back on its own once the slow activity stops.
    later, _ = _step(ev, _tone(6, theta_uv=7, alpha_uv=4, start=24))
    assert later["output/feedback_ocean"][-1] > FLOOR


@pytest.mark.parametrize("backend", BACKENDS)
def test_with_both_guards_on_a_jolt_is_held_and_does_not_go_silent(backend):
    """A jolt's edges reach 1-4 Hz. The sleep guard's 5 s minimum keeps that
    from turning every movement into silence."""
    ev = _live(_short(), backend)
    _step(ev, _tone(4, theta_uv=6, alpha_uv=10))
    _step(ev, _tone(4, theta_uv=7, alpha_uv=4, start=4))
    out, _ = _step(ev, np.concatenate([_jolt(8), _tone(8, theta_uv=7, alpha_uv=4, start=10)]))
    assert (out["output/feedback_ocean"] > 0).all()
    assert np.ptp(out["output/feedback_ocean"][FS // 5:FS // 2]) == 0   # held during the jolt


@pytest.mark.parametrize("backend", BACKENDS)
def test_exactly_one_of_the_two_sounds_is_up_at_any_moment(backend):
    """The Recorder's mixer has one active layer; so did the published software."""
    ev = _live(_short(delta_guard=False, artifact_guard=False), backend)
    _step(ev, _tone(4, theta_uv=6, alpha_uv=10))
    ev.set_control("alpha_threshold_uv", 10.0)
    ev.set_control("theta_threshold_uv", 6.0)
    t = 4 + np.arange(12 * FS) / FS
    theta = 6.0 + 4.0 * np.sin(2 * np.pi * 0.25 * t)     # swings across its threshold
    x = theta * np.sin(2 * np.pi * 6.5 * t) + 10 * np.sin(2 * np.pi * 9.5 * t)
    out, _ = _step(ev, x)
    brook, ocean = out["output/feedback_brook"][FS:], out["output/feedback_ocean"][FS:]
    assert ((brook > 0) ^ (ocean > 0)).all()
    assert (brook > 0).any() and (ocean > 0).any()
    assert brook[brook > 0].min() >= FLOOR - 1e-9
    assert ocean[ocean > 0].min() >= FLOOR + 0.85 * 0.5 - 1e-6


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("theta_uv,direction,moved_to", [
    (9.0, "harder", 6.6),   # over the threshold all the time: raise it 10%
    (3.0, "easier", 5.4),   # never over it: lower it 10%
])
def test_autopilot_keeps_theta_over_its_threshold_30_to_65_percent(theta_uv, direction, moved_to, backend):
    policy = _live(_ir(), backend).autopilot_policy()
    assert policy["reward_target"] == [0.3, 0.65]
    assert list(policy["controls"]) == ["theta_threshold_uv"]  # the alpha threshold is the operator's

    ev = _live(_short(delta_guard=False, artifact_guard=False), backend)
    _step(ev, _tone(5, theta_uv=6, alpha_uv=10))
    # Nothing is proposed before two clean minutes of training.
    _step(ev, _tone(60, theta_uv=theta_uv, alpha_uv=10, start=5))
    assert ev.advice()["state"] == "collecting"
    _step(ev, _tone(90, theta_uv=theta_uv, alpha_uv=10, start=65))
    advice = ev.advice()
    assert advice["state"] == "adjust"
    control = advice["control"]
    assert (control["name"], control["direction"]) == ("theta_threshold_uv", direction)
    assert control["proposed"] == pytest.approx(moved_to)
    assert control["auto_allowed"] is True
    ev.apply_advice(advice["id"], by="autopilot")
    _step(ev, _tone(1, theta_uv=theta_uv, alpha_uv=10, start=155))
    assert ev.last_taps()["threshold/theta_t"] == pytest.approx(moved_to)
