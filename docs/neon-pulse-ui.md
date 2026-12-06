# NEON PULSE UI

## Main-only AR (2026-12-06)

`main.py` now opts into AR by default; `--no-ar` retains raw-camera game play.
`tools.preview_gestures` and direct `HandShapeTracker.process()` callers remain
raw-camera/landmark diagnostics. `webcam.configure()` defaults to `ar=False`;
the main session explicitly passes `ar=True`. Keyboard mode loads neither model.

The camera pipeline recognizes hands on clean mirrored 640x480 pixels first.
The main-only compositor uses the bundled MediaPipe Selfie Segmentation landscape
model at a 320x240 input, then resizes its mask to logical coordinates. Person
pixels are alpha-composited over a cached procedural cyan/violet neon stage.
This is person matting intended for upper-body webcam framing; the bottom of
the torso dissolves into the floor. It does not locate shoulders/hips or promise
an anatomical waist crop. Reference:
[MediaPipe Selfie Segmentation](https://chuoling.github.io/mediapipe/solutions/selfie_segmentation.html).

The real hand silhouette is removed using a padded hull of the observed 21
landmarks. Short-lived removal masks persist for 150ms during detection loss,
but no stale avatar is rendered. `interface/virtual_hands.py` draws solid neon
armor on articulated finger segments and palm plates at original camera X/Y.
The UI uses avatar metadata only for AR observations; raw mode keeps the existing
joint skeleton. Hand labels, shapes, readiness, input lanes and timing are never
recomputed by the compositor. No foreground camera images are written to disk.

Segmentation failure logs its reason and disables AR while preserving the live
camera and hand-input path. `webcam.close()` releases both the tracking and
segmentation resources; raw diagnostics do not construct the latter at all.

Verification: 100 tests pass, including background replacement, retained person
pixels, removal/expiry of real-hand masks, nonmutation of input coordinates,
raw/AR routing, model failure fallback, resource cleanup and virtual-hand drawing.
The actual hand and segmentation models also processed eight blank frames in
the ASCII-path Python 3.12 environment. Warm median for tracking+AR was 49.2ms
on those frames, excluding camera capture, UI and display. This is not a live
recognition-accuracy or full-session FPS measurement.

For reproducible visual QA without filming anyone:

```powershell
python -m tools.render_ar_preview --output PATH_TO_AR_PREVIEWS
```

The four source/matte/play/ready scenes are explicitly labeled synthetic fixtures.
Manual camera checks should cover hair/shoulder edges, flat-palm strokes, fists,
tracking loss, clothes similar to the room, and frame timing with AR enabled.

## Hand-play comfort (2026-12-06)

This section supersedes the earlier physical TAP geometry and timing guidance.
Visual note arrivals remain at y=425. Physical hand strokes now finish at the
full-width cyan `TAP INPUT` line at y=365, with readiness still above y=345.
Camera markers/lines stay in camera coordinates rather than perspective space.
The 60px higher threshold leaves 115px below it in the camera image, reducing
the need to throw a hand off the bottom edge. HOLD can stay in its existing
y=350..479 region, including near the new input line.

When a session has a successfully initialized camera, `HAND_TIMING_GRACE=.10`
adds 100ms to both sides of the hand-only GOOD window (now ±300ms). Pending
notes remain hittable until +300ms instead of being marked MISS at +200ms before
the late gesture is processed. PERFECT remains ±100ms. Camera CHORD pairing
allows 160ms; keyboard pairing remains 100ms. This is a bounded timing window,
not an automatic input replay or a queue that awards points without a new hit.

Keyboard hits remain limited to ±200ms even in camera sessions. In a camera
session the shared MISS deadline waits for hand grace, but this cannot make a
late keyboard hit succeed. Keyboard-only/fallback sessions retain the old
deadline. HOLD start gets hand grace, but its scheduled end, release/loss rules,
and deferred score stay unchanged; a HOLD already past its end cannot start.
Input source, lane, kind and distinct-hand checks are still required.

The waiting screen distinguishes note timing at the lower pads from physical
hand motion at the upper cyan line. The HUD shows the enabled hand assist.
`tools.preview_gestures` uses the same higher line. Check short comfortable
strokes and late/early hits interactively; settings are tuning defaults rather
than measured device-latency compensation.

Regression tests cover higher-line strikes without reaching pads, rearming,
HOLD near the new line, ±300ms boundaries, keyboard isolation, wrong input types,
CHORD pairing, unchanged HOLD completion/loss, and the session update-before-hit
path that previously marked a late gesture MISS too soon.

## Gesture stabilization (2026-12-06)

The game now uses the pose policy from changook's `test_hand_shape.py`, commit
`26d912e`, with additional stabilization. Its 2D pose thresholds were carried
over first; the active policy now prefers world-space 3D joint distances.
FIST entry/retention thresholds differ, rapid downstrokes block new FIST entry,
and entry/release confirmation uses 60ms/100ms rather than frame counts.
An initially closed hand remains UNKNOWN until confirmed; it never fabricates
an OPEN-to-FIST edge to start a hold. Release filtering adds up to 100ms plus
sample time before the game observes an open hand; this is an input tradeoff,
not an extension to the game's 200ms tracking-loss grace.

`vision/hand_identity.py` matches up to two detections to short-lived trajectory
slots. Model handedness is an acquisition hint and weak tie breaker, not a
per-frame hand ID. Slots still use Left/Right to preserve the existing game/UI
contracts. Reordered observations, both model labels being identical, and label
flips can preserve distinct identities. Ambiguous overlaps are withheld instead
of moving a live HOLD to the other hand. Missing observations never report a
held fist; slots expire after 200ms. Full occlusions and abrupt crossings can
still lose identity and need device testing.

HIT keeps the ready/pad lines and 240px/s threshold but uses the peak downward
speed in the last 120ms, allowing natural deceleration at the pad. Upward motion
clears the recent stroke. Observations over 150ms apart cannot produce a HIT;
short detection gaps can retain readiness. Repeated hits still require rearming.
Note times, lane geometry, score windows, HOLD scoring and CHORD pairing remain
owned by the existing game manager.

`tools.preview_gestures` uses the same webcam and input path as the game, showing
the stable slot and, when different, the model's raw handedness. Validate with:

```powershell
& "$env:USERPROFILE\.venvs\handbeat312\Scripts\python.exe" -m tools.preview_gestures
```

Automated checks cover pose/label flicker through the camera-output-to-score
pipeline, genuine hold entry/completion, short/long tracking loss, time behavior
at 15/30/60 FPS, two-hand identity crossing/reordering, and ambiguous overlaps.
Synthetic tests and blank-frame MediaPipe smoke checks are not a measurement
of live recognition accuracy; verify flat-palm strikes and holds with the camera.

## Song-menu integration

The subsequent sync also preserves the seven remote hand-stability, camera-only
timing-grace and AR commits through `2d87dc2`. The combined menu runner accepts
`--no-ar`, retains AR startup/fallback and resource cleanup, and initializes
camera timing grace on both first play and reset. All 105 combined tests pass;
the four synthetic AR scenes were regenerated with the merged renderer.

Merged the incoming title screen, song preview/selection, difficulty selection,
music library and separate Pygame keyboard test with the neon gameplay renderer.
Both `main.py --keyboard` and `keyboard_main.py` keep the neon track; `test.py`
uses the incoming simple Pygame test renderer. Selection starts a three-second
countdown followed by a brief START cue. Music and the generated demo now live
under `music/`; saved sync calibration still applies to both entry paths.

Camera mode closes the keyboard window and never polls its inactive Pygame
display. Missing camera frames enable the keyboard fallback again. Readiness
badges, raw-input light, successful-hit effects, perspective motion and per-lane
score popups remain connected to the combined session.

Validation: 55 tests pass, including menu cancellation/resource cleanup, routing
to autostart, countdown/START expiry, camera-to-keyboard fallback and all three
difficulties loading correctly. Offscreen smoke checks exercised actual title
confirmation, song preview and difficulty selection, and rendered the merged
START cue. All 12 bundled MP3s decode; one full track produced a 466-note Normal
chart whose Easy/Normal/Hard variants all pass the chart loader. Device camera,
physical audio output and live input latency still require a local play check.

## Shared track perspective

The lane deck now uses the same depth projection as note size: its 640px width
at the judgement line narrows to 256px at the top. Lane dividers, lane tint,
moving rail lights, top labels, preparation guides, all note centers and CHORD
connectors follow that projection. HOLD energy bodies slant and taper toward
the projected head instead of hanging vertically beside it.

The four receptors remain at x=80/240/400/560, y=425. Below them the deck stays
full width. Actual camera landmarks and gesture coordinates are not warped;
the detection boundaries and timing remain unchanged. This supersedes the
reference document's original parallel-track design at the user's request.

Validation: 47 tests pass. Added checks keep scaled notes inside each projected
lane, confirm exact pad alignment and verify the HOLD core follows its slanted
path. The sustained-pad test samples outside the moving HOLD ribbon. Refreshed
the animated motion study and nine scene previews in `.design-preview/perspective-track/`;
the four approach stages and active HOLD screen were visually inspected.

## Accelerating note approach

Notes now grow from 40% size at y=74 to full size at y=425, following a quadratic
approach that increases velocity toward the pad (about 81px/s at entry and
279px/s on arrival). The previous top-to-pad travel interval of 1.95 seconds
is preserved, and each note still reaches the pad at its exact chart timestamp.
This replaces the former constant 180px/s visual movement; audio, gesture speed
thresholds, scoring and judgement windows are unchanged.

HIT, HOLD heads, HOLD end times and both CHORD endpoints share the projection in
`interface/note_motion.py`. HOLD bodies taper with depth and remain attached to
their heads; an active HOLD stays anchored to its pad until its scheduled end.
Pad positions remain unchanged. Size and acceleration
are configured in `interface/ui_theme.py`. Late pending notes continue downward;
distant future notes stay above the visible field.

Validation: 45 tests pass, including monotonic acceleration/scale, exact arrival,
late/future clipping, shared three-type projection and active HOLD end alignment.
Nine scene previews were regenerated at both supported sizes. Generate an
animated synthetic motion study with:

```powershell
.venv312\Scripts\python.exe -m tools.preview_note_motion --output .design-preview/note-motion
```

## Input feedback

Detected keyboard presses and hand actions now light their pad even when no note
matches, in ready, countdown and play. A short, dim cyan flash fades over 180ms;
held lane keys or fists maintain a dim light. These are detection indicators,
not successful judgements. Valid active HOLD keeps full green illumination.
Completed successful notes alone trigger full pad light, beams, rings, particles
and score/combo effects. A partial CHORD receives the dim input response until
the pair completes. MISS does not erase a simultaneous raw input indication.
Reset clears both visual channels. Input and scoring rules are unchanged.

Validation: 41 tests pass, including unmatched keyboard input in ready/countdown/
play, unmatched palm strikes, and simultaneous MISS/input feedback. Synthetic
idle/input/success renders were compared in `.design-preview/input-feedback.png`.

## Portrait hologram refinement (2026-12-06)

The team's preferred `assets/4.png` now guides the visual treatment. The camera
retains up to 62% brightness near the portrait center and fades toward the
edges, with cyan/violet edge light. It uses the live camera directly; no portrait
image, face detector, camera crop, or generated character is required.

- Three translucent, chamfered HUD panels with local bloom and a white combo core.
- Soft neon note halos, bright capsule highlights, chevron HOLD energy flow.
- Holographic pad orbits, short strike beams, expanding rings and spark trails.
- Slow lane highlights and a shallow grid confined below the note field.
- More transparent ready/results panels and rotating countdown arcs.
- Actual hand landmark positions are passed through as display metadata and
  redrawn in mint above the camera shading; gesture recognition is unchanged.

`interface/ui_lighting.py` caches the portrait light map and small additive glow
sprites. It adds no dependencies and performs no per-frame full-screen blur.
Preview backgrounds remain synthetic; webcam visibility and tracking must also
be checked on the target camera. Preview outputs live in ignored `.design-preview/`.

The fixed 4:3 play space, note-type colors, hand mapping, input timing and scoring
remain unchanged. The reference's decorative camera/pause buttons, invented
song metadata, and lane-specific gestures are not part of this refinement.

Validation: all 38 existing tests pass under the project `.venv312` (Python
3.12.11, OpenCV 4.11.0, NumPy 1.26.4), including rendering with landmark metadata
without mutating camera, game or hand input. Nine synthetic scenes were rendered
at both supported sizes and the ready and strike screens were visually checked.
On this machine, 120 draws after 10 warmups measured baseline median/p95
3.94/4.59ms versus 7.99/9.52ms with this refinement. This is renderer CPU time,
excluding camera, tracking, audio and display; it is not a live FPS claim.

Implements the supplied `HandBeat_Final_UI_Design.md` and the visual direction
of `assets.zip` (primarily `02-holographic.png` and `4.png`). Reference images
are mood boards: the actual game keeps four lanes and its 4:3 space, now with
the shared track perspective described above.
The ZIP and reference images are not runtime dependencies.

## Implementation

- Logical canvas: 640x480; existing resizable 960x720 window remains unchanged.
- Lane centers: 80/240/400/560; ready line: 345; hold region: 350..479;
  judgement line: 425; notes accelerate over the original 1.95-second approach.
- Cyan HIT capsules, green HOLD heads with yellow energy tails, purple CHORD
  diamonds/capsules with a persistent connector and first-hit `1/2` indicator.
- Dimmed live camera, translucent score/combo HUD, handedness badges, detector
  readiness rings, keyboard fallback, waiting/countdown/result screens.
- 300ms pad decay, sustained HOLD illumination, bounded sparks and shockwaves,
  180ms combo pulse, 450ms judgement text and actual points awarded.
- Missing HOLD input uses a dashed yellow lane and `TRACKING...`; it does not
  claim a successful hold. The game still owns release/loss judgement.
- No ranks, accuracy metric, fictional progress, or new gesture recognition.

`interface/ui_theme.py` owns BGR palette tokens and replaceable gesture help
(`display_name`, `icon_type`, `help_text`, `keyboard`). UI strings use OpenCV's
English font so this change introduces no font downloads or dependencies.

`GameManager.judgements` is a bounded queue of completed result events containing
the actual grade, kind, lanes, and awarded score. It does not change scoring or
input decisions. HOLD starts and first CHORD hits emit no completed result.
`pending_chord_ids` exposes partial CHORD status without UI access to private
state. Hand readiness comes directly from `HandMotionDetector.open_hands`.

`PadEffects` consumes each completed event once. Session reset clears its
transient state. Note geometry is clipped below the HUD, note heads render above
the pads, and hand rings remain above the waiting/countdown overlays. Verdicts
and awarded points now stay in the actual note lane, projected with the track.
CHORD totals appear once at the midpoint of the two involved lanes. Separate
lanes keep their own simultaneous results; a newer result replaces an older
popup involving the same lane. Popups float upward and expire after 450ms.
This fixes the former empty-lane selection that always preferred lane 2.
Validation: 50 tests pass, covering all four lanes, PERFECT/GOOD/MISS, a single
CHORD total, concurrent results, no early HOLD/CHORD popup, expiry and reset.

Latest main behavior takes precedence over the design's older overlap example:
HOLD with a free-hand HIT remains supported. Existing local `assets/` and
`charts/` are preserved and are not included in UI commits. In particular, the
local default chart may not contain the CHORD examples listed in the design.

## Reproduce previews and checks

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests
.venv\Scripts\python.exe -m tools.render_ui_preview --output PATH_TO_PREVIEWS
.venv\Scripts\python.exe main.py --keyboard
```

The preview command generates nine synthetic QA scenes at both 640x480 and
960x720, plus a contact sheet. It opens no camera, plays no audio, edits no
charts, and requires no GUI window. Its gradient background is a test fixture,
not recorded webcam footage. Use a writable output path outside `assets/` and
`charts/` to preserve local media.

Validation on 2026-12-01:

- 38 tests pass, including existing gameplay/session tests and new presentation
  contracts for delayed HOLD/CHORD results, mixed grades, effect expiry/reset,
  camera state/readiness, and rendering without game/camera mutation.
- Nine scenes generated at both sizes; the contact sheet and enlarged
  HOLD/partial-CHORD scenes were visually inspected.
- Representative synthetic play scene, 100 draws after 10 warmups:
  original main renderer median 10.53ms / p95 12.20ms; new renderer median
  4.28ms / p95 5.43ms. This measures CPU rendering only, excluding MediaPipe,
  audio, real camera capture, GUI display, and input latency.
- Local media/chart hashes verified against the pre-sync backup.

Actual lighting, webcam tracking, audio sync, display scaling on different
monitors, and sustained full-session FPS still need an interactive device check.
Keep optional scene artwork and full-screen effects out until that check.
