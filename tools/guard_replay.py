"""Replay recorder sessions through protocols at their defaults and print the guard tables.

Reproduces the seven-recording tables in the headers of `smr_consolidated`
and `theta_down` (tone time, interruptions, guard on-time, reward held) and
their injected-noise muscle figures (bursts and sustained tension caught),
GIVEN the recordings. Any protocol can be replayed; the envelope-accuracy
figures in `smr_consolidated_weighted` are not produced here.
No recording ships in this repository, so the figures cannot be regenerated
without them.

    python tools/guard_replay.py SESSIONS_DIR protocols/eeg/theta_down.refrain \\
        [protocols/eeg/smr_consolidated.refrain ...] [options]

`SESSIONS_DIR` is a recorder session folder (raw.xdf + feedback-session.json)
or a folder of them, searched recursively. Each recording is reported BY
POSITION in sorted path order, never by folder name, because a folder name
can identify a person.

What each recording goes through, matching the host:
- the recorded raw EEG, high-passed causally at 0.5 Hz (4th-order
  Butterworth, primed at the first sample) and notched at `--mains` Hz
  (`iirnotch`, Q 30), as the recorder conditions the engine's input;
- the protocol resolved against the session's amp profile and its recorded
  site ONLY - every other control at its default (this asks what the protocol
  does on that EEG, not what the live session did; logged control changes and
  pauses are not followed);
- stepped in 20 ms chunks, so inhibit taps are read at 20 ms, on the
  evaluator's "auto" backend - Rust whenever the refrain_core wheel is
  installed, which is what a recorder session runs.

Scored over block time: samples in a run phase that is not output-muted.

Options:
    --mains HZ              notch frequency, default 60
    --min-minutes M         skip recordings shorter than this, default 4
    --trim POS=SECONDS      use only the first SECONDS of recording POS (1-based;
                            repeatable), e.g. where the person moved or paused
    --muscle-bursts         also inject 0.5 s of 8 uV rms 70-90 Hz noise every
                            10 s from 150 s to the end, and report how many
                            bursts cut the tone (any `output/audio_gain` == 0
                            within 0.7 s of onset; bursts outside block time,
                            or whose window leaves it, are not scored)
    --muscle-sustained LIFT also inject 60 s of 70-90 Hz noise from 200 s, sized
                            so the smoothed 65-100 Hz level reaches LIFT x its
                            block-time median (added in quadrature), and report
                            the tone-silent share over the minute and per 10 s
                            (repeatable)
    --set NAME=VALUE        override a control before start (repeatable;
                            durations in seconds; a mode by name, e.g.
                            emg_guard_style=adaptive, is bound when the
                            protocol is resolved; an on/off switch, e.g.
                            artifact_guard=off, is a compile-time setting
                            since refrain 0.31)

Not run in CI: needs the recordings.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import numpy as np
from scipy import signal as sg

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import refrain  # noqa: E402
from refrain.resolver import resolve  # noqa: E402
from session_report.replay import step_through  # noqa: E402
from session_report.session import _amp_for, _switch_value, load_session  # noqa: E402

CHUNK = 5            # samples: 20 ms at 250 Hz
GUARDS = ("emg", "hbeta", "theta", "low", "eye", "drowsy")


def condition(x: np.ndarray, fs: float, mains: float) -> np.ndarray:
    """The host's engine-input conditioning: causal 0.5 Hz high-pass, mains notch."""
    sos = sg.butter(4, 0.5 / (fs / 2), "high", output="sos")
    y, _ = sg.sosfilt(sos, x, zi=sg.sosfilt_zi(sos) * x[0])
    b, a = sg.iirnotch(mains, 30, fs)
    y, _ = sg.lfilter(b, a, y, zi=sg.lfilter_zi(b, a) * y[0])
    return y


def band_noise(n: int, rms: float, fs: float, seed: int) -> np.ndarray:
    sos = sg.butter(4, [70, 90], "band", fs=fs, output="sos")
    y = sg.sosfilt(sos, np.random.default_rng(seed).standard_normal(n + 2000))[2000:]
    return y / np.sqrt(np.mean(y ** 2)) * rms


def _value(text: str) -> float | str:
    """A number for a numeric control, the text itself for a mode."""
    try:
        return float(text)
    except ValueError:
        return text


def find_sessions(root: Path) -> list[Path]:
    if (root / "raw.xdf").exists():
        return [root]
    # os.walk with followlinks, so a corpus kept as a folder of links works.
    found = [Path(d) for d, _, files in os.walk(root, followlinks=True)
             if "raw.xdf" in files and "feedback-session.json" in files]
    return sorted(found)


def runs(mask: np.ndarray) -> np.ndarray:
    d = np.diff(np.r_[0, mask.astype(int), 0])
    return np.flatnonzero(d == -1) - np.flatnonzero(d == 1)


