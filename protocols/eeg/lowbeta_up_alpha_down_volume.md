# Low-beta up, alpha down

Companion guide for [`lowbeta_up_alpha_down_volume.refrain`](lowbeta_up_alpha_down_volume.refrain).
It is the continuous form of a gate, `lowbeta_up_alpha_down`, that switches a
tone on and off from the same three bands. The gate was built and measured
alongside this file but does not ship in the library; where this guide says
"the gate", the figures are from those measurements.

## Status

| Field | Value |
| --- | --- |
| Protocol version | 1.7.0 |
| Library status | **Draft - untested as a complete system** |
| Evidence tag | Exploratory |
| Default site | Fz, referenced to the amplifier reference |
| Default session | 22.5 minutes: 2 min muted warm-up, one 20 min block, 30 s muted cooldown |
| Engine | Needs Refrain 0.31 (the guard and chime switches); earlier versions tested on Refrain 0.29.0, on both the Python evaluator and the Rust core |

The file parses, resolves and runs on both evaluators, and its volume, guards,
smoothing and thresholds are pinned by tests on synthetic signals. Its behaviour
on real signals was measured by replaying five single-channel recordings
(below). It has not been used in a live session, and nobody has listened to it.
Treat the defaults as a starting point.

## Purpose

A volume that follows two bands. It gets louder as 13-15 Hz rises above its
threshold and 8-12 Hz falls below its own, and quieter as either goes the other
way. The host can use it as the loudness of a tone or of the trainee's own
music. It is meant for the same use as the gate, where a tone that stops and
starts 20-28 times a minute is in the way.

## Signal path and training rule

One referential channel at the chosen site, default Fz. The three band readings
are the gate's, unchanged (`band_envelope`, `kind: "weighted"`):

| Signal | Default band | Declared latency | Realised delay | Correlation with a zero-phase reference (median / worst) |
| --- | --- | --- | --- | --- |
| `up_envelope` | 13-15 Hz | 256 ms | 296 ms | 0.925 / 0.917 |
| `alpha_envelope` | 8-12 Hz | 256 ms | 256 ms | 0.979 / 0.977 |
| `high_beta_envelope` | 20-30 Hz | 100 ms | 100 ms | 0.973 / 0.971 |

The 13-15 Hz and 8-12 Hz bands are only 1 Hz apart. A steady tone's reading in
the neighbouring band, relative to its reading in its own band: 13 Hz read by
8-12 Hz, -23 dB (7%); 14 Hz, -30 dB (3%); 12 Hz read by 13-15 Hz, -20 dB (10%);
10 Hz, -27.5 dB (4%). These figures were measured for the gate, whose
envelopes these are.

Each trained band's envelope then goes through one exponential average of
`volume_smoothing` (default 100 ms, live; two of 400 ms in a row until 1.3.0)
(`up_smooth`, `alpha_smooth`). Everything that decides the volume reads those
averaged envelopes:

```
up score    = sigmoid(up_smooth / up_t,       midpoint 1, steepness 6)
down score  = sigmoid(alpha_t / alpha_smooth, midpoint 1, steepness 6)
audio_gain  = up score x down score
```

Each score is 0.5 when its band sits exactly at its threshold. With both bands
at their thresholds the volume is 0.25; it is near 1 only when both are well on
target, and near 0 when either is well off. It does not reach 0 because a band
moved. Only a guard, or a muted phase, silences it.

| 13-15 Hz, relative to its threshold | Up score | | 8-12 Hz, relative to its threshold | Down score |
| --- | --- | --- | --- | --- |
| 0.5x | 0.05 | | 2x | 0.05 |
| 0.75x | 0.18 | | 1.33x | 0.18 |
| 1x | 0.50 | | 1x | 0.50 |
| 1.25x | 0.82 | | 0.8x | 0.82 |
| 1.5x | 0.95 | | 0.67x | 0.95 |

### Why the averaging, and what it costs

A 2 Hz band's amplitude fluctuates at about its own bandwidth. Without
averaging, the product of the two scores changed by 0.6 between samples taken
100 ms apart one time in ten. Measured on the recordings below:

