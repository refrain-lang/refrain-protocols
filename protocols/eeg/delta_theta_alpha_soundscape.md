# Delta/theta/alpha ladder with three water sounds

Companion guide for [`delta_theta_alpha_soundscape.refrain`](delta_theta_alpha_soundscape.refrain).

**This is an untested idea, not a replication.** It has not been run on a
person, no training study was used to design it, and nobody has tested
whether training it does anything. Read "What it cannot tell apart" before
using it.

## Status

| Field | Value |
| --- | --- |
| Protocol version | 1.0.0 |
| Library status | **Draft — not run on a person; playable in Coherence Recorder only with a folder of sounds (see Feedback)** |
| Evidence tag | Exploratory |
| Default site | Pz, referenced to the amplifier reference |
| Default session | 17 minutes: 2 quiet, then 15 with feedback |
| Needs | Refrain 0.31 or later, as `alpha_theta_soundscape` does |

What has been checked in this implementation:

- It parses, resolves and steps on Refrain 0.31 against the research
  amplifier profile, and `tests/test_delta_theta_alpha_soundscape.py` pins
  the seeding, the three stages and their levels, the delta window, both
  gongs, the three guards, the reward checks and the autopilot moves on the
  Python and the Rust engine. The signals in those tests are authored sine
  waves and bumps. They show what the arithmetic does.
- The filter delays (below) were measured on this file's own filters, and a
  test holds them.
- A replay of **real eyes-closed EEG** at Pz, the same six people and method
  as the alpha/theta guide: the public OpenNeuro ds003478 resting set, about
  82 seconds of feedback each after a 60-second baseline, 8.2 minutes in all,
  everyone awake, nobody being trained. It set three defaults (the gong time,
  the ceiling and the drift limit). `tools/delta_theta_alpha_rest_rates.py`
  reproduces the table from the recordings; it is not a test, because the
  recordings are not in this repository. A 55-second seed window is short
  for a band half a hertz wide, so every figure is rough.

| Measured on the real EEG | Result |
| --- | --- |
| All three together (alpha over, theta over, delta in its window) | 5–11% of the time, by person |
| The same if the three bands were unrelated, at each person's own rates | 5–11% |
| Share of time each sound was the current one (drift guard off, as shipped) | Brook 41–72% · ocean 13–36% · deep 16–24% |
| Time over threshold after seeding | Alpha 20–54% · theta 28–59% · delta 27–58% |
| Gongs played per minute, both kinds together, by time in the stage | 0.5 s: 5.5 · **1 s: 1.2** · 1.5 s: 0.5 · 2 s: 0.1 · 3 s: none |
| The same at the 1 s default, by kind | High 0.6 · low 0.6 (ten gongs in all) |
| Delta over its ceiling, by ceiling as a multiple of the baseline median | 2: 1–16%, one person muted · **2.5: 0–7%, nobody muted** · 3: 0–4% |
| Drift guard switched on (it ships off), by limit as a multiple of the baseline median: trips a minute, share of time held | 3: 1.5–5.1, 12–32% · **4: 0–2.2, 0–12%** · 5: 0–0.7, 0–6% |
| Movement guard up at rest | Never |
| Autopilot's verdict at the end of each block, with its watch cut from two minutes to 60 s to fit | "On track" for all six (the stack held 5–14% of the last clean minute). Run once by hand with a 20–50% target, not by the tool, it lowered a threshold for all six |

Noise with no rhythm in it at all (four 15-minute runs, `--noise` on the
same tool) gave all three together 8–12% of the time and 0.6 to 1.9 gongs a
minute. **At rest this protocol is at chance**, as any protocol whose lines
are percentiles of the person's own baseline is.

- **Playback through Coherence Recorder's renderer, offline** (2026-12-10,
  run against the Recorder, not by this repository's tests). The protocol
  file was stepped by the Refrain engine on authored tones, and every engine
  event was dispatched to the Recorder's `AudioRenderer` (branch
  `feat/alpha-theta-soundscape-sounds`, commit `d135897c`) loaded with the
  `delta_theta_alpha_soundscape_v1` sound folder through the resolver a live
  start uses, `resolve_texture_manifest(ir, folder)`. Through the stages
  brook, ocean, deep, ocean (delta over its ceiling), deep, brook, the last
  second of sound out of the renderer was that stage's own file and nothing
  else: a normalised match of 1.000 against that file and under 0.06 against
  the other two. The high gong played twice and the low gong once. The
  result was the same on the Python and the Rust engine.

