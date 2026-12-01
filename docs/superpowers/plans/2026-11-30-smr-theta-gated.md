# smr_theta_gated Implementation Plan

> **Superseded - not what was built.** This plan describes `smr_theta_gated`,
> which was dropped on 2026-11-30; see the "Redirect" section of
> `docs/superpowers/specs/2026-11-30-smr-theta-gated-design.md`. What the
> branch built instead: a new `theta_down` protocol (theta trained down on one
> envelope, continuous tone); `smr_consolidated` 1.2.0 (guard limits held from
> the warm-up, debounced mutes, a 65-100 Hz muscle reading, an eye-movement
> guard, and a drowsiness guard off by default); and
> `smr_consolidated_weighted`, the same protocol with a faster SMR reading.
> The plan's instruction not to modify `smr_consolidated.refrain` and its
> "refrain >= 0.26" no longer apply (the files need 0.28). Kept as a record.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add `smr_theta_gated`, the classic SMR-up / theta-down / high-beta-down gated protocol, built on `band_envelope` derives.

**Architecture:** One new `.refrain` file that takes its reward rule, output and threshold structure from `protocols/eeg/smr.refrain` and its derives, session block and length controls from `protocols/eeg/smr_consolidated.refrain`. No engine, tool or recorder change.

**Tech Stack:** Refrain DSL (refrain >= 0.26), pytest, `tools/build_catalog.py`.

**Spec:** `docs/superpowers/specs/2026-11-30-smr-theta-gated-design.md`

## Global Constraints

