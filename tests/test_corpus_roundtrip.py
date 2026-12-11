"""Round-trip the whole reference library through the protocol-editor shared core.

For every protocol: `describe_protocol` must not crash. If it is in-subset, the
`describe -> render -> resolve` loop must reproduce the *exact* IR. This is the
"completeness critic" over the real corpus — distinct from the SDK's handful of
inline fixtures: it catches editor regressions, and it flags which protocols
still fall outside catalog v1 (the catalog-growth TODO, in KNOWN_GAPS below).

Requires a `refrain` build that includes the `refrain.editor` module (unreleased
as of refrain 0.9.x). Skips cleanly where the editor is absent, so it does not
break this library's own CI until the `refrain` dependency pin is bumped to a
release that ships the editor.
"""
from __future__ import annotations

from pathlib import Path

import pytest

refrain = pytest.importorskip("refrain")
editor = pytest.importorskip("refrain.editor")
from refrain.amp_profile import load_amp_profile  # noqa: E402
from refrain.ir_json import ir_to_json_obj  # noqa: E402
from refrain.resolver import resolve  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ALL = sorted((ROOT / "protocols").rglob("*.refrain")) + sorted((ROOT / "drafts").rglob("*.refrain"))

# A real host always resolves against a connected amp's profile; `amp=None`
# (refrain's own default) is an artificial case that only exists in this test.
# Since the 2026-07 amp-portability sweep (docs/fork-audit-2026-07.md) moved
# most of this library's montages to `referential(..., reference:
# amp.reference)`, resolving amp-neutral makes `describe_protocol` fail closed
# before the editor's catalog-v1 matchers are ever reached — under-reporting
# how much of the library the editor can actually represent.
#
# `q21` is the amp profile chosen here: 256 Hz, linked-ears reference, and the
# full clinical 19-channel 10-20 set, vs. `brainbit_flex` (250 Hz,
# device-referenced) or `openbci_cyton` (8 channels) — the widest `requires`
# coverage of refrain's three bundled profiles, verified against every
# `requires.channels`/`requires.coupling`/placement `allowed` list in this
# corpus. It legitimately does NOT unblock everything: critical_fluctuation.refrain
# declares `sample_rate = ">= 256 Hz"` and STILL resolves fine against q21 (the
# 256 Hz is met) — its gap is unrelated to the amp. See KNOWN_GAPS below for
# the one file an EEG amp profile cannot help at all.
_EEG_AMP = load_amp_profile(str(Path(refrain.__file__).parent / "amp_profiles" / "q21.json"))


def _amp_for(path: Path):
    """The amp profile to resolve `path` against.

    hrv_resonance.refrain is this corpus's one non-EEG protocol (a cardiac
    tachogram input: `requires.channels = ["tachogram"]`, `passthrough()`
    montage, no `amp.reference` read at all). None of refrain's bundled amp
    profiles are cardiac devices, so handing it `_EEG_AMP` would fail closed on
    a missing "tachogram" channel — a false gap manufactured by this test's amp
    choice, not a property of the protocol or the editor. Resolve it
    amp-neutral, as every protocol in this corpus was resolved before this
    change.
    """
    return None if path.name == "hrv_resonance.refrain" else _EEG_AMP


