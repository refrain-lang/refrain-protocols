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
- Catching slow eye drifts or small head movements below the eye-guard limit.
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

- **Eye-movement guard (added 2026-11-30, approved).** A blink is a 50-200 uV
  transient with real 4-7 Hz content: a 100 uV, 0.3 s blink-shaped bump drives
  the engine's theta envelope to 16.8 uV against a typical 4 uV, so with theta
  gating the reward every blink would be scored as theta. A separate guard
  detects large-amplitude events on the raw input and marks those samples
  UNOBSERVABLE (`kind = "artifact"`, the mechanism `smr_consolidated` uses for
  its theta flag): reward credit freezes, it is not lost, and the moment is
  not scored as a theta failure. Its threshold is a FIXED size limit, not a
  percentile (a percentile would flag the top few percent of moments in
  someone who never blinks). It must cover the tail the blink leaves in the
  theta envelope (about half a second). Theta itself stays a true inhibit.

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

## Intended next step (agreed 2026-11-30, NOT part of this build)

If this protocol works out in live sessions, generalise it into a neutral
"train one band up, inhibit others down" template, and make the eye-movement
guard available to other protocols.

- Neutral control names and labels (not `smr_*`), so a retuned copy does not
  mislabel what it trains.
- Every `band_envelope` latency tied to its band's width with a resolve-time
  check (floor = `1000 / bandwidth` ms); today only the reward band's latency
  is a control and the inhibit latencies are literals.
- The template documents, as comments in the file, the appropriate values per
  use: band edges, latencies/filter settings per band, and guard size limits
  per site (a limit that suits Cz fires constantly at frontal sites, where
  blinks are several times larger).
- Roll the eye guard out to existing protocols that read theta or slower
  bands, or sit at frontal sites: same block in each file with a consistency
  test first; a shared parent via `extends` later, once the recorder composes
  protocols at load (it currently calls `parse` + `resolve` only) and the
  editor is checked.

So that this build does not block it: keep the eye guard and the gate as
self-contained blocks, and record in the header the measured values (limit,
hold, firing rate) the template's comments will need.

## Redirect (2026-11-30, approved): drop the gate, build `theta_down`

Replayed on two real BrainBit Flex recordings (Cz, thresholds held from the
warm-up), the gated protocol holds reward 7-10% of the time at its 250 ms
hold, 12-15% even with the theta inhibit at its loosest, and 28-44% at
50-100 ms but in 75-100 fragments a minute. `smr_consolidated` held 59% live.
Requiring reward and inhibits together starves the trainee; the hold
requirement is the main cause.

Decision:
- SMR training stays with `smr_consolidated` (theta as a guard).
- Theta-down becomes its own protocol, `theta_down`: theta is the single thing
  the feedback follows, on a declared-latency envelope, continuous tone,
  threshold held from the warm-up, with the eye-movement guard.
- The eye-movement guard is also added to `smr_consolidated`.
- `smr_theta_gated` is removed from this branch.

The eye-guard and template follow-up sections above still apply, with
`theta_down` as the protocol the guard is proven in.