def replay(ir, fs, chans, site_index, x, settings: dict):
    X = np.zeros((len(x), len(chans)))
    X[:, site_index] = x
    chunks = [X[k: k + CHUNK] for k in range(0, len(x) - CHUNK + 1, CHUNK)]

    def before(k, ev):
        if k == 0:
            for name, value in settings.items():
                ev.set_control(name, value)

    res = step_through(ir, fs, chans, chunks, skip_warmup=False, on_before_chunk=before)
    n = len(res.streams["output/audio_gain"])
    per_chunk = lambda key: np.repeat([float(bool(t.get(key, 0))) for t in res.taps_per_chunk], CHUNK)[:n]
    block = (per_chunk("phase/output_muted") < 0.5) & (np.arange(n) >= int(120 * fs))
    return res, block, per_chunk


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sessions", type=Path)
    ap.add_argument("protocols", type=Path, nargs="+")
    ap.add_argument("--mains", type=float, default=60.0)
    ap.add_argument("--min-minutes", type=float, default=4.0)
    ap.add_argument("--trim", action="append", default=[])
    ap.add_argument("--muscle-bursts", action="store_true")
    ap.add_argument("--muscle-sustained", type=float, action="append", default=[])
    ap.add_argument("--set", action="append", default=[])
    a = ap.parse_args(argv)
    trims = {int(k): float(v) for k, v in (t.split("=") for t in a.trim)}
    given = {k: _value(v) for k, v in (s.split("=") for s in a.set)}
    # a mode is chosen when the protocol is resolved; a number is set before start
    modes = {k: v for k, v in given.items() if isinstance(v, str)}
    settings = {k: v for k, v in given.items() if not isinstance(v, str)}

    for proto in a.protocols:
        print(f"\n== {proto.name} (defaults{', ' + str(given) if given else ''})")
        for pos, folder in enumerate(find_sessions(a.sessions), start=1):
            session = load_session(folder)
            fs = session.fs
            raw = np.concatenate(session.chunks)[:, 0]
            if pos in trims:
                raw = raw[: int(trims[pos] * fs)]
            if len(raw) < a.min_minutes * 60 * fs:
                continue
            x = condition(raw, fs, a.mains)
            amp = _amp_for(session)
            place = dict(session.meta.get("placements", {}))
            ast = refrain.parse_file(str(proto))
            # An on/off guard is a `boolean` switch (refrain >= 0.31): a setting, not a binding.
            kinds = {n: c.type_kind for n, c in resolve(ast, amp, bindings=place or None).controls.items()}
            switches = {k: _switch_value(k, v) for k, v in modes.items() if kinds.get(k) == "boolean"}
            bindings = {**place, **{k: v for k, v in modes.items() if k not in switches}}
            ir = resolve(ast, amp, bindings=bindings or None, **({"settings": switches} if switches else {}))
            chans = tuple(sorted(amp.channel_names()))
            site = (bindings.get("site") or "Cz").upper()
            site_index = [c.upper() for c in chans].index(site)

            res, block, tap = replay(ir, fs, chans, site_index, x, settings)
            g = res.streams["output/audio_gain"]
            mins = block.sum() / fs / 60
            cuts = runs((g == 0) & block)
            held = res.streams.get("reward.event.holds")
            line = (f"  rec {pos}: {len(x) / fs / 60:.1f} min | tone on {100 * (g[block] > 0).mean():.0f}%"
                    f" | interruptions {len(cuts) / mins:.1f}/min"
                    f" | longest {cuts.max() / fs if len(cuts) else 0:.1f} s")
            if held is not None:
                line += f" | reward held {100 * (held[block] > 0.5).mean():.0f}%"
            on = [f"{name} {100 * tap(f'inhibit/{name}')[block].mean():.1f}%"
                  for name in GUARDS if f"inhibit/{name}" in res.taps_per_chunk[-1]]
            print(line + " | on: " + ", ".join(on))

            if a.muscle_bursts:
                xb = x.copy()
                starts = list(np.arange(150, len(x) / fs - 1, 10))
                for i, t0 in enumerate(starts):
                    s0 = int(t0 * fs)
                    xb[s0: s0 + int(0.5 * fs)] += band_noise(int(0.5 * fs), 8.0, fs, i)
                gb = replay(ir, fs, chans, site_index, xb, settings)[0].streams["output/audio_gain"]
                n = caught = 0
                for t0 in starts:
                    s0, s1 = int(t0 * fs), int((t0 + 0.7) * fs)
                    if s1 >= len(block) or not (block[s0] and block[s1]):
                        continue
                    n += 1
                    caught += bool((gb[s0:s1] == 0).any())
                print(f"           muscle bursts cut the tone: {caught}/{n}")
            for lift in a.muscle_sustained:
                if "emg_smooth" not in res.streams:
                    print("           (no emg_smooth stream: sustained muscle injection skipped)")
                    break
                base = np.median(res.streams["emg_smooth"][block])
                xs = x.copy()
                s0 = int(200 * fs)
                xs[s0: s0 + int(60 * fs)] += band_noise(int(60 * fs), base * np.sqrt(lift ** 2 - 1), fs, 99)
                gs = replay(ir, fs, chans, site_index, xs, settings)[0].streams["output/audio_gain"]
                per = [round(100 * (gs[s0 + i * int(10 * fs): s0 + (i + 1) * int(10 * fs)] == 0).mean())
                       for i in range(6)]
                print(f"           sustained muscle at {lift:g}x relaxed, tone silent {np.mean(per):.0f}%"
                      f" (per 10 s: {per})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