What has not been checked:

- A session, of any length, on anyone: not a live session in the running
  app, not through a real audio device, not with a person.
- **Sleep.** Nobody in the recordings slept. The measurements show how often
  awake people cross the ceiling. They do not show that it catches sleep.
- **Whether the drift guard's trips are eye movements.** On authored bumps it
  behaves as described below. On the recordings it tripped up to twice a
  minute, and what tripped it was not examined.
- The level curve, the floor, the layer attack and release, and the
  autopilot's 5–25% target and 20-point balance margin.
- The behavioural fuzz gate. It skips this file, as it skips the alpha/theta
  one, because it cannot yet represent a threshold whose value is a control.
- What a guard sounds like. The Feedback section says what the Recorder's
  source and its own tests say a person hears during a hold and during the
  mute. The offline playback check did not cover a guard.

## Purpose

An amplitude-based delta/theta/alpha protocol in the spirit of
[`alpha_theta_soundscape`](alpha_theta_soundscape.md). It rewards energy at
three harmonically related frequencies at once: the person's alpha peak *f*,
half of it and a quarter of it. For a 9.6 Hz peak that is 9.6, 4.8 and 2.4
Hz; the defaults are 10, 5 and 2.5 Hz.

One of three background sounds is always the current one, and the deepest
stage reached decides which: a brook, then ocean waves once theta is over its
threshold, then a deeper sound once delta is also inside its window. A high
gong marks alpha and theta staying over their thresholds together. A low
gong marks all three together, which is the target.

**What is taken from `alpha_theta_soundscape`:** the montage; the session
shape; held thresholds seeded at the 55th percentile of the last 110 seconds
of a silent baseline; one sound above zero at a time; the level curve and
its floor; the gong mechanics and the gong switch; the movement guard;
muting after five seconds of high slow activity; a reward block that only
scores; and the autopilot step and timing. That protocol replicates a
published design. This one borrows its machinery and none of its evidence.

**What is new and untested:** the idea itself; the band width; the
smoothing; the delta window and its ceiling; the third sound; what the two
gongs mean; the one second a stage must hold before its gong; the drift
guard; the reward; and the autopilot target. Each is a starting point of
ours.

**Where the doubling comes from.** Klimesch proposed that the centre
frequencies of the EEG rhythms form a doubling series, with 2.5, 5 and 10 Hz
for delta, theta and alpha [1, 2]. That proposal is where the three
frequencies come from. It is a hypothesis about how rhythms are arranged. It
is not a training method, and it is not cited here as evidence that
rewarding the three bands does anything.

### What it cannot tell apart

- **Amplitude, not timing.** It rewards energy at the three frequencies. It
  never checks that the waves line up in time, so three strong bands that
  have nothing to do with each other count in full. On the resting
  recordings the three bands rose and fell independently, and the protocol
  counted them together exactly as often as chance predicts.
- **One slow wave can fill all three windows.** A wave that repeats at *f*/4
  and is not a smooth sine has overtones at exactly twice and four times its
  frequency, which are the theta and alpha windows. One sharp-edged slow
  wave, or an eye movement, puts energy in all three at once. The drift
  guard, when switched on, holds the sound on the larger slow eye movements
  and on electrode drift. Nothing here tells a sharp slow wave from three
  rhythms.
- **Falling asleep raises slow activity too.** That is why delta is rewarded
  only inside a window, and why the sound goes quiet when delta stays over
  its ceiling. The ceiling has not been checked against anyone falling
  asleep.
- **Nobody has tested whether training this does anything.**

## Signal path and training rule

One referential channel, Pz by default.

| Signal | Band at the defaults | Processing | Reaches half / 90% of a tone's level after |
| --- | --- | --- | --- |
| `alpha_envelope` | 8.9–11.2 Hz, centred on `alpha_peak_hz` | bandpass → Hilbert magnitude → 0.25 s smoothing | 0.7 s / 1.0 s |
| `theta_envelope` | 4.5–5.6 Hz, centred on `theta_center_hz` | same | 1.2 s / 1.6 s |
| `delta_envelope` | 2.2–2.8 Hz, centred on `delta_center_hz` | same, 0.5 s smoothing | 2.2 s / 3.0 s |
| `trace_level` | 1–30 Hz | bandpass → Hilbert magnitude → 0.1 s smoothing | as in the alpha/theta file |
| `drift_level` | 0.5–1.5 Hz | second-order bandpass → rectify → 0.2 s average | the eye-guard detector of `theta_down` |

