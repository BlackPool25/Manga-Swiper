# Hands-Free Reader Remote — design (project)

Date: 2026-11-27. Status: draft, awaiting human approval.
Repo: BlackPool25/Manga-Swiper clone at ~/Manga-Swiper (2 commits, 0 stars upstream).

## Intent and why

Turn Manga-Swiper into the best hands-free page-turner on Linux for
reading **while eating**: manga AND epic-length EPUB novels
(Shadow Slave: 27 MB, 3,257 chapters). Dirty hands, no keyboard, dim
evening room. Success = finish a meal-time chapter with zero
misfires and zero touches. Better than SOTA means beating NyandSign
(browser-only), Wavr (prototype), and MaciejZiel/hand_gesture_control
(pynput, no EPUB tuning) on exactly one axis: reliable OS-level
reader control on Wayland.

## Goals / non-goals / anti-goals

Goals: page next/prev + chapter jump + autoscroll toggle in Foliate,
Readest, Kavita web, KOReader; false fires ≈ 0/hour while eating;
idle CPU tolerable over a meal; one-command install + autostart.
Non-goals: browser extension, phone apps, training custom neural
nets v1, eye/voice modalities v1. Anti-goals: a demo that fires when
you chew; a second ydotool-daemon babysitting chore; X11-only tricks.

## Constraints

Ubuntu 24.04, default Wayland. Python + one pip wheel (mediapipe,
opencv). Offline after setup (vendored .task). No root daemon.
Existing code reuses: config/macro JSON system, Tkinter config UI,
ydotool backend knowledge (to be replaced).

## Approaches considered

1. Use existing tools (NyandSign/Wavr + $30 BT pedal). Zero code,
   most reliable tonight. Rejected as the build: browser-only, no
   desktop EPUB, nothing owned.
2. **Rebuild as the desktop-grade remote (PICKED).** VIDEO-mode
   landmarks + velocity swipe FSM + static hold poses, wake gating,
   evdev key injection, per-app profiles. Fills the real gap:
   OS-level reader gestures on Wayland, tuned for books.
3. Blink/nod or pedal+gesture hybrid. Fun, least reliable. Parked.

## Architecture (picked approach)

Pipeline: v4l2 fixed-exposure capture (640×480, exposure_dynamic_
framerate off) → MediaPipe HandLandmarker, VIDEO running mode, 1
hand, CPU delegate (GPU path regresses on Linux Python) → 15–30 fps
tracking, 5–10 fps pre-hand poll → per-frame: static pose vote +
wrist/index-tip velocity track → gating stack → macro → uinput key.

Gating stack (numbers from NyandSign/MaciejZiel, tuned in testing):
wake pose (open palm) arms 5 s command window, auto-sleep; 5-frame
consensus + 300 ms dwell; per-gesture cooldown 1.2 s; face-presence
gate pauses output when user looks away; no_gesture default.

Key emission: `python-evdev` on `/dev/uinput` (one udev rule, no
daemon) replacing ydotool subprocess + pynput fallback. Deletes the
heaviest setup step and works X11 + Wayland (GNOME/KDE/wlroots).

Gesture vocabulary (eating-safe, holds over swipes): palm-hold =
next page; fist-hold = prev page; victory-hold = next chapter;
thumbs-up = toggle autoscroll (Shift+A in Readest); palm-wave =
sleep. Swipe velocity FSM kept for manga skim mode only.

## EPUB integration (evidence: app docs/source, Nov 2026)

Default: force SCROLL/flow layout once, emit Page_Down/Page_Up —
never Space. PgDn scrolls the overflow container even when
paginated handlers lose focus and is native in browsers; Space and
Right get intercepted (Kavita binds Space to menu toggle;
toolbars/find-bars swallow both). Manga/fixed-layout stays
paginated with Right/Left (RTL swapped); webtoon uses Down.

