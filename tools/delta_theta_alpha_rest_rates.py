"""Rates of delta_theta_alpha_soundscape on real eyes-closed rest (OpenNeuro ds003478).

The same recordings, conditioning and shortened baseline as
`soundscape_rest_rates.py` (which this imports): for every subject whose
longest eyes-closed block runs at least two minutes, Pz minus the mean of the
mastoids at 250 Hz, replayed with a 60 s baseline and 55 s seed windows
instead of 2 min and 110 s so that a 2.4 min block leaves feedback to score.

Per subject, over the feedback period only:
- the four seeded lines, and where the ceiling sat in the baseline;
- share of time each band is over its threshold, delta is over its ceiling,
  delta is in its window, and all three hold together (with what three
  unrelated bands at the same rates would give);
- share of time each sound is the current one;
- the guards: on-time. The drift guard ships switched off, so the per-subject
  rows show it at zero; the pooled drift rows switch it on to measure how often
  it trips and how long the sound is held once its 3 s release is counted;
- gongs per minute, after the host's 8 s spacing per kind;
- what the autopilot advisor says at the end of the block. The blocks hold
  82 s of feedback and the protocol watches for two clean minutes, so for
  this one field the watch is shortened to 60 s: it shows which way the
  first move would go, not when a session would see it.

Pooled: gongs per minute for each `gong_hold`; the ceiling at 2, 2.5 and 3
times the baseline median; the drift limit at 3, 4 and 5 times.

Everyone in these recordings is awake and nobody is being trained. A 55 s
baseline is short for a band half a hertz wide, and 82 s of feedback per
person is very little: this shows how often things happen at rest. It does
not show that the ceiling catches sleep, that the drift guard catches eye
movement, or that anyone learns anything.

    BURST_CORPUS=/path/to/ds003478 python tools/delta_theta_alpha_rest_rates.py [sub-001 ...]

With `--noise` it needs no recordings: it replays four runs of 1/f noise,
which has no rhythm in it, through the same measurement (the same 60 s
baseline, then the protocol's full 15 minutes of feedback). The lines are
percentiles of the signal's own baseline, so noise passes them too; this is
the rate the resting figures have to be read against.

    python tools/delta_theta_alpha_rest_rates.py --noise

Needs scipy. Not run in CI: the recordings are not in this repository.
"""
from __future__ import annotations

import glob
import json
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import soundscape_rest_rates as rest  # noqa: E402

import refrain  # noqa: E402
from refrain.eval_ import Evaluator  # noqa: E402
from refrain.resolver import resolve  # noqa: E402

FS, CHUNK, BASELINE_S = rest.FS, rest.CHUNK, rest.BASELINE_S
PROTO = rest.PROTO_REPO / "protocols/eeg/delta_theta_alpha_soundscape.refrain"
HOLDS_S = (0.5, 1.0, 1.5, 2.0, 3.0)
CEILINGS = ("2.0", "2.5", "3.0")
DRIFTS = ("3.0", "4.0", "5.0")
DRIFT_RELEASE_S = 3.0
CEILING_SEED = 'from = "delta_envelope"; window = 110 s; scale = 2.5;'
DRIFT_SEED = 'from = "drift_level"; window = 110 s; scale = 4.0;'
WATCH = "watch         = 2 min"
ADVICE_WATCH_S = 60
STREAMS = ("alpha_envelope", "theta_envelope", "delta_envelope",
           "output/feedback_brook", "output/feedback_ocean", "output/feedback_deep")
GUARDS = ("inhibit/delta_high", "inhibit/artifact", "inhibit/drift")
GONGS = ("feedback_pair_gong", "feedback_stack_gong")


def compiled(ceiling: str = "2.5", drift: str = "4.0", drift_guard: bool = False):
    """The protocol as shipped (drift guard off) unless `drift_guard` switches it on."""
    source = PROTO.read_text()
    for old, new in (
        (CEILING_SEED, CEILING_SEED.replace("2.5", ceiling)),
        (DRIFT_SEED, DRIFT_SEED.replace("4.0", drift)),
        (f"hold(release: {DRIFT_RELEASE_S:g} s)", f"hold(release: {DRIFT_RELEASE_S:g} s)"),   # must match
        (WATCH, f"watch         = {ADVICE_WATCH_S} s"),
        ("duration = 2 min;     output_muted = true", f"duration = {BASELINE_S} s;     output_muted = true"),
        ("window = 110 s", f"window = {BASELINE_S - 5} s"),
    ):
        if old not in source:
            raise SystemExit(f"the protocol no longer contains {old!r}; update this tool")
        source = source.replace(old, new)
    return resolve(refrain.parse(source), rest.AMP, settings={"drift_guard": drift_guard})


