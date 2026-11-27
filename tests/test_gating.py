"""Gating, output allowlist, focus-fail-closed, presence sleep."""
import pytest
from src.recognizer import Event
from src.state_machine import Gate, Context
from src.evdev_output import EvdevOutput, KeyNotAllowedError
from src.presence import PresenceGate


def awake_ctx(ts, **kw):
    d = dict(focused=True, ts=ts)
    d.update(kw)
    return Context(**d)


def test_wake_required_before_command():
    g = Gate()
    assert g.update(Event("NEXT", 1.0), awake_ctx(1.0)) is None


def test_wake_then_command_fires():
    g = Gate()
    g.update(Event("WAKE", 1.0), awake_ctx(1.0))
    act = g.update(Event("NEXT", 1.0), awake_ctx(1.5))
    assert act is not None and act.keys == ["pagedown"]


def test_cooldown_blocks_double_fire():
    g = Gate()
    g.update(Event("WAKE", 1.0), awake_ctx(1.0))
    g.update(Event("NEXT", 1.0), awake_ctx(1.1))
    assert g.update(Event("NEXT", 1.0), awake_ctx(1.2)) is None


def test_unfocused_suppresses():
    g = Gate()
    g.update(Event("WAKE", 1.0), awake_ctx(1.0))
    assert g.update(Event("NEXT", 1.0), awake_ctx(1.5, focused=False)) is None


def test_hand_on_face_vetoed():
    g = Gate()
    g.update(Event("WAKE", 1.0), awake_ctx(1.0))
    ctx = awake_ctx(1.5, hand_bbox=(0.4, 0.1, 0.6, 0.4),
                    face_bbox=(0.35, 0.05, 0.65, 0.45))
    assert g.update(Event("NEXT", 1.0), ctx) is None


def test_two_hands_freezes():
    g = Gate()
    g.update(Event("WAKE", 1.0), awake_ctx(1.0))
    assert g.update(Event("NEXT", 1.0), awake_ctx(1.5, hand_count=2)) is None


def test_wake_after_command_undoes():
    g = Gate()
    g.update(Event("WAKE", 1.0), awake_ctx(1.0))
    act = g.update(Event("NEXT", 1.0), awake_ctx(1.5))
    assert act and not act.undo
    undo = g.update(Event("WAKE", 1.0), awake_ctx(2.0))
    assert undo is not None and undo.undo and undo.keys == ["pageup"]


def test_allowlist_rejects_arbitrary_keys():
    out = EvdevOutput(dry_run=True)
    with pytest.raises(KeyNotAllowedError):
        out.emit(["rm", "-rf"])


def test_chapter_emits_ctrl_shift_combo():
    out = EvdevOutput(dry_run=True)
    assert out.emit(["ctrl", "shift", "right"]) == ["ctrl", "shift", "right"]


def test_presence_sleeps_after_five_seconds_dark():
    p = PresenceGate()
    assert p.update_many([False] * 20, start=0.0, step=0.3) is False
