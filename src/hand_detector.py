"""HandLandmarker in VIDEO mode with score exposure + pinned model.

Fail-closed SHA-256: vendored models/ first, then user-data fallback
download (verified before use). close() actually releases.
"""
from __future__ import annotations
import hashlib
from pathlib import Path
from dataclasses import dataclass
import urllib.request

MODEL_SHA256 = "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1"
MODEL_FILENAME = "hand_landmarker.task"
MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/"
             "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task")

REPO_MODELS = Path(__file__).parent.parent / "models"
DATA_MODELS = Path.home() / ".local" / "share" / "manga-swiper" / "models"


class ModelIntegrityError(Exception):
    pass


@dataclass
class HandResult:
    landmarks: list  # 21 (x, y, z)
    handedness: str
    handedness_score: float
    presence_score: float
    tracking_confidence: float
    frame_w: int
    frame_h: int


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_model(filename: str = MODEL_FILENAME, url: str = MODEL_URL,
                 expected: str = MODEL_SHA256) -> str:
    for cand in (REPO_MODELS / filename, DATA_MODELS / filename):
        if cand.exists():
            if expected and _sha256(cand) != expected:
                raise ModelIntegrityError(f"hash mismatch: {cand}")
            return str(cand)
    DATA_MODELS.mkdir(parents=True, exist_ok=True)
    dest = DATA_MODELS / filename
    urllib.request.urlretrieve(url, dest)
    if expected and _sha256(dest) != expected:
        dest.unlink()
        raise ModelIntegrityError("downloaded model failed hash check")
    return str(dest)


class HandDetector:
    WRIST = 0
    THUMB_CMC, THUMB_MCP, THUMB_IP, THUMB_TIP = 1, 2, 3, 4
    INDEX_MCP, INDEX_PIP, INDEX_DIP, INDEX_TIP = 5, 6, 7, 8
    MIDDLE_MCP, MIDDLE_PIP, MIDDLE_DIP, MIDDLE_TIP = 9, 10, 11, 12
    RING_MCP, RING_PIP, RING_DIP, RING_TIP = 13, 14, 15, 16
    PINKY_MCP, PINKY_PIP, PINKY_DIP, PINKY_TIP = 17, 18, 19, 20

    def __init__(self, min_detection_confidence=0.5,
                 min_tracking_confidence=0.5, max_num_hands=2):
        import mediapipe as mp
        from mediapipe.tasks import python
        from mediapipe.tasks.python import vision
        self._mp = mp
        model = ensure_model()
        opts = vision.HandLandmarkerOptions(
            base_options=python.BaseOptions(model_asset_path=model),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=max_num_hands,
            min_hand_detection_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence,
            min_hand_presence_confidence=min_detection_confidence,
        )
        self.detector = vision.HandLandmarker.create_from_options(opts)
        self.min_presence = min_detection_confidence

    def detect_for_video(self, frame_bgr, ts_ms: int):
        """frame_bgr: already mirrored. Returns list[HandResult]."""
        import numpy as np
        h, w = frame_bgr.shape[:2]
        rgb = frame_bgr[:, :, ::-1].copy()
        img = self._mp.Image(image_format=self._mp.ImageFormat.SRGB,
                             data=rgb)
        res = self.detector.detect_for_video(img, ts_ms)
        out = []
        for i, hl in enumerate(res.hand_landmarks or []):
            hand = res.handedness[i][0] if res.handedness else None
            out.append(HandResult(
                landmarks=[(p.x, p.y, p.z) for p in hl],
                handedness=hand.category_name if hand else "Unknown",
                handedness_score=float(hand.score) if hand else 0.0,
                presence_score=float(res.hand_presence[i][0].score)
                if getattr(res, "hand_presence", None) else 1.0,
                tracking_confidence=1.0, frame_w=w, frame_h=h))
        return out

    def close(self):
        try:
            self.detector.close()
        except Exception:
            pass
