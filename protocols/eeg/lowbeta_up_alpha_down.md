# Low-beta up, alpha down

Companion guide for [`lowbeta_up_alpha_down.refrain`](lowbeta_up_alpha_down.refrain).

## Status

| Field | Value |
| --- | --- |
| Protocol version | 1.0.0 |
| Library status | **Draft - untested as a complete system** |
| Evidence tag | Exploratory |
| Default site | Fz, referenced to the amplifier reference |
| Default session | 22.5 minutes: 2 min muted warm-up, one 20 min block, 30 s muted cooldown |
| Engine | Refrain 0.27.0 or later, on both the Python evaluator and the Rust core |

The file parses, resolves and runs on both evaluators, and its rule, delays and
cross-leak are pinned by tests on synthetic signals. Its reward time was
measured by replaying seven short single-channel recordings (below). It has not
been used in a live session. Treat the defaults as a starting point.

## Purpose

A deliberately simple gate. It rewards one band rising and one band falling, and
withholds the tone when a third band is high. Nothing else is checked.

## Signal path and training rule

One referential channel at the chosen site, default Fz. Each band is read by one
`band_envelope` stage with `kind: "weighted"`:

| Signal | Default band | Declared latency | Realised delay | Correlation with a zero-phase reference (median / worst) |
| --- | --- | --- | --- | --- |
| `up_envelope` | 13-15 Hz | 256 ms | 296 ms | 0.925 / 0.917 |
| `alpha_envelope` | 8-12 Hz | 256 ms | 256 ms | 0.979 / 0.977 |
| `high_beta_envelope` | 20-30 Hz | 100 ms | 100 ms | 0.973 / 0.971 |

The reward condition is

```
dwell(all_of([ above(up_envelope, up_t),
               below(alpha_envelope, alpha_t),
               below(high_beta_envelope, hbeta_t) ]),
      duration: 304 ms, tolerance: 300 ms)
```

so the tone plays only while 13-15 Hz is above its threshold and both 8-12 Hz
and 20-30 Hz are below theirs. There is no inhibit of any kind: no eye, drowsiness
or muscle guard.

The two timings smooth the gate, which would otherwise switch 200-320 times a
minute on the recordings measured. The rule must be true for 304 ms before the
tone starts, and once sounding the tone survives any stretch of up to 300 ms in
which the rule is false. A dwell cannot forgive a dip as long as its own start
requirement, so the two cannot be set apart. The cost: about half the time the
tone sounds, the unsmoothed rule is in fact false (47-53% of tone time had the
rule true). The tone starts about 0.3 s after the rule comes true and runs on
about 0.3 s after it goes false.

### How well the bands separate

A steady tone's reading in a neighbouring band, relative to the same tone's
reading in its own band. The 13-15 Hz and 8-12 Hz bands are only 1 Hz apart.

| Tone | Read by | Leak |
| --- | --- | --- |
| 13 Hz | 8-12 Hz | -23 dB (7%) |
| 14 Hz | 8-12 Hz | -30 dB (3%) |
| 12 Hz | 13-15 Hz | -20 dB (10%) |
| 10 Hz | 13-15 Hz | -27.5 dB (4%) |

A 10 Hz peak of 16 uV reads about 0.7 uV in the 13-15 Hz envelope. The 13-15 Hz
thresholds held on the measured recordings were 0.9-1.4 uV, and the 8-12 Hz
condition has to be true as well, so a large alpha peak closes the gate before
its leak could open it.

## Session flow

| Phase | Duration | Output | Notes |
| --- | --- | --- | --- |
| warmup | 2 min | muted | Filters settle and the thresholds are measured |
| block | 20 min | on | One training block |
| cooldown | 30 s | muted | |

Durations are fixed. The tone is the only output.

## Feedback

One channel, `audio_gain`: zero unless the rule holds, and while it holds the
loudness follows how far 13-15 Hz sits above its threshold (a sigmoid on the
ratio, as in the SMR files). The host decides what sound that drives.