**The bands.** Each band runs from its centre ÷ √1.25 to its centre × √1.25,
about 11% either side, so the three are equally wide in proportion: about
2.2, 1.1 and 0.56 Hz. Energy at 6.5 Hz does not count as theta, and energy
at 3.5 Hz does not count as delta.

**Three centre controls, set by hand.** Set `alpha_peak_hz` to the person's
alpha peak, `theta_center_hz` to half of it and `delta_center_hz` to a
quarter of it. **Nothing checks that they are.** The idea calls for one
control, but the language cannot yet derive a band centre from a control by
arithmetic: `center: alpha_peak_hz / 2` resolves and then fails when the
engine builds the filter. All three are fixed when the session starts,
because the thresholds are seeded for the bands in use. This protocol does
not measure the peak.

**The bands are slow.** A narrow band cannot respond quickly, and the lower
it is the slower. The delays in the table were measured at 250 Hz with a
tone switched on at the band centre. The band filter sets most of each
delay; the smoothing is the least that keeps the envelope steady. Delta
carries 0.5 s because the Hilbert stage leaves a ripple at twice the
frequency on a band this low (6% of the level with 0.25 s, 3% with 0.5 s).
That stage also reads a 2.5 Hz tone about 18% low and a 5 Hz tone about 3%
low. Every line is seeded from the person's own envelope, so the under-read
cancels. **What the person hears trails delta by two to three seconds**,
before the host's cross-fade.

**Thresholds.** `alpha_threshold_uv`, `theta_threshold_uv` and
`delta_threshold_uv` are measured once, at the end of the baseline, as the
55th percentile of each envelope over the last 110 seconds, as in the
alpha/theta file. After that they are **held**.

**The delta window.** Delta has a second line, `delta_ceiling_uv`, seeded at
two and a half times the baseline median of the delta envelope and then
held. Delta is "in its window" while it is at or over its threshold and
under its ceiling. The ceiling is a multiple of the median, the form the
alpha/theta file uses for its sleep limit, and not a high percentile: 110
seconds of a band this narrow holds only a few dozen independent values, so
a 95th percentile would rest on the two or three largest slow bursts of the
baseline, or on one eye movement. The multiple was chosen from the table
under Status. It is an untested starting point, and the operator can move
it at any time.

**Which sound.** Exactly one of the three is above zero at any moment.

| Current sound | While | Its level follows |
| --- | --- | --- |
| Brook | theta is under its threshold | alpha |
| Ocean | theta is at or over its threshold and delta is not in its window | theta |
| Deep | theta is at or over its threshold and delta is in its window | delta |

The ladder is not strict. The deep sound needs theta and delta. It does not
need alpha. Only the low gong and the reward need all three.

**How loud.** The current sound's level follows its own band on the
alpha/theta file's curve: 0.15 at or below half the band's threshold, 0.575
at the threshold, 1 at one and a half times the threshold or above, linear
in between. The brook can sit at 0.15, which keeps the session from going
silent. The ocean and the deep sound are current only at or over a
threshold, so they run from 0.575 to 1. The deep sound's level does not
depend on the ceiling: it reaches full at one and a half times the delta
threshold, which at the seeded values is inside the window.

**Gongs.** A gong needs its condition to hold for `gong_hold` (1 s). After
sounding, the condition must be false for 2 s before the same gong can sound
again, and the host is asked to leave at least 8 s between two gongs of the
same kind.

| Gong | Condition |
| --- | --- |
| High (`feedback_pair_gong`) | alpha and theta over their thresholds, delta **outside** its window |
| Low (`feedback_stack_gong`) | alpha and theta over their thresholds, delta **inside** its window |

The two conditions cannot both be true, so the low gong replaces the high
one as delta comes in, and two gongs are never closer together than
`gong_hold`. Delta over its ceiling is outside the window, so the high gong
can sound then, until the mute below.

**Guards.**

