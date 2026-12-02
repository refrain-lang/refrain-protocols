# SMR training - continuous feedback, fast reading

Companion guide for `smr_consolidated_weighted.refrain`.

## Status

- Version 1.1.0, `status = "draft"`, evidence tier `exploratory`.
- Needs Refrain 0.29 or later (the eye guard's hold). A host on an older
  engine cannot load it.
- Untested in training: no one has trained on this protocol. What is
  established is signal behaviour on recordings and synthetic signals, not any
  effect of training.
- This protocol is `smr_consolidated` (1.3.0) with one difference: the SMR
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

**Do not use this protocol at a frontal site (Fz, F3, F4, Fp1, Fp2).** Since
version 1.1.0 the eye guard holds the tone still while it is on, where before it
only paused reward credit. Near the eyes that guard was measured on 91-100% of
the time, so at a frontal site the tone would stand still for a large part of
the session and carry little feedback. Nothing in the protocol checks the
site or stops this. It is for sensorimotor sites (Cz, C3, C4).

## Signal path and training rule

- Input: one active site (`site`, default Cz) against the amplifier's
  reference.
- SMR reading: `smr_envelope = band_envelope(band: (smr_lo_hz, smr_hi_hz),
  latency: smr_latency, kind: "weighted")`, 12-16 Hz, 200 ms.
- Threshold, reward (a de-bounce, no duration criterion), output and every
  guard - muscle (65-100 Hz), high-beta, theta, 8-12 Hz, eye movement,
  drowsiness (off by default) - are exactly those of `smr_consolidated`; see
  that file's header for each, with its measured figures and costs.
- The guards still read their bands on the tapered design (320-340 ms), so
  they react about 120 ms after the tone.

## Session flow

As `smr_consolidated`: a muted 2-minute warm-up (its last 60 s seed the held
limits), then `block_count` blocks of `block_len` (default 4 x 5 min) with
2-minute muted rests, and a 30 s cool-down.

## Feedback

One continuous tone (`audio_gain`), louder as SMR rises over its threshold. No
chime. Guards that cut the tone silence it; the 8-12 Hz guard only pauses
reward credit.

Since 1.1.0 a blink no longer cuts the tone. The eye guard holds the tone at
the level it had while it is on and for 200 ms after, and the theta guard
stands down meanwhile, exactly as in `smr_consolidated` 1.3.0; that guide's
table ("What a blink sounds like, before and after") applies here figure for
figure for silence, time held, a real theta rise and the 2 s cap on one eye
event (re-measured on this file; the guards are the same blocks). Before, a
100 uV blink cut the tone for 484 ms on the steady test signal and in 12 of
20 runs on an ordinary contact; now in none.

One thing is different here. The fast SMR reading reacts to the very start of
a blink, before the eye guard has risen, so the level the hold keeps has
already moved a little, and it is then played for the length of the hold
(about a second). Synthetic blinks:

| Blink | How far the held tone sits from its pre-blink level, this file | `smr_consolidated` (320 ms reading) |
| --- | --- | --- |
| 100 uV, steady test signal | 0.035 (tested) | 0.008 |
| 200 uV, steady test signal | 0.086 (tested) | 0.008 |
| 100 uV, ordinary contact, blink-caused (median / worst of 20) | 0.041 / 0.056 | 0.004 / 0.021 |
| 200 uV, ordinary contact | 0.091 / 0.121 | 0.003 / 0.006 |

## Controls

As `smr_consolidated`, except `smr_latency`: default 200 ms, range 130-600 ms,
fixed when the protocol is compiled (not live). Lower is faster and leakier
(160 ms: about 1.3x the 11 Hz leak of 200 ms); higher is slower.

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

The rest of `smr_consolidated`'s notes apply too, including what to do if
the tone seems stuck.

The known limits are the same as `smr_consolidated` (see its guide): the tone
stands still for about a second per blink; slow activity that hovers around
the eye guard's limit can hold the tone a large share of the time; at a
frontal site the tone would stand still for much of the session; the
drowsiness guard is off by default and tuned on
one session; and the muscle guard catches bursts and strong sustained tension
but lets most of a mild steady clench (1.5x its relaxed level) through.
`tools/guard_replay.py` replays recorder sessions through this file as it does
through `smr_consolidated`.

## Recorded data and review

Save the raw input and the engine's streams (`smr_envelope`, `smr_t`,
`reward.event.holds`, `output/audio_gain`, every `inhibit/*`, the `held` tap)
as for `smr_consolidated`. Reward time and tone time are signal measures, not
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
(the guards are the same blocks).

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

- 1.1.0 (2026-12-02): the eye guard holds the tone through a blink and the
  theta guard stands down while it does, as in `smr_consolidated` 1.3.0.
  Needs Refrain 0.29.
- 1.0.0 (2026-11-30): first version - `smr_consolidated` 1.2.0 with the SMR
  reading on the weighted envelope at 200 ms.
