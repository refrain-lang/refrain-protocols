# SMR training - continuous feedback

Companion guide for `smr_consolidated.refrain`.

## Status

- Version 1.3.0, `status = "draft"`, evidence tier `exploratory`.
- Needs Refrain 0.28 or later (the session's repeating blocks). A host on
  an older engine cannot load it.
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
   levels here; every held guard limit comes from its last 60 s. It must be
   relaxed and still: jaw loose, face still, a settled contact.
2. `block_count` blocks of `block_len` (default 4 x 5 minutes), each followed
   by a silent 2-minute rest.
3. Cool-down, 30 s, silent.

## Feedback

One continuous tone (`audio_gain`), louder as SMR rises over its threshold.
By default there is no chime; an optional one can mark SMR bursts (see "The
optional burst chime" below). When a guard cuts the tone it goes silent; when it lets go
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
- **In this file the end of a large 8-12 Hz burst can set it off** (the
  12-16 Hz reading fades more slowly than the 8-12 Hz one); the 200 ms file
  does not do this.
- **Nobody has heard it,** and no one has trained with it.

## Controls

The up-front controls are `threshold_style`, `smr_reward_pct` and
`burst_chime`. Everything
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
| `burst_chime` | off | "on" adds a chime when an SMR burst begins; fixed when compiled. See "The optional burst chime" for why it is off |
| `burst_ratio`, `burst_dominance` | 2.5, 1.0 | the chime's bar (x the running median) and how large SMR must be against the 8-12 Hz reading; fixed when compiled. A higher bar means fewer, more specific, later chimes |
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
streams, and the `audio_chime` events if the chime is on). The number of
chimes is a count of its own; reward time is still measured on the continuous
signal. Tone time, interruptions and guard on-time are signal measures, not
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
- Ossadtchi A. et al. 2017, doi:10.1038/s41598-017-04012-0, and Belinskaia A.
  et al. 2020, doi:10.1088/1741-2552/abc8d7: bursts defined as the envelope
  over a multiple of its median, and the effect of feedback delay, both
  studied on alpha. They support the optional chime's bar only; the band, the
  shape test and the chime itself are local.

## Revision history

- 1.3.0 (2026-12-02): optional burst chime (`burst_chime`, off by default).
  Nothing that is heard or scored changes unless it is turned on.
- 1.2.0 (2026-11-30): theta guard now cuts the tone; guard limits held from
  the warm-up by default; muscle guard on 65-100 Hz, smoothed; high-beta and
  theta debounced; eye-movement guard added (on); drowsiness guard added
  (off). See `CHANGELOG.md`.
- 1.1.0: session length as a setting (`block_len`, `block_count`).
