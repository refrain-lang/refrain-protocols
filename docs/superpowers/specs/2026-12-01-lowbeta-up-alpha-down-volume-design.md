# Low-beta up, alpha down as a volume - design note

Status: draft, 2026-12-01. File: `protocols/eeg/lowbeta_up_alpha_down_volume.refrain`.
Sibling: `lowbeta_up_alpha_down` (the gate) and its note of 2026-11-30. Neither
ships in the library; the gate's figures below are kept as stated numbers.

## Intent

The gate plays a tone only while three conditions hold, so the tone stops and
starts: 20-28 times a minute on replay, in stretches of about a second. That
was heard as choppy in its first live use, and it cannot drive the level of
music at all. This file keeps the gate's bands, envelopes, session, threshold
styles and rate controls and replaces the switch with a level that swells and
fades.

## The rule

`audio_gain` = up score x down score. The up score is the library's sigmoid on
13-15 Hz over its threshold; the down score is the same sigmoid on the 8-12 Hz
threshold over 8-12 Hz. Both read envelopes averaged by two 400 ms exponential
stages. 20-30 Hz is a debounced mute, not a factor. A 65-100 Hz muscle mute and
a chime exist and are off by default. `reward.event` is kept for statistics.

## Choices made by measurement

Five single-channel recordings at 250 Hz, replayed through the recorder's runner
(0.5 Hz high-pass, 60 Hz notch, Rust engine). Three are a dry-electrode headband
at Cz, one the same headband at Pz with eyes closed, one a second amplifier at
Fz. In the Fz recording only the first three block minutes are quiet; in the
rest the live feedback was paused and the signal is mostly muscle. Not
reproducible from this repository.

- **Where the averaging goes.** A derive cannot read a threshold, so there are
  two places to smooth: the envelopes before the scores, or the product after
  (which can then only read the held, seeded controls, losing the adaptive
  style). On one recording at 2 x 400 ms the 90th-percentile change per 100 ms
  over the 10th-to-90th percentile span was 0.038 over 0.35 for the smoothed
  product and 0.067 over 0.51 for smoothed envelopes: close. Envelopes were
  taken, for both styles and for the plain `sigmoid(envelope / threshold)` idiom.
  What that gives up: a smoothed product is bounded, so one large spike can move
  it less.
- **How much.** Target: 90th-percentile change of at most about 0.10 per 100 ms,
  a sustained change still arriving in about a second. 2 x 300 ms misses the
  first (0.117 worst); 2 x 400 ms meets it (0.086 worst) at 0.67 s of added
  delay; 2 x 500 ms is steadier (0.066) at 0.84 s. Two stages instead of one of
  1000 ms (same delay) keep more range (90th percentile 0.67 against 0.59).
- **Steepness 6** (the SMR files use 3 on raw envelopes): at 3 the volume spans
  0.18-0.58 between its 10th and 90th percentiles, at 6 0.10-0.79, at 8
  0.06-0.87 but with a 0.106 change.
- **Rates 28 / 75**, the gate's defaults, now applied to the averaged envelopes:
  median volume 0.41.
- **The guard reads 20-30 Hz through a 200 ms average, margin 3.** The gate's
  100 ms envelope against a 2x limit muted 24-26 times a minute on quiet
  recordings. Averaged, 2x gives about 3 a minute; 3x gives 0.7-1.0, and none
  on two recordings.
- **Muscle guard margin 4**, off by default. `smr_consolidated`'s 1.5 muted 21%
  of the quiet Fz recording, 13 times a minute, because that amplifier's
  warm-up level in 65-100 Hz is 0.67 uV. On the headband the level is the
  amplifier's own noise (2.9-15 uV) and 4x is rarely reached.
- **The scoring event includes the guards**, so muted time is not counted as on
  target.
- **Chime.** A mode cannot switch an event output. The chime is a second
  `dwell_rearm` with one extra term whose limit the mode pins out of reach or at
  zero. It costs one extra threshold (`chime_gate_t`) that a host may list.

- **Drowsiness guard, on by default** (added 2026-12-02 at the practitioner's
  request, before first release). In a live Fz session the alpha peak slid from
  9.2 to 7.5 Hz while 8-12 Hz fell; a file that rewards less 8-12 Hz and watches
  nothing slower can be satisfied partly by drowsiness. It is
  `smr_consolidated`'s slow guard: a 30 s average of a theta envelope against
  its warm-up median times a margin, held in both styles, debounced, a mute. No
  fast theta mute and no eye guard, which at Fz fire on nearly every blink.
  - **Band 5-8 Hz**, not the SMR files' 4-7 or 4-8. A 0.2-0.4 s blink is mostly
    below 5 Hz: 200 uV blinks every 2-4 s starting after the warm-up held the
    guard on 0-2% of the block at 5-8 Hz, 9-84% at 4-8, 51-94% at 4-7. A slowed
    alpha at 7-8 Hz is inside 5-8 and nearly outside 4-7. A drowsy drift was
    caught equally by all three; with blinks throughout, 93-100% at 5-8 against
    17-94%.
  - **Margin 1.5, window 30 s.** On every quiet stretch of five real sessions:
    0%. Over whole blocks 0-7.5%, of which 0-0.4% outside the 20-30 Hz guard's
    own mutes (4.1% in one session, a large artifact at its end). 1.4x doubled
    that; 1.6x missed drifts of 1.4-1.6x most of the time. 45 s fired more on
    real blocks and blinks; 20 s let more blinks through.
  - **Rejected: a low-power mean** (averaging a root of the envelope so a rare
    spike counts less). The average starts from zero in the warm-up, the root
    magnifies that, and the held limit came out far too low.
  - **Known limit:** 300 uV blinks every 2-4 s that appear only after the
    warm-up trip it (18-78%). Pinned by a test.
  - With the guard off, every output is identical to the file without it
    (checked sample for sample on both engines).

## Result

Volume above 0.05 for 89-99% of the block (the gate's tone: 46-63%), 10th /
50th / 90th percentile 0.04-0.15 / 0.32-0.45 / 0.72-0.84, 90th-percentile change
per 100 ms 0.077-0.087 (gate 0.40-0.45), cuts to zero 0-3.3 a minute and every
one a guard mute (gate 20-28). A step in both bands reaches half its effect in
1.12 s rising and 0.76-0.78 s falling (gate 0.66-0.70 s and 0.40-0.44 s).

## Open

- Nobody has heard it. The recorder's renderer adds its own 50 ms attack and
  300 ms release, not modelled here.
- On the paused part of the Fz recording the guard is up 84% of the time, and
  where the level hovers at the limit it chatters (about 10 mutes a minute). A
  longer release would calm that; the 200 ms release was kept to match
  `smr_consolidated`.
- A guard mute cuts and restores the volume at once. For music that may want a
  fade, which is the host's to add.
- One margin does not fit both amplifiers for the muscle guard.
- Whether the recorder renders `audio_chime` for this file, and how it shows
  `chime_gate_t`, was not checked.
