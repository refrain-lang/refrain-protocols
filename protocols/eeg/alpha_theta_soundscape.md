# Alpha/theta with brook and ocean

Companion guide for [`alpha_theta_soundscape.refrain`](alpha_theta_soundscape.refrain).

## Status

| Field | Value |
| --- | --- |
| Protocol version | 1.0.0 |
| Library status | **Draft — not run on a person; playable in Coherence Recorder only with a folder of sounds (see Feedback)** |
| Evidence tag | Probable |
| Default site | Pz, referenced to the amplifier reference |
| Default session | 17 minutes: 2 quiet, then 15 with feedback |

What has been checked in this implementation:

- It parses and resolves on Refrain 0.31 against the research amplifier
  profile, and `tests/test_alpha_theta_soundscape.py` pins the seeding, the
  level arithmetic, the ocean's priority, the gongs and both guards on the
  Python and the Rust engine.
- Three eight-minute replays of **synthetic** EEG (noise with steady 5–8 Hz
  and 8–11 Hz content, not a recording of a person) gave thresholds that
  seeded from the baseline, each band over its threshold 35–53% of the
  feedback period, 2.5 to 3.5 gongs a minute of each kind, and neither guard
  tripping.

- A replay of **real eyes-closed EEG** at Pz: six people from the public
  OpenNeuro ds003478 resting set, about 82 seconds of feedback each after a
  60-second baseline, 8.2 minutes in all, everyone awake. It set three
  defaults (below). `tools/soundscape_rest_rates.py` reproduces the table
  from the recordings; it is not a test, because the recordings are not in
  this repository.

| Measured on the real EEG | Result |
| --- | --- |
| Gongs played per minute, both kinds together, by time over threshold | 1 s: 4.5 · **2 s: 2.1** · 3 s: 0.85 · 4 s: 0.49 · 5 s: 0.24 |
| The same at the 2 s default, by kind | High (alpha) 0.6 · low (theta) 1.5 |
| High gongs at 3 s | None in 8.2 minutes |
| Sleep guard up while awake | Never (a first draft with no minimum time: 1.6%, and 5.5% for one person) |
| Movement guard up at rest | Never |
| Largest value of the whole-trace level, as a multiple of its baseline median | 2.3 to 4.0 across people |
| Share of time the ocean was the current sound | 19–58% by person |
| Time over threshold after seeding | 23–58%, except one person at 12% (alpha) and 19% (theta) |

What has not been checked:

- A full session. Eighty seconds of feedback is not fifteen minutes, and
  nobody in the recordings was being trained.
- **Sleep.** Nobody slept, so the measurements show the sleep guard stays
  quiet on awake people. They do not show that it catches sleep.
- Every number this guide marks "ours" that the table above does not cover:
  the level curve, the floor, and the layer attack and release.
- The behavioural fuzz gate. It skips this file, because it cannot yet
  represent a threshold whose value is a control.
- Playback in a host. The outputs were checked against how Coherence
  Recorder's mixer reads a feedback declaration (see Feedback), but no
  session has been run in it, and no sound pack ships for it.

## Purpose

This is a replication of the feedback design reported by Egner & Gruzelier
(2004) [1], with two elements from Ros et al. (2009) [2], a later study from the
same laboratory using the same software. It exists so that the library has
one alpha/theta protocol whose behaviour can be traced, line by line, to a
published method.

One of two background sounds is always the current one: ocean waves while
5–8 Hz is over its threshold, a brook the rest of the time. The host
cross-fades between them, so what is heard is a blend that leans toward the
ocean as theta spends more of its time over threshold. A band that stays over
its threshold also sounds a gong. The person training is asked to relax deeply
and let the feedback guide them toward hearing more of the theta sound,
without falling asleep [1, 2].

It differs from the library's other three alpha/theta protocols in what it
does **not** have: no theta/alpha ratio target, no crossover gate, and no
sound that marks a crossover. The listener hears the brook give way to the
ocean.

