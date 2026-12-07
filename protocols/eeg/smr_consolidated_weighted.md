# SMR training - continuous feedback, fast reading

Companion guide for `smr_consolidated_weighted.refrain`.

## Status

- Version 1.5.0, `status = "draft"`, evidence tier `exploratory`.
- Needs Refrain 0.31 or later: `artifact_guard`, `eye_guard` and
  `drowsy_guard` are run-time switches (`boolean` controls) since 1.5.0, set
  before compiling through `settings` or live with `set_control`, not modes
  passed in `bindings`. 8 compiled programs, down from 64.
- Untested in training: no one has trained on this protocol. What is
  established is signal behaviour on recordings and synthetic signals, not any
  effect of training.
- This protocol is `smr_consolidated` (1.7.0) with one difference: the SMR
  reading uses the engine's weighted envelope design at 200 ms instead of the
  tapered design at 320 ms. Everything else is identical to
  `smr_consolidated`, and a test (`tests/test_smr_consolidated_weighted.py`)
  holds it so.

## Purpose

Train the 12-16 Hz sensorimotor rhythm (SMR) up with a tone that tracks its
amplitude continuously, the same aim as `smr_consolidated`. The faster reading
is meant to let the tone follow SMR bursts while they are happening: the
median raised-SMR stretch on the measured recordings lasted about 330 ms, so a
320 ms reading mostly reacts as a burst ends.

## Signal path and training rule

- Input: one active site (`site`, default Cz) against the amplifier's
  reference.
- SMR reading: `smr_envelope = band_envelope(band: (smr_lo_hz, smr_hi_hz),
  latency: smr_latency, kind: "weighted")`, 12-16 Hz, 200 ms.
- Threshold, reward (a de-bounce, no duration criterion), output and every
  guard - muscle (65-100 Hz), high-beta, theta, 8-10 Hz, eye movement,
  drowsiness (off by default) - are exactly those of `smr_consolidated`; see
  that file's header for each, with its measured figures and costs.
- The guards still read their bands on the tapered design (320-340 ms), so
  they react about 120 ms after the tone.

## Session flow

As `smr_consolidated`: a muted 2-minute warm-up (its last 60 s seed the held
limits), then `block_count` blocks of `block_len` (default 4 x 5 min) with
2-minute muted rests, and a 30 s cool-down.

## Feedback

One continuous tone (`audio_gain`), louder as SMR rises over its threshold,
and a chime for an SMR burst held 0.5 s, at most one per 10 s (since 1.1.0,
as `smr_consolidated` 1.3.0; the host keeps the interval). The threshold is
held from the warm-up by default. Guards that cut the tone silence it; the 8-10 Hz guard and the eye guard
only pause reward credit (and the chime).

**The 8-10 Hz guard (since 1.3.0, as `smr_consolidated` 1.5.0).** It was an
8-12 Hz guard against a rolling percentile: its band ended where SMR starts,
so a strong SMR burst leaked into it and it paused credit on the trainee's best
bursts, and a rolling 85th percentile is crossed about 15% of the time whatever
the trainee does. Now its band is 8-10 Hz (read on the weighted design at 320 ms) and, by
default, its limit is 2x its
warm-up level, held (`low_guard_margin`, `low_guard_uv`; both live). Measured
on this file through the live engine, synthetic SMR bursts: at 12.5 Hz some
guard was on 32-95% of the 4 s after a burst before the fix and 2-5% after; at
14 Hz, 8-23% before and 2-3% after. Live, one trainee at Cz, two short runs:
the guard on 16% of the time and reward 45% before, 8% and 56% after - not a
paired comparison (the earlier run used adaptive thresholds). See "The 8-10 Hz
guard" in `smr_consolidated.md`.

## Controls

As `smr_consolidated`, except `smr_latency`: default 200 ms, range 130-600 ms,
fixed when the protocol is compiled (not live). Lower is faster and leakier
(160 ms: about 1.3x the 11 Hz leak of 200 ms); higher is slower.

## Autopilot

Since 1.2.0 the same autopilot policy as `smr_consolidated` (1.4.0 on),
held identical by the same test: suggest-only, `smr_reward_pct` in the
adaptive style and `smr_threshold_uv` in the baseline style, a 50-75% target,
and a ceiling and message for every guard: 15% each since 1.3.0 (the 8-12 Hz
guard had 25% in 1.2.0, when it was on about 15% of the time by design). See
"Autopilot" in `smr_consolidated.md`.

## Practitioner notes

