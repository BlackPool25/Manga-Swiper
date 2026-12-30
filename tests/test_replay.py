"""Replay harness: JSONL -> Engine (recognizer+gate) -> actions."""
import json
from tests.landmark_factory import hold_sequence, frame, PALM, FIST
from src.engine import Engine, build_engine
from src.replay import replay_file
from src.settings import DEFAULTS
from src.recognizer import RecognizerConfig
from src.state_machine import Tunables


def _engine():
    return build_engine(DEFAULTS, load_prototypes=False)


def test_scripted_palm_hold_fires_next_once():
    acts = replay_file("tests/fixtures/scripted_gestures.jsonl", _engine(),
                       armed=True)
    assert [a for _, a in acts if a.keys == ["f13"]] != []
    assert len([a for _, a in acts if not a.undo]) == 2  # NEXT + PREV


def test_scripted_fist_hold_fires_prev_once():
    acts = replay_file("tests/fixtures/scripted_gestures.jsonl", _engine(),
                       armed=True)
    assert [a for _, a in acts if a.keys == ["f14"]] != []


def test_eating_session_zero_fires():
    assert replay_file("tests/fixtures/eating_negatives.jsonl", _engine(),
                       armed=True) == []


def _write(path, frames):
    with open(path, "w") as f:
        for fr in frames:
            f.write(json.dumps(fr) + "\n")


def test_missing_frames_reset_stale_hold(tmp_path):
    p = tmp_path / "gap.jsonl"
    frames = hold_sequence(PALM, 0.2, label="palm_hold", t0=0.0)
    frames += [frame(None, ts=0.5, label="gap"),
               frame(None, ts=5.0, label="gap")]
    frames += [frame(PALM, ts=5.1, label="palm_hold"),
               frame(PALM, ts=5.13, label="palm_hold")]
    _write(p, frames)
    assert replay_file(p, _engine(), armed=True) == []


def test_palm_fires_within_350ms(tmp_path):
    p = tmp_path / "lat.jsonl"
    frames = [frame(None, ts=0.0, label="gap")]
    frames += hold_sequence(PALM, 0.6, label="palm_hold", t0=0.1)
    _write(p, frames)
    events = replay_file(p, _engine(), armed=True)
    hits = [(t, a) for t, a in events if a.action == "NEXT"]
    assert len(hits) == 1
    assert hits[0][0] - 0.1 <= 0.35


def test_moving_none_pose_never_swipes(tmp_path):
    from tests.landmark_factory import make_hand
    p = tmp_path / "swipe.jsonl"
    ring_only = (False, False, False, True, False)
    frames = [frame(None, ts=0.0, label="gap")]
    for i in range(24):
        h = make_hand(ring_only, dx=-0.4 + 0.05 * i)
        frames.append({"t": round(0.1 + i / 30, 3), "label": "swipe",
                       "landmarks": h["landmarks"],
                       "handedness": h["handedness"]})
    _write(p, frames)
    assert replay_file(p, _engine(), armed=True) == []


def test_canned_nn_pose_overrides_landmarks(tmp_path):
    from tests.landmark_factory import make_hand
    p = tmp_path / "nn.jsonl"
    frames = [frame(None, ts=0.0, label="gap")]
    for i in range(1, 22):
        h = make_hand(PALM)
        frames.append({"t": round(i / 30, 3), "label": "nn",
                       "landmarks": h["landmarks"],
                       "handedness": h["handedness"],
                       "gesture": "Closed_Fist", "gesture_score": 0.95})
    _write(p, frames)
    events = replay_file(p, _engine(), armed=True)
    assert [a.action for _, a in events] == ["PREV"]
    assert events[0][1].keys == ["f14"]


def test_two_hands_never_fire(tmp_path):
    p = tmp_path / "two.jsonl"
    frames = [frame(None, ts=0.0, label="gap")]
    for i in range(1, 22):
        fr = frame(PALM, ts=i / 30, label="two")
        fr["hand_count"] = 2
        frames.append(fr)
    _write(p, frames)
    assert replay_file(p, _engine(), armed=True) == []
