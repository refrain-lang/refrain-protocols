"""Rates of alpha_theta_soundscape on real eyes-closed rest (OpenNeuro ds003478).

For every subject whose longest eyes-closed block runs at least two minutes:
Pz minus the mean of the mastoids, the recorder's conditioning (0.5 Hz
high-pass, 60 Hz notch), 250 Hz, starting 3 s after the eyes close. The
protocol is replayed on the engine a host would run (Rust when the wheel is
installed) with ONE change so that a 2.4 min block leaves feedback to score:
a 60 s baseline with 55 s seed windows instead of 2 min and 110 s.

Per subject, over the feedback period only:
- share of time each band is over its seeded threshold;
- share of time each sound is the current one;
- on-time of the sleep and movement guards;
- the largest whole-trace level as a multiple of its baseline median;
- gongs per minute for each `gong_hold`, after the host's 8 s spacing per kind.

Everyone in these recordings is awake and nobody is being trained: this
measures how often things happen at rest, not whether the guard catches
sleep or whether anyone learns.

Writes one JSON line per subject and a pooled line to stdout. Reproduces the
MEASURED ON REAL EEG figures in the protocol's header and guide:

    BURST_CORPUS=/path/to/ds003478 python tools/soundscape_rest_rates.py [sub-001 ...]

Needs scipy. Not run in CI: the recordings are not in this repository.
"""
from __future__ import annotations

import glob
import json
import os
import sys
from pathlib import Path

import numpy as np
import scipy.io as sio
from scipy import signal as sg

PROTO_REPO = Path(__file__).resolve().parents[1]
import refrain  # noqa: E402
from refrain.amp_profile import load_amp_profile  # noqa: E402
from refrain.eval_ import Evaluator  # noqa: E402
from refrain.resolver import resolve  # noqa: E402

FS = 250
CHUNK = FS // 50
BASELINE_S = 60
HOLDS_S = (1.0, 2.0, 3.0, 4.0, 5.0)
SPACING_S = 8.0
ROOT = os.environ.get("BURST_CORPUS", "")
PROTO = PROTO_REPO / "protocols/eeg/alpha_theta_soundscape.refrain"
AMP = load_amp_profile(str(Path(refrain.__file__).parent / "amp_profiles" / "q21.json"))
CHANNELS = tuple(sorted(AMP.channel_names()))
PZ = [c.upper() for c in CHANNELS].index("PZ")


def short_source() -> str:
    source = PROTO.read_text()
    for old, new in (
        ("duration = 2 min;     output_muted = true", f"duration = {BASELINE_S} s;     output_muted = true"),
        ("window = 110 s", f"window = {BASELINE_S - 5} s"),
    ):
        if old not in source:
            raise SystemExit(f"the protocol no longer contains {old!r}; update this tool")
        source = source.replace(old, new)
    return source


