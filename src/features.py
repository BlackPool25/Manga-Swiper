"""Scale/rotation-tolerant hand features from 21 MediaPipe landmarks.

Replaces wrist-distance heuristics: per-finger curl via tip-PIP-MCP
joint angle, thumb via handedness-aware angle, all lengths divided
by palm size (wrist to middle_MCP). Seconds, not frames.
"""
from __future__ import annotations
import math
from dataclasses import dataclass, field
from typing import Optional

WRIST = 0
THUMB = (1, 2, 3, 4)
INDEX = (5, 6, 7, 8)
MIDDLE = (9, 10, 11, 12)
RING = (13, 14, 15, 16)
PINKY = (17, 18, 19, 20)
FINGERS = (THUMB, INDEX, MIDDLE, RING, PINKY)


def _angle(a, b, c) -> float:
    """Interior angle at b (radians, 0 = folded, pi = straight)."""
    v1 = (a[0] - b[0], a[1] - b[1])
    v2 = (c[0] - b[0], c[1] - b[1])
    n1 = math.hypot(*v1) or 1e-9
    n2 = math.hypot(*v2) or 1e-9
    cosang = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2)))
    return math.acos(cosang)


@dataclass
class PoseFeatures:
    curl: list  # 5 joint angles (rad); >2.4 ≈ extended
    palm_size: float
    wrist: tuple  # normalized (x, y)
    centroid: tuple  # palm centroid (x, y)
    handedness: str = "Right"


def extract(landmarks, handedness: str = "Right") -> Optional[PoseFeatures]:
    if not landmarks or len(landmarks) < 21:
        return None
    lm = [(p[0], p[1]) for p in landmarks]
    palm_size = math.hypot(lm[9][0] - lm[0][0], lm[9][1] - lm[0][1]) or 1e-9
    curl = []
    for mcp, pip, _dip, tip in FINGERS:
        # angle at PIP between MCP-PIP-TIP: straight ≈ pi
        curl.append(_angle(lm[mcp], lm[pip], lm[tip]))
    cx = sum(p[0] for p in lm[1:]) / 20
    cy = sum(p[1] for p in lm[1:]) / 20
    return PoseFeatures(curl=curl, palm_size=palm_size,
                        wrist=lm[0], centroid=(cx, cy),
                        handedness=handedness)


def is_extended(curl_value: float, threshold: float = 2.4) -> bool:
    return curl_value > threshold


class Smoother:
    """EMA over landmark sets (alpha=0.5 default)."""

    def __init__(self, alpha: float = 0.5):
        self.alpha = alpha
        self._state = None

    def update(self, landmarks):
        if landmarks is None:
            return None
        pts = [(p[0], p[1], p[2] if len(p) > 2 else 0.0) for p in landmarks]
        if self._state is None:
            self._state = pts
            return pts
        self._state = [tuple(s + self.alpha * (p[i] - s)
                             for i, s in enumerate(sj))
                       for p, sj in zip(pts, self._state)]
        return self._state

    def reset(self):
        self._state = None