| Averaging | Added delay to half | Volume, 10th / 50th / 90th percentile (recording 5) | Change per 100 ms, 90th percentile (recording 5 / worst) |
| --- | --- | --- | --- |
| none | 0 s | 0.03 / 0.39 / 0.98 | 0.61 / 0.65 |
| 1 x 400 ms | 0.28 s | 0.08 / 0.34 / 0.78 | 0.18 / 0.18 |
| 1 x 1000 ms | 0.69 s | 0.10 / 0.31 / 0.59 | 0.080 / 0.088 |
| 2 x 300 ms | 0.50 s | 0.08 / 0.33 / 0.72 | 0.105 / 0.117 |
| **2 x 400 ms** | 0.67 s | 0.09 / 0.33 / 0.67 | 0.074 / 0.086 |
| 2 x 500 ms | 0.84 s | 0.10 / 0.31 / 0.62 | 0.055 / 0.066 |
| 2 x 600 ms | 1.01 s | 0.10 / 0.31 / 0.58 | 0.044 / 0.053 |

More averaging means a steadier volume, a narrower range and a longer delay.
2 x 400 ms is the shortest that keeps the 90th-percentile change under 0.10 on
every recording, and was the choice until 1.3.0.

1.3.0 puts latency first. Reward latency is the constraint (a 250-350 ms
guideline, Sherlin et al. 2011; in the one controlled EEG study, feedback at
244 ms left lasting change and at 744 ms none, Belinskaia et al. 2020), and
2 x 400 ms took 1.12 s from a step to half the change. Smoothing is now one
stage set by `volume_smoothing`, default 100 ms, adjustable live. Measured on
the tests' synthetic step and rhythms, through the Coherence Recorder's own
volume smoother (50 ms up, 300 ms down):

| `volume_smoothing` | First response | Halfway | Change per 100 ms, 90th percentile |
|---|---|---|---|
| none | 0.23 s | 0.31 s | 0.24 |
| **100 ms (default)** | 0.30 s | 0.40 s | 0.21 |
| 150 ms | 0.33 s | 0.45 s | 0.19 |
| 400 ms | 0.44 s | 0.63 s | 0.12 |
| 2 x 400 ms (until 1.3.0) | 0.73 s | 1.05 s | 0.07 |

The gate this replaced, heard as choppy, changed by 0.40-0.45. Raise
`volume_smoothing` for a trainee who finds the default jittery.

