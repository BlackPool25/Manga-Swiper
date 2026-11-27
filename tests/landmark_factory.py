"""Synthetic 21-point hand landmarks for tests. No camera needed.

MediaPipe indices: 0 wrist, 1-4 thumb, 5-8 index, 9-12 middle,
13-16 ring, 17-20 pinky. Y grows downward; extended fingers point
up (-y), curled fingers fold toward the palm.
"""
from __future__ import annotations
import math
import random


def _finger(mcp, extended: bool, spread: float = 0.0, length: float = 0.28):
    """Return (mcp, pip, dip, tip) for a finger rooted at mcp (x, y)."""
    mx, my = mcp
    if extended:
        pip = (mx + spread, my - length * 0.35)
        dip = (mx + spread * 1.5, my - length * 0.7)
        tip = (mx + spread * 2.0, my - length)
    else:  # curled into palm
        pip = (mx, my - length * 0.12)
        dip = (mx, my - length * 0.02)
        tip = (mx + 0.01, my + length * 0.05)
    return [mcp, pip, dip, tip]


def make_hand(extended: tuple[bool, bool, bool, bool, bool],
              handedness: str = "Right",
              wrist: tuple[float, float] = (0.5, 0.85),
              scale: float = 1.0,
              jitter: float = 0.0,
              dx: float = 0.0) -> dict:
    """extended = (thumb, index, middle, ring, pinky). Returns fixture dict."""
    wx, wy = wrist
    rng = random.Random(42)
    mcps = [(wx - 0.09 * scale + dx, wy - 0.10 * scale),
            (wx - 0.03 * scale + dx, wy - 0.13 * scale),
            (wx + 0.03 * scale + dx, wy - 0.13 * scale),
            (wx + 0.09 * scale + dx, wy - 0.10 * scale)]
    pts = [(wx + dx, wy, 0.0)]  # wrist
    # thumb: out to the side when extended, folded when not
    if extended[0]:
        side = -1.0 if handedness == "Right" else 1.0
        pts += [(wx + side * 0.06 * scale + dx, wy - 0.02, 0.0),
                (wx + side * 0.11 * scale + dx, wy - 0.06, 0.0),
                (wx + side * 0.15 * scale + dx, wy - 0.10, 0.0),
                (wx + side * 0.18 * scale + dx, wy - 0.14, 0.0)]
    else:
        pts += [(wx - 0.05 * scale + dx, wy - 0.02, 0.0),
                (wx - 0.015 * scale + dx, wy + 0.005, 0.0),
                (wx - 0.04 * scale + dx, wy + 0.03, 0.0),
                (wx - 0.015 * scale + dx, wy + 0.045, 0.0)]
    spreads = [0.0, 0.0, 0.0, 0.0]
    for i, ext in enumerate(extended[1:]):
        pts += _finger(mcps[i], ext, spreads[i], 0.28 * scale)
    pts = [(p[0], p[1], p[2] if len(p) > 2 else 0.0) for p in pts]
    if jitter:
        pts = [(x + rng.uniform(-jitter, jitter),
                y + rng.uniform(-jitter, jitter), z) for x, y, z in pts]
    return {"landmarks": pts, "handedness": handedness}


PALM = (True, True, True, True, True)
FIST = (False, False, False, False, False)
VICTORY = (False, True, True, False, False)
THUMBS_UP = (True, False, False, False, False)
ILOVE = (True, True, False, False, True)


def frame(pose=None, ts: float = 0.0, label: str = "", **kw) -> dict:
    if pose is None:
        return {"t": ts, "landmarks": None, "handedness": None, "label": label}
    h = make_hand(pose, **kw)
    h.update({"t": ts, "label": label})
    return h


def hold_sequence(pose, seconds: float, fps: int = 30, label: str = "", t0: float = 0.0, **kw):
    n = int(seconds * fps)
    return [frame(pose, ts=t0 + i / fps, label=label, **kw) for i in range(n)]


def reach_through(fps: int = 30, label: str = "reach", t0: float = 0.0):
    """Palm sweeping across the frame — must never fire (no stillness)."""
    return [frame(PALM, ts=t0 + i / fps, label=label, dx=-0.3 + 0.6 * i / (2 * fps),
                  jitter=0.01) for i in range(2 * fps)]
