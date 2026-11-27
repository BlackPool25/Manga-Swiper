"""Fetch + hash-pin .task models (one-time, then offline)."""
import hashlib
from pathlib import Path
from src.hand_detector import MODEL_URL, MODEL_FILENAME
from src.presence import MODEL_URL as FACE_URL, MODEL_FILENAME as FACE_FILE

REPO_MODELS = Path(__file__).parent.parent / "models"


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def main():
    import urllib.request
    REPO_MODELS.mkdir(exist_ok=True)
    for url, name in ((MODEL_URL, MODEL_FILENAME), (FACE_URL, FACE_FILE)):
        dest = REPO_MODELS / name
        if not dest.exists():
            print(f"downloading {name}...")
            urllib.request.urlretrieve(url, dest)
        print(name, sha256(dest))


if __name__ == "__main__":
    main()
