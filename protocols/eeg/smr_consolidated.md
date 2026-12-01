# SMR training - continuous feedback

Companion guide for `smr_consolidated.refrain`.

## Status

- Version 1.2.0, `status = "draft"`, evidence tier `exploratory`.
- Untested in training: no one has trained on this version. What is
  established is how the protocol behaves on recordings and synthetic
  signals, not any effect of training.
- 1.2.0 changes what an existing user hears: see "Revision history" below
  and `CHANGELOG.md`.

## Purpose

Train the 12-16 Hz sensorimotor rhythm (SMR) up with a tone that follows its
amplitude continuously. The protocol does not wait to see whether a burst
lasts: the tone is louder the more SMR rises over its threshold, at every
moment. Guards cut the tone when the reading is likely to be something other
than SMR - muscle, fast arousal activity, large slow activity.

## Signal path and training rule

- Input: one active site (`site`, default Cz) against the amplifier's
  reference. The host removes the electrode offset and mains hum before the
  engine (it must; see the protocol header).
- SMR reading: a 12-16 Hz envelope with a declared delay of 320 ms
  (`smr_latency`). (`smr_consolidated_weighted` is the same protocol with a
  faster, 200 ms reading.)
- Threshold: a 2-minute rolling percentile of the trainee's own SMR by
  default (`threshold_style = "adaptive"`), or a level held from the warm-up
  (`"baseline"`).
- Reward: credited whenever SMR is over threshold (a 4 ms de-bounce, no
  duration criterion).
- Guards (each described below): muscle, high-beta, theta, 8-12 Hz, eye
  movement, drowsiness (off by default).

## Session flow

1. Warm-up, 2 minutes, silent. The protocol measures the trainee's relaxed
   levels here; every held guard limit comes from this minute and the next.
   It must be relaxed and still: jaw loose, face still, a settled contact.
2. `block_count` blocks of `block_len` (default 4 x 5 minutes), each followed
   by a silent 2-minute rest.
3. Cool-down, 30 s, silent.

## Feedback

One continuous tone (`audio_gain`), louder as SMR rises over its threshold.
There is no chime. When a guard cuts the tone it goes silent; when it lets go
the tone comes back (after a 200 ms release).

What each guard does, in plain words:

| Guard | Watches | What the trainee hears when it fires | Default limit |
| --- | --- | --- | --- |
| Muscle | 65-100 Hz activity (jaw, face, neck tension) | silence | 1.5x its warm-up level, held |
| High-beta | 16-30 Hz activity | silence | 2x its warm-up level, held |
| Theta | 4-7 Hz activity | silence | 3x its warm-up level, held |
| 8-12 Hz | the band just below SMR | nothing - it pauses reward credit only | rolling percentile |
| Eye movement | 1.3-4 Hz slow activity (blinks, eye movements) | nothing - it pauses reward credit only | 2x its warm-up level, held |
| Drowsiness (off) | a 30 s average of theta | silence | 1.4x its warm-up level, held |

Every cutting guard waits for its activity to last `guard_debounce` (100 ms)
before cutting, so brief flickers do not chop the tone.

## Controls

The two up-front controls are `threshold_style` and `smr_reward_pct`. Everything
else is Advanced. Settings that matter most:

| Control | Default | What changing it does |
| --- | --- | --- |
| `smr_reward_pct` | 40 (shown as 60% reward rate) | how often SMR counts as over threshold |
| `guard_style` | baseline | high-beta and theta: "baseline" holds a limit from the warm-up; "adaptive" uses a rolling percentile that re-centres within seconds |
| `emg_guard_style` | baseline | the same choice for the muscle guard |
| `hbeta_guard_margin`, `theta_guard_margin`, `emg_guard_margin` | 2.0, 3.0, 1.5 | how far over its warm-up level a guard's reading must go to cut the tone; live - raise it to release a guard that will not let go |
| `*_guard_uv` | seeded from the warm-up | the guard's base level (its warm-up median); the limit is this times the margin; live |
| `hbeta_inhibit_rate`, `theta_inhibit_rate`, `artifact_strictness` | 95, 95, 95 | the rolling percentile in adaptive style only - they do nothing in the default held style |
| `guard_debounce` | 100 ms | how long an excursion must last before a guard cuts the tone; fixed when compiled |
| `eye_guard`, `eye_guard_margin` | on, 2.0 | the eye guard and its limit (x its warm-up level); the margin is live |
| `drowsy_guard`, `drowsy_margin`, `drowsy_window` | off, 1.4, 30 s | the drowsiness guard; off unless chosen |
| `artifact_guard` | on | "off" disables the muscle guard entirely |
| `block_len`, `block_count` | 5 min, 4 | session length; fixed when compiled |

