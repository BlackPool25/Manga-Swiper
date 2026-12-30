"""Tiny COCO object detector for the eating veto.

Runs in the context-poller thread at low frequency; any food/utensil
class overlapping the hand bbox yields an object_mass in [0, 1] that
the Gate vetoes above max_object_mass (spec: utensils never command).
Uses MediaPipe ObjectDetector + efficientdet_lite0 int8 (no new runtime
beyond mediapipe/opencv).
"""
from __future__ import annotations
from dataclasses import dataclass

from .hand_detector import ensure_model

MODEL_FILENAME = "efficientdet_lite0.tflite"
MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/"
             "object_detector/efficientdet_lite0/int8/1/"
             "efficientdet_lite0.tflite")
MODEL_SHA256 = "0720bf247bd76e6594ea28fa9c6f7c5242be774818997dbbeffc4da460c723bb"

WATCH_CLASSES = frozenset({
    "bottle", "wine glass", "cup", "fork", "knife", "spoon", "bowl",
    "banana", "apple", "sandwich", "orange", "broccoli", "carrot",
    "hot dog", "pizza", "donut", "cake", "scissors", "toothbrush",
})


@dataclass(frozen=True)
class Detection:
    label: str
    score: float
    bbox: tuple  # (x0, y0, x1, y1) normalized


def _overlaps(a, b) -> bool:
    return not (a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1])


def hand_object_mass(hand_bbox, detections, watch=WATCH_CLASSES,
                     pad: float = 0.02) -> float:
    """Max score of a watched object overlapping the (padded) hand box."""
    if not hand_bbox or not detections:
        return 0.0
    hb = (hand_bbox[0] - pad, hand_bbox[1] - pad,
          hand_bbox[2] + pad, hand_bbox[3] + pad)
    best = 0.0
    for d in detections:
        label = getattr(d, "label", "").lower()
        if label not in watch:
            continue
        if _overlaps(hb, tuple(d.bbox)):
            best = max(best, float(d.score))
    return min(1.0, best)


class ObjectDetector:
    def __init__(self, score_threshold: float = 0.4, max_results: int = 10,
                 model_path: str | None = None):
        import mediapipe as mp
        from mediapipe.tasks import python
        from mediapipe.tasks.python import vision
        self._mp = mp
        model = model_path or ensure_model(MODEL_FILENAME, MODEL_URL,
                                           MODEL_SHA256)
        opts = vision.ObjectDetectorOptions(
            base_options=python.BaseOptions(model_asset_path=model),
            running_mode=vision.RunningMode.IMAGE,
            score_threshold=score_threshold,
            max_results=max_results,
        )
        self.detector = vision.ObjectDetector.create_from_options(opts)

    def detect(self, frame_bgr, max_side: int = 320) -> list[Detection]:
        import cv2
        h, w = frame_bgr.shape[:2]
        scale = min(1.0, max_side / max(h, w))
        small = (cv2.resize(frame_bgr, (int(w * scale), int(h * scale)))
                 if scale < 1.0 else frame_bgr)
        sh, sw = small.shape[:2]
        rgb = small[:, :, ::-1].copy()
        img = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        res = self.detector.detect(img)
        out = []
        for det in res.detections or []:
            if not det.categories:
                continue
            cat = det.categories[0]
            b = det.bounding_box
            out.append(Detection(
                str(cat.category_name).lower(), float(cat.score),
                (b.origin_x / sw, b.origin_y / sh,
                 (b.origin_x + b.width) / sw,
                 (b.origin_y + b.height) / sh)))
        return out

    def close(self):
        try:
            self.detector.close()
        except Exception:
            pass
