"""Contract for the separately selectable melodic narrowband protocol."""

from pathlib import Path

import numpy as np
import pytest

from refrain import parse
from refrain.amp_profile import load_amp_profile
from refrain.eval_ import Evaluator
from refrain.ir_json import ir_to_json_obj
from refrain.resolver import resolve


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "protocols/eeg/alpha_theta_narrowband_melodic.refrain"
EXISTING = ROOT / "protocols/eeg/alpha_theta_narrowband.refrain"
AMP = load_amp_profile(
    str(Path(__import__("refrain").__file__).parent / "amp_profiles/q21.json")
)


@pytest.mark.parametrize("name,target", [
    ("alpha_theta", "crossover_target"),
    ("alpha_theta_narrowband", "reward_ratio_target"),
    ("alpha_theta_narrowband_melodic", "reward_ratio_target"),
])
def test_alpha_theta_review_names_are_authored_in_each_protocol(name, target):
    ir = resolve(parse((ROOT / "protocols/eeg" / f"{name}.refrain").read_text()), amp=AMP)
    fields = ir.meta.fields
    assert fields["review_version"].value == 1
    assert fields["review_ratio_stream"].value in ir.derives
    assert fields["review_target_control"].value == target
    assert fields["review_literal_threshold"].value == 1.0


def test_melodic_is_separate_with_the_same_narrowband_training_rule():
    ir = resolve(parse(PROTOCOL.read_text()), amp=AMP)
    original = resolve(parse(EXISTING.read_text()), amp=AMP)

    assert ir.name == "alpha_theta_narrowband_melodic"
    assert original.name == "alpha_theta_narrowband"
    assert set(ir.inhibits) == {"slow", "fast"}
    assert set(ir.derives) == set(original.derives)
    assert ir.controls["reward_ratio_target"].default.value == 0.85
    assert ir.controls["crossover_dwell"].default.value == 1.0
    assert ir.controls["sustained_dwell"].default.value == 3.0
    assert {"feedback_approach", "feedback_crossover", "feedback_sustained"} <= set(ir.output)
    assert ir.meta.fields["feedback_style"].value == "layered_texture"
    assert ir.meta.fields["feedback_asset_bundle"].value == "narrowband_melodic_v1"
    assert ir.meta.fields["feedback_crossover_attack_s"].value == 1.0
    assert ir.meta.fields["feedback_sustained_attack_s"].value == 1.5


def test_melodic_declares_its_three_feedback_layers():
    ir = resolve(parse(PROTOCOL.read_text()), amp=AMP)
    assert ir.feedback.external_background is True
    assert [(entry.role, entry.output, entry.priority) for entry in ir.feedback.entries] == [
        ("approach", "feedback_approach", 10),
        ("crossover", "feedback_crossover", 20),
        ("sustained", "feedback_sustained", 30),
    ]
    assert [entry.attack_ms for entry in ir.feedback.entries] == [4000, 1000, 1500]
    # 0.5 for the feedback layers until 1.2.0; the run-time guard switches
    # (`slow_guard ? ... : 100`) compile to IR-JSON 0.10 since then.
    assert ir_to_json_obj(ir)["refrain_ir_version"] == "0.10"


def test_melodic_autopilot_only_changes_the_graded_reward_target():
    ir = resolve(parse(PROTOCOL.read_text()), amp=AMP)
    assert ir.autopilot.reward_target == (0.10, 0.35)
    assert ir.autopilot.watch_ms == 120_000
    assert ir.autopilot.between_moves_ms == 180_000
    assert ir.controls["reward_ratio_target"].autopilot.apply == "auto"
    assert ir.controls["reward_ratio_target"].autopilot.step == 0.05
    assert all(ir.controls[name].autopilot is None for name in (
        "crossover_dwell", "sustained_dwell", "slow_inhibit_rate", "fast_inhibit_rate"
    ))


def test_melodic_approach_has_an_audible_floor_before_crossover():
    """An authored signal checks output math, not a clinical state."""
    source = PROTOCOL.read_text().replace(
        "duration = 2 min;  output_muted = true",
        "duration = 2 s;  output_muted = true", 1,
    ).replace("window = 60 s; target_pct = 50", "window = 1 s; target_pct = 50")
    ir = resolve(parse(source), amp=AMP, settings={"slow_guard": False, "fast_guard": False})
    # The engine reads the montage from the amp's full channel set; a lone
    # "Pz" column resolves to a zero input, and this test then passed on
    # silence: the ratio read 0, and the floor is the floor with no signal.
    channels = tuple(sorted(AMP.channel_names()))
    pz = [c.upper() for c in channels].index("PZ")
    evaluator = Evaluator.live(
        ir, sample_rate_hz=250, channel_names=channels,
        record_streams=True, backend="python",
    )
    evaluator.start()
    for second in range(5):
        if second == 4:
            evaluator.set_control("theta_reference_uv", 100.0)
        t = second + np.arange(250) / 250
        signal = 5 * np.sin(2 * np.pi * 7 * t) + 20 * np.sin(2 * np.pi * 10 * t)
        chunk = np.zeros((250, len(channels)))
        chunk[:, pz] = signal
        evaluator.step_chunk(chunk)
    assert evaluator.last_streams()["raw"].std() > 1.0
    assert 0.1 < evaluator.last_taps()["derive/theta_alpha_ratio"] < 0.85
    assert evaluator.last_streams()["output/feedback_approach"][-1] == pytest.approx(0.30, abs=0.03)
