# Reader Remote (was Manga-Swiper)

Hands-free page-turner for manga **and** EPUB novels while eating.
Webcam gestures → OS keys. Linux + Wayland native via `/dev/uinput`.

## Quick start

```
uv venv --python 3.12 .venv && uv pip install -r requirements.txt
python scripts/fetch_models.py        # one-time, hash-pinned
sudo ./scripts/install-uinput.sh      # udev rule + input group, then re-login
python main.py                          # headless; --preview for debug window
python ui/reader_remote.py             # GTK4 control window + first-run
```

v1 target: **Kavita web, scroll layout** — force scroll mode once,
then palm-hold = PageDown, fist-hold = PageUp, thumbs-up ×2 =
bookmark, ILoveYou = wake/undo, palm-cover = sleep.

## How it works

`main.py` loop (5 FPS idle poll → burst on hand) → HandLandmarker
VIDEO → joint-angle features → pure `Recognizer` (holds + swipe
FSM, score-gated) → `Gate` (reserved wake, vetoes, cooldown, undo)
→ evdev `UInput` (`MangaSwiper` device, allowlisted keys only).
Focus guard suppresses keys unless the reader is focused.

## Verify

```
python -m pytest tests/            # 20 tests, incl. replay harness
python scripts/record_eval.py --label dinner_1 --seconds 300
```

Eval: 0 false fires / 3 meal sessions, miss < 5%, p95 < 300 ms.
Landmark JSONL lives in `~/.local/share/manga-swiper/eval/`
(opt-in, never committed). Privacy guarantees in the design doc:
`docs/superpowers/specs/2026-11-27-hands-free-reader-remote-design.md`.

## Autostart

Copy `packaging/reader-remote.service` to
`~/.config/systemd/user/` (or enable from the UI), then
`systemctl --user enable --now reader-remote`.
