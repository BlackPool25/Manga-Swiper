"""Active-window check: emit keys only when a whitelisted reader is
focused. Backends: Sway, Hyprland, KDE (kdotool), GNOME (Focused
Window D-Bus or Window Calls extension). Fail closed when unknown.

GNOME Shell's org.gnome.Shell.Eval is restricted since GNOME 41, so
Wayland focus needs one of the two D-Bus extensions:
  - Focused Window D-Bus (ext 5592): org.gnome.shell.extensions.FocusedWindow.Get
  - Window Calls (ext 4724): org.gnome.Shell.Extensions.Windows.List
"""
from __future__ import annotations
import ast
import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass

DEFAULT_CLASSES = ("firefox", "chromium", "chrome", "librewolf", "zen",
                   "brave", "foliate", "readest", "koreader", "calibre",
                   "ebook-viewer")

_FOCUSED_PATH = "/org/gnome/shell/extensions/FocusedWindow"
_FOCUSED_IFACE = "org.gnome.shell.extensions.FocusedWindow"
_WINDOWS_PATH = "/org/gnome/Shell/Extensions/Windows"
_WINDOWS_IFACE = "org.gnome.Shell.Extensions.Windows"


@dataclass
class FocusInfo:
    cls: str = ""
    title: str = ""
    backend: str = ""


def _run(cmd, timeout=1.0):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True,
                           timeout=timeout)
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""


def _desktop() -> str:
    return (os.environ.get("XDG_CURRENT_DESKTOP", "") + " " +
            os.environ.get("XDG_SESSION_DESKTOP", "")).lower()


def _sway_window() -> FocusInfo:
    out = _run(["swaymsg", "-t", "get_tree"])
    if not out:
        return FocusInfo(backend="sway")
    try:
        def find(node):
            if node.get("focused"):
                cls = (node.get("app_id")
                       or node.get("window_properties", {}).get("class") or "")
                return cls, node.get("name") or ""
            for n in node.get("nodes", []) + node.get("floating_nodes", []):
                hit = find(n)
                if hit:
                    return hit
            return None
        hit = find(json.loads(out))
        if hit:
            return FocusInfo(hit[0].lower(), hit[1], "sway")
    except Exception:
        pass
    return FocusInfo(backend="sway")


def _hyprland_window() -> FocusInfo:
    out = _run(["hyprctl", "activewindow", "-j"])
    try:
        d = json.loads(out or "{}")
        return FocusInfo(str(d.get("class", "")).lower(),
                         str(d.get("title", "")), "hyprland")
    except Exception:
        return FocusInfo(backend="hyprland")


def _kdotool_window() -> FocusInfo:
    cls = _run(["kdotool", "getactivewindow", "getwindowclassname"])
    title = _run(["kdotool", "getactivewindow", "getwindowname"])
    return FocusInfo(cls.lower(), title, "kde-kdotool")


def _gvariant_field(out: str, key: str) -> str:
    m = re.search(r"'" + re.escape(key) + r"':\s*'((?:\\.|[^'])*)'", out)
    if not m:
        return ""
    return m.group(1).replace("\\'", "'").replace("\\\\", "\\")


def _gnome_focused_dbus() -> FocusInfo | None:
    out = _run(["gdbus", "call", "--session", "--dest", "org.gnome.Shell",
                "--object-path", _FOCUSED_PATH,
                "--method", f"{_FOCUSED_IFACE}.Get"])
    if not out or "wm_class" not in out:
        return None
    return FocusInfo(_gvariant_field(out, "wm_class").lower(),
                     _gvariant_field(out, "title"),
                     "gnome:focused-window")


def _parse_window_calls(out: str) -> FocusInfo | None:
    try:
        val = ast.literal_eval(out)
    except (ValueError, SyntaxError):
        return None
    if isinstance(val, tuple) and len(val) == 1:
        val = val[0]
    if isinstance(val, str):
        try:
            val = json.loads(val)
        except ValueError:
            return None
    if not isinstance(val, list):
        return None
    for item in val:
        if not isinstance(item, dict):
            continue
        if item.get("focus") or item.get("focused") or item.get("is_focused"):
            return FocusInfo(str(item.get("wm_class") or "").lower(),
                             str(item.get("title") or ""),
                             "gnome:window-calls")
    return None


def _gnome_window_calls() -> FocusInfo | None:
    out = _run(["gdbus", "call", "--session", "--dest", "org.gnome.Shell",
                "--object-path", _WINDOWS_PATH,
                "--method", f"{_WINDOWS_IFACE}.List"])
    if not out:
        return None
    return _parse_window_calls(out)


def _missing_backend() -> str:
    if "gnome" in _desktop():
        return "gnome:missing-extension"
    return "unavailable"


def active_window() -> FocusInfo:
    if shutil.which("swaymsg") and os.environ.get("SWAYSOCK"):
        return _sway_window()
    if shutil.which("hyprctl") and os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return _hyprland_window()
    desktop = _desktop()
    prefer_kde = "kde" in desktop or "plasma" in desktop
    if prefer_kde and shutil.which("kdotool"):
        return _kdotool_window()
    if shutil.which("gdbus") and not prefer_kde:
        info = _gnome_focused_dbus() or _gnome_window_calls()
        if info:
            return info
    if shutil.which("kdotool"):
        return _kdotool_window()
    return FocusInfo(backend=_missing_backend())


def active_window_class() -> str:
    return active_window().cls


def focus_backend_status() -> str:
    return active_window().backend


def is_reader_focused(classes=DEFAULT_CLASSES,
                      title_contains: str | None = None,
                      info: FocusInfo | None = None) -> bool:
    info = info or active_window()
    cls = info.cls
    if not cls:
        return False  # fail closed: unknown focus suppresses keys
    if not any(c in cls for c in classes):
        return False
    if title_contains and title_contains.lower() not in info.title.lower():
        return False
    return True
