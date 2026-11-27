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

## EPUB integration

Universal key: PageDown/PageUp + Space. Per-app map: Foliate —
PgDn/space next, PgUp prev (vim j/k/h/l also); Readest — scrolled
mode + Shift+A teleprompter (session resumes across reopen!),
Shift+J toggles layout, paginated best for prose; Kavita web —
arrows/space, prefer scroll layout with gesture remote; KOReader —
LPgFwd/LPgBack codes, AutoTurn/autoturnplus precedent for timed
turn. Profiles per app (reader vs browser) with per-action
cooldowns; focus rule: keys go to focused window, remote Pensieve
tray shows target + "click reader first" hint on misfire.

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
