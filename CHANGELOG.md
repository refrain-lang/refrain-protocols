# Changelog

## Unreleased

### Added
- **`delta_theta_alpha_soundscape` 1.0.0 (draft, exploratory): an untested
  three-band ladder on the alpha/theta soundscape's machinery.** It rewards
  energy at the alpha peak, half of it and a quarter of it (10 / 5 / 2.5 Hz
  by default), amplitude only. It is not a replication, it has not been run
  on a person, and its header and guide say what it cannot tell apart: it
  never checks timing, one sharp slow wave or an eye movement fills all three
  windows, and at rest it is at chance. One of three sounds is current
  (brook; ocean once theta is over its threshold; a deep sound once delta is
  also inside a window between its threshold and a ceiling), with a high gong
  for alpha and theta together and a low gong for all three. For a host:
  - three layers (`feedback_brook`, `feedback_ocean`, `feedback_deep`; asset
    roles `brook`, `ocean`, `deep`), of which exactly one is above zero at a
    time, and two events (`feedback_pair_gong`, `feedback_stack_gong`; asset
    roles `gong_high`, `gong_low`). No fallback outputs and no sound pack;
  - three centre controls (`alpha_peak_hz`, `theta_center_hz`,
    `delta_center_hz`) that the operator must set to the peak, half and a
    quarter: the language cannot derive a band centre from a control
    (`center: alpha_peak_hz / 2` resolves, then fails when the engine builds
    the filter);
  - `delta_ceiling_uv`, seeded at 2.5 times the baseline median of the delta
    envelope, is the top of the window and the level at which a 5 s mute
    starts counting; the operator moves it and autopilot never does;
  - `drift_guard` is a new run-time switch (default off): a hold on 0.5-1.5 Hz
    activity, for slow eye movement and electrode drift;
  - autopilot is offered for the three thresholds (10% steps, exploratory).
    Its target is all three together 5-25% of clean time, chosen to contain
    where baseline-seeded lines start (5-11% on six resting recordings), so
    it does not begin by lowering every line. Inside the range
    `balance_margin = 20%` raises a band that is over its own line more than
    65% of the time; over the range the alpha threshold is still raised
    first;
  - it needs refrain 0.31, as `alpha_theta_soundscape` does.
  Three defaults were set from the same six resting recordings as the
  alpha/theta file (`tools/delta_theta_alpha_rest_rates.py` reproduces them,
  and with `--noise` the chance rates): a gong after 1 s in a stage (1.2 a
  minute; the alpha/theta file's 2 s gives 0.1), the ceiling multiple (nobody
  awake muted), and the drift limit at four times the baseline median (the
  sound held 0-12% of the time). Not run as a session and not checked against
  sleep. The behavioural fuzz gate skips it; its own tests run on both
  engines.
- **`alpha_theta_soundscape` 1.0.0 (draft): alpha/theta with a brook and an
  ocean, after Egner & Gruzelier 2004.** A fourth alpha/theta protocol, and
  the first written as a replication of one published method: Pz, theta 5-8
  Hz, alpha 8-11 Hz, a silent two-minute baseline that seeds two held
  thresholds, then 15 minutes in which ocean waves are the current sound
  while theta is over its threshold and a brook is the rest of the time, each
  following its own band, with a high and a low gong for a band that stays
  over its threshold. The ocean's priority over the brook and the 1-4 Hz
  sleep inhibit come from Ros et al. 2009. It has no ratio target, no
  crossover gate and no autopilot. The companion guide marks every number the
  papers do not give (the level curve, gong timing, both guard limits) as
  ours. For a host:
  - it plays through the `feedback` declaration only: two layers
    (`feedback_brook`, `feedback_ocean`; asset roles `brook`, `ocean`), of
    which exactly one is above zero at a time, and two events
    (`feedback_alpha_gong`, `feedback_theta_gong`; asset roles `gong_high`,
    `gong_low`). There is no `audio_gain` / `audio_chime` fallback, and it
    names no sound pack because none exists yet: Coherence Recorder plays it
    from a folder of four WAV files (the guide lists them);
  - it is the first file here to declare a feedback `event`, with `rearm` and
    `min_interval`;
  - `gongs` is a new run-time switch (default on);
  - it declares no `review_*` metadata, because the Recorder refuses a
    review contract without a ratio target control and this protocol has no
    ratio target;
  - it has no closing muted phase, so that stopping fades the sound instead
    of cutting it.
  Three defaults were set from a replay of real eyes-closed EEG (six people
  from OpenNeuro ds003478, 8.2 minutes of feedback, all awake;
  `tools/soundscape_rest_rates.py` reproduces it): a gong after 2 s over
  threshold (about two a minute in all, against 4.5 at 1 s), a sleep guard
  that needs 5 s of slow activity (it never tripped on awake people and no
  longer turns a movement into silence), and a movement limit at five times
  the baseline level. The high gong sounds only while the brook is the
  current sound. Not run as a session, and not checked against sleep. The behavioural fuzz gate skips it (a threshold whose value is a
  control); its own tests run on both engines.

### Fixed
- `tests/test_alpha_theta_narrowband_melodic.py`: the audible-floor test fed
  the engine a lone "Pz" column, which the q21 profile's linked-ears montage
  reads as a zero input, so it passed on silence. It now feeds the amp's full
  channel set and asserts the input is not zero. The protocol is unchanged
  and the test still passes.

## 0.12.0 — on/off guards are run-time switches