**Why one sound at a time and not two independent levels.** The papers ask
the person to maximise the time spent hearing the theta sound, which only
means something if that sound is not always present. The software they used
is documented as cross-fading a single environment sound from stream to
ocean, choosing the ocean when both bands are over threshold [5]. It is also
the only form Coherence Recorder's mixer can play today: it has one active
layer.

## Signal path and training rule

One referential channel, Pz by default.

| Signal | Band | Processing | Source |
| --- | --- | --- | --- |
| `theta_envelope` | 5–8 Hz | fourth-order bandpass → Hilbert magnitude → 0.5 s smoothing | Band and 0.5 s time constant [1]; filter ours |
| `alpha_envelope` | 8–11 Hz | same | Band and time constant [1]; filter ours |
| `theta_alpha_ratio` | — | theta envelope ÷ alpha envelope, for review only | Learning measure [1] |
| `delta_level` | 1–4 Hz | bandpass → Hilbert magnitude → 0.5 s smoothing | Band [2]; the rest ours |
| `trace_level` | 1–30 Hz | bandpass → Hilbert magnitude → 0.1 s smoothing | Ours, standing in for artifact limits set around the raw 0–30 Hz trace [1] |

**Thresholds.** `alpha_threshold_uv` and `theta_threshold_uv` are measured
once, at the end of the baseline, as the 55th percentile of each envelope over
the last 110 seconds. That places each band over its threshold about 45% of
the time, the middle of the 30–60% the paper used for its starting thresholds
[1]. After that they are **held**: nothing moves them but the operator.

**Which sound.** While theta is at or over its threshold the ocean is the
current sound, whatever alpha is doing. That is the ocean's priority [2]. The
rest of the time the brook is. The other sound's output is zero, so exactly
one of the two is above zero at any moment.

**How loud.** The current sound's level follows its own band:

- at or below half the band's threshold, 0.15;
- at the threshold, 0.575;
- at one and a half times the threshold or above, 1;
- linear in between.

The ocean is current only at or over its threshold, so it runs from 0.575 to
1. The brook can sit at 0.15, which is what keeps the session from going
silent when neither band is up.

On the real EEG a stretch of theta over threshold lasted about half a second
at the median. The outputs therefore switch often, and the smooth blend the
listener hears comes from the host's three-second cross-fade, not from this
file.

**Gongs.** A gong belongs to the current sound. The low gong sounds once
theta has stayed over its threshold for `gong_hold` (2 s). The high gong
sounds once alpha has stayed over its threshold for the same time **while
theta stayed under its own**, that is, while the brook was the current sound.
So the low gong replaces the high one as the ocean takes over [5], and two
gongs are never closer together than `gong_hold`. After sounding, a gong's
condition must be false for 2 s before it can sound again, and the host is
asked to leave at least 8 s between two gongs of the same kind. On the real
EEG a stretch over threshold lasted 0.5 to 0.7 s at the median and 1.8 to
2.9 s at the 90th percentile, so two seconds picks out the long stretches:
about two gongs a minute in all.

**Guards.**

| Guard | Trips when | What it does | Source |
| --- | --- | --- | --- |
| Sleep (`delta`) | `delta_level` has been over twice its baseline median for 5 s (dips under 0.5 s forgiven) | Mutes both sounds and both gongs, with a 1 s release | A 1–4 Hz inhibit against sleep [2]; the limit, the 5 s and the action are ours |
| Movement (`artifact`) | `trace_level` is over five times its baseline median | Holds both sounds where they were; no gong; 0.5 s release | Feedback suspended during gross movement [1]; the limit is ours |

Both limits are measured from the same baseline as the thresholds and do not
adapt afterwards. The sleep guard therefore stays up for as long as the slow
activity does.

A movement is held, not silenced. A jolt's edges reach 1–4 Hz and a mute
outranks a hold, so without the five-second minimum every large movement
would have cut the sound for seconds. A movement lifts the slow level for a
second or two; the sounds stay where they were and carry on. A disturbance
that keeps the slow level up for five seconds is treated as slow activity,
whatever caused it.

