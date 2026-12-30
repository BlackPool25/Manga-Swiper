# Hands-free Reader Remote — research & improvement review

Date: 2026-12-30. Scope: BlackPool25/Manga-Swiper (local clone `~/Manga-Swiper`),
plus online research via searxng. No source code changed.

## 0. What is actually where

- **GitHub `main`** (pushed 2026-01-20, `4161459`) = the old *Manga-Swiper*
  prototype: two-finger point/swipe gestures, `macro_manager`, `visualizer`,
  PyQt-era UI.
- **Local `main`** (`313da94`, 2026-11-27) is **5 commits ahead and unpushed**:
  full redesign as *Reader Remote* (welcome/design doc, M1 engine plan,
  VIDEO HandLandmarker, own joint-angle classifier, gating, evdev, GTK4 shell).
- This review analyses the local M1 redesign (it is the design of record), and
  flags that GitHub still shows the old prototype.
- Verified locally: `python -m pytest tests/` = 20 passed, but ONLY synthetic
  landmarks — MediaPipe/OpenCV are not installed in the active Python 3.14
  (README expects a Python 3.12 venv), so the real pipeline has not been
  exercised here. `models/hand_landmarker.task` hash matches the pin; there is
  no hash pin for BlazeFace, and `models/*.task` is gitignored.

## 1. Correctness / false-positive bugs found (verified by probe or code read)

1. **Stale hold survives no-hand gaps → instant fire on re-entry.**
   `main.py` `continue`s on `not hands`, presence sleep, etc. and never calls
   `Recognizer.push(None, ...)`. Probe: brief palm glimpse + 5 s no-hand gap +
   one palm frame → `NEXT` fires immediately (dwell already elapsed, votes
   still in deque). Same after camera loss/asleep.
2. **Swipe gesture is dead in two independent ways.**
   - `Gate.COMMAND_EVENTS` excludes `"SWIPE"` → even a recognised swipe is
     silently dropped.
   - In `Recognizer.push`, every new hold start does `self._track.clear()`;
     while a hand moves in a valid pose, stillness resets the hold and the
     next frame restarts it, clearing the track again. Probe: moving open palm
     yields 0 swipe events; only a moving `NONE` pose ever emits `SWIPE`
     (then Gate drops it).
3. **GNOME Wayland focus guard fails closed on Ubuntu 24.04 (GNOME 46).**
   `focus.py` calls `org.gnome.Shell.Eval`; Eval has been restricted since
   GNOME 41 (needs unsafe mode). Result `""` → `is_reader_focused()==False` →
   **every key is suppressed**. KDE Plasma has no branch at all (falls through
   to the same broken GNOME path) → also suppressed. Sway/Hyprland OK.
