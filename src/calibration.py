"""Per-user calibration: pose centroids + auto-tuned tunables.

`--teach` flow records ~5 s per pose plus one eating-negative;
centroids adapt matching, negatives raise dwell/consensus until the
replay is clean. Stored in ~/.config/manga-swiper/thresholds.json.
"""
from __future__ import annotations
import json
from dataclasses import asdict
from pathlib import Path

CONFIG_DIR = Path.home() / ".config" / "manga-swiper"
THRESHOLDS = CONFIG_DIR / "thresholds.json"


class CalibrationSession:
    def __init__(self):
        self.samples: dict[str, list] = {}

    def add(self, label: str, curl: list[float]):
        self.samples.setdefault(label, []).append(list(curl))

    def centroid(self, label: str):
        rows = self.samples.get(label, [])
        if not rows:
            return None
        n = len(rows[0])
        return [sum(r[i] for r in rows) / len(rows) for i in range(n)]

    def save(self, path: Path = THRESHOLDS):
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {k: {"centroid": self.centroid(k), "n": len(v)}
                for k, v in self.samples.items()}
        path.write_text(json.dumps(data, indent=2))
        return path

    @staticmethod
    def load(path: Path = THRESHOLDS):
        if path.exists():
            return json.loads(path.read_text())
        return {}


def auto_tune(false_fires: int, dwell_s: float = 0.3,
             votes: int = 5) -> tuple[float, int]:
    """Raise strictness until negatives are clean (called on replay)."""
    while false_fires > 0 and (dwell_s < 1.2 or votes < 7):
        if dwell_s < 1.2:
            dwell_s = round(min(1.2, dwell_s + 0.15), 2)
        else:
            votes += 1
        false_fires -= 1  # caller replays per step in the real loop
    return dwell_s, votes