`reward.event` is true while theta has been over its threshold for one
second. It exists for scoring and review. Nothing sounds on it.

## Session flow

| Stage | Duration | Feedback | Purpose |
| --- | ---: | --- | --- |
| Baseline | 2 min | Quiet | Eyes closed and still; seeds both thresholds and both guard limits [1] |
| Training | 15 min | Active | One continuous period of feedback [1] |

The feedback length can be set from 15 to 27 minutes before the session
starts; 27 minutes is the 2009 study's length [2]. There is no rest and no
second block, because the papers ran none.

If the baseline is cut short, skipped, or loses signal for part of it, the
thresholds cannot be measured and **the session stays silent** for its whole
length. That is Refrain's rule for a seeded control, not a fault in the
recording. Start again.

The paper faded the sound out slowly at the end [1]. This file cannot express
a fade, and it deliberately has no closing quiet stage: in Coherence Recorder
a muted stage cuts the sound in a tenth of a second, while stopping a session
fades it over two seconds. A slow fade is the host's to add.

## Feedback

The protocol declares four outputs and what each means. How they sound is the
host's decision.

| Output | Kind | Asset role | Meaning |
| --- | --- | --- | --- |
| `feedback_brook` | Layer, 0 or 0.15–1 | `brook` | Current when theta is under its threshold; follows alpha |
| `feedback_ocean` | Layer, 0 or 0.575–1 | `ocean` | Current when theta is at or over its threshold; follows theta |
| `feedback_alpha_gong` | Event | `gong_high` | Alpha has stayed over its threshold while the brook was current |
| `feedback_theta_gong` | Event | `gong_low` | Theta has stayed over its threshold |

The layers ask for a three-second attack and a six-second release, so a
change of sound is heard as a cross-fade and never as a switch. The water is
the background: the declaration turns the separate external background off.

**How loud a gong is cannot be set here.** An event carries no level. The
gongs are meant to be quiet, well under the water, and that has to be built
into the sound files and the host's gong level.

A host that does not read the `feedback` declaration will play nothing:
there is no `audio_gain` or `audio_chime` fallback.

### In Coherence Recorder today

Read from the Recorder's source on 2026-12-07; none of it has been run with
this protocol.

- **It needs a folder of sounds.** No pack is bundled for this protocol, so
  Start stays disabled until "Folder of sounds" names a folder holding
  `brook.wav` and `ocean.wav` (stereo, 16-bit, 44.1 kHz, the same length,
  longer than ten seconds) and `gong_high.wav` and `gong_low.wav` (mono,
  16-bit, 44.1 kHz).
- **Load the file with "Open protocol file…"** until the Recorder's pin on
  this library moves to a release that contains it.
- **The sleep guard is a quiet brook, not silence.** While a guard mutes the
  outputs, the Recorder keeps its first layer playing at a tenth of its
  level. A movement is held as described above.
- **One gong level for both gongs.** It defaults to 35%, and its control is
  not shown for this kind of feedback, so set it in a gong-style protocol's
  setup first or make the gong files quiet.
- **A new gong cuts off one that is still ringing.** Both gongs share one
  voice. Keep the files short.
- **The per-layer trim and single-layer preview controls do not work** for
  these layer names. The feedback ceiling, the contrast and release controls
  and "Preview all" do.
- **Choose "Continuous texture", not "Gongs (legacy)".** The legacy choice
  would run silent.

## Controls

