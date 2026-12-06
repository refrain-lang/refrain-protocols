# SMR training - continuous feedback

Companion guide for `smr_consolidated.refrain`.

## Status

- Version 1.7.0, `status = "draft"`, evidence tier `exploratory`.
- Needs Refrain 0.31 or later: `artifact_guard`, `eye_guard` and
  `drowsy_guard` are run-time switches (`boolean` controls) since 1.7.0. A
  host sets them before compiling through `settings` (true/false), or during
  the session with `set_control` (1.0 on, 0.0 off); they are no longer
  `mode`s and must not be passed in `bindings`. The modes left
  (`threshold_style`, `guard_style`, `emg_guard_style`) make 8 compiled
  programs, down from 64.
- Untested in training: no one has trained on this version. What is
  established is how the protocol behaves on recordings and synthetic
  signals, not any effect of training.
- 1.3.0 changes what an existing user hears (a chime, held thresholds), as
  1.2.0 did: see "Revision history" below and `CHANGELOG.md`.
- 1.5.0 changes when reward credit and the chime pause (the 8-10 Hz guard,
  below); the tone is unaffected.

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
- Guards (each described below): muscle, high-beta, theta, 8-10 Hz, eye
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

Open, not changed in 1.3.0 or 1.5.0: the alpha shoulder only pauses credit,
so alpha/mu leaking into the SMR band can still make the tone louder. A volume
factor on the shoulder was tried and withdrawn (see the protocol header); it
needs tuning on recordings.

**The 8-10 Hz guard (since 1.5.0).** Until 1.5.0 this guard watched 8-12 Hz
against a rolling percentile, and it paused credit for two reasons that had
nothing to do with alpha. Its band ended at 12 Hz, where SMR starts, so part of
a strong SMR burst leaked into it and it paused credit on the trainee's best
bursts (and stopped their chime). And a rolling 85th percentile is crossed
about 15% of the time whatever the trainee does. Now the band is 8-10 Hz (a
2 Hz gap below SMR, read on the engine's weighted envelope design at 320 ms,
because the library refuses a tapered 320 ms reading on so narrow a band), and
by default its limit is 2x its warm-up level, held, like the high-beta guard.
The live run below used a tapered reading of the same band; on synthetic input
the weighted one lets in less SMR and reacts to alpha about 25 ms later. In synthetic tests a strong SMR burst at 12.5 Hz
had some guard on 32-95% of the 4 s after it before, and 2-5% after; in one
short live run the guard was on 8% of the time against 16% before (not a
paired comparison: see the protocol header). In adaptive guard style it still
uses the rolling percentile.

What each guard does, in plain words:

| Guard | Watches | What the trainee hears when it fires | Default limit |
| --- | --- | --- | --- |
| Muscle | 65-100 Hz activity (jaw, face, neck tension) | silence | 1.5x its warm-up level, held |
| High-beta | 16-30 Hz activity | silence | 2x its warm-up level, held |
| Theta | 4-7 Hz activity | silence | 3x its warm-up level, held |
| 8-10 Hz | alpha, just below SMR (a 2 Hz gap) | nothing - it pauses reward credit and the chime only | 2x its warm-up level, held |
| Eye movement | 1.3-4 Hz slow activity (blinks, eye movements) | nothing - it pauses reward credit only | 2x its warm-up level, held |
| Drowsiness (off) | a 30 s average of theta | silence | 1.4x its warm-up level, held |

Every guard but the eye guard waits for its activity to last `guard_debounce`
(100 ms) before acting, so brief flickers do not chop the tone or pause
credit.

## Controls

The two up-front controls are `threshold_style` and `smr_reward_pct`. Everything
else is Advanced. Settings that matter most:

| Control | Default | What changing it does |
| --- | --- | --- |
| `smr_reward_pct` | 40 (shown as 60% reward rate) | how often SMR counts as over threshold |
| `guard_style` | baseline | high-beta, theta and 8-10 Hz: "baseline" holds a limit from the warm-up; "adaptive" uses a rolling percentile that re-centres within seconds |
| `emg_guard_style` | baseline | the same choice for the muscle guard |
| `hbeta_guard_margin`, `theta_guard_margin`, `emg_guard_margin` | 2.0, 3.0, 1.5 | how far over its warm-up level a guard's reading must go to cut the tone; live - raise it to release a guard that will not let go |
| `low_guard_margin` | 2.0 | how far over its warm-up level the 8-10 Hz reading must go to pause credit (baseline guard style); live |
| `*_guard_uv` | seeded from the warm-up | the guard's base level (its warm-up median); the limit is this times the margin; live |
| `hbeta_inhibit_rate`, `theta_inhibit_rate`, `low_inhibit_rate`, `artifact_strictness` | 95, 95, 85, 95 | the rolling percentile in adaptive style only - they do nothing in the default held style |
| `low_lo_hz`, `low_hi_hz` | 8 Hz, 10 Hz | the 8-10 Hz guard's band; fixed when compiled. Moving the top edge back toward 12 Hz lets SMR bursts leak in again |
| `guard_debounce` | 100 ms | how long an excursion must last before a guard cuts the tone; fixed when compiled |
| `eye_guard`, `eye_guard_margin` | on, 2.0 | the eye guard (a switch) and its limit (x its warm-up level); both live |
| `drowsy_guard`, `drowsy_margin`, `drowsy_window` | off, 1.4, 30 s | the drowsiness guard (a switch, live); off unless chosen |
| `artifact_guard` | on | a switch, live: off disables the muscle guard entirely |
| `block_len`, `block_count` | 5 min, 4 | session length; fixed when compiled |

Seeded values (`*_guard_uv` including `low_guard_uv`, `eye_guard_uv`, `drowsy_guard_uv`,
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
recordings, and SMR was above its line about 60% of the time live. The 8-10 Hz
and eye guards only pause credit, so autopilot does not count their pauses
against reward; it reports them as guard activity.

**Guards.** Each has a ceiling on the share of training time it is on, and a
plain message shown when it is over (for example "Blinks or eye movements are
pausing credit often. Ask the trainee to rest their gaze on one point; check
the electrode is not moving."): 15% for every guard. In 1.4.0 the 8-12 Hz
guard had 25%, because its rolling percentile kept it on about 15% of the time
by design (live 14-18%). Since 1.5.0 its limit is held from the warm-up, so it
is no longer on a fixed share of the time (live 8% in one run), and it has the
same 15% as the others. In adaptive guard style it is still on up to about 15%
by design, so autopilot may hold on it there; its message says to raise the
8-10 Hz inhibit rate in that style.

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

- 1.7.0: `artifact_guard`, `eye_guard` and `drowsy_guard` become run-time
  switches (`boolean`, Refrain 0.31) instead of modes: same names and
  defaults, live, set before compiling through `settings`. 8 compiled
  programs instead of 64. See `CHANGELOG.md`.
- 1.6.0 (2026-12-04): autopilot applies itself when Autopilot is on. See
  `CHANGELOG.md`.
- 1.5.0 (2026-12-04): the 8-12 Hz guard becomes the 8-10 Hz guard: band top
  edge 12 -> 10 Hz, and in baseline guard style a limit held from the warm-up
  (`low_guard_uv` x `low_guard_margin`, 2.0) instead of a rolling percentile;
  still pauses credit only. Autopilot's ceiling for it 25% -> 15%. The
  seven-recording figures in the header predate this and need a re-run. See
  "The 8-10 Hz guard" and `CHANGELOG.md`.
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
