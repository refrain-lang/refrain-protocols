# Theta training - continuous feedback

Companion guide for `theta_down.refrain`.

## Status

- Version 1.2.0, `status = "draft"`, evidence tier `exploratory`.
- Needs Refrain 0.31 or later: `artifact_guard` and `eye_guard` are run-time
  switches (`boolean` controls) since 1.2.0. A host sets them before
  compiling through `settings` (true/false), or during the session with
  `set_control` (1.0 on, 0.0 off); they are no longer modes and must not be
  passed in `bindings`. The modes left make 8 compiled programs, down from
  32. (The eye guard's hold already needed 0.29.)
- Untested in training: no one has trained on this protocol. What is
  established is how it behaves on recordings and synthetic signals, not any
  effect of training.

## Purpose

Train 4-7 Hz theta down, with theta as the single thing the feedback follows:
one continuous tone that grows louder as theta falls below its threshold and
fades as theta rises. Guards cut the tone when the reading is likely to be
muscle or fast arousal activity. During a blink the tone is held where it was
and reward credit is paused.

**Do not use this protocol at a frontal site (Fz, F3, F4, Fp1, Fp2).** Near
the eyes the eye guard was measured on 91-100% of the time. Since version
1.1.0 that guard holds the tone still while it is on, so at a frontal site the
tone would stay frozen at one level for nearly the whole session: it would
sound like a working session and carry no feedback. Nothing in the protocol
checks the site or stops this. Use Cz.

## Signal path and training rule

- Input: one active site (`site`, default Cz) against the amplifier's
  reference. The host removes the electrode offset and mains hum before the
  engine (it must: an offset leaks into the theta reading).
- Theta reading: a 4-7 Hz envelope with a declared delay of 400 ms
  (`theta_latency`; the band's floor is 334 ms). It was 340 ms until 1.0.0;
  the extra 60 ms lets the eye guard rise before a blink reaches the tone.
- Threshold: held at a level from the warm-up by default
  (`threshold_style = "baseline"`), or a 2-minute rolling percentile
  (`"adaptive"`).
- Reward: credited whenever theta is below threshold (a 4 ms de-bounce, no
  duration criterion).
- Tone: `sigmoid(threshold / theta, midpoint 1, steepness 3)` - half volume
  at the threshold, about 0.95 at half the threshold.
- Guards: muscle (65-100 Hz), high-beta (16-30 Hz), eye movement. No theta or
  8-12 Hz guard.

## Session flow

1. Warm-up, 2 minutes, silent. The theta threshold and every held guard limit
   come from its last 60 s. It must be relaxed and still: jaw loose, face
   still, eyes open and steady, a settled contact.
2. `block_count` blocks of `block_len` (default 4 x 5 minutes), each followed
   by a silent 2-minute rest.
3. Cool-down, 30 s, silent.

## Feedback

One continuous tone (`audio_gain`), louder as theta falls. No chime.

| Guard | Watches | What the trainee hears when it fires | Default limit |
| --- | --- | --- | --- |
| Muscle | 65-100 Hz activity (jaw, face, neck tension) | silence | 1.5x its warm-up level, held |
| High-beta | 16-30 Hz activity | silence | 2x its warm-up level, held |
| Eye movement | 1.3-4 Hz slow activity (blinks, eye movements) | the tone stays at the level it had, then follows theta again; reward credit is paused | 2x its warm-up level, held |

A blink carries real 4-7 Hz content, so a tone that simply followed the theta
reading would dip on every blink (it did, until 1.0.0). The eye guard now
holds the tone where it was while it is on and for 200 ms after, and keeps
the blink from being scored. What that looks like, on synthetic blinks:

| | Before (1.0.0) | Now (1.1.0) |
| --- | --- | --- |
| Tone change through a 100 uV blink, steady test signal (a very quiet contact) | 0.87 | 0.047 (tested) |
| Blink-caused tone change still heard, realistic slow-activity floor, 100 uV (median of 20 runs / worst) | 0.79 / 0.89 | 0.01 / 0.32 |
| Same change, 200 uV | 0.88 / 0.93 | 0.01 / 0.02 |
| Same change, 50 uV | 0.65 / 0.80 | 0.27 / 0.59 |
| Time the tone is held per 100 uV blink | none | about 1.0 s (up to 1.5 s; 1.1 s on the steady test signal) |
| Share of time held, one 100 uV blink every 3 s | none | 39% |
| Share of time held, quiet slow activity and no blinks | none | 5.6% |

Three things to know about the hold:

- **It is only as good as the guard's timing: a blink can still leave the
  tone frozen slightly off its pre-blink level.** If the guard rises after
  the tone has started to move, the hold keeps playing the already-moved
  level for the length of the hold. With the theta reading at 400 ms the
  guard is usually up first: at 100 uV more than 0.1 of movement was left in
  1 of 20 runs (it was 8 of 20 with the reading at 340 ms). Small blinks
  (about 50 uV) are mostly missed: 14 of 20.
- **While held, the tone carries no information.** A trainee who blinks every
  few seconds hears a tone that is standing still more than a third of the
  time.
- **Silence still wins.** If the muscle or high-beta guard fires during a
  hold the tone goes silent; when that guard lets go, the tone returns at the
  held level.

A host can tell a held tone from a silenced one: the engine reports `held`
separately from `muted`. An artifact indicator that reads only `muted` shows
nothing during a blink.

The muscle and high-beta guards wait for activity to last `guard_debounce`
(100 ms) before cutting.

## Controls

| Control | Default | What changing it does |
| --- | --- | --- |
| `theta_reward_rate` | 60 | the reward rate directly: raising it raises reward (an easier threshold). Deliberately not named `*_reward_pct`, because the recorder inverts sliders with that name, which would read backwards for a down-trained band |
| `threshold_style` | baseline | held threshold from the warm-up, or a rolling percentile |
| `theta_latency` | 400 ms | the theta reading's delay; fixed when compiled; not below 340 ms. Lower makes the tone quicker and lets more blinks reach it before the eye guard rises (340 ms: 8 of 20 synthetic 100 uV blinks, against 1 of 20) |
| `guard_style`, `emg_guard_style` | baseline, baseline | high-beta and muscle: held limits from the warm-up, or rolling percentiles that re-centre within seconds |
| `hbeta_guard_margin`, `emg_guard_margin` | 2.0, 1.5 | how far over its warm-up level a guard's reading must go to cut the tone; live |
| `*_guard_uv` | seeded from the warm-up | the guard's base level (warm-up median); the limit is this times the margin; live |
| `hbeta_inhibit_rate`, `artifact_strictness` | 95, 95 | adaptive style only - they do nothing in the default held style |
| `eye_guard_floor_uv` | 7 uV | the lowest the eye guard's limit may be, whatever the warm-up measured; live. Lower catches smaller blinks on a very quiet contact and brings back the risk in the note below; 0 turns the floor off |
| `eye_guard`, `eye_guard_margin` | on, 2.0 | the eye guard (a switch) and its limit (x its warm-up level); both live. A higher margin holds the tone less often and lets more blinks through. The 200 ms the hold lasts after the guard lets go is fixed in the file |
| `guard_debounce` | 100 ms | how long an excursion must last before a guard cuts the tone; fixed when compiled |
| `artifact_guard` | on | a switch, live: off disables the muscle guard |
| `block_len`, `block_count` | 5 min, 4 | session length; fixed when compiled |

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
  28-59% on-time - and the tone is held still for at least that share of the
  session; the muscle limit and the theta threshold become very loose. Always
  run the warm-up.
- **The eye guard's limit has a floor, so a very quiet warm-up cannot freeze
  the tone on real theta.** The limit is twice the slow-activity level in the
  warm-up, but never lower than `eye_guard_floor_uv` (7 uV). Without the
  floor, a warm-up with unusually little slow activity (under about 1.5 uV;
  the two recordings measured sat near 5.4 uV) set the limit so low that a
  real rise in theta kept the guard on, and the tone stayed at its low-theta
  level while theta was high. Synthetic test, share of a raised-theta stretch
  with the tone held, without / with the floor:

  | Warm-up slow level | Theta rises to 9 uV | to 12 uV | to 20 uV |
  | --- | --- | --- | --- |
  | 0.6 uV | 100% / 0% | 100% / 0% | 100% / 0% |
  | 1.5 uV | 24% / 0% | 76% / 0% | 100% / 0% |
  | 2.7 uV | 8% / 0% | 11% / 0% | 53% / 5% |
  | 3.4 uV | 7% / 6% | 8% / 7% | 26% / 20% |
  | 5.4 uV (as recorded) | 6% / 6% | 6% / 6% | 10% / 10% |

  What the floor costs: on a very quiet contact the guard reacts a little
  later, so a 100 uV blink there moves the tone 0.04 (0.005 without the
  floor), and a 50 uV blink there is mostly missed, as it already is on an
  ordinary contact. On an ordinary contact nothing changes. What it does not
  fix: a very large theta rise (20 uV) after a middling warm-up (3.4-4 uV) is
  still held 14-20% of the time; there the relative limit decides, not the
  floor.
- **If the tone seems stuck.** A tone that sits at one level while the
  trainee's state is clearly changing is probably being held by the eye
  guard (the host's `held` indicator, where it has one, confirms it). Check
  for frequent blinking or eye movement, a slow wobble from an unsettled
  contact, or a frontal placement. Raising `eye_guard_margin` releases it;
  so does restarting with a settled warm-up. Switching `eye_guard` off (live)
  removes the hold, and blinks then dip the tone and are scored.
- **On some contacts the guards fire much more.** On seven recordings from
  2026-11-30 (measured at version 1.0.0, not re-measured) the tone was on
  70-98% of block time; on one, the muscle guard
  was on 16% of it (see the protocol header).
- **Muscle tension.** Short bursts are caught. Sustained tension is cut
  reliably only when it lifts the 65-100 Hz level to about twice its relaxed
  level; at 1.5x - the limit itself - the tone was silent only 20-38% of the
  time on two recordings, so most of a mild, steady clench gets through.
- **Not at frontal sites: the tone would freeze.** Near the eyes, eye
  activity fills the theta band. Measured live at Fz with eyes open (with an
  earlier version of the eye guard): the theta reading roughly doubled, it
  tracked real theta much less well (correlation 0.48 against 0.84 at Cz),
  the warm-up threshold was inflated, and the eye guard was on 91-100% of the
  time. Since 1.1.0 the guard holds the tone while it is on, so the tone
  would stand still for nearly the whole session (this follows from the
  measured on-time; it has not been run). Turning the eye guard off is not a
  fix: eye activity then drives the tone. Nothing in the protocol stops a
  frontal placement. Use this protocol at Cz.

## Recorded data and review

Save the raw input and the engine's streams (`theta_envelope`, `theta_t`,
`reward.event.holds`, `output/audio_gain`, every `inhibit/*`, and the `held`
tap). Time held is time the tone was not following theta. Tone time,
interruptions and guard on-time are signal measures, not outcomes.
`tools/guard_replay.py` replays recorder sessions through this protocol at its
defaults and prints them.

## Provenance

| Element | Origin | What the citation supports | Local adaptation |
| --- | --- | --- | --- |
| Training theta down with feedback | Lubar J.F., theta downtraining (as cited in `meta.citation`) | That theta down-training is an established practice | Continuous tone, held threshold, one declared-latency envelope |
| Muscle, high-beta and eye guards | Local design | Nothing in the literature; measured locally | Detectors, bands and limits chosen on recordings and synthetic signals |

## Evidence limits

Every figure in the protocol header describes signal behaviour on a small
number of recordings from one headset, or on synthetic signals; real-recording
figures are not reproducible from this repository (recordings are never
committed). Muscle figures come from injected band-limited noise. The hold's
figures come from synthetic blinks on synthetic signals: no recording has
been replayed through version 1.1.0 and no one has listened to a held tone in
a session. Nothing here establishes a benefit of training.

## References

- Lubar J.F., theta downtraining (citation as given in the protocol's
  `meta.citation`; no stable link is recorded in this library).

## Revision history

- 1.2.0: `artifact_guard` and `eye_guard` become run-time switches
  (`boolean`, Refrain 0.31) instead of modes: same names and defaults, live,
  set before compiling through `settings`. 8 compiled programs instead of 32.
  See `CHANGELOG.md`.
- 1.1.0 (2026-12-01): the eye guard holds the tone through a blink (it only
  paused reward credit before, and the tone dipped). The theta reading's
  delay goes from 340 to 400 ms so the guard is usually up before a blink
  reaches the tone. The eye guard's limit gets a 7 uV floor
  (`eye_guard_floor_uv`). Needs Refrain 0.29.
- 1.0.0 (2026-11-30): first version.
