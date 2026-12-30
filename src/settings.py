"""Shared settings/state paths + atomic JSON I/O for engine and UI."""
from __future__ import annotations
import copy
import json
import os
import tempfile
from pathlib import Path

CONFIG_DIR = Path.home() / ".config" / "manga-swiper"
SETTINGS_PATH = CONFIG_DIR / "settings.json"
THRESHOLDS_PATH = CONFIG_DIR / "thresholds.json"
DATA_DIR = Path.home() / ".local" / "share" / "manga-swiper"
STATE_PATH = DATA_DIR / "state.json"

DEFAULTS = {
    "reader": "kavita",
    "key_mode": "hybrid",  # hybrid: F13-F16 mapped in reader; native: reader's defaults
    "gestures": {
        "palm": True,
        "fist": True,
        "victory": False,
        "thumbs_up": False,
        "swipe": False,  # disabled: swipe is not wired to actions yet
    },
    "gating": {
        "dwell_s": 0.3,
        "cooldown_s": 1.2,
        "idle_s": 15.0,
        "consensus_s": 0.10,
        "stillness_r": 0.18,
    },
    "camera": {"device": 0, "width": 640, "height": 480, "idle_fps": 5},
    "focus": {"title_contains": ""},
    "object_veto": {"enabled": True, "threshold": 0.4, "max_mass": 0.35},
    "wizard_done": False,
}


def _deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load_settings(path: Path = SETTINGS_PATH) -> dict:
    try:
        data = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return copy.deepcopy(DEFAULTS)
    if not isinstance(data, dict):
        return copy.deepcopy(DEFAULTS)
    return _deep_merge(DEFAULTS, data)


def _atomic_write_json(path: Path, data, mode: int = 0o644):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def save_settings(data: dict, path: Path = SETTINGS_PATH):
    _atomic_write_json(path, data)


def write_state(data: dict, path: Path = STATE_PATH):
    _atomic_write_json(path, data, mode=0o600)


def read_state(path: Path = STATE_PATH) -> dict:
    try:
        data = json.loads(Path(path).read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_thresholds(data: dict, path: Path = THRESHOLDS_PATH):
    _atomic_write_json(path, data, mode=0o600)


def load_thresholds(path: Path = THRESHOLDS_PATH) -> dict | None:
    try:
        data = json.loads(Path(path).read_text())
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None
