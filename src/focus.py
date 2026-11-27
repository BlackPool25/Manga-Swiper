"""Active-window check: emit keys only when a whitelisted reader
is focused. Per-compositor backends, fail-closed (suppress + notify).
"""
from __future__ import annotations
import os
import shutil
import subprocess

DEFAULT_CLASSES = ("firefox", "chromium", "chrome", "foliate",
                   "readest", "koreader", "calibre", "ebook-viewer")


def _run(cmd, timeout=3):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True,
                           timeout=timeout)
        return r.stdout.strip()
    except Exception:
        return ""


def _gnome_class():
    out = _run(["gdbus", "call", "--session", "--dest", "org.gnome.Shell",
                "--object-path", "/org/gnome/Shell",
                "--method", "org.gnome.Shell.Eval",
                "global.display.focus_window.get_wm_class()"])
    return out.lower()


def _sway_class():
    import json
    out = _run(["swaymsg", "-t", "get_tree"])
    if not out:
        return ""
    try:
        def find(node):
            if node.get("focused"):
                return (node.get("app_id") or node.get("window_properties", {})
                        .get("class") or "")
            for n in node.get("nodes", []) + node.get("floating_nodes", []):
                hit = find(n)
                if hit:
                    return hit
            return ""
        return str(find(json.loads(out))).lower()
    except Exception:
        return ""


def _hyprland_class():
    import json
    out = _run(["hyprctl", "activewindow", "-j"])
    try:
        return str(json.loads(out or "{}").get("class", "")).lower()
    except Exception:
        return ""


def active_window_class() -> str:
    if shutil.which("swaymsg") and os.environ.get("SWAYSOCK"):
        return _sway_class()
    if shutil.which("hyprctl") and os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return _hyprland_class()
    if shutil.which("gdbus"):
        return _gnome_class()
    return ""


def is_reader_focused(classes=DEFAULT_CLASSES) -> bool:
    cls = active_window_class()
    if not cls:
        return False  # fail closed: unknown focus suppresses keys
    return any(c in cls for c in classes)
