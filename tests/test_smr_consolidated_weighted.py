"""smr_consolidated_weighted.refrain: smr_consolidated with the SMR reading weighted.

The only intended differences from smr_consolidated: the SMR derive is
`band_envelope(..., kind: "weighted")`, and `smr_latency` defaults to 200 ms
(range 130-600 ms). The library has no way to share one body between two
files that the recorder can load (`extends` needs a parent loader; the
recorder calls parse + resolve only), so the file is a duplicate and these
tests hold it equal.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

refrain = pytest.importorskip("refrain")
from refrain.ir_json import ir_to_json_obj  # noqa: E402
from refrain.resolver import CompileSettingError, resolve  # noqa: E402

from test_declared_latency import _chain, _num  # noqa: E402
from test_theta_down import BRAINBIT, CHANS, FS, Q21, SITE, _backends  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
EEG = ROOT / "protocols" / "eeg"
PATH = EEG / "smr_consolidated_weighted.refrain"
BASE = EEG / "smr_consolidated.refrain"


def _ir(path: Path, settings=None) -> dict:
    return ir_to_json_obj(resolve(refrain.parse_file(str(path)), Q21, settings=settings))


def test_every_block_but_the_smr_reading_is_smr_consolidated():
    w, b = _ir(PATH), _ir(BASE)
    for section in ("requires", "thresholds", "inhibits", "reward", "output", "session"):
        assert w[section] == b[section], section
    assert set(w["derives"]) == set(b["derives"])
    # `shoulder_envelope` (the burst chime's 8-12 Hz reading) follows the SMR
    # reading's design and delay by construction, so it differs in the same
    # one way; the check below holds it to that.
    for name in w["derives"]:
        if name not in ("smr_envelope", "shoulder_envelope"):
            assert w["derives"][name] == b["derives"][name], name
    for path_ir, kind in ((w, "weighted"), (b, None)):
        _, call = _chain(path_ir["derives"]["shoulder_envelope"]["expression"])
        args = {a["name"]: a["value"] for a in call["args"] if a["name"]}
        assert args["latency"]["target"] == "control/smr_latency"
        assert (args.get("kind") or {}).get("value") == kind
    assert set(w["controls"]) == set(b["controls"])
    for name in w["controls"]:
        if name != "smr_latency":
            assert w["controls"][name] == b["controls"][name], name
    # Meta: only the identity fields differ.
    differ = {k for k in set(w["meta"]) | set(b["meta"]) if w["meta"].get(k) != b["meta"].get(k)}
    assert differ <= {"version", "title", "description"}, differ
    # The two intended differences, exactly.
    names, call = _chain(w["derives"]["smr_envelope"]["expression"])
    assert names == ["band_envelope"]
    args = {a["name"]: a["value"] for a in call["args"] if a["name"]}
    assert args["kind"]["value"] == "weighted"
    assert args["latency"]["target"] == "control/smr_latency"
    lat = w["controls"]["smr_latency"]
    assert (_num(lat["default"]), lat["range_low"]["value"], lat["range_high"]["value"]) == (
        200.0, 130.0, 600.0)
    assert lat["live_tunable"] is False


@pytest.mark.parametrize("ms", [130, 200, 600])
def test_resolves_at_the_range_ends(ms):
    for amp in (Q21, BRAINBIT):
        ir = resolve(refrain.parse_file(str(PATH)), amp, settings={"smr_latency": ms / 1000})
        assert ir is not None


def test_below_the_weighted_floor_is_refused():
    with pytest.raises(CompileSettingError):
        resolve(refrain.parse_file(str(PATH)), Q21, settings={"smr_latency": 0.1})


@pytest.mark.parametrize("backend", _backends())
def test_realised_delay_of_the_smr_reading_is_200_ms(backend):
    # A 14 Hz rhythm whose amplitude wanders (smoothed noise), on a small
    # floor. The lag at which the engine's envelope best matches a zero-phase
    # reference envelope is the reading's realised delay: 200 ms, within one
    # 20 ms step.
    from scipy import signal as sg

    from refrain.eval_ import Evaluator

    rng = np.random.default_rng(4)
    n = int(60 * FS)
    t = np.arange(n) / FS
    amp = 4.0 + 3.0 * sg.filtfilt(np.ones(60) / 60, [1.0], rng.standard_normal(n)) * 8
    x = np.clip(amp, 0.5, None) * np.sin(2 * np.pi * 14.0 * t) + rng.normal(0, 0.3, n)
    ir = resolve(refrain.parse_file(str(PATH)), BRAINBIT)
    ev = Evaluator.live(ir, sample_rate_hz=float(FS), channel_names=CHANS,
                        backend=backend, record_streams=True)
    ev.start(skip_warmup=True)
    X = np.zeros((n, len(CHANS)))
    X[:, SITE] = x
    env = []
    for k in range(0, n, 25):
        ev.step_chunk(X[k: k + 25])
        env.append(np.asarray(ev.last_streams()["smr_envelope"], float))
    e = np.concatenate(env)
    ref = np.abs(sg.hilbert(sg.filtfilt(sg.firwin(751, [12, 16], pass_zero=False, fs=FS),
                                        [1.0], x)))
    ok = slice(int(5 * FS), n - int(2 * FS))
    lags = np.arange(0, int(0.5 * FS))
    r = [np.corrcoef(e[ok][L:], ref[ok][: len(ref[ok]) - L])[0, 1] if L else
         np.corrcoef(e[ok], ref[ok])[0, 1] for L in lags]
    delay_ms = int(np.argmax(r)) * 1000 / FS
    assert abs(delay_ms - 200.0) <= 20.0, delay_ms
