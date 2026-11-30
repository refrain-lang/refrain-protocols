# `smr_theta_gated` — the classic SMR recipe on declared-latency envelopes

Date: 2026-11-30. Status: approved in conversation (band amended to 12-16 Hz).

## Intent

A protocol that trains SMR up **and theta down**, in the published
Sterman/Lubar arrangement, using the library's newer `band_envelope`
front end.

Today the library offers one or the other, not both:

- `smr.refrain` has the classic rule (SMR above, theta below, high-beta below,
  all inside the reward condition) on the old four-stage chain
  (`bandpass -> hilbert -> magnitude -> smooth`), whose delay is not declared.
- `smr_consolidated` / `smr_spindle` use `band_envelope` with a declared
  latency, but moved theta out of the reward: there it is a `flag()` inhibit
  that pauses credit and never touches the tone, so nothing the trainee hears
  depends on theta and theta is not trained.

## Goals

- Theta is a real inhibit: reward (and the tone) require theta below threshold.
- Same reward rule and sound as `smr.refrain`: chime on each reward, tone only
  while the reward holds.
- `band_envelope` derives with declared latencies at or above each band's
  floor (`1000 / bandwidth` ms).
- Thresholds held from the warm-up by default, so a real drop in theta earns
  more reward. A rolling percentile re-centres on the trainee and cannot
  reward a sustained change. The adaptive style stays selectable.
- Session length adjustable (`block_len`, `block_count`) as in
  `smr_consolidated`.

## Non-goals

- Changing or retiring `smr.refrain` (people assigned it keep what they were
  assigned).
- An 8-12 Hz guard (not part of the published recipe).
- Any recorder change. The recorder picks this up when its
  `refrain-protocols` pin moves to a release that contains it.

## Anti-goals

- A protocol that starves the trainee: `smr.refrain` measured 13.1% reward
  time on the replay corpus. Defaults must be measured, and loosened through
  the threshold defaults (never by weakening the rule) if reward is too sparse.
- Indications, populations, or therapeutic claims in `meta` or the guide
  (library rule: general-wellness vocabulary only).

## Approaches considered

| | What the trainee hears | Trade-off |
|---|---|---|
| **A. Gate (chosen)** | Tone and reward only while SMR is above and theta (and high-beta) below | The published form; reward can be sparse when theta runs high |
| B. Graded blend | Tone loudness = SMR score x theta score | Smoother, but not a published form; trainee cannot tell which band is holding it down |
| C. Ratio | One tone on theta/SMR | Published for theta/beta; either band alone can satisfy it; noisy |

A was chosen to stay with the arrangement the positive trials used.

## Decided

- New file `protocols/eeg/smr_theta_gated.refrain` plus companion guide
  `smr_theta_gated.md`. `status = "draft"`.
- Bands and declared latencies: SMR 12-16 Hz at 320 ms (control
  `smr_latency`, as `smr_consolidated`); theta 4-7 Hz at 340 ms; high-beta
  20-30 Hz at 320 ms.
- Reward: `dwell(all_of([above SMR, below theta, below high-beta]),
  duration: reward_dwell)`, `reward_dwell` default 250 ms. `continuous` is the
  SMR sigmoid as in `smr.refrain`.
- Output: `audio_chime = reward.event`; `audio_gain = reward.event.holds ?
  reward.continuous : 0`.
- `threshold_style` default `"baseline"`, choices `["baseline", "adaptive"]`;
  seeded voltage controls for all three thresholds.
- EMG guard (50-100 Hz, mute, 200 ms release) with the `artifact_guard` /
  `artifact_strictness` controls, as in `smr.refrain`.
- Site placement control, default Cz; `amp.reference`.

## Left to the builder

- Default percentile seeds (`smr_reward_pct`, `theta_inhibit_rate`,
  `hbeta_inhibit_rate`), chosen by the measurement rule in the plan.
- `meta.evidence` value, per `docs/evidence.md`.
- Wording of the header, `meta` text and the guide.

## Dependency to state in the guide/PR

On amplifiers that deliver a DC offset (BrainBit Flex measured at about
-120,000 uV), `band_envelope` leaks DC into the theta envelope. The host must
AC-couple the engine input (coherence-recorder PR 297). Without that, the
theta inhibit reads the offset.
