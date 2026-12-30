"""Generate deterministic JSONL fixtures for the replay harness."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests.landmark_factory import (hold_sequence, reach_through, frame,
                                    PALM, FIST)

FIX = Path(__file__).parent.parent / "tests" / "fixtures"


def main():
    FIX.mkdir(parents=True, exist_ok=True)
    t = 0.0
    scripted = []
    scripted += hold_sequence(PALM, 1.0, label="palm_hold", t0=t)
    t += 1.0
    scripted += [frame(None, ts=t + i / 30, label="gap") for i in range(15)]
    t += 0.5
    scripted += hold_sequence(FIST, 1.0, label="fist_hold", t0=t)
    with open(FIX / "scripted_gestures.jsonl", "w") as f:
        for fr in scripted:
            f.write(json.dumps(fr) + "\n")
    t = 0.0
    neg = []
    neg += [frame(None, ts=t + i / 30, label="no_hand") for i in range(30)]
    t += 1.0
    neg += reach_through(label="reach", t0=t)
    t += 2.0
    neg += hold_sequence(FIST, 1.2, label="grip", t0=t, jitter=0.02)
    t += 1.2
    neg += hold_sequence(PALM, 0.2, label="flicker", t0=t)
    with open(FIX / "eating_negatives.jsonl", "w") as f:
        for fr in neg:
            f.write(json.dumps(fr) + "\n")
    print(f"wrote {len(scripted)} scripted + {len(neg)} negative frames")


if __name__ == "__main__":
    main()
