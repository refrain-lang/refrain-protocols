# Low-beta up, alpha down

Companion guide for [`lowbeta_up_alpha_down_volume.refrain`](lowbeta_up_alpha_down_volume.refrain).
It is the continuous form of a gate, `lowbeta_up_alpha_down`, that switches a
tone on and off from the same three bands. The gate was built and measured
alongside this file but does not ship in the library; where this guide says
"the gate", the figures are from those measurements.

## Status

| Field | Value |
| --- | --- |
| Protocol version | 1.0.0 |
| Library status | **Draft - untested as a complete system** |
| Evidence tag | Exploratory |
| Default site | Fz, referenced to the amplifier reference |
| Default session | 22.5 minutes: 2 min muted warm-up, one 20 min block, 30 s muted cooldown |
| Engine | Tested on Refrain 0.29.0, on both the Python evaluator and the Rust core |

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

Each trained band's envelope then goes through two 400 ms exponential averages
in a row (`up_smooth`, `alpha_smooth`). Everything that decides the volume
reads those averaged envelopes:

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
every recording.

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

`audio_chime`, only when `chime` is "on": one chime each time both bands come on
target (the scoring condition below), and not again until that condition has
been false for 1 s. On the recordings measured that was 9.5-10.7 a minute.

`reward.event` is for session statistics. It is true while both averaged bands
are on the rewarded side of their thresholds and neither guard's level is over
its limit, with the gate's timing (304 ms to start, dips up to 300 ms forgiven).
It held 39-52% of the block.

## Controls

Visible: `threshold_style` and one rate per trained band. Everything else is
under Advanced.

| Control | Default | Range | Live | Effect |
| --- | --- | --- | --- | --- |
| `threshold_style` | baseline | baseline / adaptive | no | Baseline: thresholds read from the last minute of the warm-up and held. Adaptive: each follows its band's last 2 minutes, so the volume re-centres |
| `up_reward_pct` | 28 | 15-85 | yes | Stored as a percentile: 28 means averaged 13-15 Hz is above its threshold 72% of the time. The recorder shows it as 72 |
| `alpha_inhibit_rate` | 75 | 15-95 | yes | Averaged 8-12 Hz is below its threshold 75% of the time |
| `site` | Fz | placement | no | Training site |
| `up_lo_hz` `up_hi_hz` | 13, 15 Hz | 1-45 | no | 13-15 Hz band edges |
| `alpha_lo_hz` `alpha_hi_hz` | 8, 12 Hz | 1-45 | no | 8-12 Hz band edges |
| `hbeta_lo_hz` `hbeta_hi_hz` | 20, 30 Hz | 1-45 | no | 20-30 Hz band edges |
| `up_threshold_uv` | 1.5 uV | 0.1-10 | yes | Baseline-style bar, seeded from the warm-up at the rate above |
| `alpha_threshold_uv` | 5.0 uV | 1-60 | yes | Same, for 8-12 Hz |
| `hbeta_guard_margin` | 3 | 1-20 | yes | 20-30 Hz limit, as a multiple of the warm-up median |
| `hbeta_guard_uv` | 2.5 uV | 0.5-50 | yes | That warm-up median, seeded |
| `artifact_guard` | off | off / on | no | Muscle guard |
| `emg_guard_margin` | 4 | 1-20 | yes | 65-100 Hz limit, as a multiple of the warm-up median |
| `emg_guard_uv` | 3.0 uV | 0.1-100 | yes | That warm-up median, seeded |
| `guard_debounce` | 100 ms | 4-300 | no | How long a guard's level must stay over its limit before it mutes |
| `chime` | off | off / on | no | Chime when both bands come on target |

Band edges bake into the filters when the protocol resolves; changing them needs
a restart.

## Measured behaviour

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

## Practitioner notes

- Expect a volume that sits around a third to a half, rises toward full when
  both bands move the right way for a second or more, and fades toward silence
  when either moves the wrong way. It fades below 0.05 one to five times a minute.
- It lags. A sustained change takes about a second to show. The gate is about
  0.4 s quicker and much choppier.
- Raising either rate lowers that band's bar and lifts the typical volume. At
  rates of 50 / 50 the median volume on the recordings was 0.18; at the default
  72 / 75 it was 0.41; at 80 / 80 it was 0.51.
- In the adaptive style a sustained improvement stops being louder after a
  couple of minutes, because the bars follow it.
- When the guard cuts in, the volume drops to nothing at once and returns at
  once. If that happens more than about once a minute on a settled signal, raise
  `hbeta_guard_margin`. If the trainee is tensing, the guard is doing its job.
- There is no eye or drowsiness guard. A blink can move any of the bands.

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

- 1.0.0 - first draft.
