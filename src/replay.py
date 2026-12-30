"""Replay landmark JSONL through the same Engine as the camera loop."""
from __future__ import annotations
import json
from types import SimpleNamespace

from .engine import Engine
from .settings import load_settings
from .state_machine import Action, Context


def _hand_from_frame(fr: dict):
    lm = fr.get("landmarks")
    if not lm:
        return None
    return SimpleNamespace(
        landmarks=lm,
        handedness=fr.get("handedness") or "Right",
        handedness_score=float(fr.get("handedness_score", 1.0) or 0.0),
        presence_score=float(fr.get("presence_score", 1.0) or 0.0),
        gesture_name=fr.get("gesture", fr.get("gesture_name", "")) or "",
        gesture_score=float(fr.get("gesture_score", 0.0) or 0.0),
        world_landmarks=fr.get("world_landmarks") or None,
    )


def replay_file(path, engine: Engine | None = None, armed: bool = False
                ) -> list[tuple[float, Action]]:
    if engine is None:
        from .engine import build_engine
        engine = build_engine(load_settings())
    out: list[tuple[float, Action]] = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            fr = json.loads(line)
            t = float(fr.get("t", 0.0))
            label = str(fr.get("label", ""))
            hand = _hand_from_frame(fr)
            hand_count = int(fr.get("hand_count",
                                    1 if hand is not None else 0))
            ctx = Context(
                face_bbox=fr.get("face_bbox"),
                hand_bbox=fr.get("hand_bbox"),
                object_mass=float(fr.get("object_mass",
                                          0.9 if "grip" in label else 0.0)),
                hand_count=hand_count,
                blur=float(fr.get("blur", 200.0)),
                focused=bool(fr.get("focused", True)),
                ts=t,
            )
            if armed and t == 0.0:
                engine.arm(t)
            act = engine.step(hand if hand_count == 1 else None, ctx, t)
            if act is not None:
                out.append((t, act))
    return out
