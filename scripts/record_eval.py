"""Record eval sessions: landmark JSONL (~50 KB/min, no video).

Every sampled frame writes a line: one hand -> landmarks + gesture;
no hand or 2+ hands -> null line with hand_count. Null frames preserve
timing gaps so replay catches stale-state bugs and vetoes.
"""
from __future__ import annotations
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
EVAL_DIR = Path.home() / ".local" / "share" / "manga-swiper" / "eval"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--seconds", type=float, default=120)
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--fps", type=float, default=20.0)
    args = ap.parse_args()

    from src.hand_detector import HandDetector
    from src.worker import FrameGrabber

    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    out = EVAL_DIR / f"{args.label}.jsonl"
    grabber = FrameGrabber(args.camera)
    grabber.start()
    det = HandDetector(max_num_hands=2)
    interval = 1.0 / max(1.0, args.fps)
    t0 = time.monotonic()
    last_seq = -1
    frames = 0
    try:
        with open(out, "w") as f:
            next_t = 0.0
            while time.monotonic() - t0 < args.seconds:
                frame, seq, _ = grabber.wait_new(last_seq, timeout=0.2)
                if frame is None:
                    continue
                last_seq = seq
                now = time.monotonic()
                if now - t0 < next_t:
                    continue
                next_t = now - t0 + interval
                ts_ms = int((now - t0) * 1000)
                hands = det.detect_for_video(frame, ts_ms, mirrored=True)
                t = round(now - t0, 3)
                if len(hands) == 1:
                    h = hands[0]
                    rec = {
                        "t": t,
                        "landmarks": [[round(c, 5) for c in p] for p in h.landmarks],
                        "world_landmarks": [[round(c, 5) for c in p]
                                            for p in h.world_landmarks] or None,
                        "handedness": h.handedness,
                        "handedness_score": round(h.handedness_score, 3),
                        "presence_score": round(h.presence_score, 3),
                        "gesture": h.gesture_name,
                        "gesture_score": round(h.gesture_score, 3),
                        "hand_count": 1,
                        "label": args.label,
                    }
                else:
                    rec = {"t": t, "landmarks": None, "handedness": None,
                           "hand_count": len(hands), "label": args.label}
                f.write(json.dumps(rec) + "\n")
                frames += 1
    finally:
        grabber.stop()
        det.close()
    print(f"saved {out} ({frames} frames)")


if __name__ == "__main__":
    main()
