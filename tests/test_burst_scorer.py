"""The burst scorer's plumbing: surrogates, recorder sessions, and what it prints.

Nothing here measures EEG. These gate the three places the scorer could be
quietly wrong on a recorder session: handing the engine a surrogate whose
montage is not a surrogate of the montage, reading the wrong electrode, and
printing a folder name that identifies someone.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("scipy")
pytest.importorskip("refrain")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from session_fixture import build_session  # noqa: E402

import score_burst_trigger as sbt  # noqa: E402
from burst_reference import surrogate  # noqa: E402
from session_report.replay import step_through  # noqa: E402

FS = 250
BURST = ROOT / "protocols" / "eeg" / "smr_burst.refrain"


def _eeg(seconds: float, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(seconds * FS)
    spec = np.fft.rfft(rng.standard_normal(n))
    f = np.fft.rfftfreq(n, 1 / FS)
    spec[1:] /= f[1:] ** 0.75
    spec[0] = 0
    x = np.fft.irfft(spec, n)
    return 10.0 * x / x.std()


def _session(tmp_path: Path, seconds: float = 20.0, site: str = "C3", name: str = "s") -> Path:
    eeg = np.column_stack([_eeg(seconds, 1), _eeg(seconds, 2)])      # C3, Cz: different signals
    return build_session(tmp_path / name, fs=FS, channel_names=["C3", "Cz"], eeg=eeg, chunk=25,
                         protocol_id="smr_consolidated", markers=[], telemetry=[],
                         placements={"site": site})


def test_a_surrogate_keeps_every_spectrum_including_a_montage_s():
    X = np.column_stack([_eeg(8.0, 3), _eeg(8.0, 4)])
    S = surrogate(X, np.random.default_rng(0))
    spec = lambda v: np.fft.rfft(v, axis=0)  # noqa: E731
    assert not np.allclose(S, X)
    assert np.allclose(np.abs(spec(S)), np.abs(spec(X)), atol=1e-6)
    # One rotation for every channel, so what a referential montage reads -
    # a channel difference - keeps its spectrum too, and so does the
    # cross-spectrum between the channels.
    assert np.allclose(np.abs(spec(S[:, 0] - S[:, 1])), np.abs(spec(X[:, 0] - X[:, 1])), atol=1e-6)
    assert np.allclose(spec(S)[:, 0] * np.conj(spec(S)[:, 1]), spec(X)[:, 0] * np.conj(spec(X)[:, 1]), atol=1e-3)
    # The control: a draw per channel keeps each spectrum and loses the montage's.
    apart = np.column_stack([surrogate(X[:, 0], np.random.default_rng(1)), surrogate(X[:, 1], np.random.default_rng(2))])
    assert not np.allclose(np.abs(spec(apart[:, 0] - apart[:, 1])), np.abs(spec(X[:, 0] - X[:, 1])), atol=1e-6)
    # A single signal, and the first live channel of several, are the same surrogate.
    assert np.array_equal(surrogate(X[:, 0], np.random.default_rng(0)), S[:, 0])
    padded = np.column_stack([np.zeros(len(X)), X[:, 0], np.zeros(len(X))])
    out = surrogate(padded, np.random.default_rng(0))
    assert np.array_equal(out[:, 1], S[:, 0]) and not out[:, [0, 2]].any()


def test_session_folders_takes_one_session_or_a_folder_of_them(tmp_path):
    a, b = _session(tmp_path, name="a"), _session(tmp_path, name="b")
    (tmp_path / "not_a_session").mkdir()
    assert sbt.session_folders(str(a)) == [str(a)]
    assert sbt.session_folders(str(tmp_path)) == [str(a), str(b)]


def test_a_session_is_scored_on_the_electrode_it_was_recorded_at(tmp_path):
    # The session placed the training site at C3. The protocol's default is
    # Cz, and Cz is in the recording too - so a scorer that ignored the
    # session's placement would run happily on the wrong electrode.
    folder = _session(tmp_path, site="C3")
    copies = sbt._copies([str(BURST)], {}, str(tmp_path))
    X, chans, irs, notes = sbt._session_recording(str(folder), copies)
    session, data, _ = sbt.load_recorder_session(str(folder))
    assert session.channel_names == ["C3", "Cz"] and data.shape == (20 * FS, 2)
    upper = [c.upper() for c in chans]
    assert np.array_equal(X[:, upper.index("C3")], data[:, 0])
    assert np.array_equal(X[:, upper.index("CZ")], data[:, 1])
    assert not X[:, [i for i, c in enumerate(upper) if c not in ("C3", "CZ")]].any()
    cn = FS // 20
    res = step_through(irs[str(BURST)], float(FS), chans, (X[k: k + cn] for k in range(0, 2 * FS, cn)),
                       skip_warmup=True, keep_streams={"raw"})
    raw = np.asarray(res.streams["raw"])
    assert len(raw) >= 2 * FS and np.allclose(raw, data[: len(raw), 0])


def test_a_short_or_unreadable_session_is_skipped_without_naming_its_folder(tmp_path):
    job = lambda folder: ("session", str(folder), "", 0, [str(BURST)], ["amp2.5"], [300.0], 0, {}, str(tmp_path))  # noqa: E731
    (tmp_path / "r0").mkdir()
    short = sbt._one(job(_session(tmp_path, seconds=20.0, name="jane-doe-2026-11-28")))
    assert "skipped" in short and "20 s long" in short["skipped"]
    broken = tmp_path / "john-smith"
    broken.mkdir()
    (broken / "raw.xdf").write_bytes(b"not an xdf")
    out = sbt._one(job(broken))
    assert "skipped" in out and "john-smith" not in out["skipped"], out


@pytest.mark.skipif(importlib.util.find_spec("refrain_core") is None,
                    reason="200 s through six rolling percentiles is minutes on the Python backend")
def test_a_whole_session_scores_end_to_end(tmp_path):
    folder = _session(tmp_path, seconds=200.0)
    (tmp_path / "r0").mkdir()
    out = sbt._one(("session", str(folder), "", 0, [str(BURST)], ["amp2.5"], [300.0], 0, {}, str(tmp_path)))
    assert "skipped" not in out, out
    got = out[str(BURST)]
    assert 0.0 < got["rt"] < 100.0
    assert set(got["rate"]) == {"chime", "onset"} and got["rate"]["onset"][0] > 0
    assert got["sc"][("chime", "amp2.5", 300.0)]["events"] > 0
