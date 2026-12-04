# SMR training - continuous feedback

Companion guide for `smr_consolidated.refrain`.

## Status

- Version 1.4.0, `status = "draft"`, evidence tier `exploratory`.
- Needs Refrain 0.28 or later (the session's repeating blocks). A host on
  an older engine cannot load it.
- Untested in training: no one has trained on this version. What is
  established is how the protocol behaves on recordings and synthetic
  signals, not any effect of training.
- 1.3.0 changes what an existing user hears (a chime, held thresholds), as
  1.2.0 did: see "Revision history" below and `CHANGELOG.md`.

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
- Threshold: a level held from the warm-up by default (`threshold_style =
  "baseline"`, since 1.3.0), or a 2-minute rolling percentile of the
  trainee's own SMR (`"adaptive"`). An adaptive threshold keeps the reward
  rate whatever the brain does, so it can reward without learning.
- Reward: credited whenever SMR is over threshold (a 4 ms de-bounce, no
  duration criterion).
- Guards (each described below): muscle, high-beta, theta, 8-12 Hz, eye
  movement, drowsiness (off by default).

## Session flow

1. Warm-up, 2 minutes, silent. The protocol measures the trainee's relaxed
   levels here; every held guard limit comes from its last 60 s. It must be
   relaxed and still: jaw loose, face still, a settled contact.
2. `block_count` blocks of `block_len` (default 4 x 5 minutes), each followed
   by a silent 2-minute rest.
3. Cool-down, 30 s, silent.

## Feedback

One continuous tone (`audio_gain`), louder as SMR rises over its threshold,
and one discrete reward (`audio_chime`, since 1.3.0): a chime when SMR has
stayed over its threshold for 0.5 s, the burst `smr_spindle` rewards. The
host keeps chimes at least 10 s apart (`chime_min_interval_s` in `meta`;
Refrain has no refractory period of its own), so at most 6 a minute. When a
guard cuts the tone it goes silent, and a muted burst does not chime; when the
guard lets go the tone comes back (after a 200 ms release).

Open, not changed in 1.3.0: the 8-12 Hz shoulder only pauses credit, so
alpha/mu leaking into the SMR band can still make the tone louder. A volume
factor on the shoulder was tried and withdrawn (see the protocol header); it
needs tuning on recordings.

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
`smr_threshold_uv`) are measured over the last 60 s of the warm-up; their
written defaults are used only if the warm-up is skipped (see the notes below
for what that costs).

## Autopilot

Since 1.4.0 the protocol carries a Refrain autopilot policy
(`smr_consolidated_weighted` 1.2.0 carries the same one). When a host has
autopilot turned on, it watches the training blocks (never the warm-up, rests
or cooldown) and, after 2 minutes of clean signal in a block, may propose one
change at a time, no more often than every 2 minutes, so a 5-minute block can
take a second step. **Every proposal is a suggestion:** the practitioner
applies it or not. Autopilot never changes a guard setting.

| Control | Threshold style | Step | Limits | Suggest or auto |
| --- | --- | --- | --- | --- |
| SMR reward rate (`smr_reward_pct`) | adaptive | 5 points | 20-50 (SMR above its line 50-80% of the time) | Suggest |
| SMR threshold (`smr_threshold_uv`) | baseline | 10% of its value, to 0.1 uV | 0.5-10 uV (its range) | Suggest |

In the baseline style (the default) `smr_reward_pct` only seeds the line once,
at the end of the warm-up; after that the slider moves nothing, so autopilot
moves the line itself. In the adaptive style the line follows a percentile and
SMR is above it at roughly the chosen rate by construction, so autopilot there
only pulls a rate set far from the target back in.

**Target: 50-75%** of clean training time with SMR above its line, the library
default. The design rate (60%) is inside it; reward held 58-61% on the seven
recordings, and SMR was above its line about 60% of the time live. The 8-12 Hz
and eye guards only pause credit, so autopilot does not count their pauses
against reward; it reports them as guard activity.

**Guards.** Each has a ceiling on the share of training time it is on, and a
plain message shown when it is over (for example "Blinks or eye movements are
pausing credit often. Ask the trainee to rest their gaze on one point; check
the electrode is not moving."): muscle, high-beta, theta, drowsiness and eye
15%; the 8-12 Hz guard 25%, because at its default rate it is on about 15% of
the time by design (live 14-18%), and a 15% ceiling would hold advice back on a
normal session about half the time.

**Provenance tier: exploratory.** The numbers come from the design rate, the
recordings above and one trainee's five-minute live runs at Cz, and need
re-confirming on recorded sessions.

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

- 1.4.0 (2026-12-04): an autopilot policy, suggest-only: the reward check is
  named "smr"; `smr_reward_pct` (adaptive) and `smr_threshold_uv` (baseline)
  carry knobs; target 50-75%; a ceiling and message for every guard. See
  "Autopilot" and `CHANGELOG.md`.
- 1.3.0 (2026-12-03): thresholds held from the warm-up by default; a chime for
  an SMR burst held 0.5 s, at most one per 10 s (host-enforced). See
  `CHANGELOG.md`.
- 1.2.0 (2026-11-30): theta guard now cuts the tone; guard limits held from
  the warm-up by default; muscle guard on 65-100 Hz, smoothed; high-beta and
  theta debounced; eye-movement guard added (on); drowsiness guard added
  (off). See `CHANGELOG.md`.
- 1.1.0: session length as a setting (`block_len`, `block_count`).