## Controls

Visible: `threshold_style`, and one rate per band. Everything else is under
Advanced.

| Control | Default | Range | Live | Effect |
| --- | --- | --- | --- | --- |
| `threshold_style` | baseline | baseline / adaptive | no | Baseline: thresholds read from the last minute of the warm-up and held. Adaptive: each follows its band's last 2 minutes |
| `up_reward_pct` | 28 | 15-85 | yes | Stored as a percentile: 28 means 13-15 Hz is above its threshold 72% of the time. The recorder shows it as 72 |
| `alpha_inhibit_rate` | 75 | 15-95 | yes | 8-12 Hz is below its threshold 75% of the time |
| `hbeta_inhibit_rate` | 80 | 15-95 | yes | 20-30 Hz is below its threshold 80% of the time |
| `site` | Fz | placement | no | Training site |
| `up_lo_hz` `up_hi_hz` | 13, 15 Hz | 1-45 | no | 13-15 Hz band edges |
| `alpha_lo_hz` `alpha_hi_hz` | 8, 12 Hz | 1-45 | no | 8-12 Hz band edges |
| `hbeta_lo_hz` `hbeta_hi_hz` | 20, 30 Hz | 1-45 | no | 20-30 Hz band edges |
| `up_threshold_uv` | 1.0 uV | 0.1-10 | yes | Baseline-style bar, seeded from the warm-up at the rate above |
| `alpha_threshold_uv` | 6.0 uV | 1-60 | yes | Same, for 8-12 Hz |
| `hbeta_threshold_uv` | 3.5 uV | 0.5-30 | yes | Same, for 20-30 Hz |

Band edges bake into the filters when the protocol resolves; changing them needs
a restart, and the declared latencies were chosen for the default edges. Narrowing
a band below its default width can make refrain refuse the latency.

## Practitioner notes

- The three rates multiply, roughly, into the time the rule is true (33-47% of
  the block on the measured recordings); the forgiveness lifts the time the tone
  sounds to 41-64% with baseline thresholds. Raising any rate makes it sound more.
- The tone holds for about a second at a time and drops out about 22 times a
  minute (16-23 per recording). Before the 300 ms forgiveness it was 59-76 with
  a 100 ms / 80 ms setting and 200-320 with none. Much of that is the signal, not
  the filter (a zero-phase reference switched 120-145 times a minute at the same
  thresholds).
- Nothing stops the tone for blinks, muscle activity or drowsiness. A blink or a
  clench can raise or lower any of the three bands.

## Recorded data and review

The host should save the raw signal and the three envelopes and thresholds. Time
in reward and interruptions per minute are measured behaviour of the gate; they
say nothing by themselves about the trainee.

## Provenance

| Element | Origin | What the citation supports | Local adaptation |
| --- | --- | --- | --- |
| Rewarding a band up while gating on other bands | Operant conditioning of the sensorimotor rhythm (Sterman) | The general approach of rewarding a band under a gate | The 13-15 Hz and 8-12 Hz targets, the Fz site, the three-band gate and every number here are a practitioner's design |
| Weighted band envelope | Smetanin et al. 2020 | The low-latency complex filter design | Latencies chosen by measurement on the recordings above |

## Evidence limits

Seven short recordings from one device and a small number of sessions, replayed
offline, say how often the gate is open and how fast it is. They do not say what
the training does. A rule that passes its tests on synthetic signals has not been
shown to have any effect.

## References

- Sterman M.B. Operant conditioning of the sensorimotor rhythm, foundational
  corpus, 1970s-1990s.
- Smetanin N., Belinskaya A., Lebedev M., Ossadtchi A. Digital filters for
  low-latency quantification of brain rhythms in real time. J Neural Eng
  2020;17(4):046022. doi:10.1088/1741-2552/ab890f

## Revision history

- 1.0.0 - first draft.
