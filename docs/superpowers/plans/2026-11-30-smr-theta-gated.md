# smr_theta_gated Implementation Plan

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

### Task 2: Measure the defaults, then guide, catalog, changelog

**Files:**
- Modify: `protocols/eeg/smr_theta_gated.refrain` (header table; defaults only if the rule below says so)
- Create: `protocols/eeg/smr_theta_gated.md` (from `docs/protocol-guide-template.md`)
- Modify: `catalog.json` (via `python tools/build_catalog.py`), `CHANGELOG.md` (Unreleased)

**Interfaces:**
- Consumes: Task 1's protocol and taps.

- [ ] **Step 1: Find how `smr_consolidated`'s header figures were produced** (the replay over the file-I/O corpus; look in `tools/`, `tests/test_session_replay.py`, the `smr_spindle` plan in `docs/superpowers/plans/`) and reuse that tooling. If the corpus is not available locally, say so and measure on what is.

- [ ] **Step 2: Measure, Rust backend, default controls, both threshold styles:** reward-held time, reward onsets per minute, tone-audible time, and how often each of the three conditions is individually true. Also for `theta_inhibit_rate` in {70, 80, 85, 90} and `reward_dwell` in {100, 250, 500} ms. Report `n` and medians.

- [ ] **Step 3: Apply the default rule.** Keep `theta_inhibit_rate = 80` and `reward_dwell = 250 ms` if median reward-held time is >= 35%. Otherwise raise `theta_inhibit_rate` to the lowest listed value that reaches 35%; if none does, lower `reward_dwell` to 100 ms; if still short, leave the defaults at 90 / 100 ms and flag it prominently in the header and the report. Never touch the reward rule.

- [ ] **Step 4: Fill the header table** with the measured figures, stating what the corpus is and is not (see `smr_consolidated`'s wording), and re-run `pytest tests/test_smr_theta_gated.py -q` if any default moved.

- [ ] **Step 5: Write the guide** `protocols/eeg/smr_theta_gated.md`: signal rule, session flow, controls, feedback, recorded measures, provenance (cited recipe vs local choices), evidence limits, references with stable links. Wellness vocabulary only.

- [ ] **Step 6: Regenerate the catalog, add the CHANGELOG entry, run everything.**
  Run: `python tools/build_catalog.py && pytest -q`
  Expected: all pass, catalog-current check included.

- [ ] **Step 7: Commit** `docs(smr_theta_gated): measured defaults, companion guide, catalog`.
