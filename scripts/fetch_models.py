"""Fetch + hash-verify .task/.tflite models (one-time, then offline)."""
import hashlib
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.hand_detector import (MODEL_URL as GESTURE_URL,
                               MODEL_FILENAME as GESTURE_FILE,
                               MODEL_SHA256 as GESTURE_SHA)
from src.presence import (MODEL_URL as FACE_URL, MODEL_FILENAME as FACE_FILE,
                          MODEL_SHA256 as FACE_SHA)
from src.object_detector import (MODEL_URL as OBJ_URL, MODEL_FILENAME as OBJ_FILE,
                                 MODEL_SHA256 as OBJ_SHA)

REPO_MODELS = Path(__file__).parent.parent / "models"
MODELS = ((GESTURE_URL, GESTURE_FILE, GESTURE_SHA),
          (FACE_URL, FACE_FILE, FACE_SHA),
          (OBJ_URL, OBJ_FILE, OBJ_SHA))


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def main():
    REPO_MODELS.mkdir(exist_ok=True)
    for url, name, expected in MODELS:
        dest = REPO_MODELS / name
        if not dest.exists():
            print(f"downloading {name}...")
            tmp = dest.with_suffix(dest.suffix + ".part")
            urllib.request.urlretrieve(url, tmp)
            tmp.replace(dest)
        got = sha256(dest)
        if expected and got != expected:
            dest.unlink(missing_ok=True)
            raise SystemExit(f"{name}: SHA mismatch ({got}); removed")
        print(f"{name} {got} ok")


if __name__ == "__main__":
    main()
