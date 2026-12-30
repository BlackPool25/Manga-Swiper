"""Pure recognizer core: features + pose scores + timestamp -> Event.

No camera, no clock, no subprocess. All timing in seconds, all
distances palm-normalized. Replayable from landmark JSONL.

Pose resolution order:
1. per-user prototype model (if confident),
2. MediaPipe canned NN gesture + score (if >= nn_min_score),
3. improved angle heuristic (fallback).
"""
from __future__ import annotations
import math
from collections import deque
from dataclasses import dataclass

from .features import PoseFeatures, is_extended

PALM = "palm"
FIST = "fist"
VICTORY = "victory"
THUMBS_UP = "thumbs_up"
ILOVE = "ilove"
POINT = "point"
NONE = "none"

HOLD_EVENTS = {PALM: "NEXT", FIST: "PREV", VICTORY: "CHAPTER",
               THUMBS_UP: "BOOKMARK", ILOVE: "WAKE"}
CANNED_TO_POSE = {
    "Open_Palm": PALM, "Closed_Fist": FIST, "Victory": VICTORY,
    "Thumb_Up": THUMBS_UP, "ILoveYou": ILOVE, "Pointing_Up": POINT,
    "None": NONE, "Unknown": NONE, "": NONE,
}


@dataclass
class Scores:
    presence: float = 1.0
    handedness: float = 1.0


@dataclass
class Event:
    type: str  # NEXT|PREV|CHAPTER|BOOKMARK|SLEEP|WAKE|UNDO|SWIPE|NONE
    confidence: float = 0.0
    direction: str = "none"


@dataclass
class RecognizerConfig:
    min_presence: float = 0.5
    min_handedness: float = 0.7
    nn_min_score: float = 0.6
    prototype_min_score: float = 0.6
    consensus_s: float = 0.10  # pose must agree over this span (not frames)
    dwell_s: float = 0.3
    stillness_r: float = 0.18  # palm units over stillness_window_s
    stillness_window_s: float = 0.20
    swipe_vel: float = 0.8
    swipe_window: tuple = (0.3, 0.6)
    # shortcut: swipe is disabled until a real device eval picks a
    # dedicated start pose; Gate also drops SWIPE events.
    swipe_enabled: bool = False
    enabled_events: set[str] | None = None  # None -> NEXT/PREV (+WAKE always)


def heuristic_pose(feat: PoseFeatures) -> str:
    t, i, m, r, p = (is_extended(c) for c in feat.curl)
    four = (i, m, r, p)
    if all(four):
        return PALM
    if not any((t, i, m, r, p)):
        return FIST
    if i and m and not r and not p and not t:
        return VICTORY
    if t and not (i or m or r or p):
        return THUMBS_UP
    if t and i and p and not (m or r):
        return ILOVE
    if i and not (m or r or p):
        return POINT
    return NONE


def classify_pose(feat: PoseFeatures, gesture: str | None = None,
                  gesture_score: float = 0.0,
                  nn_min_score: float = 0.6,
                  prototypes=None,
                  prototype_min_score: float = 0.6) -> str:
    if prototypes is not None:
        label, conf = prototypes.predict(feat.feature_vector())
        if label is not None and conf >= prototype_min_score:
            return label
    if gesture in CANNED_TO_POSE and gesture_score >= nn_min_score:
        return CANNED_TO_POSE[gesture]
    return heuristic_pose(feat)