def replay(ir, x: np.ndarray, gong_hold_s: float | None = None):
    ev = Evaluator.live(ir, sample_rate_hz=FS, channel_names=rest.CHANNELS, record_streams=True)
    if gong_hold_s is not None:
        ev.set_control("gong_hold", gong_hold_s * 1000.0)   # the engine takes milliseconds
    ev.start()
    streams = {k: [] for k in STREAMS}
    guards = {k: [] for k in GUARDS}
    gongs: dict[str, list[float]] = {k: [] for k in GONGS}
    for k in range(0, len(x) - CHUNK + 1, CHUNK):
        chunk = np.zeros((CHUNK, len(rest.CHANNELS)))
        chunk[:, rest.PZ] = x[k:k + CHUNK]
        for e in ev.step_chunk(chunk):
            if e.channel in gongs:
                gongs[e.channel].append(e.timestamp_s)
        s, taps = ev.last_streams(), ev.last_taps()
        for name in STREAMS:
            streams[name].append(np.asarray(s[name], dtype=float))
        for name in GUARDS:
            guards[name].append(bool(taps.get(name)))
    taps = ev.last_taps()
    lines = {k: float(taps[f"threshold/{k}_t"]) for k in ("alpha", "theta", "delta", "delta_ceiling")}
    return ({k: np.concatenate(v) for k, v in streams.items()}, {k: np.array(v) for k, v in guards.items()},
            gongs, lines, ev.seed_report(), ev.advice())


def said(advice: dict) -> dict:
    """The advisor's verdict, cut down to what it would do."""
    out = {"state": advice["state"], "reason": advice["reason"]}
    evidence = advice.get("evidence") or {}
    if evidence.get("reward_rate") is not None:
        out["reward_pct"] = round(100 * evidence["reward_rate"], 1)
    if advice.get("limiter"):
        out["limiter"] = advice["limiter"]["check"]
    if advice.get("control"):
        out["move"] = f'{advice["control"]["name"]} {advice["control"]["direction"]}'
    return out


def pct(mask) -> float:
    return round(100 * float(np.mean(mask)), 1)


def held(tap: np.ndarray, release_s: float) -> np.ndarray:
    """The guard's on-time with its release counted: on, plus `release_s` after each trip."""
    out, last, n = tap.copy(), -10**9, int(release_s * FS / CHUNK)
    for i, on in enumerate(tap):
        if on:
            last = i
        elif i - last <= n:
            out[i] = True
    return out


