#!/usr/bin/env python3
"""Replay eval JSONL files through the engine and report actions.

Examples:
  python scripts/eval_replay.py ~/.local/share/manga-swiper/eval/dinner_1.jsonl
  python scripts/eval_replay.py --armed tests/fixtures/scripted_gestures.jsonl
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.engine import build_engine          # noqa: E402
from src.replay import replay_file           # noqa: E402
from src.settings import DEFAULTS            # noqa: E402

NEGATIVE_WORDS = ("eat", "neg", "meal", "dinner", "breakfast", "lunch")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--armed", action="store_true",
                    help="arm the wake window at t=0 (scripted tests)")
    args = ap.parse_args()
    for path in args.files:
        events = replay_file(path, build_engine(DEFAULTS, load_prototypes=False),
                             armed=args.armed)
        duration = 0.0
        with open(path) as f:
            for line in f:
                if line.strip():
                    duration = max(duration, float(json.loads(line).get("t", 0.0)))
        hours = duration / 3600.0 if duration > 0 else 0.0
        rate = f"{len(events) / hours:.1f}/h" if hours else "n/a"
        negative = any(w in Path(path).name.lower() for w in NEGATIVE_WORDS)
        flag = " [NEGATIVE: expect 0]" if negative else ""
        print(f"{path}: {len(events)} actions in {duration:.1f}s ({rate}){flag}")
        for t, act in events:
            print(f"  t={t:7.3f} {'+'.join(act.keys):16s} "
                  f"{'undo ' if act.undo else ''}{act.label}")


if __name__ == "__main__":
    main()
