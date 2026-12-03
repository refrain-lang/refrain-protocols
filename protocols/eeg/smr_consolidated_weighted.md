# SMR training - continuous feedback, fast reading

Companion guide for `smr_consolidated_weighted.refrain`.

## Status

- Version 1.1.0, `status = "draft"`, evidence tier `exploratory`.
- Needs Refrain 0.28 or later (the session's repeating blocks). A host on
  an older engine cannot load it.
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

As `smr_consolidated`: a muted 2-minute warm-up (its last 60 s seed the held
limits), then `block_count` blocks of `block_len` (default 4 x 5 min) with
2-minute muted rests, and a 30 s cool-down.

## Feedback

One continuous tone (`audio_gain`), louder as SMR rises over its threshold. By
default no chime; an optional one can mark SMR bursts (see "The optional
burst chime" below). Guards that cut the tone silence it; the 8-12 Hz guard and the eye guard
only pause reward credit.

### The optional burst chime (`burst_chime`, off by default)

Turned on, it adds a second sound to the tone: one chime when an SMR burst
begins. It is off by default because, on the recordings measured, it mostly
sounds after its burst has ended and fires almost as often on noise (below).

What counts as a burst is the definition `smr_burst` uses: the SMR reading is
over 2.5 times the trainee's own running median, and at least as large as the
8-12 Hz reading beside it (so a real 12-16 Hz peak, not the edge of a larger
8-12 Hz one). One long burst gives one chime: it re-arms only after the burst
has been gone for 300 ms. The chime never sounds while a guard has silenced
the tone (tested). It changes nothing else: the tone, the guards and the
reward-time figure are identical with it on and off (tested), and the chimes
are an extra count. A host sees them as events on the `audio_chime` channel.

Measured on seven recordings (63 minutes of training time, replayed
read-only; not reproducible from this repository) and on synthetic signals:

| | 200 ms reading (`smr_consolidated_weighted`) | 320 ms reading (`smr_consolidated`) |
| --- | --- | --- |
| Chimes a minute (range over recordings) | 7.2 (3.3-9.4) | 7.5 (3.8-9.6) |
| Same rule on noise with the same spectrum | 5.3 | 5.5 |
| Bursts in the recordings (signal over 2.5x its median, found offline) | 13.4 a minute, median 144 ms long | the same |
| Share of those bursts the chime catches | 48% | 46% |
| Chime after the burst started (median; middle half) | 208 ms; 188-240 | 324 ms; 292-356 |
| Burst still going when the chime sounds | 29% | 19% |
| Synthetic burst that switches on abruptly: chime after onset | 108 ms | 240 ms |
| Chimes just after a guard's silence ends (share; chance) | 9.1%; 6.3% | 8.5%; 6.3% |

The delays do not include the time the sound takes to reach the ear
(estimated 90-130 ms, not measured).

What to take from that:

- **The chime usually comes after its burst has ended.** These bursts are
  short (half of them under 0.15 s), shorter than either reading's delay.
  With the 200 ms reading about three in ten are still going when the chime
  sounds; with the 320 ms reading two in ten, and only 9% of all bursts last
  320 ms at all. **The 320 ms file cannot deliver the chime inside a typical
  burst.**
- **Most chimes are not specific to brain rhythms.** Noise with the same
  spectrum sets off about five of the seven a minute.
- **No setting fixes both.** Raising the bar (`burst_ratio` 3.0) makes the
  chime specific - about 3-4 a minute against 1-2 on noise - but rarer and
  later within its burst (three to four in ten still going). A faster reading
  (130 ms) with a lower bar (2.0) catches six in ten bursts while they are
  still going, at 23 chimes a minute, no more than noise gives. Nothing tried
  reaches both twice the noise rate and half the bursts still going.
- **About seven chimes a minute** at the defaults, one every four to five
  seconds.
- **Blinks do not set it off;** a blink every 3 s lowered the chime rate in a
  synthetic test. Muscle bursts add a few chimes just after their silence
  ends.
- **Nobody has heard it,** and no one has trained with it.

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
`reward.event.holds`, `output/audio_gain`, every `inhibit/*`, and the
`audio_chime` events if the chime is on) as for `smr_consolidated`. The number
of chimes is a count of its own; reward time is still measured on the
continuous signal. Reward time and tone time are signal measures, not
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
- Ossadtchi A. et al. 2017, doi:10.1038/s41598-017-04012-0, and Belinskaia A.
  et al. 2020, doi:10.1088/1741-2552/abc8d7: bursts defined as the envelope
  over a multiple of its median, and the effect of feedback delay, both
  studied on alpha. They support the optional chime's bar only; the band, the
  shape test and the chime itself are local.

## Revision history

- 1.1.0 (2026-12-02): optional burst chime (`burst_chime`, off by default).
  Nothing that is heard or scored changes unless it is turned on.
- 1.0.0 (2026-11-30): first version - `smr_consolidated` 1.2.0 with the SMR
  reading on the weighted envelope at 200 ms.
