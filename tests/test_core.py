"""Unit tests: features + recognizer core."""
from tests.landmark_factory import make_hand, hold_sequence, PALM, FIST
from src.features import extract, Smoother, is_extended
from src.recognizer import Recognizer, Scores, classify_pose


def frange(a, b, step):
    t = a
    while t < b:
        yield t
        t += step


def palm_features(**kw):
    return extract(make_hand(PALM, **kw)["landmarks"])


def test_curl_invariant_to_scale():
    f1 = extract(make_hand(PALM, scale=1.0)["landmarks"])
    f2 = extract(make_hand(PALM, scale=0.5)["landmarks"])
    assert all(abs(a - b) < 0.05 for a, b in zip(f1.curl, f2.curl))


def test_extended_beats_folded():
    f = extract(make_hand(PALM)["landmarks"])
    assert all(is_extended(c) for c in f.curl)
    f = extract(make_hand(FIST)["landmarks"])
    assert not any(is_extended(c) for c in f.curl)


def test_palm_hold_emits_next_after_dwell():
    r = Recognizer()
    evts = [r.push(palm_features(), Scores(), t) for t in frange(0, 1.0, 1 / 30)]
    assert [e for e in evts if e and e.type == "NEXT"] != []


def test_flicker_below_dwell_emits_nothing():
    r = Recognizer()
    evts = [r.push(palm_features(), Scores(), t) for t in frange(0, 0.2, 1 / 30)]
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
        f = extract(make_hand(PALM, dx=-0.3 + 0.6 * i / 30)["landmarks"])
        evts.append(r.push(f, Scores(), t))
    assert [e for e in evts if e and e.type == "NEXT"] == []


def test_smoother_converges():
    s = Smoother()
    a = make_hand(PALM)["landmarks"]
    b = make_hand(PALM, dx=0.2)["landmarks"]
    for _ in range(20):
        out = s.update(b)
    assert abs(out[8][0] - b[8][0]) < 0.05
