# Reader Remote (was Manga-Swiper)

Hands-free page-turner for manga **and** EPUB novels while eating.
Webcam gestures → OS keys. Linux + Wayland native via `/dev/uinput`.

## Quick start

```
uv venv --python 3.12 .venv && uv pip install -r requirements.txt
.venv/bin/python scripts/fetch_models.py    # one-time, hash-verified
sudo ./scripts/install-uinput.sh            # udev rule + input group, re-login
.venv/bin/python main.py                    # engine; --preview for debug window
python3 ui/reader_remote.py                 # GTK4 control window (system python3 + PyGObject)
```

Kavita users: bind in **Settings → Key Binds** (hybrid mode default):
PageDown → **F13** (next), PageUp → **F14** (prev), Next Chapter → **F15**,
Bookmark Page → **F16**. Native mode (`ArrowDown`/`ArrowUp`/`Ctrl+Shift+Right`/`Ctrl+B`)
is selectable in the UI.

GNOME Wayland needs the **Focused Window D-Bus** extension
(ext #5592) or **Window Calls** (#4724) for focus detection; keys are
suppressed (fail-closed) if the focused window is unknown. KDE uses
`kdotool`; Sway/Hyprland are built in.

## Gestures

| Pose | Action | Notes |
|---|---|---|
| 🤟 ILoveYou hold 0.5 s | wake (and undo last page within 5 s) | always enabled |
| Open palm hold | next page | default on |
| Closed fist hold | previous page | default on |
| Victory hold | next chapter | opt-in in UI |
| Thumbs-up hold | bookmark (`Ctrl+B`) | opt-in in UI |

Holds need ~0.1 s agreement (time-based) + 0.3 s dwell + still hand, with the
awake window sliding 15 s after wake/last command. Palm-covering the lens for
1 s sleeps; focus loss sleeps; wake pose re-arms. Two visible hands freeze
output. Face overlap, blur and in-hand objects veto commands. Swipe is
currently disabled.

## How it works

- **Recognition:** MediaPipe `GestureRecognizer` (VIDEO mode) gives 21
  landmarks + canned gesture + score. Pose priority: per-user prototypes
  (`--teach`) → canned NN score ≥ 0.6 → improved angle heuristic fallback.
- **Threads (child process):** capture thread keeps only the newest frame;
  context poller thread handles D-Bus focus, blur/luma, BlazeFace face box,
  and EfficientDet-Lite0 hand-object veto; main thread paces inference
  (5 FPS idle, burst on hand). Supervisor parent restarts the child.
- **Filtering:** One Euro smoothing; time-based consensus; sliding stillness
  window; gating unifies wake/undo/cooldown/vetoes.
- **Optional personalisation:** `.venv/bin/python main.py --teach` records
  ~3 s per pose plus an eating-negative `none` class into
  `~/.config/manga-swiper/thresholds.json` (5-10 examples per class is enough;
  confident prototype predictions override the canned classifier).
- **Object veto:** MediaPipe `ObjectDetector` (EfficientDet-Lite0 int8) flags
  fork/spoon/cup/etc overlapping the hand; `object_mass > 0.35` vetoes.
- **State for UI:** `~/.local/share/manga-swiper/state.json` (0600) carries
  mode, landmarks (skeleton only), confidence and last event; no video.

## Verify

```
.venv/bin/python -m pytest tests/          # 48 offline tests
.venv/bin/python scripts/record_eval.py --label dinner_1 --seconds 300
.venv/bin/python scripts/eval_replay.py ~/.local/share/manga-swiper/eval/dinner_1.jsonl
```

Eval target: 0 false fires / 3 meal sessions, miss < 5%, p95 < 300 ms.
Recordings are opt-in landmark JSONL with explicit null frames; never
committed. See `docs/superpowers/specs/` for the original design and
`docs/research/2026-12-30-hands-free-reader-research.md` for the evidence
behind these choices.

## Autostart

Use the UI "Install autostart" button, or copy `packaging/reader-remote.service`
to `~/.config/systemd/user/` and `systemctl --user enable --now reader-remote`.
