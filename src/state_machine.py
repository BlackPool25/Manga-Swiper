"""Wake-gated command router with vetoes, cooldown, and undo memory.

Reserved-wake design: ILoveYou hold wakes (5 s command window);
ILoveYou again within 5 s of a page command = UNDO (inverse keys).
Vetoes: unfocused reader, face overlap, object in hand, 2+ hands,
blur. Emits Action (key names), never touches hardware.
"""
from __future__ import annotations
import time
from dataclasses import dataclass, field

from .recognizer import Event

NEXT_KEYS = ["pagedown"]
PREV_KEYS = ["pageup"]
CHAPTER_KEYS = ["ctrl", "shift", "right"]
AUTOSCROLL_KEYS = ["ctrl", "b"]  # Kavita v1: bookmark (useful, harmless)
INVERSE = {"NEXT": PREV_KEYS, "PREV": NEXT_KEYS}

COMMAND_EVENTS = {"NEXT", "PREV", "CHAPTER", "AUTOSCROLL"}


@dataclass
class Context:
    face_bbox: tuple | None = None   # (x0, y0, x1, y1) normalized
    hand_bbox: tuple | None = None
    object_mass: float = 0.0         # 0..1 rigid mass past fingers
    hand_count: int = 1
    blur: float = 100.0              # Laplacian variance; <25 = suppress
    focused: bool = True
    ts: float = 0.0


@dataclass
class Action:
    kind: str  # "keys"
    keys: list
    undo: bool = False
    label: str = ""


@dataclass
class Tunables:
    cooldown_s: float = 1.2
    wake_window_s: float = 5.0
    undo_window_s: float = 5.0
    min_blur: float = 25.0
    max_object_mass: float = 0.35


class Gate:
    def __init__(self, tunables: Tunables | None = None):
        self.t = tunables or Tunables()
        self._awake_until = 0.0
        self._cooldown_until: dict[str, float] = {}
        self._last_cmd: tuple[str, float] | None = None  # (type, ts)

    def _overlaps(self, a, b) -> bool:
        if not a or not b:
            return False
        return not (a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1])

    def update(self, event: Event | None, ctx: Context) -> Action | None:
        now = ctx.ts
        if event is None:
            return None
        if not ctx.focused or ctx.hand_count >= 2 or ctx.blur < self.t.min_blur:
            return None
        if self._overlaps(ctx.hand_bbox, ctx.face_bbox):
            return None
        if ctx.object_mass > self.t.max_object_mass:
            return None

        if event.type == "WAKE":
            # undo shortcut: wake pose right after a command reverses it
            if self._last_cmd and now - self._last_cmd[1] <= self.t.undo_window_s:
                prev, _ = self._last_cmd
                if prev in INVERSE:
                    self._last_cmd = None
                    self._awake_until = 0.0
                    return Action("keys", INVERSE[prev], undo=True,
                                  label=f"undo-{prev.lower()}")
            self._awake_until = now + self.t.wake_window_s
            return None

        if event.type not in COMMAND_EVENTS:
            return None
        if now > self._awake_until:
            return None  # asleep: commands need a wake first
        if now < self._cooldown_until.get(event.type, 0.0):
            return None
        self._cooldown_until[event.type] = now + self.t.cooldown_s
        self._last_cmd = (event.type, now)
        keys = {"NEXT": NEXT_KEYS, "PREV": PREV_KEYS,
                "CHAPTER": CHAPTER_KEYS,
                "AUTOSCROLL": AUTOSCROLL_KEYS}[event.type]
        return Action("keys", keys, label=event.type.lower())
