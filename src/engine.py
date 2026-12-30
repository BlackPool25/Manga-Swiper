"""Runtime engine: hand result → smoothing → recognizer → gate.

Owns the Recognizer/Gate glue so replay tests and the camera loop run
exactly the same state machine. No camera, clock, or subprocess here.
"""
from __future__ import annotations

from .calibration import PrototypeModel
from .features import Smoother, extract
from .profiles import enabled_events, keys_for
from .recognizer import Event, Recognizer, RecognizerConfig, Scores
from .state_machine import Action, Context, Gate, Tunables


class Engine:
    def __init__(self, rec_cfg=None, tunables=None, keymap=None,
                 enabled=None, prototypes=None, reader="kavita",
                 key_mode="hybrid"):
        self.rec = Recognizer(rec_cfg, prototypes=prototypes)
        self.gate = Gate(tunables, keymap=keymap, enabled=enabled,
                         reader=reader, key_mode=key_mode)
        self.smoother = Smoother()
        self.last_landmarks = None

    def reset(self):
        self.smoother.reset()
        self.rec.reset()
        self.last_landmarks = None

    def sleep(self):
        self.gate.sleep()
        self.reset()

    def arm(self, ts: float):
        self.gate.update(Event("WAKE", 1.0), Context(ts=ts))

    def step(self, hand, ctx: Context, ts: float) -> Action | None:
        if hand is None:
            self.reset()
            self.rec.push(None, Scores(), ts)
            return None
        lm = self.smoother.update(hand.landmarks, ts)
        world = getattr(hand, "world_landmarks", None) or None
        feat = extract(lm, getattr(hand, "handedness", "Right"), world=world)
        if feat is None:
            self.rec.push(None, Scores(), ts)
            self.last_landmarks = lm
            return None
        self.last_landmarks = lm
        scores = Scores(
            presence=float(getattr(hand, "presence_score", 1.0) or 0.0),
            handedness=float(getattr(hand, "handedness_score", 1.0) or 0.0))
        ev = self.rec.push(
            feat, scores, ts,
            gesture=getattr(hand, "gesture_name", None),
            gesture_score=float(getattr(hand, "gesture_score", 0.0) or 0.0))
        if ev is None:
            return None
        return self.gate.update(ev, ctx)


def build_engine(settings: dict, prototypes=None,
                 load_prototypes: bool = True) -> Engine:
    g = settings.get("gating", {})
    enabled = enabled_events(settings)
    rec_cfg = RecognizerConfig(
        dwell_s=float(g.get("dwell_s", 0.3)),
        consensus_s=float(g.get("consensus_s", 0.10)),
        stillness_r=float(g.get("stillness_r", 0.18)),
        swipe_enabled=False,
        enabled_events=enabled,
    )
    tun = Tunables(
        cooldown_s=float(g.get("cooldown_s", 1.2)),
        wake_window_s=float(g.get("idle_s", 15.0)),
        max_object_mass=float(settings.get("object_veto", {}).get("max_mass", 0.35)),
    )
    reader = settings.get("reader", "kavita")
    key_mode = settings.get("key_mode", "hybrid")
    if prototypes is None and load_prototypes:
        prototypes = PrototypeModel.load()
    return Engine(
        rec_cfg, tun,
        keymap=keys_for(reader, key_mode),
        enabled=enabled, prototypes=prototypes,
        reader=reader, key_mode=key_mode)