From a step in both bands at once to the volume reaching half its change
(synthetic signal, through the recorder's input filters): 1.12 s rising,
0.76-0.78 s falling. The gate on the same signal: 0.66-0.70 s to start,
0.40-0.44 s to stop.

### The 20-30 Hz guard

A mute, separate from the volume. Once the 20-30 Hz level has been over its
limit for 100 ms the volume is cut to 0; it returns 200 ms after the level drops
back under. The level is the 100 ms envelope through a 200 ms average, and the
limit is the warm-up median of that level times `hbeta_guard_margin` (default
3), held for the session in both threshold styles.

Share of the block muted and mutes per minute, by margin:

| Recording | 1.5x | 2x | 3x | 4x | 6x |
| --- | --- | --- | --- | --- | --- |
| 1 (Cz) | 15% / 18 | 3% / 3.6 | 0.8% / 1.0 | 0.1% / 0.3 | 0 |
| 3 (Cz) | 4% / 7 | 0 | 0 | 0 | 0 |
| 4 (Cz, noisy) | 6% / 11 | 0.1% / 0.2 | 0 | 0 | 0 |
| 5 (Fz), quiet part | 12% / 14 | 3% / 2.7 | 0.3% / 0.7 | 0 | 0 |
| 2 (Pz, eyes closed, movement) | 25% / 19 | 12% / 5.7 | 7.5% / 3.3 | 5.5% / 2.3 | 3.7% / 1.5 |
| 5 (Fz), paused part | 97% / 1.7 | 95% / 2.0 | 90% / 10 | 77% / 19 | 48% / 30 |

Without the 200 ms average the same guard at 2x cut the volume 24-26 times a
minute on recordings 1 and 5.

### The muscle guard

Off by default (`artifact_guard`). When on: 65-100 Hz, a 50 ms envelope through
a 200 ms average, the same debounce and release, limit = warm-up median times
`emg_guard_margin` (default 4). The right margin depends on the amplifier. On
recording 5 the warm-up median was 0.67 uV and a 1.5x limit muted 21% of the
quiet part, 13 times a minute; at 4x, 1.6% and 1.7 a minute. On the other four
the warm-up median was 2.9-15 uV, the amplifier's own noise, and 4x is almost
never reached, so the guard needs a lower margin there to do anything.

### The drowsiness guard

**On by default.** This protocol rewards less 8-12 Hz activity and, without a
check, watches nothing slower. A rhythm that slows down and a rise in slow
activity often go with drowsiness, so the volume could be earned partly by
getting drowsy. The drowsiness guard silences the volume while slow activity
(5-8 Hz) stays well above where it was in the warm-up.

How it works: the 5-8 Hz level is averaged over 30 seconds and compared with
the same average measured during the last minute of the warm-up. When it has
been more than 1.5 times that warm-up level for 100 ms, the volume is cut to 0;
it comes back 200 ms after the level falls below. The warm-up level is held for
the whole session in both threshold styles. It is the slow form of the guard in
`smr_consolidated`; there is deliberately no fast theta mute and no eye guard,
because at Fz both would cut the volume on nearly every blink.

Why 5-8 Hz: a blink of 0.2-0.4 s puts most of its energy below 5 Hz, so starting
at 5 Hz keeps blinks out; ending at 8 Hz takes in an alpha rhythm that has slowed
to 7-8 Hz and stays clear of the trained 8-12 Hz band. Measured on two quiet Fz
recordings with synthetic additions (30 s, 1.5x):

| Added to the recording | 4-7 Hz | 4-8 Hz | 5-8 Hz (used) |
| --- | --- | --- | --- |
| Blinks of 100 uV every 2-4 s, after the warm-up | on 0-1% | 0% | 0% |
| Blinks of 200 uV | 51-94% | 9-84% | 0-2% |
| Blinks of 300 uV | 95-96% | 94-95% | 18-78% |
| Blinks of 300 uV, also in the warm-up | 0% | 0% | 0% |
| Alpha (9-11 Hz) rising | 0% | 0% | 0% |
| Drowsy drift: 5-8 Hz rising to 1.7-1.9x over 4 min | muted 98-100% of the last 3 min | 99-100% | 100% |
| The same drift with 150 uV blinks throughout | 17-78% | 49-94% | 93-100% |

The drift was built as a rhythm sliding from 9.2 to 7.5 Hz while it grows, plus
rising 4-7 Hz activity. Its first mute came 3.2-3.9 minutes after the 4-minute
rise began. A sudden sustained rise to 2.5 times the warm-up level mutes within
about half a minute.

On real sessions, replayed through the recorder's input filters (three Fz
sessions on a second, low-noise amplifier, two Cz sessions on a headband), the guard was
never on in the quiet stretches. Over whole blocks it was on 0-7.5% of the time.
Most of that was time the 20-30 Hz guard was already muting for muscle or
contact noise. The only session where it added much (4.1%) was one with a large
artifact at the end of the recording.

What it does not do:

- **Large blinks that start only after the warm-up can trip it.** Blinks of
  about 300 uV every 2-4 s add as much 5-8 Hz activity as a 1.5-fold rise. If
  the person blinked like that in the warm-up too, it does not trip.
- **It does not catch a rhythm that slows without growing.** In one client
  session the alpha peak moved from 9.2 to 7.5 Hz while 8-12 Hz fell. The
  guard's level stayed at most 0.70 of its limit.
- **Rises under about 1.3 times the warm-up level are not caught,** and rises of
  1.4-1.6 times are caught only part of the time.