Seeded values (`*_guard_uv`, `eye_guard_uv`, `drowsy_guard_uv`,
`smr_threshold_uv`) are measured at the end of the warm-up; their defaults are
used only if the warm-up is skipped.

## Practitioner notes

- **A held guard can latch.** If the trainee's activity in a guarded band
  rises for good after the warm-up (posture, a shifted electrode, a cable near
  a power supply), that guard stays over its limit and the tone stays silent,
  with the artifact indicator on. Raise that guard's margin (live), or switch
  its style to "adaptive" for that person. The muscle guard at 1.5x has the
  smallest margin and is the most likely to do this.
- **A noisy warm-up loosens every limit.** If the warm-up included electrode
  settling or tension, the held limits are set high and the guards fire less
  for the whole session.
- **On some contacts the guards fire much more.** On two of seven recordings
  from 2026-11-30 the muscle and high-beta guards were on 5-16% of block time
  and the tone was on only 67-78% (see the protocol header). The defaults were
  tuned on two other recordings.
- **Muscle tension.** Short bursts are caught (every injected burst, on two
  recordings). Sustained tension is cut reliably only when it lifts the
  65-100 Hz level to about twice its relaxed level. At 1.75x the tone was
  silent 75-90% of the time; at 1.5x - the limit itself - only 20-38%, so
  most of a mild, steady clench still gets through. Tension on a contact whose
  noise floor is already high is caught less still.
- **Blinks.** The eye guard pauses reward credit during a blink but does not
  hold the tone. A large blink can still silence the tone briefly, through
  the theta guard (its 4-7 Hz content). Holding the tone through a blink
  needs an engine feature not yet available.
- **Not at frontal sites.** The eye guard is set up for Cz. Near the eyes
  (measured live at Fz, eyes open, with an earlier version of the guard) eye
  activity is several times larger and fills the slow bands almost all the
  time: the guard was on 91-100% of the time, pausing credit for most of the
  session, and the warm-up limits were inflated by it. The guard only pauses
  credit, so it cannot keep that activity out of the readings or the tone.
- **Drowsiness guard (off).** When on, a sustained rise in slow activity over
  the warm-up level cuts the tone until it falls back or the margin is
  raised. It is tuned on one drowsy block from one person, and a drowsy
  warm-up blinds it. Turn it on only deliberately.

## Recorded data and review

Save the raw input and the engine's streams (`smr_envelope`, `smr_t`,
`reward.event.holds`, `output/audio_gain`, every `inhibit/*`, the `*_guard_level`
streams). Tone time, interruptions and guard on-time are signal measures, not
outcomes. `tools/guard_replay.py` replays recorder sessions through this
protocol at its defaults and prints those measures.

## Provenance

| Element | Origin | What the citation supports | Local adaptation |
| --- | --- | --- | --- |
| Training SMR up with feedback | Sterman M.B., operant conditioning of the sensorimotor rhythm (as cited in `meta.citation`) | That SMR can be operantly trained | Band 12-16 Hz, continuous tone, no duration criterion |
| Theta and high-beta inhibits | Established neurofeedback convention | That practitioners inhibit these bands during SMR training | Held limits from the warm-up, debounced mutes; margins chosen on two recordings |
| Muscle, eye and drowsiness guards | Local design | Nothing in the literature; measured locally | Detectors, bands and limits chosen on recordings and synthetic signals |

## Evidence limits

Every figure in the protocol header describes signal behaviour on a small
number of recordings from one headset, or on synthetic signals. Real-recording
figures are not reproducible from this repository (recordings are never
committed). Muscle figures come from injected band-limited noise; no recording
of real sustained tension has been tested. Nothing here establishes a benefit
of training.

## References

- Sterman M.B., operant conditioning of the sensorimotor rhythm (citation as
  given in the protocol's `meta.citation`; no stable link is recorded in this
  library).

## Revision history

- 1.2.0 (2026-11-30): theta guard now cuts the tone; guard limits held from
  the warm-up by default; muscle guard on 65-100 Hz, smoothed; high-beta and
  theta debounced; eye-movement guard added (on); drowsiness guard added
  (off). See `CHANGELOG.md`.
- 1.1.0: session length as a setting (`block_len`, `block_count`).
