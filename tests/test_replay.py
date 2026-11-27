"""Replay harness: JSONL sessions -> recognizer -> gate -> actions.

Label-derived context mirrors the real pipeline (object-mass and
face estimators feed Gate; here labels stand in until M-vision).
Wake is armed at t=0: tests prove NO fire even when awake.
"""
import json
from src.features import extract, Smoother
from src.recognizer import Recognizer, Scores, Event
from src.state_machine import Gate, Context


def replay(path):
    """Recognizer-level events (no gating)."""
    rec = Recognizer()
    smooth = Smoother()
    events = []
    with open(path) as f:
        for line in f:
            fr = json.loads(line)
            lm = fr.get("landmarks")
            if lm is not None:
                lm = smooth.update(lm)
            feat = extract(lm, fr.get("handedness") or "Right") if lm else None
            ev = rec.push(feat, Scores(), fr.get("t", 0.0))
            if ev is not None:
                events.append(ev)
    return events


def replay_gated(path):
    """Full pipeline: wake armed at t=0, label-derived veto context."""
    rec = Recognizer()
    gate = Gate()
    smooth = Smoother()
    actions = []
    with open(path) as f:
        for line in f:
            fr = json.loads(line)
            t = fr.get("t", 0.0)
            label = fr.get("label", "")
            lm = fr.get("landmarks")
            if lm is not None:
                lm = smooth.update(lm)
            feat = extract(lm, fr.get("handedness") or "Right") if lm else None
            ev = rec.push(feat, Scores(), t)
            ctx = Context(
                object_mass=0.9 if "grip" in label else 0.0,
                focused=True, blur=200.0, ts=t)
            if t == 0.0:
                gate.update(Event("WAKE", 1.0), ctx)  # armed, worst case
            if ev is not None:
                act = gate.update(ev, ctx)
                if act is not None:
                    actions.append(act)
    return actions


def test_scripted_palm_hold_fires_next_once():
    acts = replay_gated("tests/fixtures/scripted_gestures.jsonl")
    assert [a for a in acts if a.keys == ["pagedown"]] != []
    assert len([a for a in acts if not a.undo]) == 2  # NEXT + PREV


def test_scripted_fist_hold_fires_prev_once():
    acts = replay_gated("tests/fixtures/scripted_gestures.jsonl")
    assert [a for a in acts if a.keys == ["pageup"]] != []


def test_eating_session_zero_fires():
    assert replay_gated("tests/fixtures/eating_negatives.jsonl") == []
