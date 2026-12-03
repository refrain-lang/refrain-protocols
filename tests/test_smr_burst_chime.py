"""The optional burst chime in smr_consolidated and smr_consolidated_weighted, on BOTH backends.

`burst_chime = "on"` adds a second sound to the continuous tone: one chime
when an SMR burst begins. The burst definition is smr_burst.refrain's - the
envelope over `burst_ratio` x the trainee's rolling median, and at least
`burst_dominance` x the 8-12 Hz envelope read with the same design and delay,
re-armed after 300 ms false - on each file's own SMR reading (200 ms weighted,
320 ms tapered). A mode cannot switch an event output, so the chime's
condition carries one more term, against a limit that "off" pins out of reach.

What is pinned: the chime marks a burst while it is still under way; it
refuses the skirt of an 8-12 Hz burst; one long burst gives one chime; it
never sounds while a mute is up (nor while a hold is, in a file that has
one); "off" never chimes; and the tone, the reward and every guard are sample for sample
what they are with the chime off.

The input is synthetic (pink-ish noise with authored bursts), so these say
what the rule does, not anything about EEG.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

refrain = pytest.importorskip("refrain")
from refrain.eval_ import Evaluator  # noqa: E402
from refrain.ir_json import ir_to_json_obj  # noqa: E402
from refrain.resolver import resolve  # noqa: E402

from test_declared_latency import _chain  # noqa: E402
from test_smr_burst import _background, _burst  # noqa: E402
from test_theta_down import BRAINBIT, CHANS, FS, Q21, SITE, WARMUP_S, _backends  # noqa: E402

EEG = Path(__file__).resolve().parents[1] / "protocols" / "eeg"
TAPERED = EEG / "smr_consolidated.refrain"
WEIGHTED = EEG / "smr_consolidated_weighted.refrain"
BURST = EEG / "smr_burst.refrain"
BOTH = [WEIGHTED, TAPERED]
RUN_S = 40.0
BURSTS_AT = (10.0, 15.0, 20.0, 25.0, 30.0)   # seconds into the run
BLINK_AT = 22.0                               # seconds into the run, where used


def _named(call: dict) -> dict:
    return {a["name"]: a["value"] for a in call["args"] if a.get("name")}


def _session_signal(seed: int = 1) -> np.ndarray:
    """The declared 2-minute warm-up and RUN_S of run, all pink-ish noise at EEG scale."""
    return _background(WARMUP_S + RUN_S, seed=seed)


def _play(path: Path, x: np.ndarray, backend: str, *, chime: str = "on", src: str | None = None,
          **bindings) -> dict:
    """Run a whole session; chime times (s into the run) and per-20 ms taps and streams."""
    ast = refrain.parse(src) if src is not None else refrain.parse_file(str(path))
    ir = resolve(ast, BRAINBIT, bindings={"burst_chime": chime, **bindings})
    ev = Evaluator.live(ir, sample_rate_hz=float(FS), channel_names=CHANS, backend=backend,
                        record_streams=True)
    ev.start()
    X = np.zeros((len(x), len(CHANS)))
    X[:, SITE] = x
    step = 5
    chimes, taps, streams = [], {"muted": [], "held": []}, {}
    for k in range(0, len(x) - step + 1, step):
        chimes += [e.timestamp_s - WARMUP_S for e in ev.step_chunk(X[k: k + step])
                   if e.channel == "audio_chime"]
        t = ev.last_taps()
        for key in taps:
            taps[key].append(bool(t[key]))
        for key in ("output/audio_gain", "reward.event.holds"):
            streams.setdefault(key, []).append(np.asarray(ev.last_streams()[key], dtype=float))
    assert ev.state == "run"
    out = {k: np.concatenate(v) for k, v in streams.items()}
    out.update({k: np.repeat(v, step) for k, v in taps.items()})
    out["chimes"] = chimes
    return out


def _with_bursts(x: np.ndarray, hz: float = 14.0, uv: float = 14.0) -> np.ndarray:
    x = x.copy()
    for t in BURSTS_AT:
        _burst(x, WARMUP_S + t, hz=hz, uv=uv, dur_s=1.0)
    return x


# --------------------------------------------------------------------------
# structure
# --------------------------------------------------------------------------
def test_versions():
    for path, version in ((TAPERED, "1.3.0"), (WEIGHTED, "1.1.0")):
        ir = ir_to_json_obj(resolve(refrain.parse_file(str(path)), Q21))
        assert ir["meta"]["version"]["value"] == version, path.name


@pytest.mark.parametrize("path", BOTH, ids=lambda p: p.stem)
def test_the_burst_definition_is_smr_bursts(path):
    ir = ir_to_json_obj(resolve(refrain.parse_file(str(path)), Q21))
    ref = ir_to_json_obj(resolve(refrain.parse_file(str(BURST)), Q21))
    # The bar, the shape test, the median and their two controls: smr_burst's.
    for derive in ("smr_burst_level", "smr_dominance"):
        assert ir["derives"][derive] == ref["derives"][derive], derive
    assert ir["thresholds"]["smr_median"] == ref["thresholds"]["smr_median"]
    for control in ("burst_ratio", "burst_dominance"):
        assert ir["controls"][control] == ref["controls"][control], control
    # The chime is smr_burst's dwell_rearm with one more term, the mode's gate.
    chime, theirs = ir["output"]["audio_chime"], ref["output"]["audio_chime"]
    assert chime["callee"] == theirs["callee"] == "dwell_rearm"
    mine, base = _named(chime), _named(theirs)
    assert (mine["duration"], mine["rearm"]) == (base["duration"], base["rearm"])
    conditions = mine["condition"]["args"][0]["value"]["elements"]
    assert conditions[:2] == base["condition"]["args"][0]["value"]["elements"]
    assert len(conditions) == 3
    assert "chime_gate_t" in str(conditions[2])
    # The shoulder is read with the SMR envelope's own design and delay.
    _, smr = _chain(ir["derives"]["smr_envelope"]["expression"])
    _, shoulder = _chain(ir["derives"]["shoulder_envelope"]["expression"])
    a, b = _named(smr), _named(shoulder)
    assert a["latency"] == b["latency"] and a.get("kind") == b.get("kind")
    assert b["band"] == _named(_chain(ir["derives"]["low_envelope"]["expression"])[1])["band"]
    # The 8-12 Hz flag pauses the reward's clock, not the chime's.
    assert ir["inhibits"]["low"]["exempt"] == ["audio_chime"]
    # No other inhibit is exempt: every mute stops the chime.
    assert [n for n, i in ir["inhibits"].items() if i.get("exempt")] == ["low"]


@pytest.mark.parametrize("path", BOTH, ids=lambda p: p.stem)
def test_the_chime_is_an_option_and_scoring_is_not_built_on_it(path):
    ir = resolve(refrain.parse_file(str(path)), Q21)
    control = ir.controls["burst_chime"]
    # OFF by default in both files - see BURST CHIME in the headers for the
    # measurements behind that.
    assert (control.choices, control.default_mode) == (("off", "on"), "off")
    j = ir_to_json_obj(ir)
    # Reward time is still the de-bounced "SMR over threshold"; the tone is
    # still the continuous reward. The chime reads neither.
    event = j["reward"]["event"]
    assert event["callee"] == "dwell" and "smr_t" in str(event) and "burst" not in str(event)
    gain = j["output"]["audio_gain"]
    assert (gain["node"], gain["field_path"]) == ("reward_field", "continuous")
    assert "reward" not in str(j["output"]["audio_chime"])


# --------------------------------------------------------------------------
# behaviour
# --------------------------------------------------------------------------
# How long after a burst STARTS its chime may come. These Hann-shaped bursts
# peak at +500 ms and cross the bar on the way up; measured +188 to +328 ms
# on the 200 ms weighted reading and +316 to +456 ms on the 320 ms tapered
# one. Both are inside the 1 s burst.
LATEST = {WEIGHTED: 0.42, TAPERED: 0.56}


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("path", BOTH, ids=lambda p: p.stem)
def test_a_burst_chimes_once_while_it_is_still_under_way_and_off_never_chimes(path, backend):
    quiet = _session_signal()
    x = _with_bursts(quiet)
    off = _play(path, x, backend, chime="off")
    assert off["chimes"] == []
    background = _play(path, quiet, backend)["chimes"]
    on = _play(path, x, backend)
    new = [t for t in on["chimes"] if t not in background]
    for t0 in BURSTS_AT:
        mine = [t for t in new if t0 <= t < t0 + 1.0]
        assert len(mine) == 1, (t0, mine)
        assert mine[0] - t0 <= LATEST[path], (t0, mine)
    # The second sound changes nothing else: tone, reward, mutes and holds are
    # sample for sample what they are with the chime off.
    for key in ("output/audio_gain", "reward.event.holds", "muted", "held"):
        np.testing.assert_array_equal(on[key], off[key], err_msg=key)


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("path", BOTH, ids=lambda p: p.stem)
def test_the_skirt_of_a_10_hz_burst_does_not_chime(path, backend):
    # 60 uV at 10 Hz puts far more than 2.5x the median into the 12-16 Hz
    # envelope through the filter's skirt. The shape test refuses it; with the
    # shape test taken out the same input chimes, so this is not a skirt too
    # small to matter.
    # A KNOWN LIMIT OF THE 320 ms FILE, pinned: as such a burst ENDS, the
    # tapered 12-16 Hz reading rings down more slowly than the tapered 8-12 Hz
    # one, so for a moment the pair reads "dominant and over the bar" and one
    # of the five bursts here chimes 1.29 s after it began. The 200 ms
    # weighted file does not do this.
    quiet = _session_signal()
    x = _with_bursts(quiet, hz=10.0, uv=60.0)
    background = _play(path, quiet, backend)["chimes"]
    new = lambda ts: [t for t in ts if t not in background]  # noqa: E731
    during = lambda ts: [t for t in new(ts) if any(t0 - 0.2 <= t < t0 + 1.0 for t0 in BURSTS_AT)]  # noqa: E731
    trailing = lambda ts: [t for t in new(ts) if any(t0 + 1.0 <= t < t0 + 1.4 for t0 in BURSTS_AT)]  # noqa: E731
    got = _play(path, x, backend)["chimes"]
    assert during(got) == []
    assert len(trailing(got)) <= (0 if path == WEIGHTED else 1), trailing(got)
    text = path.read_text().replace('        above("smr_dominance", 1.0),\n', "")
    assert text != path.read_text()
    assert len(during(_play(path, x, backend, src=text)["chimes"])) >= 3


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("path", BOTH, ids=lambda p: p.stem)
def test_one_long_burst_with_a_dip_gives_one_chime(path, backend):
    # Three seconds of 14 Hz whose amplitude dips to nothing and back over a
    # quarter of a second in the middle: the pair goes false for less than the
    # 300 ms re-arm, so it is still one burst and one chime. (Slow edges and a
    # modest 10 uV on purpose: a burst that switches abruptly leaks into
    # 16-30 Hz and trips the high-beta mute, and a mute longer than the re-arm
    # inside a burst does let it chime again when the mute lifts - measured at
    # 14 uV and at 20 uV with sharp edges. Here any mute is shorter than that.)
    quiet = _session_signal()
    x = quiet.copy()
    t0 = WARMUP_S + 12.0
    n = int(3.0 * FS)
    t = np.arange(n) / FS
    amp = np.clip(np.minimum(t, 3.0 - t) / 0.6, 0.0, 1.0)
    dip = (t >= 1.5) & (t < 1.75)
    amp[dip] *= 1.0 - np.hanning(dip.sum())
    x[int(t0 * FS): int(t0 * FS) + n] += 10.0 * amp * np.sin(2 * np.pi * 14.0 * t)
    background = _play(path, quiet, backend)["chimes"]
    s = _play(path, x, backend)
    w = slice(int((WARMUP_S + 12.0) * FS), int((WARMUP_S + 15.3) * FS))
    assert s["muted"][w].sum() < 0.3 * FS
    mine = [t for t in s["chimes"] if t not in background and 12.0 <= t < 15.3]
    assert len(mine) == 1, mine
    # ...and it IS the re-arm doing that: with the re-arm at one sample the
    # same burst chimes again after the dip.
    text = path.read_text().replace("      rearm: 300 ms\n", "      rearm: 4 ms\n")
    assert text != path.read_text()
    again = [t for t in _play(path, x, backend, src=text)["chimes"]
             if t not in background and 12.0 <= t < 15.3]
    assert len(again) >= 2, again


@pytest.mark.parametrize("backend", _backends())
@pytest.mark.parametrize("path", BOTH, ids=lambda p: p.stem)
def test_no_chime_while_the_tone_is_muted(path, backend):
    # A burst that would chime, placed inside a muscle mute (a 75 Hz burst
    # starting 0.4 s before it) and, separately, 0.3 s after a 200 uV blink
    # starts (whose 4-7 Hz content trips the theta mute): no chime while the
    # tone is silenced. The same burst alone chimes. Over each whole run no
    # chime falls on a muted sample - nor on a held one: these files have no
    # hold today, and the engine's rule that a hold stops event outputs is
    # what would keep that true if one were added.
    quiet = _session_signal()
    at = WARMUP_S + BLINK_AT

    def burst(x):
        _burst(x, at, hz=14.0, uv=14.0, dur_s=0.6)
        return x

    background = _play(path, quiet, backend)["chimes"]
    alone = [t for t in _play(path, burst(quiet.copy()), backend)["chimes"]
             if t not in background and BLINK_AT <= t < BLINK_AT + 0.6]
    assert len(alone) == 1, alone

    blink = quiet.copy()
    n = int(0.3 * FS)
    a = int((at - 0.3) * FS)
    blink[a: a + n] += 200.0 * np.sin(np.pi * np.arange(n) / n) ** 2
    muscle = quiet.copy()
    tt = np.arange(len(muscle)) / FS
    m = (tt >= at - 0.4) & (tt < at + 0.8)
    muscle[m] += 12.0 * np.hanning(m.sum()) * np.sin(2 * np.pi * 75.0 * tt[m])
    for label, base in (("blink", blink), ("muscle", muscle)):
        s = _play(path, burst(base.copy()), backend)
        w = slice(int((WARMUP_S + BLINK_AT) * FS), int((WARMUP_S + BLINK_AT + 0.6) * FS))
        silenced = s["muted"][w] | s["held"][w]
        assert silenced.mean() >= 0.5, (label, silenced.mean())
        for t in s["chimes"]:
            i = int(round((t + WARMUP_S) * FS))
            assert not s["held"][i] and not s["muted"][i], (label, t)
    # The muscle mute covers the whole burst, so nothing chimes in it.
    s = _play(path, burst(muscle.copy()), backend)
    w = slice(int((WARMUP_S + BLINK_AT) * FS), int((WARMUP_S + BLINK_AT + 0.6) * FS))
    assert s["muted"][w].mean() >= 0.9
    assert [t for t in s["chimes"] if BLINK_AT <= t < BLINK_AT + 0.6] == []