4. **Kavita key defaults do not match what the engine emits.**
   Kavita's defaults (`key-bind.service.ts`): PageDown target = `ArrowDown`,
   PageUp = `ArrowUp`, PageRight = `ArrowRight`, PageLeft = `ArrowLeft`,
   BookmarkPage = `Ctrl+B`, NextChapter = `Ctrl+Shift+ArrowRight`,
   PreviousChapter = `Ctrl+Shift+ArrowLeft`, ToggleMenu = `Space`.
   `state_machine.NEXT_KEYS=["pagedown"]` / `PREV_KEYS=["pageup"]` are NOT
   bound by default; they only work if the user remapped Kavita (custom
   keybinds exist since v0.8.9) or browser-native PageDown happens to scroll
   the reader container. `AUTOSCROLL_KEYS=["ctrl","b"]` is actually Kavita's
   BookmarkPage (and Readest's bookmark) — fine, but misnamed.
5. **Hold stillness is far too strict.** `stillness_r=0.03` palm units. With a
   typical palm_size≈0.13 normalized, that is ≈0.004 normalized ≈ 2–3 px at
   640×480 from the *hold start point* (cumulative, not per-frame). Natural
   hand sway while holding a palm pose will reset the hold repeatedly → misses.
   Also EMA `alpha=0.5` lags holds and swipes.
6. **Latency budget is missed by construction.** Hold timer starts only after
   the 4th agreeing frame (`vote_needed=4`), then requires `dwell_s=0.3`:
   ≈ 0.40 s at 30 fps, ≈ 0.60 s at 10 fps, before detector/focus overhead.
   p95 target is 300 ms. Consensus is frame-count based, not seconds (violates
   the design constraint and changes with FPS/CPU load).
7. **Wake window is non-sliding 5 s.** `_awake_until` is set only by WAKE and
   is not extended by commands. Reading turns a page every 10–30 s → must form
   ILoveYou again for every page. Harder, and likely the top usability friction.
8. **Handedness is inverted.** `main.py` mirrors the frame
   (`cv2.flip(frame, 1)`) then uses `h.handedness` as returned. MediaPipe docs:
   "Passing a horizontally mirrored image will invert these [handedness]
   outputs." Currently only used as a gating score (≥0.7), and `features.py`
   ignores the label, so no effect yet — but any handedness-aware feature,
   left-hand parity work, or personalization will be wrong unless flipped back.
9. **Rule-based pose classifier is the weak link.**
   - Only 2D PIP angles; no 3D world landmarks, no palm-pose decoupling
     (Google's own heuristic uses 3D world keypoints + palm rotation/scale).
   - `PALM` requires thumb extended too: probe shows open palm with tucked
     thumb (very common) → `NONE`.
   - `VICTORY` checks only index+middle and ignores thumb (`if i and m and not r
     and not p`), so thumb-extended V also classifies as victory; chopsticks
     risk remains unless the object veto works — and it does not.
10. **Object-in-hand veto is dead.** `Context.object_mass` defaults to 0.0 in
    `main.py`; nothing computes it. Spec calls this the defence against
    utensils — currently unimplemented.
11. **Other integration holes:**
    - UI gesture toggles + reader profile are saved but never read by engine.
      `load_tunables()` reads only `dwell_s`/`cooldown_s`; `config/settings.json`
      (old schema) is dead; `detection.min_detection_confidence=0.7` unused
      (`HandDetector()` uses defaults 0.5).
    - `ui/reader_remote.py` does `from src...` while run as a script from
      `ui/` (`sys.path[0]=ui/`) → `_test_fire` import fails; autostart writer
      hardcodes `/home/shreyas/...`.
    - `EvdevOutput` default allowed-keys list omits `alt`, `up`, `down`
      although `ALLOWLIST` and `InputController.KEY_MAPPING` list them.
    - `packaging/reader-remote.service` has `WatchdogSec=60` but `main.py`
      never calls `sd_notify` → systemd kills + restarts the service every 60 s.
    - MediaPipe `ts_ms += 66` fixed increment regardless of real loop rate;
      reset to 0 on camera reopen with the same VIDEO-mode detector (VIDEO
      requires monotonic timestamps; recreate detector on reopen).
    - Presence gate: face-absent 5 s sleeps hand inference (looking down at
      food can rotate face out → misses); camera is never released/LED never
      off while "asleep" (spec privacy claim unmet); palm-cover sleep not
      implemented; `--preview` `cv2.waitKey` runs only after an event fires.
    - BlazeFace `MODEL_SHA256=""` (no fail-closed); `fetch_models.py` prints
      hash but never verifies; network download lacks timeout/atomic write.
    - No real-landmark eval exists yet; `record_eval.py` drops no-hand frames
      and multi-hand rows, which hides stale-state bugs (see #1) in replay;
      `auto_tune()` decrements a count without replaying.
    - Test env currently can't run the real pipeline (no venv, system 3.14).

## 2. Research findings + recommended changes

### A. Static pose recognition: replace the hand-rolled heuristic with MediaPipe's trained classifier

Evidence:
- Google's HGR paper (arXiv 2111.00038) compares the same two families:
  *heuristic* thresholds on finger angles: **0.86 % FPR but 44.4 % recall**;
  *NN classifier* on landmark features: **87.9 % average recall at 1 % FPR**
  across 6 gestures. The project implements the heuristic family (simplified
  further: 2D PIP angles only).
- `gesture_recognizer.task` (8,373,440 B; SHA-256
  `97952348cf6a6a4915c2ea1496b4b37ebabc50cbbf80571435643c455f2b0482`)
  bundles `hand_landmarker.task` (7.82 MB) + `hand_gesture_recognizer.task`
  (0.55 MB). Its canned labels map 1:1 onto the project vocabulary:
  `Open_Palm, Closed_Fist, Victory, Thumb_Up, ILoveYou, Pointing_Up, None`
  (+`Thumb_Down`). Same task API returns landmarks + per-hand gesture category
  + confidence scores. Benchmark latency is essentially identical to
  HandLandmarker (16.76 ms vs 17.12 ms CPU on Pixel 6), so the swap is nearly
  free.
- Use 3D `world_landmarks` for features, and compute finger state with the
  finger polyline max angle / palm-pose decoupling like the paper, instead of
  PIP-only 2D angles. Prefer model output as primary, heuristic only as a
  fallback/diagnostic.

Concrete: wrap `vision.GestureRecognizer` in `hand_detector.py` (hash-pin the
task, fail closed), output `gesture_name` + `gesture_score` in `HandResult`,
feed the score into a confidence-gated recognizer; keep the pure `Recognizer`
seam by pushing `(pose, score, landmarks, ts)` instead of raw curls.

### B. Temporal stability: adaptive filter + time-based consensus + bi-level threshold

- **One Euro filter** (Casiez et al., CHI 2012; MediaPipe ships
  `OneEuroSmootherPoint3f` internally) adapts cutoff to speed: damps jitter
  during a hold, follows fast swipes with low lag. Replace EMA `alpha=0.5`
  over 21 landmarks (≈20 lines). This directly addresses hold jitter and
  swipe lag.
- **Time-based consensus/dwell**, not frames: e.g. require pose agreement over
  a 100–150 ms window, then dwell 200–300 ms measured from the *first*
  agreeing sample (backdate), keeping total p95 < 300 ms and FPS-independent.
- **Bi-level thresholding / hysteresis** (HCI literature: 16 % recall gain at
  >94 % precision on 27 gestures; "recognition safety net" paper): accept
  high-confidence poses at normal dwell; for mid-confidence poses require a
  longer dwell or show a confirmation/Undo toast (already in the design's
  "5 s undo everywhere"). Use classifier score + margin, not just vote ratio.
- **Stillness**: use a sliding displacement window (e.g. centroid spread over
  last 200 ms) and/or per-frame velocity, with a realistic tolerance
  (~0.1–0.2 palm units total drift, tune on data), not 0.03 from hold start.
- **Reset on every no-hand / second-hand / presence-asleep / focus-loss
  transition** (`rec.reset()`), and record null frames in `record_eval.py`.

### C. Eating-context false positives: object/mouth veto + hard negatives

- "When2Trigger" (2024) found hand+object-in-hand detection (YOLOX-nano,
  0.91 M params, ~3 MB quantized) raised episode precision from 0.31 to 0.64
  (F1 0.49 → 0.87 for non-smokers). Another all-day RGB-T study reports
  **57 % of eating false positives were non-eating hand-to-mouth gestures**.
  So: (a) implement the object veto or delete the claim; (b) mouth/face
  proximity veto is worth making landmark-precise (face bbox currently only,
  and only if the face detector didn't fail); (c) collect your own hard
  negatives (fork/chopsticks/spoon in hand, glass, wiping mouth, glasses,
  scratching, phone, talking hands, child crossing) as replay fixtures.
- Don't rely on a closed fist as "previous page" by default. A hand holding a
  fork is fist-like far more often than an open palm while eating. Make
  **single-pose default**: Open_Palm hold = next; prev optional/opt-in until
  calibration shows it safe. This is the largest "easier AND fewer false
  positives" win: fewer active poses, most common collisions removed.
- Swipe for manga skim: either fix both bugs and require a distinct starting
  pose + command window, or keep it off by default (dynamic gestures are the
  highest-FP class; paper studies only static poses).

### D. Personalisation that fits the existing recorder

- The Proton-VM study (small 12-participant IJERT paper, treat as directional)
  reports prototypical networks on 77-dim landmark features (raw coords +
  inter-finger angles + fingertip–wrist distances + curl ratios):
  5-shot/class **94.9 %**, 10-shot **96.7 %**, personalisation 0.03 s,
  inference 36.5 ms, 1.8 % FPR — no retraining. Even without the meta-trained
  embedding, a nearest-prototype classifier over user samples is ~20 lines of
  numpy and can be built on the existing `record_eval.py` JSONL.
- Practical: `--teach` records 5–10 short samples per class *plus a `none`
  class* (eating negatives); compute prototypes; confidence-gate with fallback
  to the canned classifier. MediaPipe Model Maker custom training needs
  ~100 samples/class and cannot mix with canned gestures without storing all
  of them, so it is not the lazy first step.
- Wire `CalibrationSession`/`thresholds.json` or delete them; current
  `auto_tune` is a no-op stub.

### E. Wake / command window design

- Make the awake window sliding/extendable by successful commands (e.g. +5 s
  per command, sleep after 10–15 s idle or palm-cover), otherwise every page
  after 5 s needs a re-wake. Trade-off: longer armed time raises FP exposure,
  so pair with the stricter classifier + object/mouth veto + Undo.
- Keep ILoveYou as reserved wake (canned, rare in eating). Implement
  palm-cover sleep via luma drop + 1 s confirm; optionally release the camera
  while asleep to satisfy the privacy claim.
- Optional accessibility ladder: one-pose mode (already promised, not built),
  then a $30 USB foot pedal (near-zero FPR), then voice via your existing
  local ASR setup. Blink/nod remain M4.

### F. Integration: focus, keys, readers

- **GNOME focus**: use the *Focused Window D-Bus* extension
  (`gdbus call --session --dest org.gnome.Shell --object-path
  /org/gnome/shell/extensions/FocusedWindow --method
  org.gnome.shell.extensions.FocusedWindow.Get` → JSON with `wm_class`,
  `title`; supports GNOME 45–51; extension #5592) or *Window Calls* (#4724).
  Surface "install extension" in the UI when missing. Keep `Eval` as last
  resort only. Add optional title filter (e.g. "Kavita") to reduce wrong-tab
  risk. On KDE Wayland use `kdotool getactivewindow getwindowclassname`
  (or KWin scripting); keep sway/hyprland paths.
- **Wrong-tab risk**: class-only matching accepts any tab in Firefox/Chrome.
  PageDown scrolls unrelated pages; Ctrl+B bookmarks them; Ctrl+Shift+Right
  selects text. Options, in order of laziness:
  1. emit rare keys **F13–F24** and ask users to bind them in the reader
     (Kavita custom keybinds since v0.8.9 accept arbitrary key capture;
     Readest has custom keyboard shortcuts + a Page Turner/hardware-button
     section). Then stray events are no-ops everywhere else.
  2. browser extension-like tab check (NyandSign approach) reporting active
     tab URL/title; more work, best precision.
- **Per-reader key profiles** (reader selection currently ignored):
  - Kavita web defaults: next `ArrowDown`, prev `ArrowUp`, chapter
    `Ctrl+Shift+ArrowRight/Left`, bookmark `Ctrl+B`, menu `Space` (avoid Space).
  - Readest: next `→`/`L`/`Space`/`PgDn`, prev `←`/`H`/`PgUp`, chapter
    `Alt+→/←`, bookmark `Ctrl+B`; keys + hardware page-turner remappable.
  - Foliate v3 (gtk4 source): next `n`/`Page_Down`/`space`, prev
    `p`/`Page_Up`/`Shift+space`; no default section (chapter) shortcut.
  - Calibre viewer: next `PageDown`/`Space`, prev `PageUp`, section
    `Ctrl+PageDown/Up`; remappable.
  - KOReader: `PgUp/PgDn`/arrows etc. per its shortcuts dialog.
  Store profiles as data, not constants; allow custom map.
- **UI wiring**: apply gesture toggles/profile to the engine; publish live
  state (asleep/awake/command-window) to the GTK window (a state file or
  D-Bus is enough); fix `src` import path and `%h`-relative autostart unit;
  remove `WatchdogSec` or implement `sd_notify("WATCHDOG=1")` (simplest lazy fix:
  drop the watchdog until sd_notify exists, else the service restarts every
  60 s).
- **Ops**: derive `ts_ms` from monotonic clock; recreate VIDEO detector after
  timestamp reset/camera reopen; pass detection config through; pace idle
  loop (skip frames to ~5 FPS without hand, burst on hand); prefetch focus on
  a 0.5–1 s timer so it is never in the event path; pin BlazeFace SHA or
  reuse an already-vendored face detector; implement EBUSY/backoff message.

## 3. Suggested order (smallest evidence-producing steps)

1. Add regression tests for the probe bugs: stale hold across missing frames
   (expect no fire), swipe gate mapping, mirrored handedness if used.
2. Swap `HandLandmarker` → `GestureRecognizer` (pinned task) and feed its
   score/pose; keep old heuristic as fallback. Verify on your real camera and
   the canned pose set.
3. One Euro smoothing; time-based consensus; fix stillness; sliding wake
   window; reset on transitions; prefetch focus.
4. Record 2×5–10 min real sessions with `record_eval.py` patched to write null
   frames: one eating hard-negative session, one scripted-gesture session.
   Add replay tests; compute per-hour FP, recall, p95 latency.
5. Fix focus backend (GNOME extension / kdotool), per-reader key profiles,
   rare-key mapping; wire UI settings.
6. Only then: calibration prototypes with `none` negatives; consider object
   veto (tiny detector or user-specific negative prototypes); fix/restore
   swipe.
7. Retire or fix `double`/dead code: `auto_tune`, old `config/settings.json`,
   duplicate `src/hand_landmarker.task`, `calibration.py` if unused.

## 4. Sources

- MediaPipe Gesture Recognizer docs & model: https://developers.google.com/edge/mediapipe/solutions/vision/gesture_recognizer ; https://huggingface.co/litert-community/MediaPipe-GestureRecognizer
- Sung et al., On-device Real-time Hand Gesture Recognition: https://arxiv.org/abs/2111.00038
- MediaPipe Model Maker data guidance: https://developers.google.com/edge/mediapipe/solutions/model_maker
- Handedness/mirroring note: https://github.com/google-ai-edge/mediapipe/issues/6376
- Casiez et al., 1€ Filter: https://gery.casiez.net/1euro/
- Bi-Level Thresholding: https://dl.acm.org/doi/fullHtml/10.1145/3181672 ; safety-net paper: https://www.ruizlab.org/wp-content/uploads/2023/06/A-recognition-safety-net-bi-level-threshold-recognition-for-mobile-motion-gestures.pdf
- Proton-VM few-shot personalisation: https://www.ijert.org/few-shot-gesture-personalization-for-touchless-mouse-control-via-prototypical-networks-on-mediapipe-landmarks-ijertv15is031760
- When2Trigger: https://pmc.ncbi.nlm.nih.gov/articles/PMC11864366/
- All-day RGB-T eating false positives: https://pmc.ncbi.nlm.nih.gov/articles/PMC11864367/
- GNOME Eval restriction: https://unix.stackexchange.com/questions/399753/how-to-get-a-list-of-active-windows-when-using-wayland
- Focused Window D-Bus: https://github.com/flexagoon/focused-window-dbus ; https://extensions.gnome.org/extension/5592/focused-window-d-bus/
- Window Calls: https://github.com/ickyicky/window-calls ; kdotool: https://github.com/jinliu/kdotool
- Kavita keybinds: https://github.com/Kareadita/Kavita/blob/develop/UI/Web/src/app/_services/key-bind.service.ts ; custom keybinds release: https://github.com/Kareadita/Kavita/releases/tag/v0.8.9
- Readest shortcuts/hardware buttons: https://readest.com/docs/reading ; https://readest.com/docs/advanced ; https://github.com/readest/readest/pull/4177
- Foliate shortcuts (gtk4 source): https://github.com/johnfactotum/foliate/blob/gtk4/src/book-viewer.js
- Calibre viewer manual: https://manual.calibre-ebook.com/viewer.html
- KOReader user guide: https://koreader.rocks/user_guide/
- NyandSign browser extension: https://github.com/8796n/nyandsign
