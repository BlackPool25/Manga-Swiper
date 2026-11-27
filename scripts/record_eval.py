"""Record eval sessions: landmark JSONL (~50 KB/min, no video)."""
from __future__ import annotations
import argparse
import json
import time
from pathlib import Path

EVAL_DIR = Path.home() / ".local" / "share" / "manga-swiper" / "eval"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--seconds", type=float, default=120)
    ap.add_argument("--camera", type=int, default=0)
    args = ap.parse_args()

    import cv2
    from src.hand_detector import HandDetector
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    out = EVAL_DIR / f"{args.label}.jsonl"
    det = HandDetector()
    cap = cv2.VideoCapture(args.camera)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    t0 = time.monotonic()
    ts_ms = 0
    with open(out, "w") as f:
        while time.monotonic() - t0 < args.seconds:
            ok, frame = cap.read()
            if not ok:
                continue
            frame = cv2.flip(frame, 1)
            for r in det.detect_for_video(frame, ts_ms):
                f.write(json.dumps({
                    "t": round(time.monotonic() - t0, 3),
                    "landmarks": r.landmarks,
                    "handedness": r.handedness,
                    "label": args.label,
                }) + "\n")
            ts_ms += 66
    cap.release()
    det.close()
    print(f"saved {out}")


if __name__ == "__main__":
    main()
