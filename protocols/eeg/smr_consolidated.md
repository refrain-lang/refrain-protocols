# SMR training - continuous feedback

Companion guide for `smr_consolidated.refrain`.

## Status

- Version 1.3.0, `status = "draft"`, evidence tier `exploratory`.
- Needs Refrain 0.29 or later (the eye guard's hold). A host on an older
  engine cannot load it.
- Untested in training: no one has trained on this version. What is
  established is how the protocol behaves on recordings and synthetic
  signals, not any effect of training.
- 1.2.0 and 1.3.0 each change what an existing user hears: see "Revision
  history" below and `CHANGELOG.md`. In short, since 1.3.0 a blink no longer
  cuts the tone; the tone is held where it was for about a second.

## Purpose

Train the 12-16 Hz sensorimotor rhythm (SMR) up with a tone that follows its
amplitude continuously. The protocol does not wait to see whether a burst
lasts: the tone is louder the more SMR rises over its threshold, at every
moment. Guards cut the tone when the reading is likely to be something other
than SMR - muscle, fast arousal activity, large slow activity. During a
blink the tone is held where it was.

**Do not use this protocol at a frontal site (Fz, F3, F4, Fp1, Fp2).** Since
version 1.3.0 the eye guard holds the tone still while it is on, where before it
only paused reward credit. Near the eyes that guard was measured on 91-100% of
the time, so at a frontal site the tone would stand still for a large part of
the session and carry little feedback. Nothing in the protocol checks the
site or stops this. It is for sensorimotor sites (Cz, C3, C4).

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
   levels here; every held guard limit comes from its last 60 s. It must be
   relaxed and still: jaw loose, face still, a settled contact.
2. `block_count` blocks of `block_len` (default 4 x 5 minutes), each followed
   by a silent 2-minute rest.
3. Cool-down, 30 s, silent.

## Feedback

One continuous tone (`audio_gain`), louder as SMR rises over its threshold.
There is no chime. When a guard cuts the tone it goes silent; when it lets go
the tone comes back (after a 200 ms release). The eye guard does not cut the
tone: it holds it at the level it had.

What each guard does, in plain words:

| Guard | Watches | What the trainee hears when it fires | Default limit |
| --- | --- | --- | --- |
| Muscle | 65-100 Hz activity (jaw, face, neck tension) | silence | 1.5x its warm-up level, held |
| High-beta | 16-30 Hz activity | silence | 2x its warm-up level, held |
| Theta | 4-7 Hz activity | silence | 3x its warm-up level, held |
| 8-12 Hz | the band just below SMR | nothing - it pauses reward credit only | rolling percentile |
| Eye movement | 1.3-4 Hz slow activity (blinks, eye movements) | the tone stays at the level it had, then follows SMR again; reward credit is paused; the theta guard does not cut meanwhile | 2x its warm-up level, held, never under 7 uV; one event lasts at most 2 s |
| Drowsiness (off) | a 30 s average of theta | silence | 1.4x its warm-up level, held |

Every cutting guard waits for its activity to last `guard_debounce` (100 ms)
before cutting, so brief flickers do not chop the tone.

### What a blink sounds like, before and after 1.3.0

A blink carries real 4-7 Hz content. Until 1.2.0 that tripped the theta guard,
so every large blink cut the tone for about half a second. Now the eye guard
holds the tone and the theta guard stands down while it does. Synthetic
blinks (a 0.3 s shape; "ordinary contact" is a signal with as much slow
activity as two real recordings showed, 20 runs):

| | Before (1.2.0) | Now (1.3.0) |
| --- | --- | --- |
| 100 uV blink, steady test signal | tone silent for 484 ms | no silence; tone within 0.008 of its level (tested) |
| 200 uV blink, steady test signal | tone silent for 616 ms | no silence; within 0.008 (tested) |
| 100 uV blink, ordinary contact: runs in which the tone was cut | 12 of 20 (318 ms median, 484 ms worst) | 0 of 20 |
| 200 uV blink, ordinary contact | 19 of 20 (542 ms median, 616 ms worst) | 0 of 20 |
| 50 uV blink, ordinary contact | not cut | not cut |
| Time the tone is held per blink (median / worst) | none | 50 uV: 0.6 / 1.0 s; 100 uV: 1.0 / 1.5 s; 200 uV: 1.2 / 1.5 s |
| One 100 uV blink every 3 s: tone silent / tone held | 8.9% / 0% | 0% / 37.5% |
| One 100 uV blink every 2 s | 16.9% / 0% | 0% / 51.8% |
| No blinks, ordinary contact: tone held | 0% | 4.6% |

What that means in practice:

- **A blink no longer cuts the tone, but the tone stands still for about a
  second.** The time in which the tone is not following SMR goes up (about
  1.0 s per blink against 0.3-0.5 s of silence), in exchange for no dropouts.
  A trainee who blinks every 2-3 seconds hears a tone that is standing still
  a third to half of the time.
- **A real rise in theta still cuts the tone.** With theta raised to 2x, 3x
  and 4x its warm-up level the tone was silent 3%, 12% and 41% of the time
  before and after alike; at about 7x, 99.9% before and 98.6% after; at 10x,
  100% and 96%. At the top of that range theta itself starts to look like eye
  movement to the eye guard, and for those moments the tone is held instead
  of cut.
- **Muscle and high-beta still cut the tone during a hold.** When they let go
  the tone comes back at the held level (tested).
- **One eye event holds the tone for at most 2.2 s** (`eye_guard_max` plus
  the 200 ms release). Slow activity that goes over the eye guard's limit and
  stays there costs one hold, then the tone follows SMR again and the theta
  guard works again. Without that cap the tone would stay frozen and the
  theta guard switched off for as long as the slow activity lasted (measured:
  99% of a minute; with the cap 10%).
- **What is still open.** Slow activity that hovers around the limit, coming
  and going every second or two, starts a fresh event each time: in one
  synthetic test (slow activity three times its warm-up level) the tone was
  held 37% of the time and the theta guard fired 16% of the time against 22%
  before. A frontal placement would behave like that or worse.

A host can tell a held tone from a silenced one: the engine reports `held`
separately from `muted`. An artifact indicator that reads only `muted` shows
nothing during a blink.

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
| `eye_guard`, `eye_guard_margin` | on, 2.0 | the eye guard and its limit (x its warm-up level); the margin is live. A higher margin holds the tone less often and lets more blinks reach the theta guard. "off" removes the hold, the credit pause and the theta guard's stand-down: blinks cut the tone again, as at 1.2.0 |
| `eye_guard_floor_uv` | 7 uV | the lowest the eye guard's limit may be, whatever the warm-up measured; live. It keeps a very quiet warm-up from setting the limit so low that real theta looks like eye movement |
| `eye_guard_max` | 2 s | the longest one eye event may hold the tone and stand the theta guard down; fixed when compiled. Shorter frees the tone sooner when slow activity stays high (1 s also ends ordinary blink holds early, with no silence in the tests) |
| `drowsy_guard`, `drowsy_margin`, `drowsy_window` | off, 1.4, 30 s | the drowsiness guard; off unless chosen |
| `artifact_guard` | on | "off" disables the muscle guard entirely |
| `block_len`, `block_count` | 5 min, 4 | session length; fixed when compiled |

Seeded values (`*_guard_uv`, `eye_guard_uv`, `drowsy_guard_uv`,
`smr_threshold_uv`) are measured over the last 60 s of the warm-up; their
written defaults are used only if the warm-up is skipped (see the notes below
for what that costs).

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
  28-59% on-time - and the tone is then held still for a comparable share of
  the session; the muscle and theta limits become very loose. Always run the
  warm-up.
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
- **Blinks.** The eye guard holds the tone at its pre-blink level through a
  blink and pauses reward credit; the theta guard does not cut meanwhile. See
  the table under Feedback for what it costs.
- **If the tone seems stuck.** A tone that sits at one level while SMR is
  clearly changing is probably being held by the eye guard (the host's `held`
  indicator, where it has one, confirms it). Check for frequent blinking or
  eye movement, a slow wobble from an unsettled contact, or a frontal
  placement. Raising `eye_guard_margin` holds less often; `eye_guard = "off"`
  removes the hold and brings back the half-second cut on each large blink.
- **Not at frontal sites: the tone would stand still.** The eye guard is set
  up for Cz. Near the eyes (measured live at Fz, eyes open, with an earlier
  version of the guard) eye activity is several times larger and fills the
  slow bands almost all the time: the guard was on 91-100% of the time, and
  the warm-up limits were inflated by it. Before 1.3.0 that paused credit
  for most of the session; now it holds the tone, in stretches of up to 2.2
  s, for a large part of it, and the theta guard is stood down in those
  stretches (not run at a frontal site; this follows from the measured
  on-time). Nothing in the protocol stops a frontal placement.
- **Drowsiness guard and heavy blinking.** If the drowsiness guard is turned
  on, a trainee who blinks hard every 2 s or so can trip it (synthetic: the
  tone cut 4% of the time with 100 uV blinks, 79% with 200 uV blinks), because
  its 30 s theta average takes in each blink. The eye guard does not prevent
  that. Leave it off for such a trainee, or raise `drowsy_margin`.
- **Drowsiness guard (off).** When on, a sustained rise in slow activity over
  the warm-up level cuts the tone until it falls back or the margin is
  raised. It is tuned on one drowsy block from one person, and a drowsy
  warm-up blinds it. Turn it on only deliberately.

## Recorded data and review

Save the raw input and the engine's streams (`smr_envelope`, `smr_t`,
`reward.event.holds`, `output/audio_gain`, every `inhibit/*`, the `*_guard_level`
streams, and the `held` tap). Time held is time the tone was not following
SMR. Tone time, interruptions and guard on-time are signal measures, not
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
of real sustained tension has been tested. Everything about the hold comes
from synthetic blinks on synthetic signals: no recording has been replayed
through version 1.3.0, the real-recording tables in the header are 1.2.0's,
and no one has listened to it. Nothing here establishes a benefit of
training.

## References

- Sterman M.B., operant conditioning of the sensorimotor rhythm (citation as
  given in the protocol's `meta.citation`; no stable link is recorded in this
  library).

## Revision history

- 1.3.0 (2026-12-02): the eye guard holds the tone at its pre-blink level
  through a blink, and the theta guard stands down while it does, so a blink
  no longer cuts the tone. The eye guard's limit gets a 7 uV floor and one
  eye event is capped at 2 s. Needs Refrain 0.29.
- 1.2.0 (2026-11-30): theta guard now cuts the tone; guard limits held from
  the warm-up by default; muscle guard on 65-100 Hz, smoothed; high-beta and
  theta debounced; eye-movement guard added (on); drowsiness guard added
  (off). See `CHANGELOG.md`.
- 1.1.0: session length as a setting (`block_len`, `block_count`).