# Protocols not yet covered by catalog v1 — each is a catalog-growth TODO.
# When the catalog grows to cover one, `test_known_gaps_stay_flagged` fails and
# reminds us to move it out of this set (it will then be gated as in-subset).
KNOWN_GAPS = {
    # bands{} fan-out + autocorr — a non-operant early-warning cue, outside
    # catalog v1 (`_build_model` raises "section 'bands' not in subset").
    # Unrelated to the amp: this file's `requires.sample_rate = ">= 256 Hz"` is
    # satisfied by q21, so it resolves fine and reaches (then fails) the real
    # catalog matcher, same as every other entry left in this set.
    "critical_fluctuation.refrain",
    # draft: resolves fine (no engine gap) — out of subset because its near-DC
    # derive pipeline (`bandpass(...), smooth(...)`, no hilbert/magnitude/rectify
    # envelope detector) isn't one of catalog v1's recognized derive shapes
    # (`_match_derive` only knows envelope/envelope_band/lf_envelope/rectify/
    # auto_range pipelines). Not the "needs engine SCP primitives" reason this
    # entry used to carry — that description predates this check and no longer
    # matches what `describe_protocol` actually reports.
    "scp_cz.refrain",
    # alpha_theta: still out of subset on refrain v0.24.0. The other four
    # configurable goal templates (smr, beta_attention, high_beta_down,
    # alpha_up) left this set when refrain#109 taught the editor
    # control-bound band edges -- see the note below the set.
    "alpha_theta.refrain",
    # Direct envelope-vs-envelope crossover plus two mode-folded guard
    # percentiles. The protocol resolves and runs, but catalog v1 cannot yet
    # render this reward/guard combination back through the visual editor.
    "alpha_theta_narrowband.refrain",
    # The typed feedback section is validated and runnable, but catalog v1
    # cannot round-trip it through the visual editor yet. Fail closed so an
    # editor save never silently drops its audio contract.
    "alpha_theta_narrowband_melodic.refrain",
    # The custom theta fast/slow comparison and layered feedback contract are
    # runnable, but catalog v1 cannot render them back through the visual
    # editor. Keep saves fail-closed until the editor supports this graph.
    "alpha_theta_narrowband_theta_rise.refrain",
    # Reported as "control kind 'duration' not renderable" (`block_len`,
    # `gong_hold`), the reason reached first. Behind it are a typed feedback
    # section with two events and formula derives with conditionals, which
    # catalog v1 has not been shown to round-trip either. Fail closed.
    "alpha_theta_soundscape.refrain",
    # The alpha/theta soundscape's machinery on three bands, so the same first
    # reason ("control kind 'duration' not renderable": `block_len`,
    # `gong_hold`) and the same unchecked shapes behind it, plus a
    # centre-and-ratio `bandpass` and a three-stage rectified drift detector.
    # Fail closed.
    "delta_theta_alpha_soundscape.refrain",
    # Out of subset for THREE independent reasons, only the first of which is
    # a clean verdict. Measured at refrain v0.24.0 by removing them one at a
    # time (an earlier version of this comment claimed one reason and a
    # closing condition that does not close it):
    #
    #  1. `duration` is not in the editor's RENDERABLE_CONTROL_KINDS, and TWO
    #     controls are `duration`: `smr_latency` AND `spindle_duration`.
    #     Reported cleanly as "control kind 'duration' not renderable". This
    #     is the reason describe_protocol returns today, because it is reached
    #     first.
    #  2. `band_envelope(latency: <a control>)`. The derive matcher's `_to_ms`
    #     (editor/describe.py:168, from `_match_derive`:300) wants a literal
    #     number+unit and gets a NameRef, so a control-bound latency is out
    #     whatever kind the control is: swap both controls to `number` (a
    #     renderable kind, which is what fixing (1) upstream amounts to here)
    #     and describe reports "AttributeError: 'NameRef' object has no
    #     attribute 'value'" instead of in_subset. Reproduced with the hbeta
    #     inhibit deleted, so it is independent of (3).
    #  3. `metric = passthrough(input: "<a derive>")` on an inhibit.
    #     `_match_reward_component` (editor/describe.py:321-323) assumes an
    #     inhibit metric is a `bandpower(input:, band:, window:)` and reads
    #     `band.elements[0]` unconditionally; `passthrough` has no `band`, so
    #     it reports "AttributeError: 'NoneType' object has no attribute
    #     'elements'". With both `duration` controls gone and the latency a
    #     literal, swapping this one metric to `bandpower(...)` is what moves
    #     the file in-subset - so this is the last blocker, not a co-symptom.
    #
    # (2) and (3) are matcher bugs on idioms refrain documents, surfaced as
    # exception types rather than as _NotInSubset decisions; describe's
    # `except (..., AttributeError, ...)` keeps them from crashing the caller.
    # Both need upstream fixes, and adding `duration` to
    # RENDERABLE_CONTROL_KINDS on its own would move this file from a clean
    # verdict to an internal-error reason, not into subset. Keeping the
    # `passthrough` metric is deliberate (the `bandpower` alternative adds a
    # second filter stage with its own unchosen delay, which is what this file
    # exists to remove), so (3) closes upstream or not at all.
    #
    # NOTE: `test_known_gaps_stay_flagged` asserts only `in_subset is False`,
    # never the reason, which is how the old one-reason story survived here.
    "smr_spindle.refrain",
    #
    # `smr_consolidated` is `smr_spindle` with the duration criterion removed,
    # so it INHERITS all three gaps above unchanged and closes exactly when
    # they do. Specifically: still two `duration` controls (`smr_latency` and
    # `reward_dwell`, where the spindle file has `spindle_duration`), still a
    # control-bound `band_envelope(latency:)`, still a non-`bandpower` inhibit
    # metric. Verified at refrain v0.26.0: `describe_protocol` returns the same
    # reason, "control kind 'duration' not renderable", for both files. Not
    # re-derived one reason at a time the way the list above was — the shapes
    # are identical by construction, and reason (1) is reached first either way.
    # Since 1.2.0 it also carries the eye-movement guard, a `flag()` artifact
    # inhibit the editor does not render ("artifact inhibit action is flag,
    # not mute", measured on theta_down's identical block) - one more reason,
    # behind the ones above.
    "smr_consolidated.refrain",
    #
    # `smr_burst` is `smr_consolidated` plus a chime, so it inherits the same
    # gaps and adds shapes the matcher has not been asked about: a `number`
    # control folded into a `formula` derive, and an output-bound
    # `dwell_rearm`. Verified at refrain v0.27.0: `describe_protocol` returns
    # "control kind 'duration' not renderable", the same first reason as the
    # two files above. What it would say once that one closes is not known.
    "smr_burst.refrain",
    #
    # `theta_down` has smr_consolidated's front end, session and high-beta
    # mute plus an eye-movement guard. Measured at refrain v0.28.0, removing
    # blockers in turn: "control kind 'duration' not renderable" first; with
    # the `duration` controls, the control-bound latency and the `repeat`
    # session inlined, the `linear(...)` identity on the high-beta inhibit ->
    # "AttributeError: 'NoneType' object has no attribute 'value'"; with that
    # inhibit removed, the eye guard -> "artifact inhibit action is flag, not
    # mute". With all of those removed it describes in-subset. The guard's
    # three-stage `eye_level` derive is not itself a blocker. (Since 1.1.0 the
    # guard's action is `hold(release: 200 ms)`, which refrain 0.29's editor
    # also reports as out of subset; the sequence was not re-measured.)
    "theta_down.refrain",
    #
    # `smr_consolidated_weighted` is `smr_consolidated` with the SMR reading on
    # `band_envelope(kind: "weighted")`, held equal block for block by
    # tests/test_smr_consolidated_weighted.py; it inherits that file's gaps.
    "smr_consolidated_weighted.refrain",
    #
    # `lowbeta_up_alpha_down_volume`: the reason describe_protocol reports today
    # is "control kind 'duration' not renderable" (its `guard_debounce`),
    # verified at refrain v0.29.0. Behind it sit, not checked one at a time:
    # `band_envelope(kind: "weighted")` on all three bands, a reward that is a
    # product of two sigmoids, `hold_for` inhibit metrics, and a `dwell_rearm`
    # on `audio_chime`.
    "lowbeta_up_alpha_down_volume.refrain",
}
# Closed by refrain-lang/refrain#39: composite_smr_theta_cz (weighted composite) and
# hrv_resonance (passthrough / lf_envelope / auto_range / bare-ref reward) are now
# in-subset and gated by the round-trip test below. critical_fluctuation
# (multi-band bands{} fan-out + autocorr) is a new non-operant gap added here.
#
# Closed by refrain v0.21.0 (2026-07, CI pin bumped from v0.18.0): the
# catalog-v1 mode-folded-threshold matcher gap. Measured upstream: the
# round-trippable subset went from 16/38 to 36/38 with this fix, with zero
# round-trip mismatches. Only `smr_up_c4_brainbit.refrain` actually moved out
# of this set as a direct result (it's the only mode-folded-threshold core
# with a literal montage reference); its 19 amp-portable siblings stayed
# gapped by an ARTIFACT of this test: `describe_protocol`'s `resolve(amp=None)`
# call fails closed on their `amp.reference` montage read before the
# now-fixed threshold matcher is ever reached — 19 false gaps, not real ones.
#
# Closed by resolving against a real amp profile (this change, 2026-07):
# every one of those 19 amp-portable mode-threshold cores, plus
# alpha_coherence.refrain and 7 more amp-portable operant cores that carried
# no threshold_style control at all, describe in-subset and round-trip
# EXACTLY against `_EEG_AMP` (q21) — 27 entries moved out of KNOWN_GAPS with
# zero round-trip mismatches (verified by running the suite, not by
# reasoning). The amp-neutral gate was their only blocker, exactly as this
# file predicted before landing the fix. 34 -> 7.
#
# Closed by refrain v0.24.0 (refrain#109, 2026-10): band edges bound to
# `frequency` controls, and the artifact guard's conditional `target_pct`, now
# describe and render. smr, beta_attention, high_beta_down and alpha_up moved
# out of KNOWN_GAPS and are gated by the round-trip test. 9 -> 5.
_IN_SUBSET = [p for p in ALL if p.name not in KNOWN_GAPS]
_GAPS = [p for p in ALL if p.name in KNOWN_GAPS]


