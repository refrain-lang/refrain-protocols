# Session templates

Canonical `session { phases = [...] }` shapes. Protocols inline a default.

## Block length and count as settings

A protocol can make its block length and count settings with `repeat { }` and two controls, `block_len` (a `duration`) and `block_count` (a `number`). A host changes them at compile time through `settings`. They are never `live_tunable`: the phase list is fixed once the protocol is compiled. At their defaults, the expanded phases are identical to the hand-written list they replace.

```refrain
block_len   = duration { default = 5 min; range = (2 min, 10 min); label = "Block length" }
block_count = number   { default = 4;     range = (1, 8);           label = "Blocks" }
...
repeat {
  count = block_count
  phase = phase { name = "block"; duration = block_len; mode = timed_with_floor }
  rest  = phase { name = "rest";  duration = 2 min;     output_muted = true }
},
```

Expands to `block1, rest1, ..., blockN` (no rest after the last block). Requires refrain >= 0.28.0.

Converted so far: `smr_spindle`, `smr_consolidated`, `smr_burst` (`operant_staged`), and the four `alpha_theta` files (`alpha_theta_deep`). The other staged protocols still write their blocks out by hand, because the visual editor cannot yet open a protocol with a `duration` control or a `repeat`. Converting them would take them out of the editor.

`alpha_theta` and `alpha_theta_narrowband_melodic` keep their count fixed at `count = 2`. Their `autopilot.phases` names `deep1` and `deep2`, and refrain has no way to name every repeated block. Only their block length is a setting.

A host that compiles a protocol with no `repeat` still changes the session the old way: by sending a different phase list to the engine.

### `operant_staged` (the default)
`warmup 90–120s → 4×(5min block, timed_with_floor) with 2min rests → cooldown 30s`, on one baseline up front. Nobody trains SMR/θ for 30 min straight; short blocks with rests keep the person fresh. Used by every operant up/down protocol.

### `alpha_theta_deep`
`settle 2min → 2×(15min block) with a 2min rest → cooldown 2min`. The deliberate exception to the ≤5-min rule — alpha/theta crossover needs sustained eyes-closed time to reach the deep state.

### `operant_single`
`warmup → 1×20min → cooldown`. Legacy/quick single-block.

### `baseline_only`
`warmup → baseline capture → stop`. Pre/post measurement, no feedback.

> These are documented here as the agreed shapes; concrete protocols inline the matching `session` block. A future `extends`-based application (once multi-parent composition is confirmed in `refrain/compose.py`) would let protocols reference a template instead of inlining it.