def eyes_closed_pz(sub: str) -> np.ndarray | None:
    """The longest eyes-closed block at Pz, conditioned, at FS. None if under 2 min."""
    base = glob.glob(f"{ROOT}/{sub}/eeg/*_eeg.set")[0]
    eeg = sio.loadmat(base, squeeze_me=True, struct_as_record=False)["EEG"]
    fs = float(eeg.srate)
    data = np.fromfile(base.replace(".set", ".fdt"), dtype="<f4").reshape(
        (int(eeg.nbchan), int(eeg.pnts)), order="F")
    names = [line.split("\t")[0].strip().upper()
             for line in open(base.replace("_eeg.set", "_channels.tsv")).read().split("\n")[1:] if line.strip()]
    x = data[names.index("PZ")].astype(float) - 0.5 * (data[names.index("M1")] + data[names.index("M2")])
    rows = [line.split("\t") for line in open(base.replace("_eeg.set", "_events.tsv")).read().split("\n")[1:]
            if line.strip()]
    marks = [(float(r[0]), r[3].startswith("Eyes Closed")) for r in rows if r[3].startswith("Eyes")]
    runs, start, last = [], None, None
    for t, closed in marks:
        if closed:
            start, last = (t if start is None else start), t
        elif start is not None:
            runs.append((start, last))
            start = None
    if start is not None:
        runs.append((start, last))
    a, b = max(runs, key=lambda r: r[1] - r[0])
    if b - a < 120:
        return None
    sos = sg.butter(4, 0.5, btype="high", fs=fs, output="sos")
    x = sg.sosfilt(sos, x, zi=sg.sosfilt_zi(sos) * x[0])[0]
    x = sg.lfilter(*sg.iirnotch(60.0, 30.0, fs=fs), x)
    return sg.resample_poly(x[int((a + 3) * fs): int(b * fs)], 1, int(fs // FS))


def replay(ir, x: np.ndarray, gong_hold_s: float | None = None):
    ev = Evaluator.live(ir, sample_rate_hz=FS, channel_names=CHANNELS, record_streams=True)
    if gong_hold_s is not None:
        # The engine takes a duration control in milliseconds.
        ev.set_control("gong_hold", gong_hold_s * 1000.0)
    ev.start()
    keep = ("alpha_envelope", "theta_envelope", "trace_level", "output/feedback_brook", "output/feedback_ocean")
    streams = {k: [] for k in keep}
    guards = {"inhibit/delta": [], "inhibit/artifact": []}
    gongs: dict[str, list[float]] = {"feedback_alpha_gong": [], "feedback_theta_gong": []}
    for k in range(0, len(x) - CHUNK + 1, CHUNK):
        chunk = np.zeros((CHUNK, len(CHANNELS)))
        chunk[:, PZ] = x[k:k + CHUNK]
        for e in ev.step_chunk(chunk):
            if e.channel in gongs:
                gongs[e.channel].append(e.timestamp_s)
        s, taps = ev.last_streams(), ev.last_taps()
        for name in keep:
            streams[name].append(np.asarray(s[name], dtype=float))
        for name in guards:
            guards[name].append(bool(taps.get(name)))
    taps = ev.last_taps()
    return ({k: np.concatenate(v) for k, v in streams.items()}, {k: np.array(v) for k, v in guards.items()},
            gongs, taps["threshold/alpha_t"], taps["threshold/theta_t"], ev.seed_report())


def spaced(times: list[float]) -> int:
    played, last = 0, -1e9
    for t in times:
        if t >= BASELINE_S and t - last >= SPACING_S:
            played, last = played + 1, t
    return played


def one(sub: str, ir) -> dict | None:
    x = eyes_closed_pz(sub)
    if x is None:
        return None
    s, guards, _, alpha_t, theta_t, seeds = replay(ir, x)
    b = BASELINE_S * FS
    fb = slice(b, None)
    minutes = (len(s["alpha_envelope"]) - b) / FS / 60
    fbg = slice(BASELINE_S * 50, None)
    base_trace = float(np.median(s["trace_level"][b - (BASELINE_S - 5) * FS:b]))
    row = {
        "sub": sub,
        "feedback_min": round(minutes, 2),
        "seeded": all(v["status"] == "seeded" for v in seeds.values()),
        "alpha_over_pct": round(100 * float((s["alpha_envelope"][fb] > alpha_t).mean()), 1),
        "theta_over_pct": round(100 * float((s["theta_envelope"][fb] > theta_t).mean()), 1),
        "ocean_current_pct": round(100 * float((s["output/feedback_ocean"][fb] > 0).mean()), 1),
        "brook_current_pct": round(100 * float((s["output/feedback_brook"][fb] > 0).mean()), 1),
        "sleep_guard_pct": round(100 * float(guards["inhibit/delta"][fbg].mean()), 2),
        "movement_guard_pct": round(100 * float(guards["inhibit/artifact"][fbg].mean()), 2),
        "trace_peak_x_baseline": round(float(s["trace_level"][fb].max()) / base_trace, 1),
        "gongs": {},
    }
    for hold in HOLDS_S:
        _, _, gongs, *_ = replay(ir, x, hold)
        row["gongs"][f"{hold:g}"] = {"alpha": spaced(gongs["feedback_alpha_gong"]),
                                     "theta": spaced(gongs["feedback_theta_gong"])}
    return row


def main(argv=None) -> int:
    if not ROOT:
        raise SystemExit("set BURST_CORPUS to the ds003478 folder")
    subs = (argv or sys.argv[1:]) or sorted(os.path.basename(p) for p in glob.glob(f"{ROOT}/sub-*"))
    ir = resolve(refrain.parse(short_source()), AMP)
    rows = [r for r in (one(sub, ir) for sub in subs) if r is not None]
    for r in rows:
        print(json.dumps(r))
    minutes = sum(r["feedback_min"] for r in rows)
    pooled = {
        "pooled": True, "subjects": len(rows), "feedback_min": round(minutes, 1),
        "gongs_per_min": {
            f"{h:g}": {
                "alpha": round(sum(r["gongs"][f"{h:g}"]["alpha"] for r in rows) / minutes, 2),
                "theta": round(sum(r["gongs"][f"{h:g}"]["theta"] for r in rows) / minutes, 2),
                "both": round(sum(sum(r["gongs"][f"{h:g}"].values()) for r in rows) / minutes, 2),
            } for h in HOLDS_S
        },
        "sleep_guard_pct_max": max(r["sleep_guard_pct"] for r in rows),
        "movement_guard_pct_max": max(r["movement_guard_pct"] for r in rows),
        "trace_peak_x_baseline": [min(r["trace_peak_x_baseline"] for r in rows),
                                  max(r["trace_peak_x_baseline"] for r in rows)],
    }
    print(json.dumps(pooled))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
