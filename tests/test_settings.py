"""Settings/profile data plumbing."""
import json
import stat
from pathlib import Path
from src import settings
from src.profiles import (keys_for, inverse_keys, enabled_events,
                          get_profile, default_keymap)


def test_load_defaults_and_merge(tmp_path):
    p = tmp_path / "settings.json"
    assert settings.load_settings(p)["gating"]["idle_s"] == 15.0
    p.write_text(json.dumps({"gating": {"dwell_s": 0.5},
                             "gestures": {"palm": False}}))
    s = settings.load_settings(p)
    assert s["gating"]["dwell_s"] == 0.5
    assert s["gating"]["cooldown_s"] == 1.2  # default kept
    assert s["gestures"]["palm"] is False and s["gestures"]["fist"] is True
    p.write_text("{bad json")
    assert settings.load_settings(p)["reader"] == "kavita"


def test_save_load_and_state_permissions(tmp_path):
    p = tmp_path / "sub" / "settings.json"
    settings.save_settings({"reader": "kavita", "gating": {"dwell_s": 0.4}}, p)
    assert json.loads(p.read_text())["gating"]["dwell_s"] == 0.4
    st = tmp_path / "state.json"
    settings.write_state({"mode": "asleep"}, st)
    assert stat.S_IMODE(st.stat().st_mode) == 0o600
    assert settings.read_state(st) == {"mode": "asleep"}
    assert settings.read_state(tmp_path / "missing.json") == {}


def test_profiles_and_events():
    assert keys_for("kavita", "hybrid")["NEXT"] == ["f13"]
    assert keys_for("kavita", "native")["NEXT"] == ["down"]
    assert keys_for("kavita", "native")["CHAPTER"] == ["ctrl", "shift", "right"]
    assert default_keymap()["PREV"] == ["f14"]
    assert inverse_keys("kavita", "hybrid", "NEXT") == ["f14"]
    assert "kavita" in get_profile("nope").name
    s = {"gestures": {"palm": True, "fist": True, "victory": False,
                      "thumbs_up": True, "swipe": True}}
    assert enabled_events(s) == {"NEXT", "PREV", "BOOKMARK"}
    s["gestures"]["swipe"] = False
    assert "SWIPE" not in enabled_events({"gestures": {"swipe": True}})