### Changed (hosts must act)
- **The on/off guards are run-time switches, not modes.** Every `mode` whose
  choices were exactly `"on"` / `"off"` is now a `boolean` control (refrain
  0.31): same name, same label, default `"on"` -> `true` / `"off"` ->
  `false`, and `live_tunable = true`. Each only ever chose a value
  (`absolute(value: ...)` or `percentile(target_pct: ...)`), so the run-time
  choice `x ? a : b` replaces the compile-time `x == "on" ? a : b`, and the
  compiled program no longer depends on it. For a host:
  - set a switch before compiling through `settings={"artifact_guard":
    False}`, not `bindings={"artifact_guard": "off"}` (a binding of a
    boolean is refused);
  - or flip it during the session with `set_control("artifact_guard", 0.0)`
    (`1.0` on). Set the starting position through `settings`: on a protocol
    with an autopilot, a `set_control` before `start` is logged by the
    advisor as a manual change (`changed_manually`), a setting is not;
  - compile once per combination of the modes that remain: no protocol has
    more than 8 any more (`tests/test_mode_combinations.py` pins it).

  | Protocol (version) | Control: mode -> `boolean` (default) | Mode combinations |
  | --- | --- | --- |
  | `alpha_theta` 1.4.0 -> 1.5.0 | `delta_guard` ("on" -> true), `artifact_guard` ("on" -> true) | 8 -> 2 |
  | `alpha_theta_narrowband` 1.5.0 -> 1.6.0 | `slow_guard` ("on" -> true), `fast_guard` ("on" -> true) | 4 -> 1 |
  | `alpha_theta_narrowband_melodic` 1.1.0 -> 1.2.0 | `slow_guard` ("on" -> true), `fast_guard` ("on" -> true) | 4 -> 1 |
  | `alpha_theta_narrowband_theta_rise` 1.1.0 -> 1.2.0 | `slow_guard` ("on" -> true), `fast_guard` ("on" -> true) | 4 -> 1 |
  | `alpha_up` 1.0.0 -> 1.1.0 | `artifact_guard` ("on" -> true) | 4 -> 2 |
  | `beta_attention` 1.0.0 -> 1.1.0 | `artifact_guard` ("on" -> true) | 4 -> 2 |
  | `high_beta_down` 1.0.0 -> 1.1.0 | `artifact_guard` ("on" -> true) | 4 -> 2 |
  | `lowbeta_up_alpha_down_volume` 1.6.0 -> 1.7.0 | `artifact_guard` ("off" -> false), `drowsy_guard` ("on" -> true), `chime` ("on" -> true) | 16 -> 2 |
  | `smr` 1.0.0 -> 1.1.0 | `artifact_guard` ("on" -> true) | 4 -> 2 |
  | `smr_burst` 1.2.0 -> 1.3.0 | `artifact_guard` ("on" -> true) | 4 -> 2 |
  | `smr_consolidated` 1.6.0 -> 1.7.0 | `artifact_guard` ("on" -> true), `drowsy_guard` ("off" -> false), `eye_guard` ("on" -> true) | 64 -> 8 |
  | `smr_consolidated_weighted` 1.4.0 -> 1.5.0 | `artifact_guard` ("on" -> true), `drowsy_guard` ("off" -> false), `eye_guard` ("on" -> true) | 64 -> 8 |
  | `smr_spindle` 1.2.0 -> 1.3.0 | `artifact_guard` ("on" -> true) | 4 -> 2 |
  | `theta_down` 1.1.0 -> 1.2.0 | `artifact_guard` ("on" -> true), `eye_guard` ("on" -> true) | 32 -> 8 |

  The modes that stay are the structural ones, which choose between
  `absolute(...)` and `percentile(...)` (and, for the guard styles, a
  divisor): `threshold_style`, `guard_style`, `emg_guard_style`. Minor version
  bump on each file, as for the session-length settings in 0.7.0.
- **A switched-off guard's base level is still seeded.** In the old "off"
  program a guard's seeded control (`drowsy_guard_uv`, `eye_guard_uv`,
  `emg_guard_uv`) was dead and its seed was dropped; one program now carries
  both positions, so `seed_report()` lists it whichever way the switch is set,
  and switching the guard on mid-session uses the measured level.
- `tools/session_report` and `tools/guard_replay.py` pass a recorded or
  `--set` on/off value for a `boolean` control as a setting, so sessions
  recorded with the old modes still replay.
- **Needs `refrain >= 0.31.0`** for resolver and core (IR-JSON 0.10); CI
  pins refrain 0.31.0.

## 0.11.0 — low-beta volume trains both bands

### Changed
- **`lowbeta_up_alpha_down_volume` 1.6.0: design rates 80% / 60%, autopilot
  target 40-60%, and rebalancing on.** From a live session (2026-12-04): the
  8-12 Hz line seeded at 75 sat above the running level, so the band was below
  it 83% of the time for five minutes and barely trained, while the total sat
  on target and autopilot did nothing.
  - `up_reward_pct` 28 -> 20 (13-15 Hz above its line 80% of the time; the
    recorder shows 80) and `alpha_inhibit_rate` 75 -> 60. The adaptive-style
    autopilot floor for `up_reward_pct` drops 20 -> 15 so it can still ease.
  - `reward_target` 45-65% -> 40-60%, and `balance_margin = 10%` (Refrain
    0.30 advice v2: a band more than 10 points above its design rate while
    the total is on target is tightened; the other band is eased if the total
    then drops).
  - Measured on OpenNeuro ds003478 (12 resting adults, Cz, eyes open, lines
    seeded as the file seeds them): each band within about 9 points of its
    design rate; both on target 48% median (39-56%); 40-60% holds 11 of 12,
    where 45-65% would have eased 4 at once; the margin fired on none.
  - Not changed: `drowsy_margin` stays 1.5. At 1.25 the guard fired on 2 of
    the 12 resting recordings (one 93% of the time), and the file's earlier
    measurements found 1.4 muting up to 24.5% of real blocks; it is live, so a
    practitioner can lower it for a trainee who drifts.
  - Evidence stays "exploratory": one trainee live, plus rest without feedback.
- **Needs `refrain >= 0.30.0`** (the resolver must know `balance_margin`); CI
  pins refrain 0.30.0.


## 0.10.1 — autopilot applies itself

### Changed
- **`smr_consolidated` 1.6.0, `smr_consolidated_weighted` 1.4.0 and
  `lowbeta_up_alpha_down_volume` 1.5.0: autopilot knobs are `apply = "auto"`.**
  When the practitioner turns Autopilot on for a session, the reward-rate or
  threshold step is applied without a click; off (the default), it is still a
  suggestion. Guards are never moved.

## 0.10.0 — autopilot, and an SMR alpha guard that leaves SMR alone

