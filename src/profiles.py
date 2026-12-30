"""Data-driven reader profiles: focus match classes + key maps.

Hybrid mode emits rare F13-F16 keys that the reader binds explicitly
(no stray browser shortcuts if another tab is focused). Native mode
uses each reader's documented default shortcuts.
"""
from __future__ import annotations
from dataclasses import dataclass

ACTIONS = ("NEXT", "PREV", "CHAPTER", "BOOKMARK")
GESTURE_EVENTS = {
    "palm": "NEXT",
    "fist": "PREV",
    "victory": "CHAPTER",
    "thumbs_up": "BOOKMARK",
}
INVERSE_ACTIONS = {"NEXT": "PREV", "PREV": "NEXT"}


@dataclass(frozen=True)
class ReaderProfile:
    name: str
    label: str
    classes: tuple[str, ...]
    hybrid: dict[str, list[str]]
    native: dict[str, list[str]]
    hint: str


KAVITA = ReaderProfile(
    name="kavita",
    label="Kavita (web, scroll)",
    classes=("firefox", "chromium", "chrome", "librewolf", "zen", "brave"),
    hybrid={
        "NEXT": ["f13"],
        "PREV": ["f14"],
        "CHAPTER": ["f15"],
        "BOOKMARK": ["f16"],
    },
    native={
        "NEXT": ["down"],
        "PREV": ["up"],
        "CHAPTER": ["ctrl", "shift", "right"],
        "BOOKMARK": ["ctrl", "b"],
    },
    hint=(
        "Kavita: Settings -> Key Binds. Bind PageDown to F13, PageUp to F14, "
        "Next Chapter to F15, Bookmark Page to F16 (or switch to native mode). "
        "For tab-level focus certainty, install the GNOME 'Focused Window D-Bus' "
        "extension and optionally set a title filter like 'Kavita'."
    ),
)

PROFILES: dict[str, ReaderProfile] = {p.name: p for p in (KAVITA,)}


def default_keymap() -> dict[str, list[str]]:
    return keys_for("kavita", "hybrid")


def reader_names() -> list[str]:
    return list(PROFILES)


def get_profile(name: str) -> ReaderProfile:
    return PROFILES.get(name, KAVITA)


def keys_for(name: str, key_mode: str = "hybrid") -> dict[str, list[str]]:
    p = get_profile(name)
    mapping = p.hybrid if key_mode == "hybrid" else p.native
    return {action: list(keys) for action, keys in mapping.items()}


def inverse_keys(name: str, key_mode: str, action: str) -> list[str] | None:
    inv = INVERSE_ACTIONS.get(action)
    if inv is None:
        return None
    return keys_for(name, key_mode).get(inv)


def enabled_events(settings: dict) -> set[str]:
    gestures = settings.get("gestures", {})
    out = {GESTURE_EVENTS[g] for g in GESTURE_EVENTS if gestures.get(g)}
    # swipe is intentionally not wired to actions yet
    return out