def measure(ir, x: np.ndarray) -> dict:
    s, guards, gongs, lines, seeds, advice = replay(ir, x)
    b = BASELINE_S * FS
    fb, fbg = slice(b, None), slice(BASELINE_S * FS // CHUNK, None)
    minutes = (len(s["alpha_envelope"]) - b) / FS / 60
    alpha = s["alpha_envelope"][fb] > lines["alpha"]
    theta = s["theta_envelope"][fb] > lines["theta"]
    delta = s["delta_envelope"][fb] > lines["delta"]
    under = s["delta_envelope"][fb] < lines["delta_ceiling"]
    drift = guards["inhibit/drift"][fbg]
    # The rectified drift level ripples, so one event crosses the limit several
    # times: a trip is a crossing more than a second after the last time over.
    on = np.flatnonzero(drift)
    trips = 0 if not len(on) else 1 + int((np.diff(on) > FS / CHUNK).sum())
    return {
        "feedback_min": round(minutes, 2),
        "seeded": all(v["status"] == "seeded" for v in seeds.values()),
        "lines_uv": {k: round(v, 2) for k, v in lines.items()},
        "ceiling_percentile_of_baseline": pct(s["delta_envelope"][b - (BASELINE_S - 5) * FS:b] < lines["delta_ceiling"]),
        "alpha_over_pct": pct(alpha), "theta_over_pct": pct(theta), "delta_over_pct": pct(delta),
        "delta_over_ceiling_pct": pct(~under), "delta_in_window_pct": pct(delta & under),
        "all_three_pct": pct(alpha & theta & delta & under),
        "all_three_if_unrelated_pct": round(float(np.mean(alpha) * np.mean(theta) * np.mean(delta & under)) * 100, 1),
        "brook_current_pct": pct(s["output/feedback_brook"][fb] > 0),
        "ocean_current_pct": pct(s["output/feedback_ocean"][fb] > 0),
        "deep_current_pct": pct(s["output/feedback_deep"][fb] > 0),
        "delta_high_guard_pct": pct(guards["inhibit/delta_high"][fbg]),
        "movement_guard_pct": pct(guards["inhibit/artifact"][fbg]),
        "drift_guard_pct": pct(drift),
        "drift_trips_per_min": round(trips / minutes, 1),
        "drift_held_pct": pct(held(drift, DRIFT_RELEASE_S)),
        "gongs": {k: rest.spaced(v) for k, v in gongs.items()},
        f"advice_with_{ADVICE_WATCH_S}s_watch": said(advice),
    }


def span(rows: list[dict], key: str) -> list[float]:
    return [min(r[key] for r in rows), max(r[key] for r in rows)]


def pink(seconds: float, seed: int, rms_uv: float = 10.0) -> np.ndarray:
    """1/f noise: random phases, no rhythm at any frequency."""
    rng = np.random.default_rng(seed)
    n = int(seconds * FS)
    f = np.fft.rfftfreq(n, 1 / FS)
    spectrum = rng.normal(size=f.size) + 1j * rng.normal(size=f.size)
    spectrum[1:] /= np.sqrt(f[1:])
    spectrum[0] = 0
    x = np.fft.irfft(spectrum, n)
    return rms_uv * x / x.std()


def noise() -> int:
    ir = compiled()
    rows = []
    for seed in range(4):
        row = measure(ir, pink(BASELINE_S + 15 * 60, seed))
        row["gongs_per_min"] = round(sum(row["gongs"].values()) / row["feedback_min"], 2)
        rows.append({"noise_seed": seed, **row})
        print(json.dumps(rows[-1]), flush=True)
    print(json.dumps({"pooled": True, "noise_runs": len(rows),
                      **{k: span(rows, k) for k in ("all_three_pct", "gongs_per_min", "delta_over_ceiling_pct",
                                                   "delta_high_guard_pct", "drift_held_pct")}}))
    return 0


def main(argv=None) -> int:
    if "--noise" in (argv or sys.argv[1:]):
        return noise()
    if not rest.ROOT:
        raise SystemExit("set BURST_CORPUS to the ds003478 folder")
    subs = (argv or sys.argv[1:]) or sorted(os.path.basename(p) for p in glob.glob(f"{rest.ROOT}/sub-*"))
    data = {sub: x for sub in subs if (x := rest.eyes_closed_pz(sub)) is not None}
    ir = compiled()
    rows = []
    for sub, x in data.items():
        rows.append({"sub": sub, **measure(ir, x)})
        print(json.dumps(rows[-1]), flush=True)
    minutes = sum(r["feedback_min"] for r in rows)
    pooled = {"pooled": True, "subjects": len(rows), "feedback_min": round(minutes, 1), "gongs_per_min": {}}
    for hold in HOLDS_S:
        n = {k: 0 for k in GONGS}
        for x in data.values():
            for k, v in replay(ir, x, hold)[2].items():
                n[k] += rest.spaced(v)
        pooled["gongs_per_min"][f"{hold:g}"] = {
            "pair": round(n["feedback_pair_gong"] / minutes, 2), "stack": round(n["feedback_stack_gong"] / minutes, 2),
            "both": round(sum(n.values()) / minutes, 2), "counted": sum(n.values())}
    pooled["ceiling_x_median"] = {}
    for scale in CEILINGS:
        r = rows if scale == "2.5" else [measure(compiled(ceiling=scale), x) for x in data.values()]
        pooled["ceiling_x_median"][scale] = {
            "delta_over_ceiling_pct": span(r, "delta_over_ceiling_pct"),
            "delta_high_guard_pct_max": max(x["delta_high_guard_pct"] for x in r),
            "delta_in_window_pct": span(r, "delta_in_window_pct")}
    pooled["drift_x_median"] = {}
    for scale in DRIFTS:
        # The drift guard ships switched off; these rows switch it on to measure it.
        r = [measure(compiled(drift=scale, drift_guard=True), x) for x in data.values()]
        pooled["drift_x_median"][scale] = {"trips_per_min": span(r, "drift_trips_per_min"),
                                           "held_pct": span(r, "drift_held_pct")}
    for key in ("all_three_pct", "brook_current_pct", "ocean_current_pct", "deep_current_pct",
                "alpha_over_pct", "theta_over_pct", "delta_over_pct"):
        pooled[key] = span(rows, key)
    print(json.dumps(pooled))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
