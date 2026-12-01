# Low-beta up, alpha down - design note

Status: draft, 2026-11-30. File: `protocols/eeg/lowbeta_up_alpha_down.refrain`.

## Intent

One deliberately simple protocol for one electrode (default Fz, movable,
amplifier-portable, 250 Hz or more). Train 13-15 Hz up, 8-12 Hz down, with
20-30 Hz as a guard. Plain gate, no stages.

## The rule

The tone plays only while 13-15 Hz is above its threshold AND 8-12 Hz is below
its threshold AND 20-30 Hz is below its threshold. No hold before the tone
starts (an earlier gated protocol with a 250 ms hold rewarded 7-10% of the
time). Tone only, no chime.

Thresholds: `threshold_style` baseline by default (each read off the last
minute of a 2 min muted warm-up and held), adaptive selectable, exactly as in
`smr_consolidated`. Session: 2 min warm-up, one 20 min block, 30 s cooldown,
fixed. Visible settings: site (advanced), threshold style, one rate per band.

## Left out on purpose

Eye guard, drowsiness guard, muscle guard, theta, staged phases, burst logic,
any chime. Without a muscle or eye guard the gate cannot tell a blink or a
clench from a rhythm change; that is the cost of keeping it plain.

## Choices made by measurement

All figures: 7 single-channel recordings made 2026-11-30, replayed through the
engine after a causal 0.5 Hz high-pass and 60 Hz notch. Not reproducible from
this repository.

- Envelopes: `kind: "weighted"` on all three. 13-15 Hz at 256 ms realises 296 ms
  at r 0.925 (the tapered design needs 500 ms for r 0.91). 8-12 Hz at 256 ms
  realises 256 ms, r 0.979. 20-30 Hz at 100 ms realises 100 ms, r 0.973.
- Cross-leak (1 Hz apart): 13 Hz read by alpha -23 dB, 14 Hz -30 dB; 12 Hz read
  by 13-15 Hz -20 dB, 10 Hz -27.5 dB.
- De-bounce: without it the tone switched off 200-320 times a minute; a
  zero-phase reference switches 120-145, so the chatter is mostly the signal.
  100 ms before the tone starts plus an 80 ms dip tolerance gives 59-76 a
  minute. Longer was not taken.
- Defaults 80 / 80 / 85 (percent of time on the rewarded side per band) put the
  tone on 39-58% of the block with held thresholds, 48-54% adaptive.

## Open

The tone still stutters about once a second. A faster or cleaner 13-15 Hz
reading needs a wider band.
