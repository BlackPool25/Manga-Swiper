"""Focus backends: GNOME extension parsing, kdotool, title filter."""
import src.focus as focus
from src.focus import FocusInfo, is_reader_focused, _parse_window_calls


FOCUSED_OUT = (
    "({'title': 'Shadow Slave - Kavita - Firefox', 'wm_class': 'firefox', "
    "'wm_class_instance': 'Navigator', 'pid': 123, 'focus': true},)")


def test_gnome_focused_window_dbus(monkeypatch):
    calls = []
    def fake_run(cmd, timeout=1.0):
        calls.append(cmd)
        return FOCUSED_OUT
    monkeypatch.setattr(focus, "_run", fake_run)
    info = focus._gnome_focused_dbus()
    assert info is not None
    assert info.cls == "firefox" and info.backend == "gnome:focused-window"
    assert "Kavita" in info.title
    assert "/org/gnome/shell/extensions/FocusedWindow" in calls[0]


def test_gnome_window_calls_json():
    out = ("('[{\"id\": 1, \"title\": \"Shadow Slave - Kavita\", "
           "\"wm_class\": \"firefox\", \"focus\": true}, "
           "{\"id\": 2, \"title\": \"Editor\", \"wm_class\": \"code\", "
           "\"focus\": false}]',)")
    info = _parse_window_calls(out)
    assert info is not None and info.cls == "firefox"
    assert info.backend == "gnome:window-calls"
    assert "Kavita" in info.title


def test_window_calls_bad_output_is_none():
    assert _parse_window_calls("garbage") is None
    assert _parse_window_calls("('{}',)") is None


def test_is_reader_focused_and_title_filter():
    info = FocusInfo("firefox", "Shadow Slave - Kavita - Firefox", "x")
    assert is_reader_focused(info=info) is True
    assert is_reader_focused(title_contains="kavita", info=info) is True
    assert is_reader_focused(title_contains="other", info=info) is False
    assert is_reader_focused(info=FocusInfo("code", "Editor", "x")) is False
    assert is_reader_focused(info=FocusInfo("", "", "x")) is False
    assert is_reader_focused(classes=("firefox",),
                             info=FocusInfo("google-chrome", "Kavita", "x")) is False


def test_kdotool_backend(monkeypatch):
    def fake_run(cmd, timeout=1.0):
        if "getwindowclassname" in cmd:
            return "firefox"
        return "Shadow Slave - Kavita"
    monkeypatch.setattr(focus, "_run", fake_run)
    info = focus._kdotool_window()
    assert info.cls == "firefox" and info.backend == "kde-kdotool"
    assert "Kavita" in info.title
