"""Unit tests: features, smoothing, classifier priority, prototypes."""
import math
from tests.landmark_factory import (make_hand, PALM, FIST, VICTORY,
                                    ILOVE as ILOVE_POSE)
from src.features import extract, Smoother, is_extended
from src.recognizer import (Recognizer, RecognizerConfig, Scores,
                            classify_pose, PALM as P, FIST as F, NONE,
                            VICTORY as V)
from src.calibration import CalibrationSession, PrototypeModel


def frange(a, b, step):
    t = a
    while t < b:
        yield t
        t += step


def feat(pose, **kw):
    return extract(make_hand(pose, **kw)["landmarks"])


def palm_features(**kw):
    return feat(PALM, **kw)


def test_curl_invariant_to_scale():
    f1 = extract(make_hand(PALM, scale=1.0)["landmarks"])
    f2 = extract(make_hand(PALM, scale=0.5)["landmarks"])
    assert all(abs(a - b) < 0.05 for a, b in zip(f1.curl, f2.curl))


def test_extended_beats_folded():
    f = extract(make_hand(PALM)["landmarks"])
    assert all(is_extended(c) for c in f.curl)
    f = extract(make_hand(FIST)["landmarks"])
    assert not any(is_extended(c) for c in f.curl)


def test_smoother_converges():
    s = Smoother()
    a = make_hand(PALM)["landmarks"]
    b = make_hand(PALM, dx=0.2)["landmarks"]
    t = 0.0
    out = None
    for _ in range(40):
        out = s.update(b, t)
        t += 1 / 30
    assert abs(out[8][0] - b[8][0]) < 0.05


def test_heuristic_fixes_thumb_tucked_palm_and_victory_thumb():
    assert classify_pose(extract(make_hand((False, True, True, True, True))
                                 ["landmarks"])) == P
    assert classify_pose(extract(make_hand((True, True, True, False, False))
                                 ["landmarks"])) != V


def test_canned_gesture_wins_when_confident():
    f = palm_features()
    assert classify_pose(f, gesture="Closed_Fist", gesture_score=0.95) == F
    # None with high confidence rejects even though landmarks look like palm
    assert classify_pose(f, gesture="None", gesture_score=0.9) == NONE
    # low score falls back to heuristic
    assert classify_pose(f, gesture="Closed_Fist", gesture_score=0.2) == P


def test_palm_hold_fires_after_dwell_not_before():
    r = Recognizer()
    evts = [(t, r.push(palm_features(), Scores(), t))
            for t in frange(0, 1.0, 1 / 30)]
    fired = [(t, e) for t, e in evts if e and e.type == "NEXT"]
    assert len(fired) == 1
    assert 0.28 <= fired[0][0] <= 0.36  # backdated consensus + 0.3s dwell


def test_flicker_below_dwell_emits_nothing():
    r = Recognizer()
    evts = [r.push(palm_features(), Scores(), t)
            for t in frange(0, 0.2, 1 / 30)]
    assert [e for e in evts if e is not None] == []


def test_low_scores_abstain():
    r = Recognizer()
    bad = Scores(presence=0.1, handedness=0.1)
    assert all(r.push(palm_features(), bad, t) is None
               for t in frange(0, 1.0, 1 / 30))


def test_moving_hand_does_not_hold_fire():
    r = Recognizer()
    evts = []
    for i, t in enumerate(frange(0, 1.0, 1 / 30)):
        f = extract(make_hand(PALM, dx=-0.3 + 0.02 * i)["landmarks"])
        evts.append(r.push(f, Scores(), t))
    assert [e for e in evts if e and e.type == "NEXT"] == []


def test_small_sway_is_tolerated():
    r = Recognizer()
    evts = []
    for t in frange(0, 0.8, 1 / 30):
        f = extract(make_hand(PALM, dx=0.004 * math.sin(2 * math.pi * t))
                    ["landmarks"])
        evts.append(r.push(f, Scores(), t))
    assert [e for e in evts if e and e.type == "NEXT"] != []


def test_reset_prevents_stale_fire():
    r = Recognizer()
    for t in frange(0, 0.2, 1 / 30):
        r.push(palm_features(), Scores(), t)
    r.reset()
    assert r.push(palm_features(), Scores(), 5.0) is None


def test_swipe_disabled_by_default():
    r = Recognizer()
    ring_only = (False, False, False, True, False)  # heuristic NONE
    evts = []
    for i in range(24):
        f = extract(make_hand(ring_only, dx=-0.4 + 0.05 * i)["landmarks"])
        e = r.push(f, Scores(), i / 30)
        if e:
            evts.append(e)
    assert evts == []


def test_enabled_events_filter():
    cfg = RecognizerConfig(enabled_events={"NEXT"})
    r = Recognizer(cfg)
    evts = [r.push(feat(FIST), Scores(), t) for t in frange(0, 1.0, 1 / 30)]
    assert [e for e in evts if e is not None] == []
    # wake pose is always allowed
    r2 = Recognizer(cfg)
    evts2 = [r2.push(feat(ILOVE_POSE), Scores(), t)
             for t in frange(0, 1.0, 1 / 30)]
    assert [e.type for e in evts2 if e] == ["WAKE"]


def _session_with_samples():
    s = CalibrationSession()
    for _ in range(4):
        s.add("palm", palm_features().feature_vector())
        s.add("fist", feat(FIST).feature_vector())
        s.add("none", feat(VICTORY).feature_vector())
    return s


def test_prototype_overrides_canned_when_confident():
    model = _session_with_samples().build()
    f = palm_features()
    assert classify_pose(f, gesture="Closed_Fist", gesture_score=0.99,
                         prototypes=model) == P
    # far-away vector -> no confident prototype -> falls back to canned
    weird = type(f)(curl=[10.0] * 5, palm_size=f.palm_size,
                    wrist=f.wrist, centroid=f.centroid,
                    tip_dist=[10.0] * 5, spread=[10.0] * 4)
    assert classify_pose(weird, gesture="Closed_Fist", gesture_score=0.9,
                         prototypes=model) == F


def test_prototype_min_samples_and_roundtrip(tmp_path):
    s = CalibrationSession()
    s.add("palm", [1.0] * 14)
    s.add("palm", [1.0] * 14)  # only 2 samples -> skipped
    assert s.build().prototypes == {}
    s = _session_with_samples()
    path = tmp_path / "thresholds.json"
    s.save(path)
    loaded = PrototypeModel.load(path)
    assert loaded is not None and set(loaded.prototypes) == {"palm", "fist", "none"}
    label, conf = loaded.predict(palm_features().feature_vector())
    assert label == "palm" and conf >= loaded.min_score
    assert PrototypeModel.load(tmp_path / "missing.json") is None