| Guard | Trips when | What it does |
| --- | --- | --- |
| Delta high (`delta_high`) | `delta_envelope` has been over its ceiling for 5 s (dips under 0.5 s forgiven) | Mutes the three sounds and both gongs until delta is back under; 1 s release |
| Movement (`artifact`) | `trace_level` is over five times its baseline median | Holds the sounds where they were; no gong; 0.5 s release |
| Slow drift (`drift`), off unless switched on | `drift_level` is over four times its baseline median | Holds the sounds where they were; no gong; 3 s release |

All three limits are measured from the baseline and do not adapt. The table
says what the protocol's outputs do. What a person hears during each guard
is the host's doing: in Coherence Recorder a hold cannot be heard and the
mute is a faint brook (see Feedback).

Delta at or over its ceiling leaves the window at once: the ocean becomes
the sound. The mute follows only if it stays there for five seconds, so that
a single slow burst or a movement does not cut the sound.

**The drift guard is off unless switched on.** The session is eyes closed at
a posterior site, and against a mastoid or ear reference a slow eye movement
is small there. On the resting recordings the guard held the sound up to 12%
of the time, on trips nobody examined. Switch it on when the reference
electrode is near the eyes, or when the deep sound comes on with no slow
rhythm in the trace. That it is not needed at Pz is a judgement, not a
measurement.

The guard exists because a slow eye movement or a drifting electrode
puts energy in the delta band without any delta rhythm. On authored signals,
with a 16 µV drift limit and a 2 µV delta threshold:

- the hold begins 0.7 to 1.0 s before the delta envelope crosses its
  threshold, and lasts 3 s after the drift level clears, because the delta
  filter rings on. That covers a shift of gaze of up to 100 µV with half a
  second to spare. After a 200 µV one the delta envelope stays over its
  threshold 0.7 s longer than the hold;
- a 60 µV half-second bump or a 75 µV shift of gaze trips it;
- **a 50 µV shift of gaze does not trip it**, and lifts the delta envelope
  over that threshold for about three seconds. With the guard off and alpha
  and theta over their thresholds, the 60 µV bump alone, with no delta
  rhythm present, brings on the deep sound and sounds the low gong.

`reward.event` is true while alpha and theta are over their thresholds and
delta is in its window, for one second. It exists for scoring and review.
Nothing sounds on it. Its four named checks are `alpha`, `theta`, `delta`
(over its threshold) and `delta_ceiling` (under its ceiling).

## Session flow

| Stage | Duration | Feedback | Purpose |
| --- | ---: | --- | --- |
| Baseline | 2 min | Quiet | Eyes closed and still; seeds the three thresholds, the delta ceiling and the two guard limits |
| Training | 15 min | Active | One continuous period of feedback |

The feedback length can be set from 15 to 30 minutes before the session
starts.

If the baseline is cut short, skipped, or loses signal for part of it, the
lines cannot be measured and **the session stays silent** for its whole
length. That is Refrain's rule for a seeded control. Start again.

There is no closing quiet stage, for the reason the alpha/theta guide gives:
in Coherence Recorder a muted stage cuts the sound in a tenth of a second,
while stopping a session fades it over two seconds.

## Feedback

The protocol declares five outputs and what each means. How they sound is
the host's decision.

| Output | Kind | Asset role | Meaning |
| --- | --- | --- | --- |
| `feedback_brook` | Layer, 0 or 0.15–1 | `brook` | Current while theta is under its threshold; follows alpha |
| `feedback_ocean` | Layer, 0 or 0.575–1 | `ocean` | Current while theta is at or over its threshold and delta is not in its window; follows theta |
| `feedback_deep` | Layer, 0 or 0.575–1 | `deep` | Current while theta is at or over its threshold and delta is in its window; follows delta |
| `feedback_pair_gong` | Event | `gong_high` | Alpha and theta have stayed over their thresholds, delta outside its window |
| `feedback_stack_gong` | Event | `gong_low` | All three together, delta inside its window |

The layers ask for a three-second attack and a six-second release, and their
priorities rise with the ladder (brook, ocean, deep). The water is the
background: the declaration turns the separate external background off. An
event carries no level, so how loud a gong is belongs to the sound files and
the host.

A host that does not read the `feedback` declaration will play nothing:
there is no `audio_gain` or `audio_chime` fallback.

### In Coherence Recorder today

Read from the Recorder's source and tests on 2026-12-10 (branch
`feat/alpha-theta-soundscape-sounds`, commit `d135897c`). The stages and
gongs were also played through its renderer offline (see Status); the rest
has not been run with this protocol.