- Do not modify `protocols/eeg/smr.refrain`, `smr_consolidated.refrain` or any other existing protocol.
- `meta` and the guide use general-wellness vocabulary only: no indications, no populations, no diagnostic or therapeutic claim (`docs/contributing.md`).
- Every `band_envelope` latency is at or above its band's floor, `1000 / bandwidth_hz` ms, at the declared defaults.
- Must build and step on BOTH backends (Python and Rust). Do not use `passthrough(...)` as a compute primitive (Rust panics; see the note in `smr_consolidated.refrain`).
- No `tolerance` on the dwell (see `smr_consolidated.refrain`'s reward comment: a duration bound to a control skips the tolerance check).
- `status = "draft"`. `catalog.json` is regenerated with `python tools/build_catalog.py`, never hand-edited.
- No recording, session folder or subject data is committed.

## Review Focus

1. Theta sitting above threshold for the whole run: reward must never hold and `output/audio_gain` must be 0, not merely lower. (Task 1 test.)
2. Baseline mode from a cold start: thresholds must come from the warm-up signal, not from the literal microvolt defaults. If the engine does not seed at session start, the default style cannot be `"baseline"`. (Task 1 test; stop and report if it fails.)
3. High-beta burst while SMR is above and theta below: reward must drop. (Task 1 test.)
4. A practitioner narrowing the SMR band below 4 Hz wide makes `smr_latency` sub-floor; the header must carry the same hazard note `smr_spindle` does. (Task 1, header.)
5. Reward too sparse at the defaults (the 13.1% failure of `smr.refrain`). (Task 2 measurement.)
6. A blink (100 uV, 0.3 s) while the reward holds: it must not be scored as a theta failure, and real sustained theta must still block. (Task 1B tests.)

---

### Task 1: The protocol file and its behaviour tests

**Files:**
- Create: `protocols/eeg/smr_theta_gated.refrain`
- Create: `tests/test_smr_theta_gated.py`
- Modify: any test that enumerates the SMR family or the non-legacy set and would otherwise miss or reject the new file (start with `tests/test_session_controls.py:35`, `tests/test_corpus_roundtrip.py` KNOWN_GAPS, `tests/test_declared_latency.py`, `tests/test_both_backends.py`); add the new id where the list is explicit.

**Interfaces:**
- Produces: protocol id `smr_theta_gated`; taps `derive/smr_envelope`, `derive/theta_envelope`, `derive/high_beta_envelope`, `threshold/smr_t`, `threshold/theta_t`, `threshold/hbeta_t`, `reward/event.holds`, `output/audio_gain`; controls listed below.

- [ ] **Step 1: Read the two source protocols in full** (`smr.refrain`, `smr_consolidated.refrain`) and `tests/test_smr_spindle.py` / `tests/test_both_backends.py` for how tests build an evaluator on each backend and feed synthetic signals.

- [ ] **Step 2: Write the failing tests** in `tests/test_smr_theta_gated.py`, each parametrised over both backends, on a synthetic single-channel signal at 250 Hz (sinusoids at 5.5 Hz, 14 Hz, 25 Hz plus low white noise; amplitudes switched per segment), `threshold_style = "adaptive"` unless stated, warm-up skipped or run through as the existing tests do:

  - `test_resolves_and_steps_on_both_backends`
  - `test_reward_holds_when_smr_high_theta_low`: after settling, `reward/event.holds` is True for >= 80% of a segment with strong 14 Hz and weak 5.5 Hz, and `output/audio_gain > 0` there.
  - `test_theta_above_threshold_blocks_reward_and_silences_tone`: same SMR, 5.5 Hz amplitude stepped well above its threshold: `holds` False and `audio_gain == 0` for >= 95% of the segment after one envelope latency.
  - `test_high_beta_above_threshold_blocks_reward`: same with the 25 Hz component.
  - `test_reward_needs_the_dwell`: an SMR burst shorter than `reward_dwell` (100 ms above threshold) never sets `holds`.
  - `test_baseline_thresholds_come_from_the_warmup`: `threshold_style = "baseline"`, run the declared warm-up on a signal whose SMR envelope is about 5 uV; at the first run-phase chunk `threshold/smr_t` is within 30% of the warm-up envelope's `smr_reward_pct` percentile and is NOT the literal default; same for `theta_t`. It then stays constant (max-min < 1e-9) over 60 s of run phase.
  - `test_declared_latencies_meet_floors`: for each `band_envelope`, default latency >= `1000 / (hi - lo)` ms.
  - `test_does_not_change_existing_protocols`: `git`-free check that the file's protocol id is unique in the catalog.

- [ ] **Step 3: Run them; confirm they fail because the file does not exist.**
  Run: `pytest tests/test_smr_theta_gated.py -q`

- [ ] **Step 4: Write `protocols/eeg/smr_theta_gated.refrain`.** Decisions the file must carry:

  - `protocol "smr_theta_gated"`; `meta`: `version = "1.0.0"`, `family = "smr"`, `threshold_style = "selectable"`, `status = "draft"`, `modality = "eeg"`, `eyes = "open"`, `goals = ["focus_attention", "sleep_quality"]`, `author = "Peak Mind"`, `control_ref = "library/operant/smr_sham@1.0"`, `citation` = the `smr.refrain` Sterman/Lubar citation plus a clause that the envelope front end is a local implementation choice, `evidence` per `docs/evidence.md`. Title `"SMR training - theta and high-beta inhibits"`.
  - `requires` identical to `smr_consolidated`.
  - Derives: `smr_envelope = band_envelope(band: (smr_lo_hz, smr_hi_hz), latency: smr_latency)`; `theta_envelope` 4-7 Hz at `340 ms`; `high_beta_envelope` at `320 ms`.
  - Thresholds `smr_t`, `theta_t`, `hbeta_t`: the `threshold_style == "baseline" ? absolute(...) : percentile(..., window: 2 min)` shape from `smr.refrain`, `live_tunable = true`.
  - `inhibit "emg"`: copied from `smr.refrain`.
  - `reward.event = dwell(condition: all_of([above("smr_envelope","smr_t"), below("theta_envelope","theta_t"), below("high_beta_envelope","hbeta_t")]), duration: reward_dwell)`; `continuous = sigmoid("smr_envelope" / "smr_t", midpoint: 1.0, steepness: 3)`.
  - `output`: `audio_chime = reward.event`; `audio_gain = reward.event.holds ? reward.continuous : 0`.
  - Controls: `block_len`, `block_count`, `site` (default `"Cz"`), `artifact_guard`, `artifact_strictness`, `smr_latency` copied from `smr_consolidated`; `threshold_style` choices `["baseline", "adaptive"]` default `"baseline"`; `smr_reward_pct` default 40 range (15, 70); `theta_inhibit_rate` default 80 range (50, 95); `hbeta_inhibit_rate` default 95 range (50, 95); band edges `smr` 12/16, `theta` 4/7, `hbeta` 20/30 (all `live_tunable = false`); `reward_dwell` default `250 ms` range `(100 ms, 500 ms)`, `live_tunable = false`; seeded `smr_threshold_uv`, `theta_threshold_uv`, `hbeta_threshold_uv` exactly as `smr.refrain` declares them.
  - `advanced_controls`: everything except `threshold_style` and `smr_reward_pct`.
  - `session`: copied from `smr_consolidated`.
  - Header comment: what it is, how it differs from `smr` (front end, default threshold style, session length) and from `smr_consolidated` (theta and high-beta gate the reward and the tone; no 8-12 Hz guard), the narrowed-band latency hazard, the host AC-coupling dependency from the spec, and a "what has not been established" list. Leave a clearly marked placeholder table for Task 2's measured figures.

- [ ] **Step 5: Run the new tests on both backends until green.**
  If `test_baseline_thresholds_come_from_the_warmup` cannot pass because the engine does not seed a baseline-mode cold start: STOP and report what the engine does instead. Do not work around it in the protocol.

- [ ] **Step 6: Mutation checks.** Remove the `below("theta_envelope", ...)` term → the theta test must fail. Change `audio_gain` to `reward.continuous` → the tone-silencing assertion must fail. Restore both.

- [ ] **Step 7: Run the whole suite and fix enumerating tests legitimately** (add the id to lists; do not loosen assertions).
  Run: `pytest -q`

- [ ] **Step 8: Commit** `feat(smr_theta_gated): classic SMR/theta/high-beta gate on declared-latency envelopes`.

### Task 1B: Eye-movement guard

Runs after Task 1 and before Task 2 (Task 2 measures the protocol with the guard in it).

**Files:**
- Modify: `protocols/eeg/smr_theta_gated.refrain`
- Modify: `tests/test_smr_theta_gated.py`
- Modify: `catalog.json` (regenerate) if Task 1 committed one

**Interfaces:**
- Consumes: Task 1's protocol, taps and test helpers.
- Produces: `inhibit "eye"` (tap `inhibit/eye`); controls `eye_guard` (mode, choices `["on", "off"]`, default `"on"`) and `eye_guard_uv` (the size limit), both in `advanced_controls`.

- [ ] **Step 1: Establish what the engine offers, on both backends, before writing anything.** Read how `smr_consolidated`'s `inhibit "theta"` (`action = flag()`, `kind = "artifact"`) freezes the dwell, and what `freeze` and `mute(release:)` do (refrain `primitive_impls.py`, `eval_.py`, SPEC 4.6). Find a metric primitive usable in an inhibit on BOTH backends that responds to a large slow transient on the raw input (e.g. `bandpower(input: "raw", band: ..., window: ...)`), and confirm an inhibit accepts `absolute(value: ...)` as its threshold. Write down, in the report, what happens to `reward/event.holds` and `output/audio_gain` while an artifact-kind inhibit is active.

- [ ] **Step 2: Write the failing tests** (both backends; the blink is a 100 uV, 0.3 s `sin^2` bump added to a signal that otherwise holds the reward: strong 14 Hz, weak 5.5 Hz):
  - `test_eye_guard_fires_on_a_blink_and_not_on_clean_signal`: `inhibit/eye` is True at some point within 0.3 s of the bump's onset and False throughout 20 s of the clean signal.
  - `test_blink_does_not_cost_the_reward_with_guard_on`: time with `reward/event.holds` False in the 2 s after the bump's onset is at most 40% of the same figure with `eye_guard = "off"`, and the guard-off figure is at least 0.4 s (so the comparison is not vacuous).
  - `test_eye_guard_covers_the_theta_tail`: while `derive/theta_envelope` is above `threshold/theta_t` because of the bump, `inhibit/eye` is True for at least 90% of those samples.
  - `test_sustained_theta_still_blocks_reward_with_guard_on`: the Task 1 theta test passes unchanged with `eye_guard = "on"` and `inhibit/eye` stays False during it (real theta at a few uV is not an eye event).
  - `test_eye_guard_off_never_fires`: with `eye_guard = "off"`, `inhibit/eye` is False through the bump.

- [ ] **Step 3: Run them; confirm they fail** (no `inhibit/eye` tap).

- [ ] **Step 4: Add the guard.** `inhibit "eye"` with `kind = "artifact"`, a fixed (non-percentile) threshold bound to `eye_guard_uv`, the on/off fold done the way `artifact_guard` does it but with a value that cannot trip when off. The guard must not mute the tone: if the engine keeps `holds` during the frozen stretch the tone continues by itself; if it does not, STOP and report rather than restructure `output`. Choose the metric band/window and the default `eye_guard_uv` so the Step 2 tests pass and a 30 uV, 0.3 s bump does NOT fire it; state the chosen values and why in the header. Add a header paragraph: what it catches, what it does not (slow drifts and small movements under the limit; it cannot tell a blink from genuine large slow activity).

- [ ] **Step 5: Run the file's tests on both backends until green, then the mutation checks:** remove `kind = "artifact"` → the reward-cost test must fail; replace the fixed threshold with `percentile(target_pct: 95, window: 2 min)` → the clean-signal assertion must fail. Restore.

- [ ] **Step 6: Full suite, regenerate catalog if needed, commit** `feat(smr_theta_gated): eye-movement guard so blinks are not scored as theta`.

### Task 2: Measure the defaults, then guide, catalog, changelog

**Files:**
- Modify: `protocols/eeg/smr_theta_gated.refrain` (header table; defaults only if the rule below says so)
- Create: `protocols/eeg/smr_theta_gated.md` (from `docs/protocol-guide-template.md`)
- Modify: `catalog.json` (via `python tools/build_catalog.py`), `CHANGELOG.md` (Unreleased)

**Interfaces:**
- Consumes: Task 1's protocol and taps.

- [ ] **Step 1: Find how `smr_consolidated`'s header figures were produced** (the replay over the file-I/O corpus; look in `tools/`, `tests/test_session_replay.py`, the `smr_spindle` plan in `docs/superpowers/plans/`) and reuse that tooling. If the corpus is not available locally, say so and measure on what is.

- [ ] **Step 2: Measure, Rust backend, default controls, both threshold styles:** reward-held time, reward onsets per minute, tone-audible time, and how often each of the three conditions is individually true, and how often the eye guard fires (with `eye_guard` on and off). Also for `theta_inhibit_rate` in {70, 80, 85, 90} and `reward_dwell` in {100, 250, 500} ms. Report `n` and medians.

- [ ] **Step 3: Apply the default rule.** Keep `theta_inhibit_rate = 80` and `reward_dwell = 250 ms` if median reward-held time is >= 35%. Otherwise raise `theta_inhibit_rate` to the lowest listed value that reaches 35%; if none does, lower `reward_dwell` to 100 ms; if still short, leave the defaults at 90 / 100 ms and flag it prominently in the header and the report. Never touch the reward rule.

- [ ] **Step 4: Fill the header table** with the measured figures, stating what the corpus is and is not (see `smr_consolidated`'s wording), and re-run `pytest tests/test_smr_theta_gated.py -q` if any default moved.

- [ ] **Step 5: Write the guide** `protocols/eeg/smr_theta_gated.md`: signal rule, session flow, controls, feedback, recorded measures, provenance (cited recipe vs local choices), evidence limits, references with stable links. Wellness vocabulary only.

- [ ] **Step 6: Regenerate the catalog, add the CHANGELOG entry, run everything.**
  Run: `python tools/build_catalog.py && pytest -q`
  Expected: all pass, catalog-current check included.

- [ ] **Step 7: Commit** `docs(smr_theta_gated): measured defaults, companion guide, catalog`.
