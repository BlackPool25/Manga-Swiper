# Hands-Free Reader Remote — design (project)

Date: 2026-11-27. Status: decisions locked, awaiting human approval
to build.
Repo: BlackPool25/Manga-Swiper clone at ~/Manga-Swiper (2 commits,
0 stars upstream). Evidence: 8 research lanes (models, solutions,
EPUB integration, robustness, ML red-team, UI/UX, false-positive
red-team, accessibility, systems, privacy).

## Intent and why

The best hands-free page-turner on Linux for reading **while
eating**: manga AND epic-length EPUB novels (Shadow Slave: 27 MB,
3,257 chapters). Dirty hands, no keyboard, evening room with lamp.
Success = finish a meal-time chapter with zero misfires and zero
touches. Better than SOTA = beating NyandSign (browser-only), Wavr
(prototype), MaciejZiel/hand_gesture_control (pynput, no EPUB
tuning) on one axis: reliable OS-level reader control on Wayland.

## Human decisions (locked 2026-11-27)

- v1 acceptance target: **Kavita web, scroll layout** (Shadow Slave
  already ingested there; PgDn/PgUp keys, never Space).
- Gesture style: **hybrid** — static holds turn book pages, velocity
  swipes skim manga.
- Wake: **reserved pose**, never a command. Default: ILoveYou hold
  0.5 s wakes (canned, near-zero eating occurrence); palm-cover
  approach-to-fill 1 s sleeps (no wave — wave = fly-swat
  collision). Undo: double-fist within 5 s + giant on-screen
  button.
- Camera: **Logitech USB primary, laptop cam must also work**
  (720p path + v4l2-lock path both tested).
- Lamp assumed (diffuse 4000–5000 K aimed at hands); first-run
  traffic-light lux gate, red blocks without acknowledgement.
