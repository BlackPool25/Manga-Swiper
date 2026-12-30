"""MediaPipe GestureRecognizer in VIDEO mode (landmarks + canned
gesture classifier + scores), pinned model, fail-closed SHA-256.

Canned labels map 1:1 onto the engine vocabulary: Open_Palm,
Closed_Fist, Victory, Thumb_Up, ILoveYou, Pointing_Up, None.
"""
from __future__ import annotations
import hashlib
from dataclasses import dataclass, field
from pathlib import Path
import urllib.request

MODEL_SHA256 = "97952348cf6a6a4915c2ea1496b4b37ebabc50cbbf80571435643c455f2b0482"
MODEL_FILENAME = "gesture_recognizer.task"
MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/"
             "gesture_recognizer/gesture_recognizer/float16/1/"
             "gesture_recognizer.task")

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
    gesture_name: str = "None"
    gesture_score: float = 0.0
    world_landmarks: list = field(default_factory=list)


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
    tmp = dest.with_suffix(dest.suffix + ".part")
    urllib.request.urlretrieve(url, tmp)
    if expected and _sha256(tmp) != expected:
        tmp.unlink(missing_ok=True)
        raise ModelIntegrityError("downloaded model failed hash check")
    tmp.replace(dest)
    return str(dest)


def _swap_handedness(name: str) -> str:
    if name == "Left":
        return "Right"
    if name == "Right":
        return "Left"
    return name


class HandDetector:
    """Thin wrapper around MediaPipe GestureRecognizer (VIDEO mode)."""

    def __init__(self, min_detection_confidence=0.5,
                 min_tracking_confidence=0.5, max_num_hands=2):
        import mediapipe as mp
        from mediapipe.tasks import python
        from mediapipe.tasks.python import vision
        self._mp = mp
        model = ensure_model()
        opts = vision.GestureRecognizerOptions(
            base_options=python.BaseOptions(model_asset_path=model),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=max_num_hands,
            min_hand_detection_confidence=min_detection_confidence,
            min_hand_presence_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )
        self.detector = vision.GestureRecognizer.create_from_options(opts)
        self.min_presence = min_detection_confidence

    def detect_for_video(self, frame_bgr, ts_ms: int, mirrored: bool = True):
        """frame_bgr: BGR frame. Returns list[HandResult].

        MediaPipe assumes mirrored input for handedness; when the caller
        passes a horizontally flipped (selfie) frame we swap labels so
        Left/Right refer to the reader's real hands.
        """
        h, w = frame_bgr.shape[:2]
        rgb = frame_bgr[:, :, ::-1].copy()
        img = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        res = self.detector.recognize_for_video(img, int(ts_ms))
        out = []
        for i, hl in enumerate(res.hand_landmarks or []):
            hand = res.handedness[i][0] if res.handedness else None
            hname = hand.category_name if hand else "Unknown"
            if mirrored:
                hname = _swap_handedness(hname)
            gest = None
            if res.gestures and i < len(res.gestures) and res.gestures[i]:
                gest = res.gestures[i][0]
            world = (res.hand_world_landmarks[i]
                     if getattr(res, "hand_world_landmarks", None)
                     and i < len(res.hand_world_landmarks) else [])
            out.append(HandResult(
                landmarks=[(p.x, p.y, p.z) for p in hl],
                handedness=hname,
                handedness_score=float(hand.score) if hand else 0.0,
                presence_score=1.0,
                tracking_confidence=1.0,
                frame_w=w, frame_h=h,
                gesture_name=gest.category_name if gest else "None",
                gesture_score=float(gest.score) if gest else 0.0,
                world_landmarks=[(p.x, p.y, p.z) for p in world],
            ))
        return out

    def close(self):
        try:
            self.detector.close()
        except Exception:
            pass
