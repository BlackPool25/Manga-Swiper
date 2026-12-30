"""Wake-gated command router with vetoes, cooldown, and undo memory.

Reserved-wake design: ILoveYou hold wakes; the awake window is
sliding (reset to idle_s by every accepted command). ILoveYou again
within 5 s of a page command = UNDO (inverse keys). Vetoes: unfocused
reader (also sleeps), face overlap, object in hand, 2+ hands, blur.
Emits Action (keys from the active reader profile), never hardware.
"""
from __future__ import annotations
from dataclasses import dataclass

from .profiles import default_keymap, inverse_keys, keys_for

COMMAND_EVENTS = {"NEXT", "PREV", "CHAPTER", "BOOKMARK"}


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
    action: str = ""


@dataclass
class Tunables:
    cooldown_s: float = 1.2
    wake_window_s: float = 15.0  # sliding idle window after wake/command
    undo_window_s: float = 5.0
    min_blur: float = 25.0
    max_object_mass: float = 0.35


class Gate:
    def __init__(self, tunables: Tunables | None = None,
                 keymap: dict[str, list[str]] | None = None,
                 enabled: set[str] | None = None,
                 reader: str = "kavita", key_mode: str = "hybrid"):
        self.t = tunables or Tunables()
        self.keymap = keymap if keymap is not None else default_keymap()
        self.enabled = set(enabled) if enabled is not None else {"NEXT", "PREV"}
        self.reader = reader
        self.key_mode = key_mode
        self._awake_until = 0.0
        self._cooldown_until: dict[str, float] = {}
        self._last_cmd: tuple[str, float] | None = None  # (type, ts)

    def sleep(self):
        """Disarm until the next wake pose (focus loss / palm cover)."""
        self._awake_until = 0.0
        self._last_cmd = None

    def is_awake(self, ts: float) -> bool:
        return ts <= self._awake_until

    def remaining(self, ts: float) -> float:
        return max(0.0, self._awake_until - ts)

    def _overlaps(self, a, b) -> bool:
        if not a or not b:
            return False
        return not (a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1])

    def update(self, event, ctx: Context) -> Action | None:
        if event is None:
            return None
        now = ctx.ts
        if not ctx.focused:
            self.sleep()
            return None
        if ctx.hand_count >= 2 or ctx.blur < self.t.min_blur:
            return None
        if self._overlaps(ctx.hand_bbox, ctx.face_bbox):
            return None
        if ctx.object_mass > self.t.max_object_mass:
            return None

        if event.type == "WAKE":
            # undo shortcut: wake pose right after a command reverses it
            if self._last_cmd and now - self._last_cmd[1] <= self.t.undo_window_s:
                prev, _ = self._last_cmd
                inv = inverse_keys(self.reader, self.key_mode, prev)
                if inv:
                    self._last_cmd = None
                    self._awake_until = 0.0
                    inv_action = "PREV" if prev == "NEXT" else "NEXT"
                    return Action("keys", inv, undo=True,
                                  label=f"undo-{prev.lower()}",
                                  action=inv_action)
            self._awake_until = now + self.t.wake_window_s
            return None

        if event.type not in COMMAND_EVENTS:
            return None
        if event.type not in self.enabled:
            return None
        if event.type not in self.keymap:
            return None
        if now > self._awake_until:
            return None  # asleep: commands need a wake first
        if now < self._cooldown_until.get(event.type, 0.0):
            return None
        self._cooldown_until[event.type] = now + self.t.cooldown_s
        self._last_cmd = (event.type, now)
        self._awake_until = now + self.t.wake_window_s  # sliding idle window
        return Action("keys", list(self.keymap[event.type]), label=event.type.lower(),
                      action=event.type)


def keymap_for(reader: str, key_mode: str) -> dict[str, list[str]]:
    return keys_for(reader, key_mode)