class Recognizer:
    def __init__(self, config: RecognizerConfig | None = None,
                 prototypes=None):
        self.cfg = config or RecognizerConfig()
        self.prototypes = prototypes
        self.reset()

    def reset(self):
        self._votes: list[tuple[float, str]] = []
        self._hold_pose: str | None = None
        self._hold_start: float = 0.0
        self._fired_hold: str | None = None
        self._still: deque = deque()
        self._track: deque = deque(maxlen=32)
        self._fired_swipe_at: float = -1e9

    def _reset_hold(self, clear_votes: bool = False):
        self._hold_pose = None
        self._hold_start = 0.0
        self._fired_hold = None
        self._still.clear()
        if clear_votes:
            self._votes = []

    def _event_enabled(self, ev_type: str) -> bool:
        if ev_type == "WAKE":
            return True
        enabled = self.cfg.enabled_events
        if enabled is None:
            enabled = {"NEXT", "PREV"}
        return ev_type in enabled

    def hold_progress(self, ts: float) -> tuple[str | None, float]:
        if self._hold_pose is None:
            return None, 0.0
        p = (ts - self._hold_start) / max(self.cfg.dwell_s, 1e-9)
        return self._hold_pose, max(0.0, min(1.0, p))

    def push(self, feat: PoseFeatures | None, scores: Scores, ts: float,
             gesture: str | None = None, gesture_score: float = 0.0
             ) -> Event | None:
        cfg = self.cfg
        if feat is None or scores.presence < cfg.min_presence \
                or scores.handedness < cfg.min_handedness:
            self.reset()
            return None
        pose = classify_pose(feat, gesture, gesture_score, cfg.nn_min_score,
                             self.prototypes, cfg.prototype_min_score)

        self._votes.append((ts, pose))
        horizon = max(1.0, cfg.consensus_s * 4)
        while self._votes and ts - self._votes[0][0] > horizon:
            self._votes.pop(0)
        if len(self._votes) > 64:
            self._votes = self._votes[-64:]

        run: list[tuple[float, str]] = []
        for t, p in reversed(self._votes):
            if p != pose:
                break
            run.append((t, p))
        run.reverse()
        span = run[-1][0] - run[0][0] if len(run) >= 2 else 0.0
        agreed = (pose != NONE and len(run) >= 2
                  and span >= cfg.consensus_s - 1e-9)

        swipe_event = self._maybe_swipe(feat, ts) if cfg.swipe_enabled else None

        if agreed:
            if self._hold_pose != pose:
                self._hold_pose = pose
                self._hold_start = run[0][0]  # backdated: no extra vote delay
                self._fired_hold = None
                self._still.clear()
            self._still.append((ts, feat.wrist[0], feat.wrist[1]))
            while self._still and ts - self._still[0][0] > cfg.stillness_window_s:
                self._still.popleft()
            if len(self._still) >= 2:
                x0, y0 = self._still[0][1], self._still[0][2]
                drift = math.hypot(feat.wrist[0] - x0,
                                   feat.wrist[1] - y0) / max(feat.palm_size, 1e-9)
                if drift > cfg.stillness_r:
                    # fresh consensus required: never backdate across a reset
                    self._reset_hold(clear_votes=True)
            if (self._hold_pose == pose
                    and ts - self._hold_start >= cfg.dwell_s - 1e-9
                    and pose in HOLD_EVENTS
                    and self._fired_hold != pose):
                ev_type = HOLD_EVENTS[pose]
                if self._event_enabled(ev_type):
                    self._fired_hold = pose
                    conf = (float(gesture_score) if gesture_score > 0
                            else min(1.0, len(run) / 4.0))
                    return Event(ev_type, confidence=conf)
        elif self._hold_pose is not None and pose != self._hold_pose:
            self._reset_hold()
        return swipe_event

    def _maybe_swipe(self, feat: PoseFeatures, ts: float) -> Event | None:
        self._track.append((ts, feat.centroid[0], feat.centroid[1]))
        lo, hi = self.cfg.swipe_window
        if len(self._track) < 4 or ts - self._fired_swipe_at <= 1.0:
            return None
        t1, x1, y1 = self._track[-1]
        for t0, x0, y0 in self._track:
            dt = t1 - t0
            if dt < lo:
                break
            if dt > hi:
                continue
            dist = math.hypot(x1 - x0, y1 - y0) / max(feat.palm_size, 1e-9)
            if dist / dt >= self.cfg.swipe_vel and dist > 0.5:
                self._fired_swipe_at = ts
                horizontal = abs(x1 - x0) >= abs(y1 - y0)
                if horizontal:
                    direction = "right" if x1 > x0 else "left"
                else:
                    direction = "down" if y1 > y0 else "up"
                return Event("SWIPE", confidence=min(1.0, dist),
                             direction=direction)
            break
        return None