### Added
- **Autopilot policies for `lowbeta_up_alpha_down_volume` 1.4.0,
  `smr_consolidated` 1.4.0 and `smr_consolidated_weighted` 1.2.0**
  (refrain's docs/AUTOPILOT-AUTHORING.md). None of them had one, so a host's
  autopilot could not move anything, and in the baseline threshold style the
  reward-rate slider, the obvious thing to reach for, only seeds the line once
  at the end of the warm-up. Each policy moves the setting that is live in the
  chosen style, paired as `alpha_theta` pairs its own: the rate (adaptive,
  5-point steps) or the held line (baseline, 10% steps rounded to 0.1 uV).
  Every knob only suggests; no guard is ever moved. Evidence `exploratory`.
  - Low-beta: checks named `up` and `alpha` (8-12 Hz is trained down, so a
    lower line is harder). Target 45-65%, not the default 50-75%: the design
    rates (72% / 75%) give about 54% together, and the default band would ease
    a correctly seeded session. 8-12 Hz is tightened first; its warm-up line
    tends to sit slack. The joint share tracks the continuous volume (Spearman
    0.997 with the mean volume over 25 threshold pairs on a synthetic block),
    but one number cannot see a slack band behind a hard one.
  - SMR: the check is named `smr` (a one-element `all_of`, same condition).
    Target 50-75%, around the 60% design rate. The 8-12 Hz guard's ceiling is
    25%, not 15%: it is on about 15% of the time by construction. 2 minutes
    between moves, so a 5-minute block can take a second step.
  - `smr_consolidated_weighted` carries exactly `smr_consolidated`'s policy;
    `tests/test_smr_consolidated_weighted.py` now pins the `autopilot`
    section too.

### Fixed
- **`smr_consolidated` 1.5.0, `smr_consolidated_weighted` 1.3.0,
  `smr_burst` 1.2.0 and `smr_spindle` 1.2.0: the alpha-shoulder guard no
  longer flags SMR bursts or a fixed 15% of training time.** Found 2026-12-04 in live sessions and engine measurements. The
  8-12 Hz guard's band ended at 12 Hz, where SMR starts, so part of a strong
  SMR burst leaked into it and it paused credit (and the chime) on the
  trainee's best bursts; and its limit was a rolling 85th percentile in every
  guard style, crossed about 15% of the time whatever the trainee does.
  - `low_hi_hz` 12 Hz -> 10 Hz, a 2 Hz gap below SMR's 12 Hz edge. The
    8-10 Hz envelope is read on the weighted design at 320 ms: the library's
    floor gate refuses a tapered 320 ms on a 2 Hz band (floor 500 ms). This
    differs from the copy measured live (tapered 320 ms); on synthetic input
    it leaks less SMR and flags an alpha step about 25 ms later.
  - `smr_consolidated` and `smr_consolidated_weighted`: the `low` guard is built like the high-beta guard: in baseline guard style
    (the default) its limit is the warm-up median (`low_guard_uv`, seeded,
    held) x `low_guard_margin` (2.0), both new, live and Advanced; adaptive
    style keeps the rolling `low_inhibit_rate` percentile. It is now debounced
    by `guard_debounce` (100 ms) in both styles. Still `flag()` with `kind =
    "artifact"`: it pauses credit and the chime and never mutes the tone.
  - Measured on `smr_consolidated_weighted` through the live Evaluator
    (synthetic SMR bursts ramped in over 50 ms on 1/f noise, median of 5
    seeds; share of the 4 s after a burst with any guard on, bursts 1.5-5x
    background): at 12.5 Hz 32-95% before, 2-5% after; at 14 Hz 8-23%
    before, 2-3% after. The SMR reading's timing is unchanged. Narrowing the
    band alone was not enough (83-99% at 8-11 or 8-10 Hz against the rolling
    percentile). Live, one trainee at Cz, two short runs: the guard on 16%
    and reward 45% before, 8% and 56% after - not paired (the earlier run used
    adaptive thresholds).
  - Autopilot: the `low` guard's ceiling 25% -> 15%, like every other guard,
    now that it no longer flags a fixed share in the default style; its
    message names 8-10 Hz and, for adaptive guard style, the inhibit rate.
  - `smr_burst` and `smr_spindle` had the same guard but no `guard_style`
    switch and no debounce, so the smallest consistent fix is used there: the
    8-10 Hz band and the held limit (warm-up median x `low_guard_margin`) in
    both threshold styles, not debounced, like their other guards.
    `low_inhibit_rate` is removed from both (nothing reads it any more).
    `smr_burst`'s chime shape test keeps 8-12 Hz: `shoulder_envelope` now
    ends at `smr_lo_hz` instead of the guard's `low_hi_hz`, so the chime and
    its rule are unchanged. COST: `low_guard_uv` is their first control seeded
    in the adaptive style (their default), and refrain fails closed on a seed
    it could not take, so a skipped or cut-short warm-up now silences the
    whole session unless the host sets `low_guard_uv`.
    `tools/score_burst_trigger.py` replays with the warm-up skipped and does
    not set it yet, so it cannot re-measure these two files until it does.
  - The seven-recording replay figures in the SMR consolidated headers, and
    the corpus figures in `smr_burst` and `smr_spindle`, predate the fix and
    need a re-run.

## 0.9.0 — one held chime, held thresholds, latency first

### Changed
- **`smr_consolidated` 1.3.0 (and `smr_consolidated_weighted` 1.1.0, which
  follows it) and `lowbeta_up_alpha_down_volume` 1.3.0: the reward strategy,
  to best practice** (a review of the evidence, 2026-12-03).
  - **One discrete reward each, at the start of a held success.**
    `smr_consolidated` gains a chime for an SMR burst held 0.5 s, the dwell
    `smr_spindle` rewards (it had none: a chime on its de-bounced event would
    have rung 93 times a minute). The low-beta chime moves from a 3 s hold to
    0.5 s (Sterman's "all criteria met for .5 s"), and is on by default.
  - **A minimum interval between chimes, declared in `meta`:**
    `chime_min_interval_s` (10 s SMR, 20 s low-beta), enforced by the host,
    because Refrain has no refractory period (`dwell_rearm` re-arms only after
    the condition has been false). At most 6 and 3 a minute; the low-beta rate
    stays where the 3 s hold put it after a live session found 11 a minute
    too many. A host that ignores the field rings at every 0.5 s hold.
  - **`smr_consolidated` holds its threshold from the warm-up by default**
    (`threshold_style = "baseline"`); an adaptive percentile holds the reward
    rate whatever the brain does. "adaptive" remains a choice.
  - **Latency first on the low-beta volume.** One average instead of two of
    400 ms, its time constant a live setting, `volume_smoothing`, default
    100 ms: the first response in about 0.30 s and half the change in 0.40 s
    (through the recorder's own smoother), against 0.73 s and 1.05 s, and a
    250-350 ms guideline. The volume moves more (90th-percentile change per
    100 ms about 0.21 against 0.07; the gate it replaced, heard as choppy,
    was 0.40-0.45); a practitioner raises the setting for a trainee who finds
    it jittery.
  - Open, not changed: `smr_consolidated`'s 8-12 Hz shoulder still only
    pauses credit. A volume factor on it was tried and withdrawn; it cut the
    tone routinely and let blinks swell it. It needs tuning on recordings.

## 0.8.2 — the low-beta chime waits for a held success

### Changed
- **`lowbeta_up_alpha_down_volume` 1.2.0: the chime waits for a 3 s hold.**
  With `chime = "on"` it used to sound the moment both bands came on target
  (304 ms), and since both bands flick on and off target constantly that was
  9.5-10.7 a minute on the measured recordings and about 11 a minute in a live
  session, where the practitioner found it too frequent to bear. It now sounds
  once both bands have stayed on target for 3 s, still re-arming after 1 s off
  target: about 2.5 a minute replayed on that session, and a chime marks a held
  success rather than a touch. The scoring event, the volume, the timbre and
  the default (`chime = "off"`) are unchanged.

## 0.8.1 — the low-beta volume says which band is off

### Changed
- **`lowbeta_up_alpha_down_volume` 1.1.0: a second output, `audio_timbre`.**
  The volume is the up score times the down score, so a trainee cannot hear
  which band is off target. `audio_timbre` carries the down score (8-12 Hz
  under its threshold) on its own, 0 to 1, muted with every other output. A
  host that can vary the sound's character as well as its level can now let
  the two be heard apart; the Coherence Recorder's warm voice takes its
  brightness from it, so too much alpha veils the sound. `audio_gain`, the
  scoring event and the chime are unchanged, and a host that does not know
  the channel ignores it.

## 0.8.0 — theta down, a reworked SMR, and a volume that follows two bands

### Added
- **`lowbeta_up_alpha_down_volume` 1.0.0 (new, draft), titled "Low-beta up,
  alpha down".** 13-15 Hz up and 8-12 Hz down on one electrode, default Fz, as
  a continuous volume, for a tone or for the level of the trainee's own music:
  `audio_gain` is a score that rises as 13-15 Hz goes above its threshold times
  a score that rises as 8-12 Hz goes below its own, both read from weighted
  envelopes averaged over two 400 ms stages, so it swells and fades instead of
  switching. 20-30 Hz is a debounced mute against a limit held from the warm-up
  (3x the median, read through a 200 ms average); a 65-100 Hz muscle guard and
  a chime are there and off by default. Two-minute muted warm-up, one 20 minute
  block, thresholds held from the warm-up by default or adaptive. Replayed on
  five recordings the volume was above 0.05 for 89-99% of the block and
  changed by 0.077-0.087 per 100 ms at the 90th percentile (an on/off gate on
  the same bands, measured alongside it and not shipped: tone on 46-63%,
  0.40-0.45, 20-28 stops a minute); a step in both bands reaches half its
  effect in 1.1 s rising, 0.8 s falling. **A drowsiness guard is on by
  default:** 5-8 Hz averaged over 30 s, muting the volume while it stays above
  1.5 times its warm-up level (held in both threshold styles, debounced), so
  "8-12 Hz down" cannot be earned by getting drowsy. There is no fast theta
  mute and no eye guard, which at Fz would cut on nearly every blink. On five
  real sessions it was never on in a quiet stretch. Blinks of up to 200 uV
  every 2-4 s do not trip it; 300 uV blinks that start only after the warm-up
  do. Switch it off with `drowsy_guard = "off"`; the outputs are then identical
  to the file without it. Companion guide and design note included; listed in
  `KNOWN_GAPS` of the editor round-trip test.
- **`theta_down` 1.0.0 (new, draft).** Theta (4-7 Hz) as the single trained band, on
  one declared-latency envelope (340 ms): a continuous tone that rises as
  theta falls below a threshold held from the warm-up by default, a
  de-bounce-only reward, no chime. Muscle and high-beta mutes, and the
  eye-movement guard, as in `smr_consolidated` below.
- **`smr_consolidated_weighted` 1.0.0 (new, draft).** `smr_consolidated` with the SMR
  reading on `band_envelope(kind: "weighted")` at 200 ms instead of tapered at
  320 ms; every other block is identical (held so by a test).
- **Companion guides** `theta_down.md`, `smr_consolidated.md` and
  `smr_consolidated_weighted.md`.
- **`tools/guard_replay.py`.** Replays recorder session folders (passed on the
  command line; none ship here) through protocols at their defaults and prints
  tone time, interruptions per minute, reward held and per-guard on-time, with
  optional injected muscle bursts and sustained tension. It produced the
  seven-recording tables in the `theta_down` and `smr_consolidated` headers.

### Changed
- **`smr_consolidated` 1.1.0 -> 1.2.0. What changes for existing users** (all
  at default settings; the replay-corpus figures in its header are 1.1.0's and
  are marked so, next to a 1.2.0 table measured on seven recordings):
  - **Theta now cuts the tone.** The theta guard was a `flag()` that paused
    credit (it did nothing in a protocol with no duration criterion); it is
    now `mute(release: 200 ms)`, so a large theta excursion silences the tone.
    **Every large blink now cuts the tone for about half a second:** a blink
    carries real 4-7 Hz content, and a 100 uV, 0.3 s blink silences the tone
    from about 0.4 to 0.9 s after it starts. As a mute, theta also no longer
    freezes reward credit (it was an artifact flag). `theta_inhibit_rate`
    defaults to 95 instead of 80 (it only matters in the adaptive style).
  - **Guard limits are held from the warm-up by default.** High-beta, theta
    and muscle compare against the warm-up median of their own reading times
    a margin (2.0, 3.0, 1.5), held for the session, instead of a 2-minute
    rolling percentile. The tone can now stay silent for as long as a held
    limit stays crossed, with no automatic recovery: a guard band whose
    background steps up after the warm-up silences the tone about 33% of the
    rest of the session at 1.4x, 55% at 1.5x and 98% at 2x (muscle guard,
    synthetic). Raise the margin or the base level, or switch the style to
    "adaptive", to release it. New controls `guard_style` (high-beta
    and theta) and `emg_guard_style` (muscle), default "baseline"; per-guard
    `*_guard_margin` and seeded `*_guard_uv` base levels. In held style the
    inhibit-rate controls and `artifact_strictness` do nothing (their labels
    now say so).
  - **The muscle guard reads 65-100 Hz,** a smoothed (200 ms) declared-latency
    envelope, instead of `bandpower` over 50-100 Hz in 100 ms windows. The band
    excludes the 60 Hz mains frequency; a 50-100 Hz reading latched live on
    the notch's residue. 50 Hz mains regions are unmeasured.
  - **Muscle, high-beta and theta mutes are debounced** (`guard_debounce`,
    100 ms): a crossing must last that long before it cuts the tone. With the
    muscle reading's 200 ms smoothing, a jaw clench now cuts the tone about
    200 ms after it starts, so its first 100-300 ms are heard.
  - **Eye-movement guard added, on by default:** a flag that freezes reward
    credit during blinks (it does not touch the tone); limit 2x the warm-up
    level of its slow-wave reading.
  - **Drowsiness guard added, OFF by default** (`drowsy_guard`): a held limit
    on a 30 s average of theta; tuned on one session.
  - **What a host shows changes.** New streams and taps: the guard readings
    (`emg_smooth`, `*_guard_level`, `eye_level`, `theta_slow`), their limits
    (`threshold/*_guard_t`) and the `inhibit/eye` and `inhibit/drowsy` taps. A
    host that counts any active inhibit as time off-target (the recorder's
    session guidance does) will now often name the eye guard the busiest
    guard - it was on 1-22% of block time on seven recordings - even though it
    never touches the tone.
- **`theta_down` 1.0.0 -> 1.1.0: the eye-movement guard holds the tone.** Its
  action changes from `flag()` to `hold(release: 200 ms)` (Refrain 0.29):
  while the guard is up, and for 200 ms after, the tone repeats the value it
  had just before, then follows theta again. Detection, limit and every
  other guard are unchanged. The theta reading's delay (`theta_latency`)
  goes from 340 to 400 ms, so that the guard is usually up before a blink
  reaches the tone; the tone reacts to everything 60 ms later. All figures
  are synthetic (a 0.3 s blink shape; 2026-12-01); no recording has been
  replayed through it, and the real-recording tables in the header are
  1.0.0's.
  - **A blink no longer dips the tone.** On the tests' steady signal a 100 uV
    blink moved the tone 0.87 before and 0.047 now, held for about 1.1 s
    (tested on both backends; that signal is a very quiet contact, where the
    floor below decides the limit). On a realistic slow-activity floor the tone is
    held about 1.0 s per 100 uV blink and the blink-caused movement still
    heard falls from 0.79 to 0.01 (median of 20 runs).
  - **A blink can still leave the tone frozen slightly off its pre-blink
    level.** The guard sometimes rises after the tone has started to move,
    and the hold then keeps that moved value: over 0.1 in 1 of 20 runs at
    100 uV (0.32). With the reading left at 340 ms it was 8 of 20, which is
    why it moved. Blinks of about 50 uV are mostly missed, as before.
  - **The guard's limit has an absolute floor** (`eye_guard_floor_uv`, 7 uV,
    live): the limit is the larger of twice the warm-up's slow-activity level
    and the floor. Without it, a warm-up with almost no slow activity (under
    about 1.5 uV; the recordings measured sat near 5.4) set the limit so low
    that a real theta rise kept the guard up and the hold kept the tone at
    its low-theta level: held 100% of a raised-theta stretch, 0% with the
    floor (synthetic; pinned by a test on both backends). On an ordinary
    contact nothing changes. On a very quiet one a 100 uV blink now moves the
    tone 0.04 (0.005 without the floor) and 50 uV blinks are mostly missed.
    Not fixed: a 20 uV rise after a 3.4-4 uV warm-up is still held 14-20% of
    the time. Two new taps, `threshold/eye_guard_t` and
    `threshold/eye_floor_t`.
  - **The cost: the tone does not follow theta while held.** One 100 uV
    blink every 3 s holds the tone about 38% of the time (synthetic); quiet
    slow activity alone, 5.6%.
  - **Scoring:** credit is paused through a blink as before, 200 ms longer
    per guard event (the release counts as unreadable too). The hold does
    not move the seeded thresholds; the slower reading moves the theta
    threshold slightly (-4% on a realistic floor, under 0.2% on steady
    signals).
  - **Hosts:** the engine's `held` tap is true while the tone is held;
    `muted` is not. An artifact indicator driven by `muted` alone shows
    nothing during a held stretch.
  - **Not at frontal sites.** Near the eyes the guard was measured on 91-100%
    of the time; with a hold that means a tone frozen for nearly the whole
    session. Nothing in the file prevents a frontal placement. Use Cz.
  - **`smr_consolidated` and `smr_consolidated_weighted` keep `flag()`.**
    There a large blink is silenced by the theta mute, and a mute wins over a
    hold, so a hold would add time with the tone standing still and nothing
    that can be heard.
- **Engine requirement.** `theta_down` needs Refrain 0.29 or later: the eye
  guard's `hold` compiles to IR-JSON 0.9, which a 0.28 engine refuses at
  load. `smr_consolidated` and `smr_consolidated_weighted` need Refrain 0.28
  or later (session `repeat` blocks; the weighted envelope also needs 0.27).
- **Engine pin v0.28.0 → v0.29.0** (CI and `pyproject.toml`). Load-bearing:
  `action = hold(release: ...)` is new in 0.29. 0.29 also refuses a setting
  or binding the protocol never reads; nothing in this library relied on one.

## 0.7.0 — session length as a setting, and eyes open or closed

### Added
- **`eyes` meta tag (`open` | `closed`).** Says whether a protocol is trained
  with eyes open or closed, so a host can tell the person before the session
  starts. Every non-legacy EEG protocol now declares it: the four
  `alpha_theta` family files are `closed`, the rest `open`. The tag has no
  default — a user's file that omits it should show nothing, not a guess.
  Metadata only; no protocol's IR moves.

### Changed
- **Session length is a setting on seven protocols.** `smr_spindle`,
  `smr_consolidated`, `smr_burst` and the four `alpha_theta` files now write
  their blocks with `repeat { }` and declare `block_len` (and, on five of
  them, `block_count`). A host sets them at compile time; neither is live.
  At default settings each session's phase list compiles identical to before,
  every field of every phase. The rest of the compiled protocol is unchanged
  too, apart from the two new controls. SMR files: 4 × 5 min, length 2–10
  min, count 1–8. alpha/theta files: 2 × 15 min with the 2 min rest kept,
  length 10–20 min, count 1–8. `alpha_theta` and
  `alpha_theta_narrowband_melodic` keep a fixed count of 2, because their
  autopilot names `deep1` and `deep2`. The new controls are listed in
  `advanced_controls`, so the up-front controls a host shows are unchanged.
  Minor version bump on each file.
- The other six staged protocols (`smr`, `alpha_up`, `beta_attention`,
  `beta_focus_staged_fz`, `high_beta_down`, `smr_classic_baseline_staged_cz`)
  are not converted. The visual editor cannot yet open a protocol with a
  `duration` control or `repeat`, and these six open in it today.
- **Engine pin v0.27.0 → v0.28.0** (CI and `pyproject.toml`). Load-bearing:
  `repeat { }` and a control-bound phase `duration` are new in 0.28.

## 0.6.0 — a burst chime, scored against references that are not its own rule

### Added
- **`smr_burst` — "SMR training - burst-marked feedback".** `smr_consolidated`
  plus a chime, on refrain v0.27.0's `band_envelope(kind: "weighted")` at
  160 ms. The chime commits when the envelope is above 2.5× the trainee's own
  rolling median **and** at least as large as the 8–12 Hz envelope beside it,
  re-armed after 300 ms false. Measured on the engine over 12 resting
  recordings (OpenNeuro ds003478), each replayed as recorded and as a
  phase-randomised surrogate, against rhythmic episodes that are not the
  protocol's own rule (`ridge3`, 209 events, ±300 ms):

  | | chimes/min | real/noise | recall | precision | in-burst | lag |
  |---|---|---|---|---|---|---|
  | **`smr_burst`** | 6.8 | 1.75 (12/12) | 56.5% | 24.9% | 77.1% | 220 ms |
  | 93rd-percentile crossing | 21.9 | 0.90 (2/12) | 71.8% | 11.6% | 44.0% | 324 ms |
  | `smr_spindle`'s 500 ms chime | 10.5 | 1.09 (7/12) | 25.4% | 6.6% | 58.5% | 156 ms |

  Reward time is 60.4%, against `smr_consolidated`'s 59.3% on the same
  recordings — the tone is the same contingency. Three of four chimes still
  do not land on a reference burst, the reference is not expert scoring, and
  nobody has trained on it. Status `draft`. Retires nothing.
- **`tools/burst_reference.py`, `tools/score_burst_trigger.py`** — references
  for a burst that do not share the protocol's rule, each run on the recording
  and on its surrogate, and a scorer that replays a protocol against both.
  The first table they produced is the reason they exist: the ground truth in
  `score_onset_trigger.py` finds 13.98 "spindles" a minute in EEG and 14.48 in
  spectrum-matched noise. `tools/variants/README.md` has every table.
  The scorer takes recorder sessions as well (`BURST_SESSIONS`), resolved per
  session the way the recorder resolved them and reported by position, never
  by folder name — the tables here are untrained adults at rest, and sessions
  are the measurement they cannot stand in for.

### Changed
- **Engine pin v0.26.0 → v0.27.0** (CI and `pyproject.toml`). Load-bearing:
  `smr_burst` declares `kind: "weighted"`. No existing protocol's IR moves.
- **`test_declared_latency`'s bandwidth floor is kind-aware.** One
  bandwidth-period for the default design, half for `"weighted"` — where the
  resolver itself refuses it, and where v0.27.0 measured it matching the
  default design's accuracy at twice the latency.
- **`tools/score_onset_trigger.py` is importable.** It read `sys.argv` and
  made a temp directory at import; both now happen in `main()`. No figure it
  prints changes. Its `backend` argument is still only printed — the engine
  picks Rust whenever the wheel is importable, whatever that argument says.

## 0.5.0 — SMR without the spindle criterion

### Added
- **`smr_consolidated` — "SMR training - continuous feedback".** The guard
  redesign without the spindle criterion: same band, same envelope, same four
  guards, same thresholds, same session shape as `smr_spindle`, but the reward
  does not wait to see whether a burst lasts. Measured on the real evaluator
  over the replay corpus (n=13, 4 min each, Rust backend, default controls) —
  same corpus and same guards across all three rows:

  | protocol | reward time |
  |---|---|
  | `smr` (theta and high-beta AND-ed into the reward) | 13.1% |
  | `smr_spindle` (500 ms criterion) | 30.3% |
  | **`smr_consolidated`** | **59.8%** |

  Against 60.7% for the reward condition true instantaneously, so the reading
  is very nearly "time above threshold". Published SMR practice runs 50–80%
  reward; this is the first protocol in the corpus inside that band. The
  criterion it drops sits at the *median* SMR burst length (562 ms measured),
  so it was rejecting about half of all bursts by construction.

  Two deliberate absences. **No `tolerance`**, which is a safety requirement
  rather than an omission: `_validate_hold_tolerance` refuses
  `tolerance >= duration` but skips that check when `duration` binds a control,
  which `reward_dwell` does, so any declared tolerance would let a practitioner
  latch the reward permanently on. **No `audio_chime` binding**: with no
  criterion the reward is held ~60% of the session, so a chime on
  `reward.event` fires 93 times a minute at the default and 37/min even at a
  250 ms de-bounce. The tone carries the contingency continuously instead;
  `critical_fluctuation` already ships chime-less.

  Does **not** retire `smr.refrain` — anyone already assigned it keeps running
  what they were assigned, and retirement is a separate `meta.status` decision.

  Never trialled. The corpus is a file-*format* conformance set, not a
  physiological sample, and the audio output path has never been measured on
  real hardware. Two gates do not cover it, both inherited from `smr_spindle`
  and both pre-existing: the editor cannot render a `duration` control, so it
  is on the round-trip test's `KNOWN_GAPS`; and the fuzzer skips it as a
  "non-bandpass (coherence) reward signal" because it does not recognise
  `band_envelope` as a bandpass.

## 0.4.0 — the guards stop silencing the tone

### Changed
- **`smr_spindle`: theta and the low-alpha shoulder no longer mute.** They are
  `flag()` inhibits still carrying `kind = "artifact"`, so a contaminated
  sample still freezes the reward hold — the tone simply keeps playing through
  it. Measured on 13 recordings, three arms one line apart, one invocation:

  | theta/low action | onsets/min | held | heard | silent |
  |---|---|---|---|---|
  | `mute(release: 200 ms)` (before) | 10.7 | 27.8% | 6.8% | 65.8% |
  | `mute(release: 0 ms)` | 17.1 | 30.3% | 11.5% | 49.8% |
  | **`flag()`** (now) | **17.1** | **30.3%** | **18.2%** | **34.3%** |

  Audible reward nearly triples and silence halves. The middle arm is why the
  credit is split honestly: it still mutes, yet reproduces the flag arm's
  reward side to the decimal — so the **entire** reward-side gain is the 200 ms
  release hangover coming off the artifact mask, and none of it is the change
  of action. A mute-action artifact inhibit feeds the mask its *gated* signal,
  which carries the release; a flag feeds the raw condition, which does not.
  16.0 of the 31.5 silence points are the hangover; 15.5 are the silencing.

  That middle arm is **not** a candidate. A release exists to stop an audio
  gate chattering across its threshold, and at 0 ms the tone can flick on and
  off — which the measurement cannot see, since it reports how *much* of the
  window is silent, not how often it changed. A `flag()` has no audio gate, so
  there is nothing to chatter.

  **The cost:** theta and the alpha shoulder stop taking the tone away, so a
  trainee hears the shaping tone through mild contamination that used to
  silence it. The reward is unaffected. If either guard must silence, the
  measurement prices that choice at 31.5 points of audible time.
- **The `refrain` floor is `>= 0.26.0`, and not optionally.** An artifact label
  on a `flag()` makes this protocol emit IR wire version **0.7**, which a
  v0.25.x engine refuses at load. The previous mute form emitted 0.6, and so
  does the `release: 0 ms` arm — the wire version follows the feature used,
  never the size of the diff. CI checks out the same tag.

### Fixed
- The v0.3.0 entry below described high-beta and muscle as "artifact mutes".
  They are **plain** mutes — `kind` is unset on both — and the difference is
  load-bearing: at the reward stage refrain applies only the observability
  mask, so an unlabelled mute does not freeze the hold. Those two guards
  silence the tone while the streak keeps counting, which means a reward can be
  credited for SMR the trainee never heard. Corrected in place; noted here
  because v0.3.0 is already tagged and anyone diffing against that tag will see
  the text move.

## 0.3.0 — the spindle-contingent SMR protocol

### Added
- **`protocols/eeg/smr_spindle.refrain`** — SMR training contingent on a
  *sustained spindle* rather than an instantaneous threshold crossing. One
  12–16 Hz `band_envelope` at 320 ms declared latency carries the reward; the
  criterion is a 500 ms `dwell` with a 120 ms dip `tolerance`. Theta and the
  low-alpha shoulder are `kind = "artifact"` inhibits, so a contaminated
  sample freezes the hold instead of resetting it; high-beta and muscle are
  plain mutes, which silence the tone WITHOUT freezing the hold. An always-on continuous tone shapes toward the criterion and
  a ding marks the dwell.
- `tests/test_smr_spindle.py` — pins the band wiring, the reward shape, the
  percentile-only high-beta guard and the resolve-time duration control. Each
  docstring says which fact it establishes, so a later edit that breaks one
  knows what it broke.
- **`tests/test_both_backends.py`** — every protocol must build and step on
  BOTH evaluator backends. It exists because one did not: `smr_spindle` gave
  its inhibits `metric = passthrough(input: <derive>)`, which the Python
  resolver accepts (it checks only that the metric is a call) and which
  `refrain-core`'s compute dispatch panics on, because `passthrough` lives in
  that crate only as a montage. A host resolves `backend="auto"` to Rust
  whenever the wheel is importable, and the recorder ships the wheel — so a
  real session runs Rust, and 46 of 47 protocols were fine while nothing in
  CI could see the one that was not.
- `tools/measure_spindle_front_end.py` and additions to
  `tools/measure_envelopes.py`: per-inhibit activity, a decomposition of the
  reward over its `reward/condition[n]` taps, and a `_med()` that prints `--`
  rather than a confident `0.0%` when nothing measured a figure.

### Changed
- **The reward criterion pays out.** As first written the protocol rewarded
  **1.2%** of a block against a 25–40% design target. Not a tuning problem:
  every marginal was calibrated (SMR above its own threshold 60.7% of the
  time, the two vetoes satisfied 81% and 85%), but a 500 ms criterion over
  three correlated terms almost never completes, because one dipping sample
  in any term zeroes the streak. Moving theta and the low band out of the
  conjunction into artifact inhibits, plus the 120 ms tolerance, reaches
  **27.8% reward time** at 10.7 reward onsets per minute on the
  thirteen-recording replay (median, real engine).
- The `refrain` floor is **`>= 0.25.1`**, and CI checks out the same tag. It
  carries the dip `tolerance` on `dwell` / `dwell_rearm` / `hold_for` and the
  `kind` label on inhibits that this protocol needs. The floor, the CI pin and
  whatever a session actually has installed are three separate declarations;
  they move together or the first two stop meaning anything — the CI pin was
  left at v0.24.0 in the first draft of that bump, which would have validated
  the whole corpus against a refrain below the declared floor.
- Two inhibit-band thresholds and their baseline-mode microvolt controls are
  **gone** rather than left as declarations nothing reads. An inhibit's
  threshold must be a literal constructor call, so neither guard can take the
  `threshold_style` switch; in "baseline" mode only the SMR reward threshold
  becomes an operator-set value and all three guards keep chasing 2-minute
  rolling percentiles.

### Fixed
- `smr_spindle` could not have started a session (see `test_both_backends.py`
  above). The inhibit metric is now `linear(..., midpoint: 0 uV, slope: 1)`,
  verified equivalent to the `passthrough` form to 8.3e-15 on
  `output/audio_gain`.
- The protocol header discounted its own silence figure wrongly. It told the
  reader that half of the measured muting was the warmup phase "by design";
  the harness runs `skip_warmup=True`, which bypasses a leading output-muted
  phase, so **none** of it is warmup. The honest figure is 65.8% of the scored
  window silent with 6.8% delivered as audible reward — worse than the note
  implied.
- `tools/measure_envelopes.py` printed per-inhibit rows as `mute <name>` while
  reading the `inhibit/<name>` tap, which reports when a guard is **above
  threshold**. For a `mute` action the real muting is strictly larger (the
  gate drags a 200 ms release behind every crossing); for a `flag` action it
  is zero. An A-B proved the label wrong — swapping two guards to flags moved
  the aggregate muted share 66.3% → 34.2% while those rows did not move at
  all. Renamed `active <name>`.

### Also in this release
#### Tooling
- `tools/session_report/`: `python -m tools.session_report <session_folder>
  [--protocol PATH | --protocols-ref REF] [--compare PATH ...] [--json OUT]`
  reports how the protocol behaved in a saved coherence-recorder session. It
  replays the session's real EEG through refrain, following the session's own
  log (clinician control changes at the moment they happened, applied advice,
  pause and resume, phase advances), and always reconciles that replay against
  what the live run recorded. Disagreement is printed first with a verdict,
  because every other number is only as trustworthy as the replay behind it.
  Not run in CI (sessions are clinical and do not ship); its parts are
  unit-tested.
- Reward is judged against an offline, zero-phase version of the protocol's
  own reward condition, for any protocol rather than only SMR. Judging it
  against the protocol's own envelope would be circular, since that envelope
  lags by design. Mutes are judged against a high-frequency muscle measure
  that nothing in the protocol produced, so a guard cannot grade itself.
- The report states its own choices: the muscle band and its measured noise
  floor, the match tolerance, the trusted window and the excluded warmup span.
- `tools/session_report/xdf_chunks.py` reads the recorder's raw XDF chunk by
  chunk in file order. pyxdf merges chunks and discards that order, which the
  replay needs, so this adds no dependency.
- `tools/measure_envelopes.py`'s replay stepping core is now shared with the
  session report; its behaviour is unchanged.

## 0.2.0 — declared-latency tooling (no protocol changes)

First tagged release of the corpus. It also carries every "Unreleased" section
below.

### Breaking
- **`refrain` floor raised to v0.24.0** (CI pin and `pyproject`'s dependency
  floor, up from the off-main commit `0319168` / >= 0.23.0). v0.24.0 changed
  the coherence segment length (`nperseg` 188 -> 125 at 250 Hz, 192 -> 128 at
  256 Hz) that `alpha_coherence` depends on, so a host on v0.23.0 would run
  it with different numbers; and the coming family redesigns use
  `band_envelope`, which v0.24.0 ships. The floor is literal rather than
  advisory.

### Changed
- `smr`, `alpha_up`, `beta_attention` and `high_beta_down` leave the editor
  round-trip test's known-gaps list: refrain v0.24.0's editor describes and
  renders control-bound band edges (refrain#109), so they are now gated by
  the round-trip test instead.

### Added
- `tools/measure_envelopes.py`: replays a protocol over EDF recordings and
  reports each envelope's delay and accuracy against a zero-phase reference,
  plus reward onsets per minute and time held. Not run in CI (the recordings
  are clinical and do not ship); its scoring is unit-tested.
- `tests/test_declared_latency.py`: every live envelope is a `band_envelope`
  at or above its bandwidth floor, excluded with a reason, or in a file
  waiting on a named roadmap item. `legacy/` is guarded as frozen.
- `docs/research/2026-10-21-feedback-design-by-protocol.md` (literature review
  of feedback design per protocol) and
  `docs/superpowers/specs/2026-10-21-protocol-feedback-roadmap-design.md`.

### Not changed, and why
- No protocol moves to `band_envelope` yet. A one-for-one swap made every
  envelope faster and more accurate, but on replayed recordings it cut time
  holding a reward from 8.5–39.9 % to 0.4–10.1 % across the protocols: the
  old smoothing stage was steadier than the real signal, and the reward rules
  depended on it. Each family migrates together with its reward redesign;
  see the roadmap.

## Unreleased — protocol autopilot

Refrain v0.22.0 adds protocol-declared autopilot: a session-time advisor that
watches training and applies or suggests small control changes, sourced and
bounded by the protocol itself rather than judged against a generic default.

### Breaking
- **`refrain` floor raised to v0.22.0** (CI pin and `pyproject`'s dependency
  floor, both up from v0.21.0 / >= 0.10.0). Distributed protocols may now use
  v0.22 syntax — `as "name"` on a reward check, a protocol-wide
  `autopilot { }` block, and a per-control `autopilot = ...` policy — which
  an older `refrain` cannot even parse, not just resolve.

### Added
- `alpha_theta.refrain` (v1.3.0) carries an autopilot policy: the crossover
  target tightens automatically in 0.05 steps within 0.5–1.0, while the theta
  reward rate and the baseline-mode theta threshold are suggestion-only. The
  policy targets 10–35% of training time in reward, watches the delta and
  EMG guards, and is tagged evidence `exploratory` — the target band was
  carried over from earlier guidance software and needs to be re-confirmed
  against recorded sessions before it is relied on.
- The companion guide (`alpha_theta.md`) gains an Autopilot section
  documenting the same policy in practitioner-facing terms.
- `docs/protocol-guide-template.md` gains an optional Autopilot section for
  any protocol that adds a policy of its own.

## Unreleased — biosignal reframe (BREAKING)

The library is now a general-purpose **biosignal** training-protocol library:
modality-neutral, and general-wellness rather than clinical in what it ships.
No protocol's behaviour changed — no pipeline, threshold, reward, or inhibit
was touched, and the fuzzer result is byte-identical to `main`
(4/4 and 22/22 pass, 0 violations, 0 errors).

### Breaking
- **`goals` vocabulary replaced.** `adhd_attention`→`focus_attention`,
  `calm_anxiety`→`calm_stress`, `sensorimotor_sleep`→`sleep_quality`,
  `mood_regulation`→`mood_balance`. `trauma_recovery` is removed;
  `interoception` is new. Hosts bucket unknown values into "Other" as before.
- **`modality` widened** to `eeg`, `ecg`, `hrv`, `gsr`, `emg`, `temp`, `resp`;
  default stays `eeg`. Every EEG protocol now declares it explicitly.
- **`hardware`**: `clinical_amp` → `research_amp`.
- **Dropped from distributed files:** `indication`, `population`,
  `safety_monitoring`, `outcome_measures`. A host that needs them keeps them
  host-side. `control_ref` is kept.

### Changed
- `evidence` and `citation` describe how established a **technique** is and
  where it comes from — provenance, not efficacy. The tiers are unchanged.
- 21 files carried an `evidence` value that was never in the enum (19 `demo`,
  2 `clinical`). Each now carries the tier a same-technique file in the
  library already claimed — from its own protocol family where one existed
  (6 files), otherwise from the nearest family training the same thing. No
  file's tier was raised past a claim already in the library.
- Comments, titles, and summaries describe the signal training rather than a
  condition. Citations keep their real paper titles.

### Added
- `tests/test_corpus_schema.py` — validates every protocol against the whole
  schema. Its absence is why the `evidence` drift went unnoticed.
- `tests/test_neutrality.py` — forbids the dropped fields and indication
  language in distributed prose.

## [0.1.0] — unreleased
Initial seed of the reference protocol library. **All protocols `status = "draft"` (untested).**

### Added
- Metadata-organized library (flat `protocols/`, navigated by `meta` tags, not folders).
- Tag contract: `schema/protocol-meta.schema.json` (incl. the `status` axis: draft/roadmap/reviewed/stable).
- 32 generated operant up/down protocols (adaptive + baseline pairs) across the ADHD/Attention, Sensorimotor/Sleep, Alertness/Performance, Calm/Anxiety, Mood/Trauma, and Deep/Meditative goals.
- Specials: weighted composite (uses the `number` weight kind), alpha/theta crossover, interhemispheric alpha coherence, frontal alpha asymmetry, HRV resonance.
- `drafts/scp_cz.refrain` — SCP roadmap draft enumerating the four engine gaps it needs.
- Docs: host-app chooser guide, tagging, conventions, evidence policy, contributing.
- `tools/build_catalog.py` (derived cache).
- CI: parse gate + meta-schema validation + catalog-drift check.
- `critical_fluctuation.refrain` — a new **non-operant** paradigm: dynamical
  neurofeedback that cues on "critical fluctuations" (early-warning signals —
  rising variance + critical slowing down) of an impending critical transition,
  **across a broad band set** (declared once in `bands { }`, fanned out per band)
  at **any** site. `status=draft`; resolves on refrain >= 0.10.0 (`autocorr` +
  the `bands` fan-out). Refs: Scheffer 2009; Dakos 2012; Maturana 2020; Yang 2012.

### Changed
- Bumped the `refrain` pin to **v0.10.0** (CI install + `pyproject`), which ships
  the `autocorr` primitive and the `bands { }` fan-out — so `critical_fluctuation`
  now resolves, not just parses.
- Trained bands are now a **clinician knob**: each EEG-training band is a single
  `*_center` frequency control (set at session setup, frozen during the run)
  instead of a baked `(lo, hi)` literal. Uses bandpass's center/bandwidth
  (geometric) form — `center = sqrt(lo*hi)`, `ratio = hi/lo` — so behaviour is
  unchanged at the default. 35 protocols affected.
- Adaptive (percentile) protocols expose the **target reward %** as a live
  `reward_pct` control (was a baked 70/30 literal — the single most-adjusted
  clinician knob). 19 protocols affected.
- Physiological-definition bands (HRV LF 0.04–0.15 Hz, interhemispheric alpha
  coherence) intentionally keep literal bands and expose only `reward_pct`.

### Depends on (see ROADMAP)
- refrain `number` control kind (for the composite protocol to `resolve()`).
- refrain `read_meta`/`catalog` public API (host metadata reads).
