"""session_report replays EEG through the recorder's engine-input conditioning.

raw.xdf holds the amplifier's samples, and BrainBit Flex recordings carry a DC
offset of tens of thousands of uV. The recorder high-passes (0.5 Hz, causal,
primed at the first sample) and notches mains before the engine sees a sample, so
a replay must too, or the offset reads as signal. Synthetic signals only.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("scipy")
refrain = pytest.importorskip("refrain")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from session_fixture import build_session  # noqa: E402
from session_report.conditioning import condition, condition_chunks  # noqa: E402
from session_report.replay import replay_session  # noqa: E402
from session_report.session import load_session, resolve_for_session  # noqa: E402

FS = 250.0
CHUNK = 25
OFFSET_UV = -40_000.0
WEIGHTED = ROOT / "protocols" / "eeg" / "smr_consolidated_weighted.refrain"
WARMUP_S = 120.0                  # the protocol's output-muted first phase


def _eeg(seconds: float) -> np.ndarray:
    """Alpha, a slowly waxing 13.5 Hz SMR rhythm and noise: a few uV, like a scalp."""
    n = int(seconds * FS)
    t = np.arange(n) / FS
    rng = np.random.default_rng(5)
    smr = (3.0 + 2.0 * np.sin(2 * np.pi * 0.2 * t)) * np.sin(2 * np.pi * 13.5 * t)
    return 6.0 * np.sin(2 * np.pi * 10.0 * t) + smr + 2.0 * rng.standard_normal(n)


def _folder(tmp_path: Path, name: str, x: np.ndarray):
    return build_session(tmp_path / name, fs=FS, channel_names=["Cz"], eeg=x[:, None], chunk=CHUNK,
                         protocol_id="smr_consolidated_weighted", markers=[], telemetry=[],
                         placements={"site": "Cz"})


def _replay(folder: Path, mains):
    s = load_session(folder, mains=mains)
    ir, _amp, chans = resolve_for_session(s, WEIGHTED)
    return replay_session(s, ir, chans, follow_log=True)


def test_a_dc_offset_does_not_change_the_weighted_smr_envelope_or_its_threshold(tmp_path):
    x = _eeg(150.0)
    clean = _replay(_folder(tmp_path, "clean", x), 60.0)
    offset = _replay(_folder(tmp_path, "offset", x + OFFSET_UV), 60.0)
    after = int(WARMUP_S * FS)

    env, env_off = clean.streams["smr_envelope"], offset.streams["smr_envelope"]
    thr, thr_off = clean.streams["smr_t"], offset.streams["smr_t"]
    assert 1.0 < np.median(env[after:]) < 10.0          # a scalp-sized SMR reading to compare
    np.testing.assert_allclose(env_off, env, rtol=0, atol=1e-6)
    np.testing.assert_allclose(thr_off, thr, rtol=0, atol=1e-6)
    np.testing.assert_allclose([t["threshold/smr_t"] for t in offset.taps_per_chunk],
                               [t["threshold/smr_t"] for t in clean.taps_per_chunk], rtol=0, atol=1e-6)


def test_without_conditioning_the_offset_reads_as_signal(tmp_path):
    """The failure this guards against: replaying raw.xdf as stored."""
    x = _eeg(150.0)
    clean = _replay(_folder(tmp_path, "clean", x), 60.0)
    raw = _replay(_folder(tmp_path, "raw", x + OFFSET_UV), None)
    after = int(WARMUP_S * FS)
    assert np.max(np.abs(raw.streams["smr_envelope"][after:])) > 10 * np.max(
        np.abs(clean.streams["smr_envelope"][after:]))
    assert raw.streams["smr_t"][-1] > 10 * clean.streams["smr_t"][-1]


def test_conditioned_chunks_keep_the_recorded_boundaries_and_equal_one_pass(tmp_path):
    x = np.column_stack([_eeg(4.0) + OFFSET_UV, _eeg(4.0)[::-1] + 900.0])
    lengths = [0, 25, 7, 0, 300, len(x) - 332]
    chunks = np.split(x, np.cumsum(lengths)[:-1])
    got = condition_chunks(chunks, FS, 60.0)
    assert [len(c) for c in got] == lengths
    whole = np.concatenate(got)
    for j in range(x.shape[1]):
        np.testing.assert_array_equal(whole[:, j], condition(x[:, j], FS, 60.0))


def test_the_loader_conditions_only_when_asked(tmp_path):
    x = _eeg(4.0) + OFFSET_UV
    folder = _folder(tmp_path, "s", x)
    raw = load_session(folder)
    cond = load_session(folder, mains=50.0)
    assert raw.mains_hz is None and cond.mains_hz == 50.0
    assert [len(c) for c in cond.chunks] == [len(c) for c in raw.chunks]
    np.testing.assert_array_equal(np.concatenate(raw.chunks)[:, 0], x)
    np.testing.assert_allclose(np.concatenate(cond.chunks)[:, 0], condition(x, FS, 50.0))


def test_a_notch_at_or_above_nyquist_is_refused(tmp_path):
    with pytest.raises(ValueError, match="Nyquist"):
        load_session(_folder(tmp_path, "s", _eeg(1.0)), mains=125.0)


def test_the_report_states_and_applies_the_conditioning(tmp_path, capsys):
    from session_report.__main__ import main

    docs = {}
    for name, x in (("clean", _eeg(150.0)), ("offset", _eeg(150.0) + OFFSET_UV)):
        out = tmp_path / f"{name}.json"
        assert main([str(_folder(tmp_path, name, x)), "--protocol", str(WEIGHTED),
                     "--mains", "50", "--json", str(out)]) == 0
        printed = capsys.readouterr().out
        assert "high-passed at 0.5 Hz (causal, order 4) and notched at 50 Hz (Q 30)" in printed
        docs[name] = json.loads(out.read_text())
    assert docs["offset"]["tool"]["conditioning"] == {"highpass_hz": 0.5, "highpass_order": 4,
                                                      "notch_hz": 50.0, "notch_q": 30.0}
    # the replay and the muscle measure both read the conditioned signal, so the offset
    # changes nothing the report measures
    clean, offset = docs["clean"], docs["offset"]
    assert offset["muscle"]["episodes"] == clean["muscle"]["episodes"]
    for key in ("rewards_per_min", "reward_share_of_unmuted", "mute_share"):
        assert offset["protocols"][0][key] == pytest.approx(clean["protocols"][0][key]), key
    got, want = (d["protocols"][0]["thresholds_per_block"] for d in (offset, clean))
    assert got.keys() == want.keys() and "smr_t" in got
    for name in want:
        assert [b["block"] for b in got[name]] == [b["block"] for b in want[name]], name
        for g, w in zip(got[name], want[name]):
            assert (g["start"], g["end"]) == pytest.approx((w["start"], w["end"]), abs=1e-6), name
