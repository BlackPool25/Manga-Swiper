"""Pure recognizer core: features + scores + timestamp -> Event.

No camera, no clock, no subprocess. All timing in seconds, all
distances palm-normalized. Replayable from landmark JSONL.
"""
from __future__ import annotations
from collections import deque
from dataclasses import dataclass, field
import math

from .features import PoseFeatures, is_extended

# Pose ids from curl pattern (thumb, index, middle, ring, pinky)
PALM = "palm"
FIST = "fist"
VICTORY = "victory"
THUMBS_UP = "thumbs_up"
ILOVE = "ilove"
POINT = "point"
NONE = "none"

HOLD_EVENTS = {PALM: "NEXT", FIST: "PREV", VICTORY: "CHAPTER",
               THUMBS_UP: "AUTOSCROLL", ILOVE: "WAKE"}


@dataclass
class Scores:
    presence: float = 1.0
    handedness: float = 1.0


@dataclass
class Event:
    type: str  # NEXT|PREV|CHAPTER|AUTOSCROLL|SLEEP|WAKE|UNDO|SWIPE|NONE
    confidence: float = 0.0
    direction: str = "none"  # for SWIPE: left|right|up|down


@dataclass
class RecognizerConfig:
    min_presence: float = 0.5
    min_handedness: float = 0.7
    vote_window: int = 5
    vote_needed: int = 4
    dwell_s: float = 0.3
    stillness_r: float = 0.03  # palm-size units
    swipe_vel: float = 0.8  # palm sizes per second
    swipe_window: tuple = (0.3, 0.6)


def classify_pose(feat: PoseFeatures) -> str:
    ext = [is_extended(c) for c in feat.curl]
    t, i, m, r, p = ext
    if all(ext):
        return PALM
    if not any(ext):
        return FIST
    if i and m and not r and not p:
        return VICTORY
    if t and not (i or m or r or p):
        return THUMBS_UP
    if t and i and p and not (m or r):
        return ILOVE
    if i and not (m or r or p):
        return POINT
    return NONE


class Recognizer:
    def __init__(self, config: RecognizerConfig | None = None):
        self.cfg = config or RecognizerConfig()
        self._votes: deque = deque(maxlen=self.cfg.vote_window)
        self._hold_pose: str | None = None
        self._hold_start: float = 0.0
        self._hold_wrist: tuple | None = None
        self._fired_hold: str | None = None
        self._track: deque = deque(maxlen=32)  # (ts, x, y) centroid
        self._fired_swipe_at: float = -1e9

    def _reset_hold(self):
        self._hold_pose = None
        self._fired_hold = None

    def push(self, feat: PoseFeatures | None,
             scores: Scores, ts: float) -> Event | None:
        cfg = self.cfg
        if feat is None or scores.presence < cfg.min_presence \
                or scores.handedness < cfg.min_handedness:
            self._votes.clear()
            self._reset_hold()
            self._track.clear()
            return None
        pose = classify_pose(feat)
        self._votes.append(pose)
        agreed = (len(self._votes) >= cfg.vote_needed
                  and list(self._votes)[-cfg.vote_needed:].count(pose)
                  >= cfg.vote_needed and pose != NONE)

        # stillness-tracked hold state
        if self._hold_pose is None:
            if agreed:
                self._hold_pose = pose
                self._hold_start = ts
                self._hold_wrist = feat.wrist
                self._track.clear()
        else:
            moved = math.hypot(feat.wrist[0] - self._hold_wrist[0],
                               feat.wrist[1] - self._hold_wrist[1]) \
                / max(feat.palm_size, 1e-9)
            if pose != self._hold_pose or moved > cfg.stillness_r:
                self._reset_hold()
            elif (ts - self._hold_start >= cfg.dwell_s
                    and self._fired_hold != self._hold_pose
                    and self._hold_pose in HOLD_EVENTS):
                self._fired_hold = self._hold_pose
                conf = self._votes.count(self._hold_pose) / len(self._votes)
                return Event(HOLD_EVENTS[self._hold_pose], confidence=conf)

        # swipe: velocity of centroid over window, requires motion
        self._track.append((ts, feat.centroid[0], feat.centroid[1]))
        if len(self._track) >= 4:
            t0, x0, y0 = self._track[0]
            t1, x1, y1 = self._track[-1]
            dt = t1 - t0
            lo, hi = cfg.swipe_window
            if lo <= dt <= hi and ts - self._fired_swipe_at > 1.0:
                dist = math.hypot(x1 - x0, y1 - y0) \
                    / max(feat.palm_size, 1e-9)
                if dist / dt >= cfg.swipe_vel and dist > 0.5:
                    self._fired_swipe_at = ts
                    direction = ("right" if abs(x1 - x0) >= abs(y1 - y0)
                                 and x1 > x0 else
                                 "left" if abs(x1 - x0) >= abs(y1 - y0) else
                                 "down" if y1 > y0 else "up")
                    return Event("SWIPE", confidence=min(1.0, dist),
                                 direction=direction)
        return None