- uinput path accepted (udev rule + input group + one logout).
- UI toolkit: **GTK4/Libadwaita** (my call — unanimous evidence:
  only native-looking option on GNOME; Qt alien + heavy; Tauri
  unjustified; Tkinter can't do toasts/adaptive/PiP).
- Eval recordings: **landmark JSONL yes** (no raw video committed).
- Gates are **hard**: 0 false fires / 3 meal sessions, miss < 5%,
  p95 < 300 ms; M4 waits on green.

## Goals / non-goals / anti-goals

Goals: next/prev + chapter + autoscroll-toggle in Kavita v1
(Foliate/Readest/KOReader/Calibre profiles follow); 0 false
fires/hour eating; ~1 core / 215 MB; one-command install +
autostart. Non-goals: browser extension, phone apps, learned heads
v1, voice v1. Anti-goals: fires-when-you-chew demo; ydotool-daemon
babysitting; X11-only tricks; tray-or-nothing design (GNOME has no
tray).

## Constraints

Ubuntu 24.04 Wayland (GNOME first, KDE/Sway matrix). Python +
mediapipe + opencv + evdev + PyGObject. Offline after setup
(vendored, hash-pinned .task). No root daemon. Reuse: macros.json
schema (version-bumped, extended), config plumbing. Delete:
Tkinter widgets, ydotool/pynput backends, IMAGE-mode detector,
fake confidence values.

## Approaches considered

1. Use existing tools (NyandSign/Wavr + $30 pedal). Zero code,
   most reliable tonight. Rejected: browser-only, nothing owned.
2. **Rebuild as the desktop-grade remote (PICKED).** VIDEO-mode
   landmarks + calibrated holds + velocity swipe FSM, reserved
   wake, evdev keys, per-app profiles, GTK4 UI. The unfilled gap:
   OS-level reader gestures on Wayland, tuned for books.
3. Blink/nod or pedal+gesture hybrid. Parked to M4 experiment.

## Architecture

Capture (v4l2 fixed exposure, dynamic-framerate off, 640×480,
Logitech + laptop paths) → HandLandmarker VIDEO sync, 1 hand
tracked (num_hands=2 detect-to-veto), CPU delegate → 5 FPS
downscaled poll, burst 15–30 fps on hand-present → per-frame:
score gate (presence/handedness thresholds, abstain below) →
joint-angle + palm-normalized features (never raw-x, never
wrist-distance; handedness-aware) → EMA + K-of-N vote + velocity
track → gating stack → macro → evdev UInput (allowlisted keys
only, named device).

Gating stack: reserved wake (ILoveYou 0.5 s) → 5 s command window
→ 5-frame consensus + 300 ms dwell (presets: Steady / Standard /
Tremor-friendly 800–1200 ms) → stillness gate (wrist velocity
<through dwell) → face-proximity veto (hand∩face bbox = never
command) + object-in-hand veto (rigid mass past fingers) +
face-presence sleep (no-face 5 s, 3-hit hysteresis; Listen-along
mode disables it for TTS) → per-gesture cooldown 1.2 s. Two hands
visible = output frozen. Blur meter (Laplacian variance) suppresses
+ OSD "wipe lens". Timing in seconds, never frames.

Vocabulary (default 2 active, rest opt-in): palm-hold = next,
fist-hold = prev, victory-hold = chapter (remappable off
two-prong: chopsticks read as victory — highest-damage event),
thumbs-up double-pump = autoscroll toggle; swipe FSM = manga skim
only. Single-pose mode ships v1 (one pose = next, long-hold =
prev) for users who can't form the rest.

## EPUB integration (v1 = Kavita web scroll)

Emit Page_Down/Page_Up; never Space (menu toggle), never rely on
Right (intercepted). Chapter: Ctrl+Shift+arrows. F11 fullscreen
lock; Esc menu-dismiss. F13–F24 emission mapped inside apps'
bind layers (never stolen). Chapter-loss is the worst damage class:
chapter gesture needs recurrence (double-pulse), never a single
hold. Focus guard: suppress keys unless whitelisted reader focused
(per-compositor active-window check); tray "focus reader" notice.
Full per-app maps (Foliate/Readest/KOReader/Calibre) retained for
M2 profiles.

## UI/UX (GTK4/Libadwaita, no-tray-first)

Adw.Application + background flag; AppIndicator only if typelib
present, else window + persistent notification. Wizard
(Adw.Carousel, ~3 min): defaults → udev install + live F24 test →
camera pick + exposure lock → light traffic light → wake-teach
(silhouette, 3×1 s; "learning your kitchen, not the pose") →
test-fire into Kavita (worked / too slow / too jumpy adjust one
number) → autostart on. Daily: 3 states (awake / command-window
countdown / sleeping), PiP (skeleton + wake arc + single
confidence bar, drag-corner, X collapses), Adw.Toast + border
flash on trigger, 5-s Undo everywhere. Settings: 7 visible rows,
Tuning expander with reset-to-meal-tested-default. "It misfired at
dinner" replays logged landmarks, suggests one slider move.
Targets ≥ 96 px; gesture-only mid-meal (wake/command/sleep/undo).

## Robustness / systems

Worker split (inference child + supervisor; native crash ≠ dead
remote), systemd Restart=always + WatchdogSec + sd_notify, camera
monitor (fail counter → re-enumerate, reset ts base), EBUSY as
first-class state (backoff, "camera busy" tray, no v4l2loopback
tee v1), logind sleep/lock hooks (stop capture, re-init on
resume; pause on lock), idle-inhibit only while armed, no preview
render in production, 60-min power soak measured into doc,
update manifest (sha256 .task + version check; .deb + apt
preferred over AppImage for updates).

## Privacy (non-negotiable, in README)

Video never leaves machine, never saved without explicit record;
camera visibly off when asleep (LED off, VideoCapture released,
killswitch respected, start-asleep); no network/telemetry/accounts
post-setup (single pinned model fetch). JSONL: quantized,
wrist-relative, user-data dir 0600, opt-in, purge command, never
committed (*.jsonl/*.mp4 gitignored). Model vendored + SHA-256
fail-closed (fix hand_detector.py urllib hole M1). uinput: 0660 +
uaccess, minimal allowlist, named device, documented uninstall.

## Accessibility (v1 acceptance)

Single-pose mode; timing presets ≥10× range; stratified eval
(skin tone × lux reported, never pooled); slow-swipe + small-hand
pass; left-hand parity 5%; listen-along mode; off-axis setup
overlay; cold-start <3 min no manual. Ladder: gesture →
single-pose → pedal/auto-scroll profile → TTS; total vision
failure still reads.

## Verification (hard gates)

handwave-pattern harness: pure recognizer push(landmarks)→Event;
corpus = labeled eating hard negatives (chew, reach, wipe, drink,
glasses, talking-hands, kid-cross, utensil-hold, steam-lens);
scripted dinner (5 reaches, 3 drinks, 2 wipes, glasses, 2-min
talking, crosser) must yield 0 fires; sweep dwell/consensus/
cooldown/stillness programmatically, ship the knee; two clean
unscripted family-meal soaks gate M1. Metrics: 0 fires/3
sessions, miss <5%, p95 <300 ms, ~1 core / 215 MB.

## Milestones

M1 engine (VIDEO + score-gated joint-angle classifier + velocity
FSM + reserved wake + all vetoes + evdev + replay harness) green
on Kavita/Shadow Slave. M2 vocabulary + single-pose + per-app
profiles + GTK4 UI/wizard/PiP/undo. M3 packaging (uv, udev
installer + F24 test, systemd unit, .deb, manifest) + docs. M4
(only all-green): temporal head on logged landmarks, blink/nod
spike.

## Risks

Dim-room recall cliff (lamp load-bearing until stratified eval
proves otherwise); palm-detector gap for darker skin in dim light
may exceed thresholds; GNOME active-window query needs Shell
extension or suppression fallback; uinput install UX is the top
drop-off risk — fresh-VM test before M3.
