"""BlazeFace short-range presence gate: no-face-for-5 s sleeps
hand inference; 3 consecutive hits to wake. Listen-along bypass.
"""
from __future__ import annotations
from collections import deque

MODEL_FILENAME = "blaze_face_short_range.task"
MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/"
             "face_detector/blaze_face_short_range/float16/1/"
             "blaze_face_short_range.task")
MODEL_SHA256 = ""


class PresenceGate:
    def __init__(self, sleep_after_s: float = 5.0, hits_to_wake: int = 3,
                 listen_along: bool = False):
        self.sleep_after_s = sleep_after_s
        self.hits_to_wake = hits_to_wake
        self.listen_along = listen_along
        self._last_seen: float | None = None
        self._hits = 0
        self._asleep = False

    def update_many(self, flags, start=0.0, step=0.3):
        state = True
        for i, f in enumerate(flags):
            state = self.update(bool(f), start + i * step)
        return state

    @property
    def asleep(self) -> bool:
        return self._asleep and not self.listen_along

    def update(self, face_present: bool, ts: float) -> bool:
        """Returns True if hand inference may run."""
        if self.listen_along:
            return True
        if face_present:
            self._last_seen = ts
            self._hits += 1
            if self._asleep and self._hits >= self.hits_to_wake:
                self._asleep = False
        else:
            self._hits = 0
            if self._last_seen is not None \
                    and ts - self._last_seen >= self.sleep_after_s:
                self._asleep = True
        if self._last_seen is None:
            self._last_seen = ts  # grace period on startup
        return not self._asleep


class FaceDetector:
    """BlazeFace .task if vendored, else OpenCV Haar fallback (presence
    gating needs 'someone there', not landmarks)."""

    def __init__(self, min_confidence: float = 0.5):
        self._mp = None
        self.detector = None
        self._haar = None
        try:
            import mediapipe as mp
            from mediapipe.tasks import python
            from mediapipe.tasks.python import vision
            from .hand_detector import ensure_model
            model = ensure_model(MODEL_FILENAME, MODEL_URL, MODEL_SHA256)
            opts = vision.FaceDetectorOptions(
                base_options=python.BaseOptions(model_asset_path=model),
                running_mode=vision.RunningMode.VIDEO,
                min_detection_confidence=min_confidence,
            )
            self._mp = mp
            self.detector = vision.FaceDetector.create_from_options(opts)
        except Exception:
            import cv2
            self._haar = cv2.CascadeClassifier(
                cv2.data.haarcascades
                + "haarcascade_frontalface_default.xml")

    def detect(self, frame_bgr, ts_ms: int):
        import numpy as np
        if self.detector is not None:
            h, w = frame_bgr.shape[:2]
            small = frame_bgr
            try:
                import cv2
                small = cv2.resize(frame_bgr, (320, 240))
            except Exception:
                pass
            rgb = small[:, :, ::-1].copy()
            img = self._mp.Image(
                image_format=self._mp.ImageFormat.SRGB, data=rgb)
            res = self.detector.detect_for_video(img, ts_ms)
            boxes = []
            for d in res.detections or []:
                b = d.bounding_box
                boxes.append((b.origin_x / 320, b.origin_y / 240,
                              (b.origin_x + b.width) / 320,
                              (b.origin_y + b.height) / 240))
            return boxes
        # Haar fallback on grayscale
        import cv2
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        h, w = gray.shape
        found = self._haar.detectMultiScale(gray, 1.2, 4)
        return [(x / w, y / h, (x + fw) / w, (y + fh) / h)
                for x, y, fw, fh in found]

    def close(self):
        try:
            if self.detector is not None:
                self.detector.close()
        except Exception:
            pass