- **A held guard can latch, and does not recover on its own.** Each guard's
  limit is set once, from the last minute of the warm-up. If that band's
  background steps up afterwards and stays up - tension the trainee did not
  have while sitting quietly, a shifted electrode, a cable near a power
  supply - the guard keeps cutting the tone for the rest of the session, with
  the artifact indicator on. How much (muscle guard, synthetic test): a 1.4x
  rise silences the tone about a third of the time, 1.5x about half (55%),
  2x almost all of it (98%).

  What to do when the tone keeps cutting out with the artifact indicator on:
  1. Check the jaw (unclenched, teeth apart), the forehead and brow
     (relaxed), and the electrode contact (seated, cable still).
  2. If the tone is still silent more than about a third of the time a minute
     later, either restart the session so the warm-up is taken again with the
     trainee settled, or set that guard to the adaptive style for the rest of
     the session (`emg_guard_style` for muscle, `guard_style` for the
     others). Raising its margin (muscle: to 2.0) also releases it.

  The default stays held, because an adaptive muscle guard re-centres within
  seconds and forgives sustained tension. Every figure here used a 60 Hz
  mains notch; in 50 Hz regions the muscle guard is unmeasured.
- **A noisy or tense warm-up loosens every limit.** If the last minute of
  the warm-up included electrode settling or tension, the held limits are set
  high and the guards fire less for the whole session.
- **If the warm-up is skipped**, the limits fall back to their written
  defaults. The eye guard then sits at 11 uV, a fixed limit measured live at
  28-59% on-time; the muscle and theta limits become very loose. Always run
  the warm-up.

The rest of `smr_consolidated`'s notes apply too; do not use the eye guard's
figures at frontal sites.

The known limits are the same as `smr_consolidated` (see its guide): the eye
guard pauses credit but does not hold the tone through a blink; it is not
suitable at frontal sites; the drowsiness guard is off by default and tuned on
one session; and the muscle guard catches bursts and strong sustained tension
but lets most of a mild steady clench (1.5x its relaxed level) through.
`tools/guard_replay.py` replays recorder sessions through this file as it does
through `smr_consolidated`.

## Recorded data and review

Save the raw input and the engine's streams (`smr_envelope`, `smr_t`,
`reward.event.holds`, `output/audio_gain`, every `inhibit/*`) as for
`smr_consolidated`. Reward time and tone time are signal measures, not
outcomes.

## Provenance

| Element | Origin | What the citation supports | Local adaptation |
| --- | --- | --- | --- |
| Training SMR up with a feedback tone | Sterman M.B., operant conditioning of the sensorimotor rhythm (as cited in `meta.citation`) | That SMR can be operantly trained | Band 12-16 Hz, continuous tone, no duration criterion |
| Weighted 200 ms envelope | Local design (engine `band_envelope(kind: "weighted")`) | Nothing in the literature; measured locally (below) | Chosen on recordings against a zero-phase reference |
| Guards, limits, session | Local design, inherited from `smr_consolidated` | See that file | Unchanged here |

Measured on seven BrainBit Flex Cz recordings (about 100 min), 12-16 Hz,
median over recordings: match to a zero-phase reference 0.949 (tapered 320 ms:
0.869), share of each SMR burst with the tone on 47% (30%), reading for a
10 uV 11 Hz rhythm 0.9 uV (2.2 uV).

Reward held at default settings, on the same seven recordings, measured on
2026-11-30 with `tools/guard_replay.py` (not reproducible from this
repository): 57-65% of block time, against 58-61% for `smr_consolidated`. Tone
time, interruptions and guard on-time are identical to `smr_consolidated`'s
(the guards are the same blocks). These figures predate the 8-10 Hz guard
(1.3.0) and need a re-run with it.

## Evidence limits

These figures describe how well the reading follows the signal on seven
recordings from one headset. They say nothing about learning or any effect of
training. A detector or implementation test passing does not establish a
benefit.

## References

- Sterman M.B., operant conditioning of the sensorimotor rhythm (citation as
  given in the protocol's `meta.citation`; no stable link is recorded in this
  library).

## Revision history

- 1.5.0: follows `smr_consolidated` 1.7.0 - the three guard switches are
  `boolean` controls instead of modes (Refrain 0.31). See `CHANGELOG.md`.
- 1.4.0 (2026-12-04): follows `smr_consolidated` 1.6.0 - autopilot applies
  itself when Autopilot is on.
- 1.3.0 (2026-12-04): follows `smr_consolidated` 1.5.0 - the 8-12 Hz guard
  becomes the 8-10 Hz guard, its limit held from the warm-up in baseline guard
  style; autopilot's ceiling for it 25% -> 15%.
- 1.2.0 (2026-12-04): follows `smr_consolidated` 1.4.0 - its autopilot
  policy, suggest-only.
- 1.1.0 (2026-12-03): follows `smr_consolidated` 1.3.0 - thresholds held from
  the warm-up by default; a chime for an SMR burst held 0.5 s, at most one per
  10 s (host-enforced).
- 1.0.0 (2026-11-30): first version - `smr_consolidated` 1.2.0 with the SMR
  reading on the weighted envelope at 200 ms.
