#!/usr/bin/env python3
"""Hands-free reader remote: webcam gestures -> reader keys.

Headless by default. --preview shows the OpenCV window (debug).
"""
from __future__ import annotations
import argparse
import json
import time
from pathlib import Path

import cv2

from src.hand_detector import HandDetector
from src.features import extract, Smoother
from src.recognizer import Recognizer, RecognizerConfig, Scores
from src.state_machine import Gate, Context, Tunables
from src.presence import PresenceGate, FaceDetector
from src.focus import is_reader_focused
from src.evdev_output import EvdevOutput
from src.worker import run_supervised, CameraMonitor


def load_tunables() -> tuple[RecognizerConfig, Tunables, PresenceGate]:
    cfg = Path.home() / ".config" / "manga-swiper" / "settings.json"
    d = json.loads(cfg.read_text()) if cfg.exists() else {}
    g = d.get("gating", {})
    return (RecognizerConfig(dwell_s=g.get("dwell_s", 0.3)),
            Tunables(cooldown_s=g.get("cooldown_s", 1.2)),
            PresenceGate())


def child_main(camera: int, preview: bool):
    rec_cfg, tun, presence = load_tunables()
    out = EvdevOutput()
    gate = Gate(tun)
    rec = Recognizer(rec_cfg)
    smooth = Smoother()
    hand_det = HandDetector()
    face_det = None
    cap = cv2.VideoCapture(camera)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    mon = CameraMonitor()
    ts_ms = 0
    last_focus_check, focused = 0.0, True
    last_face_check = 0.0
    face_boxes: list = []
    print("Reader remote running. Sleep pose (palm-cover) to stop output.")
    try:
        while True:
            ok, frame = cap.read()
            if mon.note(ok) == "reopen":
                cap.release()
                cap = cv2.VideoCapture(camera)
                ts_ms = 0
                continue
            if not ok:
                time.sleep(0.5)
                continue
            frame = cv2.flip(frame, 1)
            now = time.monotonic()
            ts_ms += 66

            if now - last_face_check > 0.4:
                last_face_check = now
                try:
                    face_det = face_det or FaceDetector()
                    face_boxes = face_det.detect(frame, ts_ms)
                except Exception:
                    face_boxes = []
            if not presence.update(bool(face_boxes), now):
                time.sleep(0.2)
                continue

            hands = hand_det.detect_for_video(frame, ts_ms)
            if not hands:
                time.sleep(0.2)  # 5 FPS idle poll
                smooth.reset()
                continue
            h = hands[0]
            lm = smooth.update(h.landmarks)
            feat = extract(lm, h.handedness)
            if feat is None:
                continue
            scores = Scores(presence=h.presence_score,
                            handedness=h.handedness_score)
            ev = rec.push(feat, scores, now)
            if ev is None:
                continue
            if now - last_focus_check > 2.0:
                last_focus_check = now
                focused = is_reader_focused()
            import numpy as np
            hb = None
            if lm:
                xs = [p[0] for p in lm]
                ys = [p[1] for p in lm]
                hb = (min(xs), min(ys), max(xs), max(ys))
            ctx = Context(
                face_bbox=face_boxes[0] if face_boxes else None,
                hand_bbox=hb, hand_count=len(hands),
                blur=float(cv2.Laplacian(
                    cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY),
                    cv2.CV_64F).var()),
                focused=focused, ts=now)
            act = gate.update(ev, ctx)
            if act is not None:
                out.emit(act.keys)
                print(f"-> {'+'.join(act.keys)}"
                      f"{' (undo)' if act.undo else ''}")
            if preview:
                cv2.imshow("reader-remote", frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    finally:
        cap.release()
        cv2.destroyAllWindows()
        hand_det.close()
        out.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--preview", action="store_true")
    args = ap.parse_args()
    raise SystemExit(run_supervised(child_main, args.camera, args.preview))


if __name__ == "__main__":
    main()
