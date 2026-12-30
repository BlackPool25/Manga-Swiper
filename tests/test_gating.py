"""Gating, output allowlist, profiles, palm-cover gate."""
import pytest
from src.recognizer import Event
from src.state_machine import Gate, Context
from src.evdev_output import EvdevOutput, KeyNotAllowedError
from src.presence import PalmCoverGate
from src.profiles import keys_for, inverse_keys


def ctx(ts, **kw):
    d = dict(focused=True, ts=ts)
    d.update(kw)
    return Context(**d)


def armed_gate(**kw):
    g = Gate(**kw)
    g.update(Event("WAKE", 1.0), ctx(0.0))
    return g


def test_wake_required_before_command():
    g = Gate()
    assert g.update(Event("NEXT", 1.0), ctx(1.0)) is None


def test_wake_then_command_emits_f13():
    g = armed_gate()
    act = g.update(Event("NEXT", 1.0), ctx(1.5))
    assert act is not None and act.keys == ["f13"] and act.action == "NEXT"
    assert not g.update(Event("NEXT", 1.0), ctx(1.6))  # cooldown


def test_sliding_awake_window():
    g = armed_gate()
    assert g.update(Event("NEXT", 1.0), ctx(10.0)) is not None  # extends to 25
    assert g.update(Event("PREV", 1.0), ctx(20.0)) is not None  # extends to 35
    assert g.update(Event("NEXT", 1.0), ctx(34.0)) is not None  # extends to 49
    assert g.update(Event("PREV", 1.0), ctx(49.1)) is None      # asleep


def test_idle_expires_after_15s():
    g = armed_gate()
    assert g.update(Event("NEXT", 1.0), ctx(15.01)) is None


def test_focus_loss_sleeps_until_next_wake():
    g = armed_gate()
    assert g.update(Event("NEXT", 1.0), ctx(1.0, focused=False)) is None
    assert not g.is_awake(1.0)
    assert g.update(Event("NEXT", 1.0), ctx(2.0)) is None
    g.update(Event("WAKE", 1.0), ctx(3.0))
    assert g.update(Event("NEXT", 1.0), ctx(3.5)) is not None


def test_hand_on_face_vetoed():
    g = armed_gate()
    c = ctx(1.5, hand_bbox=(0.4, 0.1, 0.6, 0.4),
            face_bbox=(0.35, 0.05, 0.65, 0.45))
    assert g.update(Event("NEXT", 1.0), c) is None


def test_object_mass_veto():
    g = armed_gate()
    assert g.update(Event("NEXT", 1.0), ctx(1.0, object_mass=0.5)) is None
    g2 = armed_gate()
    assert g2.update(Event("NEXT", 1.0), ctx(1.0, object_mass=0.3)) is not None


def test_two_hands_freezes():
    g = armed_gate()
    assert g.update(Event("NEXT", 1.0), ctx(1.5, hand_count=2)) is None


def test_wake_after_command_undoes():
    g = armed_gate()
    act = g.update(Event("NEXT", 1.0), ctx(1.5))
    assert act and not act.undo
    undo = g.update(Event("WAKE", 1.0), ctx(2.0))
    assert undo is not None and undo.undo and undo.keys == ["f14"]
    assert undo.action == "PREV"


def test_enabled_events_filter():
    g = armed_gate(enabled={"NEXT"})
    assert g.update(Event("PREV", 1.0), ctx(1.0)) is None


def test_chapter_keys_hybrid_and_native():
    g = armed_gate(keymap=keys_for("kavita", "hybrid"), enabled={"CHAPTER"})
    act = g.update(Event("CHAPTER", 1.0), ctx(1.0))
    assert act and act.keys == ["f15"]
    g2 = armed_gate(keymap=keys_for("kavita", "native"), enabled={"CHAPTER"})
    act2 = g2.update(Event("CHAPTER", 1.0), ctx(1.0))
    assert act2 and act2.keys == ["ctrl", "shift", "right"]


def test_inverse_keys_only_next_prev():
    assert inverse_keys("kavita", "hybrid", "NEXT") == ["f14"]
    assert inverse_keys("kavita", "hybrid", "PREV") == ["f13"]
    assert inverse_keys("kavita", "hybrid", "CHAPTER") is None


def test_allowlist_rejects_arbitrary_keys():
    out = EvdevOutput(dry_run=True)
    with pytest.raises(KeyNotAllowedError):
        out.emit(["rm", "-rf"])


def test_evdev_accepts_f13_and_alt():
    out = EvdevOutput(dry_run=True)
    assert out.emit(["f13"]) == ["f13"]
    assert out.emit(["alt"]) == ["alt"]
    assert out.emit(["ctrl", "shift", "right"]) == ["ctrl", "shift", "right"]


def test_palm_cover_gate():
    p = PalmCoverGate(cover_s=1.0, release_s=0.3, dark_luma=12, light_luma=20)
    assert p.update(5.0, 0.0) is False
    assert p.update(5.0, 0.9) is False
    assert p.update(5.0, 1.0) is True
    assert p.update(30.0, 1.1) is True   # still covered during release window
    assert p.update(30.0, 1.4) is False
    # hysteresis band resets timers; flame flicker does not cover instantly
    assert p.update(15.0, 2.0) is False
    assert p.update(5.0, 2.1) is False
    assert p.update(15.0, 2.7) is False
    assert p.update(5.0, 2.8) is False
    assert p.update(5.0, 3.9) is True
