# SMR training - continuous feedback, fast reading

Companion guide for `smr_consolidated_weighted.refrain`.

## Status

- Version 1.0.0, `status = "draft"`, evidence tier `exploratory`.
- Untested in training: no one has trained on this protocol. What is
  established is signal behaviour on recordings and synthetic signals, not any
  effect of training.
- This protocol is `smr_consolidated` (1.2.0) with one difference: the SMR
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
  guard - muscle (65-100 Hz), high-beta, theta, 8-12 Hz, eye movement,
  drowsiness (off by default) - are exactly those of `smr_consolidated`; see
  that file's header for each, with its measured figures and costs.
- The guards still read their bands on the tapered design (320-340 ms), so
  they react about 120 ms after the tone.

## Session flow

As `smr_consolidated`: a muted 2-minute warm-up (which also seeds the held
limits), then `block_count` blocks of `block_len` (default 4 x 5 min) with
2-minute muted rests, and a 30 s cool-down.

## Feedback

One continuous tone (`audio_gain`), louder as SMR rises over its threshold. No
chime. Guards that cut the tone silence it; the 8-12 Hz guard and the eye guard
only pause reward credit.

## Controls

As `smr_consolidated`, except `smr_latency`: default 200 ms, range 130-600 ms,
fixed when the protocol is compiled (not live). Lower is faster and leakier
(160 ms: about 1.3x the 11 Hz leak of 200 ms); higher is slower.

## Practitioner notes

Everything in `smr_consolidated`'s header applies: check that the warm-up is
relaxed and still (it sets every held guard limit), watch for a guard that
stays on (raise its margin or limit, or switch its style to adaptive), and do
not use the eye guard's figures at frontal sites.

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
10 uV 11 Hz rhythm 0.9 uV (2.2 uV). Reward time on three recordings at default
settings: 57-61%, against 54-61% for `smr_consolidated` on the same recordings.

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

- 1.0.0 (2026-11-30): first version - `smr_consolidated` 1.2.0 with the SMR
  reading on the weighted envelope at 200 ms.