Per-app map (remappable except Foliate v3 hardcoded): Foliate —
n/PgDn next, p/PgUp prev, Ctrl+M layout, j/k scroll, no
autoscroll. Readest — arrows/PgDn next, Alt+arrows chapter,
Shift+J layout, Shift+A teleprompter auto-scroll that resumes on
reopen, Shift+V speed-read, T TTS, own remap UI + Page-Turner
page. Kavita web — Right/Down next, Ctrl+Shift+arrows chapter
(v0.8.9.40+), ≤5 binds/action, OPDS/Kobo/REST/profiles. KOReader
— arrows/PgDn views, Autoturn plugin (timed; autoturnplus fork
adaptive), event_map.lua remaps 200+ actions, kosync. Calibre
viewer — Space/PgDn next, Ctrl+PgDn sections, Ctrl+Space
auto-scroll + Alt+Up/Down speed, Piper read-aloud.

Pro move: emit F13–F24/media keys, mapped inside each app's bind
layer — never stolen by browsers/GTK. Spare gestures: F11
fullscreen lock, Esc menu-dismiss/refocus.

Focus pitfalls: click reading pane once after load; Esc before
page keys; fullscreen + idle-inhibit; verify Foliate
section-change focus (#1318) and KOReader image-viewer PgDn=zoom.

## Robustness (evidence: lane research, Nov 2026)

Presence gating: BlazeFace short-range FaceDetector at 2–5 FPS on
downscaled frames (~5–15 ms x86, <5% core); no-face-for-5 s with
3-hit wake hysteresis sleeps hand inference. No extra hardware.

Low light: fix exposure first — v4l2-ctl disable
exposure_auto_priority (dynamic-framerate drop destroys gesture
timing), lock exposure_absolute≈250/gain≈80; CLAHE on L-channel
only (~1–2 ms, modest gain, does not rescue <10 lux); diffuse
4000–5000 K lamp behind/above camera aimed at hands. IR only if
lights-out required.

Input: python-evdev UInput directly (sub-ms, no daemon) with
exactly the emitted keys declared (else libinput misclassifies);
udev rule KERNEL=="uinput" GROUP=input MODE=0660 TAG+=uaccess +
modules-load + input group (top install-failure point — test on
fresh Ubuntu VM first). uinput works under every Wayland
compositor incl. GNOME, unlike wtype/kwtype/X11 pynput.

Idle CPU: 5 FPS VIDEO-mode poll (detect_for_video, monotonic ts,
CAP_PROP_BUFFERSIZE=1 grab/retrieve), burst to full-res on
hand-present, sleep after 2 s handless. Avoid LIVE_STREAM
(auto-drops, timestamp stall bugs).

Packaging: uv for dev, pinned pip + Python ≤3.12 for users
(MediaPipe lags new CPython); AppImage/.deb over Flatpak (no
uinput portal, camera portal pain); systemd user unit autostart;
pystray tray optional with headless fallback (GNOME needs the
AppIndicator extension).

Evaluation: copy p4ralyn/handwave — pure recognizer
push(landmarks)→Event, record landmark JSONL (~50 KB/min,
privacy-safe, committable), filename=label, hard negatives are
field eating recordings; metrics false fires/hour primary, miss
rate, p95 latency; sweep thresholds programmatically; invariants
(distance-normalize, seconds-not-frames, rotation-tolerant).

## Verification

Replay harness from day one: record eating-session videos (hard
negatives: chewing, reaching, wiping), replay through pipeline,
metrics = false fires/hour (target 0 over 3 sessions) + miss rate
< 5% + p95 trigger latency < 300 ms. Every gating number must move
these metrics or be deleted. Performance: ~1 busy core @ 640×480,
215 MB RAM ceiling; low-light is the known dominant error — desk
lamp + presence-confidence gate required, no dark-room promises.

## Milestones

M1 engine swap (VIDEO mode + evdev, swipe FSM, wake+cooldown) with
replay harness. M2 vocabulary + per-app EPUB profiles + tray/PiP
preview. M3 packaging (uv, systemd user unit, udev rule installer)
+ docs. M4 (only on M1–M3 green): temporal-head training on logged
landmarks, blink/nod experiment.

## Risks / open questions

Dim-room recall drop (>39% in literature) — lamp required.
Wayland compositor quirks for uinput (test GNOME/KDE/Sway).
Model Maker deprecated — no custom static poses v1; holds mapped
from canned 7 + rules. Human call needed: default target reader
(Recommend: Readest scrolled + auto-scroll) and wake pose choice.