| Control | Default | Range | Live | Effect |
| --- | ---: | --- | :---: | --- |
| Alpha threshold | seeded (8.0 µV if unseeded) | 0.5–100 µV | Yes | Gong threshold for alpha, and the anchor of the brook's level curve |
| Theta threshold | seeded (6.0 µV if unseeded) | 0.5–100 µV | Yes | Gong threshold for theta, the anchor of the ocean's level curve, and the point at which the brook gives way |
| Gongs | On | On / off | Yes | Off silences both gongs and changes nothing else |
| Time over threshold before a gong | 2 s | 0.5–5 s | Yes | Longer makes gongs rarer, and at 3 s the high gong all but disappears: see the measured rates under Status. A host sets it in milliseconds |
| Feedback length | 15 min | 15–27 min | No | Length of the Training stage |
| Training site | Pz | Host-supported placements | No | Active electrode |
| Theta band | 5–8 Hz | low edge 4–6, high edge 7–8 | No | The 2009 study used 4–7 Hz [2] |
| Alpha band | 8–11 Hz | low edge 8–9, high edge 10–13 | No | |
| Sleep guard | On | On / off | Yes | Enables the 1–4 Hz mute |
| Slow-activity limit | seeded | 2–300 µV | Yes | Twice the baseline median of `delta_level` |
| Movement guard | On | On / off | Yes | Enables the hold |
| Movement limit | seeded | 10–500 µV | Yes | Five times the baseline median of `trace_level` |

Moving a threshold by hand moves three things at once: when that gong sounds,
where that sound's level curve sits, and, for theta, when the brook yields.

**Autopilot** is offered and is off unless the operator turns it on for the
session. It applies the paper's rule to the theta threshold only: when theta
has been over its threshold for more than 65% or less than 30% of two clean
minutes, it moves the threshold 10% (up when too easy, down when too hard),
then waits at least two minutes before the next move. With autopilot off the
same change is shown as a suggestion. The 30-65% range is the paper's [1, 2];
the step size and the timing are our own starting points and have not been
tested in sessions. The alpha threshold is never moved automatically.

## Practitioner notes

- **Keep each band between 30% and 65% of time over its threshold**, and use
  the same value for both thresholds where that keeps both in range. This is
  the paper's rule for the experimenter [1, 2], and with held thresholds it is
  the operator's job here. As the person settles, alpha usually falls, so the
  alpha threshold is the one most likely to need lowering.
- **Watch for sleep.** In the source study the experimenter watched the EEG
  for sleep spindles and nudged the person awake [1]. The sleep guard is a
  backstop that makes the sound go quiet; it does not wake anyone.
- **A quiet stretch has three possible causes**: the Baseline stage, the
  sleep guard, or a failed baseline. Check the stage and the guard readout
  before changing anything.
- **Check the gong level before the person settles.** Use the previews.
- **Allow time afterwards.** Practitioners have reported people feeling
  "spacey" after eyes-closed alpha/theta sessions [3, 4]. The session ends
  when the feedback does; let the person stay put until they are ready.
- The person should be reclined, eyes closed, wearing headphones, and should
  have had the two sounds explained beforehand [1, 2].

## Recorded data and review

The host should keep the raw EEG, both envelopes, the ratio, the two seeded
thresholds and every later change to them, both guard states, each gong, the
position of the gong switch, and the stage boundaries.

The papers scored a session by averaging theta, alpha and their ratio over
consecutive three-minute periods and looking at the trend across periods [1].
`theta_alpha_ratio` is derived for that. This file declares no `review_*`
metadata: Coherence Recorder's review contract requires a ratio target
control and refuses to start a protocol that declares the rest without one,
and this protocol has no ratio target. The Recorder then finds the theta and
alpha envelopes by name.

Time over threshold per band is the measure the operator steers by, and it is
not yet a declared output. It can be computed from the saved envelopes and
thresholds.

These are descriptions of a recording. They do not establish a subjective
state or an effect on the person.

## Provenance