- **Its mixer has one active layer.** Of the layers above zero it plays the
  one with the highest priority, for any number of layers. That is why
  exactly one output is above zero here.
- **It needs a folder of sounds.** The protocol names no bundled pack, so
  "Folder of sounds" must name a folder holding `brook.wav`, `ocean.wav` and
  `deep.wav` (the three the same length, in the format the alpha/theta guide
  lists) and `gong_high.wav` and `gong_low.wav`. That Recorder branch carries
  such a folder, `delta_theta_alpha_soundscape_v1`.
- **What the person hears during a guard:**

  | Guard | What is heard |
  | --- | --- |
  | Movement hold, drift hold | The sound stays as it was, at the level it had, through the guard and its release. Nothing audible marks it, and no gong sounds |
  | Delta-high mute | The sound drops to the brook at a tenth of its level until delta is back under its ceiling. It is not silence |
  | Baseline stage | Silence |

  A hold is therefore inaudible. Switched on, at its default limit, the
  drift guard held
  the sound for up to 12% of the time on the resting recordings (its trips
  plus its 3 s release): for that share of the session what is heard is
  what the bands were doing when the hold began.
- **A new gong cuts off one that is still ringing**, and both gongs share
  one level, as for the alpha/theta protocol.
- **Load the file with "Open protocol file…"** until the Recorder's pin on
  this library moves to a release that contains it, and choose "Continuous
  texture".
- **It needs a Recorder on Refrain 0.31 or later**, which is what the
  Recorder pins. Under Refrain 0.29.0 this file does not compile, and
  neither does `alpha_theta_soundscape`: both stop at the same construct, an
  on/off switch written as a `boolean` control. With that one construct
  rewritten the old way, both compile and step under 0.29.0, so this file
  adds nothing that the alpha/theta file does not already need.

## Controls

| Control | Default | Range | Live | Effect |
| --- | ---: | --- | :---: | --- |
| Alpha threshold | seeded (8.0 µV if unseeded) | 0.2–100 µV | Yes | The anchor of the brook's level curve, and alpha's part in both gongs |
| Theta threshold | seeded (3.0 µV if unseeded) | 0.2–100 µV | Yes | The point at which the brook gives way, the anchor of the ocean's level curve, and theta's part in both gongs |
| Delta threshold | seeded (2.0 µV if unseeded) | 0.2–100 µV | Yes | The bottom of the delta window and the anchor of the deep sound's level curve |
| Delta ceiling | seeded (5.0 µV if unseeded) | 0.4–300 µV | Yes | The top of the delta window, and the level at which the mute starts counting. **Never moved automatically** |
| Gongs | On | On / off | Yes | Off silences both gongs and changes nothing else |
| Time in a stage before its gong | 1 s | 0.5–5 s | Yes | Longer makes gongs rarer; at 2 s they all but disappear (see Status). A host sets it in milliseconds |
| Feedback length | 15 min | 15–30 min | No | Length of the Training stage |
| Training site | Pz | Host-supported placements | No | Active electrode |
| Alpha peak frequency | 10 Hz | 8–12 Hz | No | Centre of the alpha band. Set to the person's peak, to 0.1 Hz |
| Theta centre | 5 Hz | 4–6 Hz | No | **Set to half the alpha peak** |
| Delta centre | 2.5 Hz | 2–3 Hz | No | **Set to a quarter of the alpha peak** |
| Mute while delta stays over its ceiling | On | On / off | Yes | Off removes the mute and leaves the window where it is |
| Movement guard | On | On / off | Yes | Enables the movement hold |
| Movement limit | seeded | 10–500 µV | Yes | Five times the baseline median of `trace_level` |
| Slow-drift guard | Off | On / off | Yes | Enables the drift hold |
| Slow-drift limit | seeded | 1–500 µV | Yes | Four times the baseline median of `drift_level` |

The language has no step size for a control, so the 0.1 Hz precision of the
alpha peak is the host's to offer.

## Autopilot

Offered, and off unless the operator turns it on for the session. With it
off the same changes are shown as suggestions.

