"""Input facade: EvdevOutput primary (uinput, X11+Wayland)."""
from __future__ import annotations
from .evdev_output import EvdevOutput


class InputController:
    KEY_MAPPING = {
        "left": "left", "right": "right", "up": "up", "down": "down",
        "enter": "enter", "space": "space", "tab": "tab",
        "escape": "esc", "esc": "esc", "home": "home", "end": "end",
        "pageup": "pageup", "page_up": "pageup",
        "pagedown": "pagedown", "page_down": "pagedown",
    }
    # evdev has no enter/space/tab/home/end in our allowlist; map to
    # closest supported or raise at emit time.
    FALLBACK = {"enter": None, "space": None, "tab": None,
                "home": None, "end": None}

    def __init__(self, dry_run: bool = False):
        self._out = EvdevOutput(dry_run=dry_run)

    def press_key(self, key: str, duration_ms: float = 50.0) -> bool:
        k = self.KEY_MAPPING.get(key.lower().strip(), key.lower().strip())
        try:
            self._out.emit([k])
            return True
        except Exception as e:
            print(f"emit failed: {e}")
            return False

    def type_text(self, text: str) -> bool:
        print("type_text not supported over uinput allowlist")
        return False

    def get_backend_info(self) -> str:
        return f"Backend: {type(self._out.backend).__name__} (uinput)"

    def close(self):
        self._out.close()


def get_available_keys() -> list:
    return list(InputController.KEY_MAPPING.keys())