| Element | Origin | What the source supports | Local adaptation |
| --- | --- | --- | --- |
| Pz, theta 5–8 Hz, alpha 8–11 Hz, 0.5 s smoothing | [1] | Stated | Fourth-order bandpass and Hilbert magnitude; the paper names no filter |
| Reference | [1] | Left earlobe reference, right earlobe ground | Reads the amplifier's own reference |
| Two-minute eyes-closed baseline that sets thresholds | [1] | Stated | Seeds from the last 110 s |
| Thresholds over 30–60% of the time at the start | [1] | Stated as a range | 45%, the middle |
| Thresholds kept within 30–65% by the experimenter | [1, 2] | Stated | Held values the operator moves; nothing automatic |
| Brook level for alpha, ocean level for theta | [1, 2] | Stated; no level curve given | 15% floor, linear from half to one and a half times threshold |
| One environment sound, cross-fading from stream to ocean | [5] | Described for the software the papers used | One output above zero at a time; the host's attack time does the cross-fade |
| Ocean has priority when both bands are over threshold | [2, 5] | Stated | Ocean is the current sound whenever theta is at or over its threshold |
| Brook when neither band is over threshold | Ours | Not stated | Brook at its floor |
| High gong for alpha, low gong for theta, on supra-threshold activity | [1, 2] | Stated; no duration or spacing given | 2 s hold (set from the measured rates), 2 s re-arm, 8 s spacing |
| Low tones replace high tones as the ocean takes over | [5] | Described for the software the papers used | The high gong needs theta under its threshold |
| Gong switch | Ours | Not in the sources | On by default, as published |
| 1–4 Hz inhibit against sleep | [2] | Stated; no threshold or action given | Mute once the level has been over twice the baseline median for 5 s |
| Feedback suspended on movement artifact | [1] | Limits set by eye around the raw trace | Hold at five times the baseline median of a 1–30 Hz level |
| 15 minutes of continuous feedback | [1] | Stated; 27 min in [2] | Selectable 15–27 min |
| Slow fade-out | [1] | Stated, no length | Not implemented; left to the host |
| Three-minute-period learning measure | [1] | Stated | Named for review; not computed by the protocol |

## Evidence limits

The 2004 paper is an analysis of EEG change in 48 volunteers with no control
condition in that report. At Pz the theta/alpha ratio rose within sessions,
and it did so because alpha fell somewhat more than theta: both fell. Theta
rose modestly across sessions [1]. The 2009 study was small, and its
alpha/theta group showed no significant advantage on the outcome it measured
[2]. Neither was double-blind.

Neither paper tested the choices this file had to make: the level curve, the
floor, the gong timing, the guard limits, or a seeded percentile in place of
a threshold set by a person watching the trace. No published study compares
sound designs for alpha/theta feedback. Passing this repository's tests
establishes what the software does. It does not establish an effect.

## References

1. Egner, T., & Gruzelier, J. H. (2004). The temporal dynamics of
   electroencephalographic responses to alpha/theta neurofeedback training in
   healthy subjects. *Journal of Neurotherapy, 8*(1), 43–57.
   [doi:10.1300/J184v08n01_04](https://doi.org/10.1300/J184v08n01_04)
   · [full text](https://isnr-jnt.org/article/view/16970/10892)
2. Ros, T., Moseley, M. J., Bloom, P. A., Benjamin, L., Parkinson, L. A., &
   Gruzelier, J. H. (2009). Optimizing microsurgical skills with EEG
   neurofeedback. *BMC Neuroscience, 10*, 87.
   [doi:10.1186/1471-2202-10-87](https://doi.org/10.1186/1471-2202-10-87)
   · [PMC2723116](https://pmc.ncbi.nlm.nih.gov/articles/PMC2723116/)
3. Hammond, D. C., Stockdale, S., Hoffman, D., Ayers, M. E., & Nash, J.
   (2001). Adverse reactions and potential iatrogenic effects in neurofeedback
   training. *Journal of Neurotherapy, 4*(4), 57–69.
   [full text](https://isnr-jnt.org/article/view/17174/11091)
4. Hammond, D. C., & Kirk, L. (2008). First, do no harm: Adverse effects and
   the need for practice standards in neurofeedback. *Journal of
   Neurotherapy, 12*(1), 79–88.
   [full text](https://isnr-jnt.org/article/view/16682/10648)

5. EEG Software. "Alpha-Theta Basics", EEGer help pages.
   [page](https://ellipse-marlin-482e.squarespace.com/eeger-answers/alpha-theta-basics)
   (read 2026-12-07; the page carries EEGer's name but is served from a
   site-builder address, so treat it as vendor documentation of uncertain
   permanence).

## Revision history

- **1.0.0:** First draft.