- **A drowsy warm-up sets the limit too high,** and the guard is then blind.

**Turning it off.** Switch "Drowsiness guard" (`drowsy_guard`, under Advanced)
off, before the session or during it (it is live since 1.7.0). With it off,
every output is identical to the protocol without the guard. To make it less sensitive during a session, raise
"Drowsiness limit" (`drowsy_margin`). That setting is live.

While it is cutting the volume, the recorder's inhibit indicator reads
"drowsy", and the guard's on and off times are in the session record.

## Session flow

| Phase | Duration | Output | Notes |
| --- | --- | --- | --- |
| warmup | 2 min | muted | Filters settle; thresholds and guard levels are measured over the last minute |
| block | 20 min | on | One training block |
| cooldown | 30 s | muted | |

Durations are fixed.

## Feedback

`audio_gain`, always: the volume described above, 0 to 1. The host decides what
it drives. The recorder can use the same value to raise and lower the system
volume under the trainee's own music.

`audio_timbre`, always (since 1.1.0): the down score on its own, 0 to 1 -- near
1 with 8-12 Hz well below its threshold, 0.5 at it, toward 0 above. The volume
is both scores multiplied, so it cannot tell the trainee which band is off
target; this can. In the Coherence Recorder's warm voice it muffles the
sound, so too much 8-12 Hz veils it while the volume still follows both
bands. A host without such a voice ignores it.

`audio_chime`, on by default since 1.3.0 (switching `chime` off silences it, live): one
chime each time both bands have stayed on target (the scoring condition below)
for 0.5 s, not again until that condition has been false for 1 s, and at least
20 s after the last one (`chime_min_interval_s` in `meta`, enforced by the
host, since Refrain has no refractory period of its own): at most 3 a minute.
Before 1.2.0 it chimed the moment both bands came on target: 9.5-10.7 a minute
on the recordings measured, and about 11 a minute in a live session, which was
too frequent to bear. 1.2.0 made it wait for a 3 s hold, about 2.5 a minute;
1.3.0 keeps that rate but rings at the start of the hold, 0.5 s in (Sterman's
criterion), rather than 3 s after the burst that earned it.

`reward.event` is for session statistics. It is true while both averaged bands
are on the rewarded side of their thresholds and no guard's level is over
its limit, with the gate's timing (304 ms to start, dips up to 300 ms forgiven).
It held 39-52% of the block.

## Controls

Visible: `threshold_style` and one rate per trained band. Everything else is
under Advanced.

| Control | Default | Range | Live | Effect |
| --- | --- | --- | --- | --- |
| `threshold_style` | baseline | baseline / adaptive | no | Baseline: thresholds read from the last minute of the warm-up and held. Adaptive: each follows its band's last 2 minutes, so the volume re-centres |
| `up_reward_pct` | 20 | 15-85 | yes | Stored as a percentile: 20 means averaged 13-15 Hz is above its threshold 80% of the time. The recorder shows it as 80 (72 until 1.6.0) |
| `alpha_inhibit_rate` | 60 | 15-95 | yes | Averaged 8-12 Hz is below its threshold 60% of the time (75 until 1.6.0) |
| `site` | Fz | placement | no | Training site |
| `up_lo_hz` `up_hi_hz` | 13, 15 Hz | 1-45 | no | 13-15 Hz band edges |
| `alpha_lo_hz` `alpha_hi_hz` | 8, 12 Hz | 1-45 | no | 8-12 Hz band edges |
| `hbeta_lo_hz` `hbeta_hi_hz` | 20, 30 Hz | 1-45 | no | 20-30 Hz band edges |
| `up_threshold_uv` | 1.5 uV | 0.1-10 | yes | Baseline-style bar, seeded from the warm-up at the rate above |
| `alpha_threshold_uv` | 5.0 uV | 1-60 | yes | Same, for 8-12 Hz |
| `hbeta_guard_margin` | 3 | 1-20 | yes | 20-30 Hz limit, as a multiple of the warm-up median |
| `hbeta_guard_uv` | 2.5 uV | 0.5-50 | yes | That warm-up median, seeded |
| `artifact_guard` | off | switch | yes | Muscle guard |
| `emg_guard_margin` | 4 | 1-20 | yes | 65-100 Hz limit, as a multiple of the warm-up median |
| `emg_guard_uv` | 3.0 uV | 0.1-100 | yes | That warm-up median, seeded |
| `drowsy_guard` | on | switch | yes | Drowsiness guard |
| `drowsy_margin` | 1.5 | 1.1-2.0 | yes | 5-8 Hz limit, as a multiple of the warm-up level |
| `drowsy_window` | 30 s | 5-60 s | no | Averaging window of the 5-8 Hz level |
| `drowsy_guard_uv` | 5.0 uV | 0.5-60 | yes | That warm-up level, seeded |
| `theta_lo_hz` `theta_hi_hz` | 5, 8 Hz | 1-45 | no | Drowsiness band edges |
| `guard_debounce` | 100 ms | 4-300 | no | How long a guard's level must stay over its limit before it mutes |
| `chime` | on | switch | yes | Chime when both bands stay on target for 0.5 s (at most one per 20 s) |
| `volume_smoothing` | 100 ms | 20-800 ms | yes | One average on each trained band. Latency first: raise it only if the volume sounds jittery |

