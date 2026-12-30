"""Scale/rotation-tolerant hand features from 21 MediaPipe landmarks.

Finger curl via tip-PIP-MCP joint angle (3D world landmarks when
available), thumb via the same chain, all lengths divided by palm size
(wrist to middle_MCP). The One Euro filter adapts smoothing to hand
speed: steady during holds, responsive during fast motion.
"""
from __future__ import annotations
import math
from dataclasses import dataclass

WRIST = 0
THUMB = (1, 2, 3, 4)
INDEX = (5, 6, 7, 8)
MIDDLE = (9, 10, 11, 12)
RING = (13, 14, 15, 16)
PINKY = (17, 18, 19, 20)
FINGERS = (THUMB, INDEX, MIDDLE, RING, PINKY)
TIPS = (4, 8, 12, 16, 20)


def _angle(a, b, c) -> float:
    """Interior angle at b (radians, 0 = folded, pi = straight)."""
    dim = min(len(a), len(b), len(c))
    v1 = [a[i] - b[i] for i in range(dim)]
    v2 = [c[i] - b[i] for i in range(dim)]
    n1 = math.sqrt(sum(x * x for x in v1)) or 1e-9
    n2 = math.sqrt(sum(x * x for x in v2)) or 1e-9
    dot = sum(x * y for x, y in zip(v1, v2))
    cosang = max(-1.0, min(1.0, dot / (n1 * n2)))
    return math.acos(cosang)


def _dist(a, b) -> float:
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(2)))


@dataclass
class PoseFeatures:
    curl: list  # 5 joint angles (rad); >2.4 ~ extended
    palm_size: float
    wrist: tuple  # normalized (x, y)
    centroid: tuple  # palm centroid (x, y)
    handedness: str = "Right"
    tip_dist: list | None = None  # 5 tip-to-wrist distances / palm_size
    spread: list | None = None    # 4 adjacent-tip distances / palm_size

    def feature_vector(self) -> list[float]:
        """Compact invariant vector for per-user prototype calibration."""
        td = self.tip_dist or [0.0] * 5
        sp = self.spread or [0.0] * 4
        return [float(x) for x in list(self.curl) + list(td) + list(sp)]


def extract(landmarks, handedness: str = "Right", world=None) -> PoseFeatures | None:
    if not landmarks or len(landmarks) < 21:
        return None
    lm = [(float(p[0]), float(p[1])) for p in landmarks]
    palm_size = math.hypot(lm[9][0] - lm[0][0], lm[9][1] - lm[0][1]) or 1e-9
    src = world if world and len(world) >= 21 else landmarks
    pts = [tuple(float(c) for c in p) for p in src]
    curl = [_angle(pts[mcp], pts[pip], pts[tip]) for mcp, pip, _dip, tip in FINGERS]
    cx = sum(p[0] for p in lm[1:]) / 20
    cy = sum(p[1] for p in lm[1:]) / 20
    tip_dist = [_dist(lm[tip], lm[0]) / palm_size for tip in TIPS]
    spread = [_dist(lm[TIPS[i]], lm[TIPS[i + 1]]) / palm_size for i in range(4)]
    return PoseFeatures(curl=curl, palm_size=palm_size, wrist=lm[0],
                        centroid=(cx, cy), handedness=handedness,
                        tip_dist=tip_dist, spread=spread)


def is_extended(curl_value: float, threshold: float = 2.4) -> bool:
    return curl_value > threshold


def _alpha(cutoff: float, dt: float) -> float:
    tau = 1.0 / (2.0 * math.pi * max(cutoff, 1e-3))
    return 1.0 / (1.0 + tau / max(dt, 1e-4))


class Smoother:
    """One Euro filter (Casiez et al., CHI 2012) over all landmark coords."""

    def __init__(self, min_cutoff: float = 1.0, beta: float = 0.05,
                 d_cutoff: float = 1.0):
        self.min_cutoff = min_cutoff
        self.beta = beta
        self.d_cutoff = d_cutoff
        self.reset()

    def reset(self):
        self._state = None
        self._raw = None
        self._t = None

    def update(self, landmarks, ts: float | None = None):
        if landmarks is None:
            return None
        pts = []
        for p in landmarks:
            vals = [float(c) for c in p[:3]]
            vals += [0.0] * (3 - len(vals))
            pts.append(vals)
        if self._state is None:
            self._state = [tuple(p) for p in pts]
            self._raw = [tuple(p) for p in pts]
            self._t = 0.0 if ts is None else float(ts)
            return list(self._state)
        t = (self._t + 1.0 / 30.0) if ts is None else float(ts)
        dt = max(t - self._t, 1e-3)
        out = []
        for raw, prev_raw, prev_s in zip(pts, self._raw, self._state):
            speed = sum(abs(raw[j] - prev_raw[j]) for j in range(3)) / dt
            alpha = _alpha(self.min_cutoff + self.beta * speed, dt)
            out.append(tuple(prev_s[j] + alpha * (raw[j] - prev_s[j])
                             for j in range(3)))
        self._state = out
        self._raw = [tuple(p) for p in pts]
        self._t = t
        return list(out)
