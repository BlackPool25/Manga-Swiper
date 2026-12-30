"""Per-user prototype calibration (few-shot, no training deps).

`--teach` records ~3 s per pose plus one eating-negative ("none")
class. Each pose is the mean of its feature vectors; prediction is a
softmax over negative squared distances with a confidence margin.
Anything not confident falls through to the canned MediaPipe
classifier / heuristic.
"""
from __future__ import annotations
import math
from pathlib import Path

from .settings import THRESHOLDS_PATH, load_thresholds, save_thresholds

POSES = ("palm", "fist", "victory", "thumbs_up", "ilove", "none")
MIN_SAMPLES = 3


class CalibrationSession:
    def __init__(self):
        self.samples: dict[str, list[list[float]]] = {}

    def add(self, label: str, vector: list[float]):
        self.samples.setdefault(label, []).append([float(x) for x in vector])

    def mean(self, label: str) -> list[float] | None:
        rows = self.samples.get(label, [])
        if not rows:
            return None
        n = len(rows[0])
        return [sum(r[i] for r in rows) / len(rows) for i in range(n)]

    def build(self, min_samples: int = MIN_SAMPLES) -> "PrototypeModel":
        prototypes = {}
        counts = {}
        for label, rows in self.samples.items():
            if len(rows) < min_samples:
                continue
            n = len(rows[0])
            prototypes[label] = [sum(r[i] for r in rows) / len(rows)
                                 for i in range(n)]
            counts[label] = len(rows)
        return PrototypeModel(prototypes, counts)

    def save(self, path: Path = THRESHOLDS_PATH) -> Path:
        self.build().save(path)
        return Path(path)


class PrototypeModel:
    def __init__(self, prototypes: dict[str, list[float]] | None = None,
                 counts: dict[str, int] | None = None,
                 min_score: float = 0.6, margin: float = 0.08,
                 temp: float = 0.15, max_dist: float = 4.0):
        self.prototypes = prototypes or {}
        self.counts = counts or {}
        self.min_score = min_score
        self.margin = margin
        self.temp = temp
        self.max_dist = max_dist  # squared distance; out-of-distribution -> None

    def predict(self, vector: list[float]) -> tuple[str | None, float]:
        """Return (label|None, confidence). None = not confident enough."""
        if not self.prototypes or not vector:
            return None, 0.0
        dists = {}
        for label, proto in self.prototypes.items():
            if len(proto) != len(vector):
                continue
            dists[label] = sum((a - b) ** 2 for a, b in zip(vector, proto))
        if not dists:
            return None, 0.0
        best = min(dists.values())
        if best > self.max_dist:
            return None, 0.0
        weights = {k: math.exp(-(d - best) / self.temp) for k, d in dists.items()}
        total = sum(weights.values()) or 1e-9
        ranked = sorted(((w / total, k) for k, w in weights.items()), reverse=True)
        conf, label = ranked[0]
        second = ranked[1][0] if len(ranked) > 1 else 0.0
        if conf < self.min_score or (conf - second) < self.margin:
            return None, conf
        return label, conf

    def to_dict(self) -> dict:
        return {"version": 1,
                "prototypes": {k: {"mean": v, "n": self.counts.get(k, 0)}
                               for k, v in self.prototypes.items()}}

    def save(self, path: Path = THRESHOLDS_PATH):
        save_thresholds(self.to_dict(), path)

    @staticmethod
    def load(path: Path = THRESHOLDS_PATH) -> "PrototypeModel | None":
        data = load_thresholds(path)
        if not data or "prototypes" not in data:
            return None
        protos, counts = {}, {}
        for label, row in data["prototypes"].items():
            if isinstance(row, dict) and isinstance(row.get("mean"), list):
                protos[label] = [float(x) for x in row["mean"]]
                counts[label] = int(row.get("n", 0))
            elif isinstance(row, list):
                protos[label] = [float(x) for x in row]
                counts[label] = 0
        if not protos:
            return None
        return PrototypeModel(protos, counts)