Band edges bake into the filters when the protocol resolves; changing them needs
a restart.

`artifact_guard`, `drowsy_guard` and `chime` are switches (`boolean` controls,
since 1.7.0; they were modes). A host sets one before compiling through
`settings` (true / false), or during the session with `set_control` (1.0 on,
0.0 off). They do not change the compiled program: the one mode left,
`threshold_style`, gives 2 programs (16 before 1.7.0).

## Measured behaviour

These figures were measured before the drowsiness guard was added and were not
re-measured on these recordings. On the sessions the guard was measured on, it
added 0-0.4% of muted time outside the 20-30 Hz guard's mutes, and 4.1% in one
session with a large artifact at its end.

Default controls, thresholds held from the warm-up, five single-channel
recordings at 250 Hz replayed through the recorder's own runner on the Rust
engine (0.5 Hz high-pass and 60 Hz notch as the recorder applies them). Only the
block counts. Recordings 1, 3 and 4 are a dry-electrode headband at Cz (4 has
five times the broadband level of the others); 2 is the same headband at Pz,
eyes closed, with movement; 5 is a second amplifier at Fz, of which only the
first three block minutes are quiet. The recordings are personal data and do not
ship here, so these figures cannot be regenerated from this repository.

| | This protocol | Gate |
| --- | --- | --- |
| Volume above 0.05 | 89-99% of the block | 46-63% (tone on) |
| Volume, 10th / 50th / 90th percentile | 0.04-0.15 / 0.32-0.45 / 0.72-0.84 | 0 / 0-0.44 / 0.97-0.99 |
| Change per 100 ms, 90th percentile | 0.077-0.087 | 0.40-0.45 |
| Largest change per 100 ms away from a mute | 0.23-0.33 | 1.0 |
| Cuts to 0 per minute | 0-3.3, all of them guard mutes | 20-28 |
| Muted by the 20-30 Hz guard | 0-0.8% (7.4% on recording 2) | no guard |
| Scoring event holds | 39-52% | 46-63% |

Recording 5 is counted by its quiet part. In the rest of it the live feedback
had been paused; 20-30 Hz sat at a median 5.5 times its warm-up level and
65-100 Hz at 4-12 times. Over that stretch the guard kept the volume off 90% of
the time and let short stretches through about 10 times a minute. Over the
whole block of that recording the volume was above 0.05 for 33% of the time.

## Autopilot

Since 1.4.0 the protocol carries a Refrain autopilot policy. When a host has
autopilot turned on, it watches the training block (never the muted warm-up or
cooldown) and, after 2 minutes of clean signal, may propose one change at a
time, no more often than every 3 minutes. Since 1.5.0 the host applies each
proposal itself when the practitioner has Autopilot on for the session; off,
every proposal is a suggestion. A line the practitioner moved by hand is never
moved back automatically: that proposal stays a suggestion (Refrain 0.30).
Autopilot never changes a guard setting.