def _ir(src: str, amp) -> dict:
    return ir_to_json_obj(resolve(refrain.parse(src), amp))


def test_corpus_is_non_empty():
    assert ALL, "no .refrain files found — wrong ROOT?"


@pytest.mark.parametrize("path", ALL, ids=lambda p: p.name)
def test_describe_never_crashes(path: Path):
    editor.describe_protocol(path.read_text(), amp=_amp_for(path))  # must return, never raise


@pytest.mark.parametrize("path", _IN_SUBSET, ids=lambda p: p.name)
def test_in_subset_round_trips_to_equal_ir(path: Path):
    src = path.read_text()
    amp = _amp_for(path)
    d = editor.describe_protocol(src, amp=amp)
    assert d["in_subset"] is True, f"{path.name} unexpectedly fell out of catalog subset"
    assert _ir(src, amp) == _ir(editor.render_protocol(d["model"]), amp), (
        f"{path.name} round-trip IR differs"
    )


@pytest.mark.parametrize("path", _GAPS, ids=lambda p: p.name)
def test_known_gaps_stay_flagged(path: Path):
    # A documented catalog gap must degrade gracefully (no crash) and NOT claim
    # in-subset. If this fails, the catalog now covers it — move it out of
    # KNOWN_GAPS so it gets gated by the round-trip test above.
    d = editor.describe_protocol(path.read_text(), amp=_amp_for(path))
    assert d["in_subset"] is False
