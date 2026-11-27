"""Key emission: python-evdev if present, else pure-stdlib ctypes
uinput. Dry-run mode for tests. Named device, strict allowlist.
"""
from __future__ import annotations

ALLOWLIST = {
    "pagedown": 109, "pageup": 104, "left": 105, "right": 106,
    "up": 103, "down": 108, "ctrl": 29, "shift": 42, "alt": 56,
    "b": 48, "esc": 1, "f11": 87,
    **{f"f{i}": 182 + i for i in range(13, 25)},  # F13..F24
}
EV_KEY, EV_SYN, SYN_REPORT = 1, 0, 0
DEVICE_NAME = "MangaSwiper"


class KeyNotAllowedError(Exception):
    pass


class DryRunBackend:
    def __init__(self):
        self.emitted: list[list[str]] = []

    def send(self, keys: list[str]):
        self.emitted.append(list(keys))

    def close(self):
        pass


class _EvdevLibBackend:
    def __init__(self, keys):
        from evdev import UInput, ecodes
        caps = {ecodes.EV_KEY: [ALLOWLIST[k] for k in keys]}
        self._ui = UInput(caps, name=DEVICE_NAME)
        self._ecodes = ecodes

    def send(self, keys):
        for k in keys:
            code = ALLOWLIST[k]
            self._ui.write(self._ecodes.EV_KEY, code, 1)
        for k in reversed(keys):
            self._ui.write(self._ecodes.EV_KEY, ALLOWLIST[k], 0)
        self._ui.syn()

    def close(self):
        self._ui.close()


class _CtypesBackend:
    """Minimal uinput via fcntl+struct (no C extension needed)."""

    def __init__(self, keys):
        import fcntl
        import struct
        import os
        self._struct = struct
        self._fcntl = fcntl
        self._os = os
        self._fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
        for code in {ALLOWLIST[k] for k in keys}:
            fcntl.ioctl(self._fd, 0x40045564 + 1, code)  # UI_SET_KEYBIT
        fcntl.ioctl(self._fd, 0x40045564, EV_KEY)  # UI_SET_EVBIT
        dev = struct.pack("80sHHHHI64i64i64i64i",
                          DEVICE_NAME.encode()[:79], 3, 1, 1, 1, 0,
                          *([0] * 256))
        os.write(self._fd, dev)
        fcntl.ioctl(self._fd, ord("U") << 8 | 1)  # UI_DEV_CREATE

    def _event(self, code, value):
        import time
        t = time.time()
        self._os.write(self._fd, self._struct.pack(
            "llHHI", int(t), int((t % 1) * 1e6), EV_KEY, code, value))

    def send(self, keys):
        for k in keys:
            self._event(ALLOWLIST[k], 1)
        for k in reversed(keys):
            self._event(ALLOWLIST[k], 0)
        t = __import__("time").time()
        self._os.write(self._fd, self._struct.pack(
            "llHHI", int(t), 0, EV_SYN, SYN_REPORT, 0))

    def close(self):
        try:
            self._fcntl.ioctl(self._fd, ord("U") << 8 | 2)
        finally:
            self._os.close(self._fd)


class EvdevOutput:
    def __init__(self, keys: list[str] | None = None, dry_run: bool = False):
        keys = keys or ["pagedown", "pageup", "left", "right", "ctrl",
                        "shift", "b", "esc", "f11"] + \
            [f"f{i}" for i in range(13, 25)]
        unknown = [k for k in keys if k not in ALLOWLIST]
        if unknown:
            raise KeyNotAllowedError(f"not allowlisted: {unknown}")
        self._keys = keys
        if dry_run:
            self.backend = DryRunBackend()
            return
        try:
            __import__("evdev")
            self.backend = _EvdevLibBackend(keys)
        except Exception:
            self.backend = _CtypesBackend(keys)

    def emit(self, keys: list[str]):
        norm = [k.lower() for k in keys]
        unknown = [k for k in norm if k not in ALLOWLIST
                   or k not in self._keys]
        if unknown:
            raise KeyNotAllowedError(f"not allowlisted: {unknown}")
        self.backend.send(norm)
        return norm

    def close(self):
        self.backend.close()
