"""Per-subject pass rates of lowbeta_up_alpha_down_volume on ds003478 (eyes open).

The protocol's own envelope chain runs over each whole recording (Cz - mean
mastoids, 250 Hz, recorder conditioning). Then, offline, the protocol's seed
rule: each line is the target_pct percentile of its smoothed envelope over
the LAST 60 s of eyes-open segment 1 (the warm-up). Pass rates are scored on
eyes-open segments 2 and 3 (the block), instantaneous checks, as the
advisor judges them. Guards are not applied (rest, no movement expected).

Writes one JSON line per subject to stdout. Reproduces the ds003478 table in
the header's AUTOPILOT section and in the protocol's .md page:

    BURST_CORPUS=/path/to/ds003478 python tools/lowbeta_rest_rates.py [sub-001 ...]

Needs mne and scipy (the BIDS loader in burst_reference.py). Not run in CI.
"""
import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

import os
PROTO_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROTO_REPO / "tools"))
import refrain  # noqa: E402
from refrain.amp_profile import load_amp_profile  # noqa: E402
from refrain.resolver import resolve  # noqa: E402
from burst_reference import load_bids_rest  # noqa: E402
from guard_replay import condition  # noqa: E402
from session_report.replay import step_through  # noqa: E402

FS = 250.0
ROOT = os.environ.get("BURST_CORPUS", "")
PROTO = PROTO_REPO / "protocols/eeg/lowbeta_up_alpha_down_volume.refrain"
AMP = load_amp_profile(str(Path(refrain.__file__).parent / "amp_profiles" / "brainbit_flex.json"))
KEEP = ["up_smooth", "alpha_smooth", "theta_slow"]
CHUNK = 50


def segments(state):
    out, i = [], 0
    while i < len(state):
        j = i
        while j < len(state) and state[j] == state[i]:
            j += 1
        out.append((int(state[i]), i, j))
        i = j
    return out


def one(sub):
    for s, x, state in load_bids_rest(ROOT, fs=FS, only=sub):
        ir = resolve(refrain.parse_file(str(PROTO)), AMP,
                     bindings={"site": "Cz", "threshold_style": "baseline"})
        chans = tuple(sorted(AMP.channel_names()))
        X = np.zeros((len(x), len(chans)))
        X[:, chans.index("Cz")] = condition(x, FS, 60.0)
        chunks = [X[k:k + CHUNK] for k in range(0, len(x) - CHUNK + 1, CHUNK)]
        res = step_through(ir, FS, chans, chunks, skip_warmup=False, keep_streams=KEEP)
        up, al, th = (res.streams[k] for k in KEEP)
        eo = [(a, b) for k, a, b in segments(state[:len(up)]) if k == 1]
        if len(eo) < 3:
            return {"sub": s, "error": "fewer than 3 eyes-open segments"}
        w0, w1 = eo[0]
        warm = slice(max(w0, w1 - int(60 * FS)), w1)
        block = np.zeros(len(up), bool)
        for a, b in eo[1:]:
            block[a:b] = True
        out = {"sub": s}
        for up_pct, al_pct in ((28, 75), (20, 60), (20, 65), (25, 60), (25, 65)):
            up_line = np.percentile(up[warm], up_pct)
            al_line = np.percentile(al[warm], al_pct)
            u = up[block] > up_line
            a = al[block] < al_line
            out[f"{100 - up_pct}/{al_pct}"] = {
                "up": float(u.mean()), "alpha": float(a.mean()), "both": float((u & a).mean()),
                "indep": float(u.mean() * a.mean()),
            }
        # drowsiness ratio: theta_slow over its warm-up median, in the last 30 s of
        # each block eyes-open segment (where the 30 s smoother is mostly eyes-open)
        med = np.median(th[warm])
        tail = np.concatenate([th[max(a, b - int(30 * FS)):b] for a, b in eo[1:]]) / med
        out["theta_ratio"] = {f"p{p}": float(np.percentile(tail, p)) for p in (50, 90, 99)}
        out["theta_over"] = {str(m): float((tail > m).mean()) for m in (1.25, 1.5)}
        return out
    return {"sub": sub, "error": "not loaded"}


if __name__ == "__main__":
    if not ROOT:
        sys.exit("set BURST_CORPUS to a BIDS root (OpenNeuro ds003478)")
    subs = [f"sub-{i:03d}" for i in range(1, 13)] if len(sys.argv) < 2 else sys.argv[1:]
    with Pool(min(6, len(subs))) as pool:
        for r in pool.imap(one, subs):
            print(json.dumps(r), flush=True)