| | |
| --- | --- |
| Judges | `reward.event`: all three together, as a share of clean training time |
| Target | 5–25% |
| May move | `alpha_threshold_uv`, `theta_threshold_uv`, `delta_threshold_uv`, each 10% at a time, automatically |
| Never moves | `delta_ceiling_uv`, the guard limits, the band centres |
| Watches | the Training stage; two clean minutes before any judgement; two minutes between moves |
| Under 5%: the full stack almost never happens | eases the limiter: lowers the threshold of the band furthest below the rate its seed was drawn for (45%) |
| Over 25%: the stack is too easy | raises the alpha threshold first, then theta, then delta |
| Inside 5–25%, one band over its own line more than 65% of the time | raises that band's threshold one step (`balance_margin = 20%`) |
| Inside 5–25% otherwise | holds: "On track" |
| When the ceiling is the limiter | says so and holds: "Delta is over its ceiling too much of the time for the stack to hold. The person may be drowsy, or the ceiling may be set too low; it is not moved automatically." |
| Guards | holds, with a message, when the delta-high mute, the movement hold or the drift hold is up more than 15% of training time |
| Provenance | Exploratory. Peak Mind practice team 2026; untested starting points, not taken from any study |

**Where the 5–25% comes from.** It was chosen to contain where
baseline-seeded lines start. On the six resting recordings all three held
together 5–11% of the time (8–12% on noise), and the advisor's verdict at
the end of every block was "On track". It is an untested starting point.
The alpha/theta file keeps one band over its threshold 30–65% of the time;
that does not carry over, because three bands each over their line about
half the time are together far less often. Three unrelated bands at 37%
each are together 5% of the time, and at 63% each, 25%.

**Why not higher.** A range that starts above the seeded lines makes the
advisor lower every line from the first minute, until the ocean is on
nearly all the time and tells the person nothing. With a 20–50% target that
is what it proposed for all six recordings.

**What each end means in practice.** Under 5% the full stack almost never
happens, so the limiter is eased: a threshold is lowered. Over 25% the stack
is too easy, so a threshold is raised.

**The balance margin, and what it does not do.** Inside the range, a band
that is over its own line more than 65% of the time is raised one step: 20
points over the 45% its seed was drawn for, which is also the top of the
alpha/theta file's range for one band. On authored signals:

- theta alone far over its line, the stack on target: theta is raised, two
  minutes apart, until it is back near 65%. Alpha is not touched;
- alpha and theta both over their lines about 70% of the time, so the stack
  starts too easy: alpha is raised three times, the stack comes back into
  range, and then theta is raised twice. Without the margin all the moves
  were alpha's and theta stayed over its line 72% of the time;
- the three bands as in the baseline, or all three up together to 60%:
  nothing moves.

It does not change which threshold is raised while the stack is over 25%.
That is still alpha. A session that starts far too easy spends its moves on
alpha before the others get a turn: with alpha and theta both over their
lines about 90% of the time, nine moves and 18 minutes, which is longer
than the default session. The delta ceiling has no line of this kind and is
never rebalanced.

**Why there is a tightening order.** Without one the advisor tightens the
check that passes most often. Here that is the ceiling check, which has no
knob. Alpha goes first because asking for more of the fastest band carries
the least risk of rewarding drowsiness.

**Why "delta in its window" is two checks.** Autopilot may only move a knob
automatically when a check compares its signal directly against that knob.
A combined window check does not, and the compiler refuses it. Two checks
also let the advisor say which side of the window is the limiter.

## Practitioner notes

- **Set the three centres before the session**, from a measured alpha peak.
  A wrong peak moves all three bands off what the idea is about, and nothing
  in the protocol will show it.
- **Watch for sleep yourself.** The ceiling and its mute are a backstop that
  has not been tested against sleep, and delta is being rewarded just under
  it.
- **Watch the eyes and the electrode.** Slow movement under closed lids is
  what this protocol most easily mistakes for delta. The drift guard is
  off by default; if the deep sound comes on with no slow rhythm in the
  trace, switch it on. If it is then up often, the delta readings between
  its holds deserve less trust, not more.
- **Expect the feedback to lag.** The deep sound and the low gong answer to
  what delta was doing two to three seconds earlier.
- **A silent stretch is the Baseline stage or a failed baseline. A stretch
  with only a faint brook is the delta-high mute.** A hold cannot be heard
  at all (see Feedback), so watch the guard readouts.
- **Gongs at rest mean nothing.** Noise produces one or two a minute. Only
  a change against the person's own baseline rate is information.
- The person should be reclined, eyes closed, wearing headphones, with the
  three sounds explained beforehand, and should be given time afterwards, as
  the alpha/theta guide describes for eyes-closed sessions.