It moves the setting that is live in the chosen threshold style. In the
baseline style (the default) the two rates only seed the lines once, at the end
of the warm-up, so autopilot moves the held lines themselves.

| Control | Threshold style | Step | Limits | Suggest or auto |
| --- | --- | --- | --- | --- |
| 13-15 Hz reward rate (`up_reward_pct`) | adaptive | 5 points | 15-50 (above its line 50-85% of the time) | Auto |
| 8-12 Hz held-down rate (`alpha_inhibit_rate`) | adaptive | 5 points | 50-80 | Auto |
| 13-15 Hz threshold (`up_threshold_uv`) | baseline | 10% of its value, to 0.1 uV | 0.1-10 uV (its range) | Auto |
| 8-12 Hz threshold (`alpha_threshold_uv`) | baseline | 10% of its value, to 0.1 uV | 1-60 uV (its range) | Auto |

8-12 Hz is trained down, so a lower 8-12 Hz line, or a lower held-down rate,
makes it harder.

**What it judges.** The share of clean training time with both bands on the
rewarded side of their lines (and no guard level over its limit): the
condition the scoring event and the chime use. The volume has no on and off,
but this share tracks it: on a synthetic block with 25 pairs of lines it ranked
with the mean volume almost exactly (Spearman 0.997). It is not the share of
time the trainee hears sound, which is nearly all of it.

**Target: 40-60%** (45-65% until 1.6.0). Each band's line is set from that
person's own warm-up, so each band lands near its design rate for anyone; how
often both are on target at once depends on how that person's two bands move
together, and is not set per person. On OpenNeuro ds003478 (12 adults at rest,
Cz, eyes open, lines seeded as this file seeds them):

| Design rates (13-15 Hz / 8-12 Hz) | 13-15 Hz above | 8-12 Hz below | Both on target: median [middle half] (range) |
| --- | --- | --- | --- |
| 72% / 75% (until 1.6.0) | 67-79% | 68-84% | 52% [50-56] (47-62%) |
| 80% / 60% (1.6.0) | 76-86% | 51-69% | 48% [44-50] (39-56%) |

40-60% holds 11 of the 12 at the 1.6.0 rates; 45-65% would call 4 of them too
strict straight away. This is rest without feedback; live, 8-12 Hz can drop
once the sound starts.

**Order.** When reward is above the target, the 8-12 Hz line is tightened
before the 13-15 Hz one: its warm-up line tends to sit above the running level
(live: 5.46 uV against about 3.9 uV), which leaves alpha barely trained.

**One band slack behind the other (1.6.0, Refrain 0.30).** The total is one
number for two bands, so a band can sit on its rewarded side nearly all the
time while the total looks fine: live, 8-12 Hz was below a line seeded at 75
for 83% of five minutes, barely trained. Autopilot now judges each band
against its design rate (baseline style): when the total is too low it eases
the band furthest below its own rate, and with `balance_margin = 10%` it
tightens a band more than 10 points above its rate while the total is on
target; if the total then drops under the target, it eases the other band
rather than undoing that. On the 12 resting recordings the margin never
fired (highest 8-12 Hz rate 69% against 70%). In the adaptive style the lines
follow the signal and none of this applies.

