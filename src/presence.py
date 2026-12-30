"""Palm-cover sleep gate + BlazeFace face detector for the veto.

Face absence no longer sleeps the engine (looking down at food caused
misses). Sleep comes from focus loss or covering the camera with the
palm; the wake pose re-arms.
"""
from __future__ import annotations

MODEL_FILENAME = "blaze_face_short_range.tflite"
MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/"
             "face_detector/blaze_face_short_range/float16/1/"
             "blaze_face_short_range.tflite")
MODEL_SHA256 = "b4578f35940bf5a1a655214a1cce5cab13eba73c1297cd78e1a04c2380b0152f"


class PalmCoverGate:
    """Cover the lens (dark frames) for cover_s -> covered; uncover for
    release_s -> uncovered. Hysteresis avoids lamp/shadow flicker."""

    def __init__(self, cover_s: float = 1.0, release_s: float = 0.3,
                 dark_luma: float = 12.0, light_luma: float = 20.0):
        self.cover_s = cover_s
        self.release_s = release_s
        self.dark_luma = dark_luma
        self.light_luma = light_luma
        self.reset()

    def reset(self):
        self._dark_since: float | None = None
        self._light_since: float | None = None
        self.covered = False

    def update(self, luma: float, ts: float) -> bool:
        if luma <= self.dark_luma:
            self._light_since = None
            if self._dark_since is None:
                self._dark_since = ts
            if not self.covered and ts - self._dark_since >= self.cover_s - 1e-9:
                self.covered = True
        elif luma >= self.light_luma:
            self._dark_since = None
            if self.covered:
                if self._light_since is None:
                    self._light_since = ts
                if ts - self._light_since >= self.release_s - 1e-9:
                    self.covered = False
                    self._light_since = None
            else:
                self._light_since = None
        else:
            self._dark_since = None
            self._light_since = None
        return self.covered


class FaceDetector:
    """BlazeFace .tflite if available, else OpenCV Haar fallback."""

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
        import cv2
        if self.detector is not None:
            small = cv2.resize(frame_bgr, (320, 240))
            sh, sw = small.shape[:2]
            rgb = small[:, :, ::-1].copy()
            img = self._mp.Image(
                image_format=self._mp.ImageFormat.SRGB, data=rgb)
            res = self.detector.detect_for_video(img, int(ts_ms))
            boxes = []
            for d in res.detections or []:
                b = d.bounding_box
                boxes.append((b.origin_x / sw, b.origin_y / sh,
                              (b.origin_x + b.width) / sw,
                              (b.origin_y + b.height) / sh))
            return boxes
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