## Recorded data and review

The host should keep the raw EEG, the three envelopes, the four seeded lines
and every later change to them, the three guard states, each gong, the
position of each switch, the three centre frequencies, and the stage
boundaries.

No `review_*` metadata is declared, for the reason the alpha/theta guide
gives: Coherence Recorder's review contract requires a ratio target control,
and this protocol has no ratio target.

Time over each line, time in each stage and time with all three together can
be computed from the saved envelopes and lines. Compare them with the
person's own baseline rates and with chance (above), not with zero.

These are descriptions of a recording. They do not establish a subjective
state or an effect on the person.

## Provenance

| Element | Origin | What the source supports | Local adaptation |
| --- | --- | --- | --- |
| Three frequencies at *f*, *f*/2, *f*/4 | [1, 2] | A proposal that EEG rhythm centre frequencies form a doubling series (2.5, 5, 10 Hz). Not a training method | Three narrow bands, all rewarded. Ours, untested |
| Rewarding the three together | Ours | Nothing | Amplitude only; no check of timing |
| Band width (ratio 1.25) and smoothing | Ours | Nothing | Chosen to keep the bands narrow; delays measured |
| Montage, baseline, 55th-percentile seeds, held thresholds, 15 minutes | `alpha_theta_soundscape` | That file's sources support them for 5–8 and 8–11 Hz bands | Applied unchanged to different, narrower bands |
| One sound above zero at a time | `alpha_theta_soundscape`, and the Recorder's mixer | — | Extended from two sounds to three |
| Level curve and 15% floor | `alpha_theta_soundscape` (its own, untested) | Nothing | Unchanged |
| Delta window and its ceiling at 2.5 times the baseline median | Ours | Nothing. The multiple was chosen so that nobody awake was muted in 8.2 minutes of resting EEG | Untested against sleep |
| Mute after 5 s over the ceiling | `alpha_theta_soundscape`'s sleep guard | That file's source states a 1–4 Hz inhibit, with no threshold or action | The limit is this file's ceiling, on a 0.56 Hz band |
| Gong mechanics and switch | `alpha_theta_soundscape` | — | Hold time 1 s, from the measured rates |
| What the gongs mean (top pair; full stack) | Ours | Nothing | — |
| Movement guard | `alpha_theta_soundscape` | — | Unchanged |
| Drift guard | The eye-guard detector of `theta_down`, on 0.5–1.5 Hz | Nothing for this band or this use | Limit at four times the baseline median, from the measured rates; 3 s release, from authored signals |
| Autopilot step and timing | `alpha_theta_soundscape` (its own, untested) | Nothing | Unchanged |
| Autopilot target 5–25%, balance margin of 20 points, and tightening order | Ours | Nothing. The range was chosen to contain where seeded lines started on six resting recordings (5–11%) | Untested |

## Evidence limits

There is no evidence for this protocol. It has not been run on anyone.

The doubling proposal [1, 2] concerns how the frequencies of rhythms relate
to each other. This protocol does not test that proposal and does not rely
on it being true: it would run the same on any three bands. It rewards
amplitude and never checks timing, so it cannot tell three related rhythms
from three unrelated ones, or either from the overtones of one slow wave.

The measurements in this guide are of eight minutes of six awake people at
rest, with a baseline half as long as the protocol's own. They describe how
often things happen without training. Passing this repository's tests
establishes what the software does. It does not establish an effect.

## References

1. Klimesch, W. (2013). An algorithm for the EEG frequency architecture of
   consciousness and brain body coupling. *Frontiers in Human Neuroscience,
   7*, 766.
   [doi:10.3389/fnhum.2013.00766](https://doi.org/10.3389/fnhum.2013.00766)
   · [PMC3824085](https://pmc.ncbi.nlm.nih.gov/articles/PMC3824085/)
   (an opinion article; checked 2026-12-10)
2. Klimesch, W. (2018). The frequency architecture of brain and brain body
   oscillations: an analysis. *European Journal of Neuroscience, 48*(7),
   2431–2453.
   [doi:10.1111/ejn.14192](https://doi.org/10.1111/ejn.14192)
   · [PMC6668003](https://pmc.ncbi.nlm.nih.gov/articles/PMC6668003/)
   (checked 2026-12-10)

Both are cited for where the three frequencies come from, and for nothing
else.

## Revision history

- **1.0.0:** First draft.