**Guards.** The 20-30 Hz, muscle and drowsiness guards each have a 15% ceiling
on the share of training time they are on. Over it, autopilot holds and shows
a plain message (for example "Muscle activity is silencing the sound often. Ask
the trainee to unclench the jaw and relax the forehead and neck, then check the
electrode is seated and the cable still.").

**Provenance tier: exploratory.** The target and steps come from this file's
design rates, one trainee's live runs and the resting replay above, and need
re-confirming on recorded training sessions. Citations: Sterman (protocol lineage); Peak
Mind practice team 2026 (autopilot numbers).

## Practitioner notes

- Expect a volume that sits around a third to a half, rises toward full when
  both bands move the right way for a second or more, and fades toward silence
  when either moves the wrong way. It fades below 0.05 one to five times a minute.
- It lags. A sustained change takes about a second to show. The gate is about
  0.4 s quicker and much choppier.
- Raising either rate lowers that band's bar and lifts the typical volume. At
  rates of 50 / 50 the median volume on the recordings was 0.18; at 72 / 75
  (the default until 1.6.0) it was 0.41; at 80 / 80 it was 0.51. The 1.6.0
  default, 80 / 60, was not measured on those recordings; on the synthetic
  test block it gave a median volume of 0.45-0.60 where 72 / 75 gave 0.60-0.68.
- In the adaptive style a sustained improvement stops being louder after a
  couple of minutes, because the bars follow it.
- When the guard cuts in, the volume drops to nothing at once and returns at
  once. If that happens more than about once a minute on a settled signal, raise
  `hbeta_guard_margin`. If the trainee is tensing, the guard is doing its job.
- There is no eye guard. A blink can move any of the bands. The drowsiness
  guard is built to ignore blinks of up to about 200 uV.

## Recorded data and review

The host should save the raw signal, the two averaged envelopes and their
thresholds, the guard levels and the volume. Time with the scoring event held
and the volume's distribution are measured behaviour of this file; they say
nothing by themselves about the trainee.

## Provenance

| Element | Origin | What the citation supports | Local adaptation |
| --- | --- | --- | --- |
| Rewarding a band up while watching other bands | Operant conditioning of the sensorimotor rhythm (Sterman) | The general approach | The 13-15 Hz and 8-12 Hz targets, the Fz site, the continuous product of two scores and every number here are a practitioner's design |
| Weighted band envelope | Smetanin et al. 2020 | The low-latency complex filter design | Latencies as in the gate |
| Debounced guards with limits held from the warm-up | `smr_consolidated` in this library | The construction | Margins and the 200 ms average on 20-30 Hz chosen by measurement on the recordings above |
| Drowsiness guard on a 30 s average of slow activity | `smr_consolidated` in this library | The construction | On by default; 5-8 Hz and margin 1.5 chosen by measurement against blinks and drowsy drifts (above) |

## Evidence limits

Five short recordings, three of them from one headband at one site, replayed
offline, say how the volume moves. They do not say what it sounds like or what
the training does. A rule that passes its tests on synthetic signals has not
been shown to have any effect.

## References

- Sterman M.B. Operant conditioning of the sensorimotor rhythm, foundational
  corpus, 1970s-1990s.
- Smetanin N., Belinskaya A., Lebedev M., Ossadtchi A. Digital filters for
  low-latency quantification of brain rhythms in real time. J Neural Eng
  2020;17(4):046022. doi:10.1088/1741-2552/ab890f

## Revision history

- 1.7.0 - the muscle guard, the drowsiness guard and the chime become run-time
  switches (`boolean`, Refrain 0.31) instead of modes: same names and
  defaults, live, set before compiling through `settings`, not `bindings`.
  2 compiled programs instead of 16.
- 1.6.0 (2026-12-04) - design rates 80% / 60% (were 72% / 75%), autopilot
  target 40-60% (was 45-65%), `balance_margin = 10%`; needs Refrain 0.30.
  From a live session in which the 8-12 Hz band went barely trained, and a
  replay of 12 resting recordings (OpenNeuro ds003478). The drowsiness margin
  stays 1.5: at 1.25 it fired on 2 of the 12 resting recordings (one 93% of
  the time).
- 1.5.0 - autopilot knobs apply themselves when Autopilot is on.
- 1.4.0 (2026-12-04) - an autopilot policy, suggest-only: the two trained
  checks are named, each band has a rate knob (adaptive style) and a threshold
  knob (baseline style), target 45-65%, 8-12 Hz tightened first, a message
  for each guard. See "Autopilot".
- 1.0.0 - first draft, with the drowsiness guard on by default.
