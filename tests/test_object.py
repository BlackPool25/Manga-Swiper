"""Object-in-hand veto math (no model needed)."""
from src.object_detector import Detection, hand_object_mass


def test_overlap_scores_max_watched_object():
    hb = (0.2, 0.2, 0.5, 0.6)
    dets = [
        Detection("fork", 0.85, (0.25, 0.25, 0.55, 0.5)),   # overlaps hand
        Detection("spoon", 0.70, (0.3, 0.25, 0.45, 0.55)),  # overlaps hand
        Detection("cup", 0.95, (0.7, 0.1, 0.9, 0.4)),       # far away
        Detection("book", 0.99, (0.25, 0.25, 0.5, 0.6)),    # not watched
    ]
    assert hand_object_mass(hb, dets) == 0.85


def test_pad_and_empty():
    hb = (0.2, 0.2, 0.5, 0.6)
    just_out = Detection("fork", 0.8, (0.505, 0.25, 0.6, 0.5))
    assert hand_object_mass(hb, [just_out], pad=0.0) == 0.0
    assert hand_object_mass(hb, [just_out], pad=0.02) == 0.8
    assert hand_object_mass(None, [just_out]) == 0.0
    assert hand_object_mass(hb, []) == 0.0
