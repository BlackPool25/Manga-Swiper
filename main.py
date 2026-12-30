#!/usr/bin/env python3
"""Hands-free reader remote: webcam gestures -> reader keys.

Threading model (per child process):
  FrameGrabber thread  -> newest flipped frame only (no blocking reads)
  ContextPoller thread -> focus D-Bus, blur/luma, face bbox, object veto
  main thread          -> paced inference (5 FPS idle, burst on hand)
  supervisor (parent)  -> restart child with backoff
"""
from __future__ import annotations
import argparse
import time

from src.calibration import CalibrationSession, MIN_SAMPLES
from src.context_poller import ContextPoller
from src.engine import build_engine
from src.evdev_output import EvdevOutput
from src.features import Smoother, extract
from src.hand_detector import HandDetector
from src.presence import PalmCoverGate
from src.profiles import get_profile
from src.settings import (THRESHOLDS_PATH, load_settings, write_state)
from src.state_machine import Context
from src.worker import FrameGrabber, run_supervised

TEACH_PROMPTS = {
    "palm": "Open palm held flat toward the camera",
    "fist": "Closed fist held toward the camera",
    "victory": "Victory / V sign",
    "thumbs_up": "Thumbs up",
    "ilove": "ILoveYou (🤟) wake pose",
    "none": "Eating negatives: hold fork/spoon/glass near mouth, natural eating hand",
}


def _maybe_preview(frame, preview: bool) -> bool:
    import cv2
    if not preview:
        return False
    cv2.imshow("reader-remote", frame)
    return (cv2.waitKey(1) & 0xFF) == ord("q")


def child_main(camera: int, preview: bool):
    import cv2

    s = load_settings()
    cam = s.get("camera", {})
    idle_interval = 1.0 / max(1, int(cam.get("idle_fps", 5)))
    profile = get_profile(s.get("reader", "kavita"))
    title_filter = s.get("focus", {}).get("title_contains") or None

    grabber = FrameGrabber(camera, int(cam.get("width", 640)),
                           int(cam.get("height", 480)))
    grabber.start()
    det = HandDetector(max_num_hands=2)
    poller = ContextPoller(
        grabber, classes=profile.classes, title_contains=title_filter,
        object_veto=bool(s.get("object_veto", {}).get("enabled", True)),
        object_threshold=float(s.get("object_veto", {}).get("threshold", 0.4)))
    poller.start()
    out = EvdevOutput()
    engine = build_engine(s)
    palm = PalmCoverGate()

    now = time.monotonic()
    state = {
        "mode": "asleep", "awake_remaining": 0.0, "hand_present": False,
        "landmarks": None, "gesture": "", "gesture_score": 0.0,
        "confidence": 0.0, "hold_pose": None, "hold_progress": 0.0,
        "hand_count": 0, "focus_backend": "unknown", "focus_cls": "",
        "object_mass": 0.0, "blur": 0.0, "luma": 0.0, "error": "",
        "event_seq": 0, "last_event": None, "reader": s.get("reader", "kavita"),
        "key_mode": s.get("key_mode", "hybrid"),
        "idle_s": float(s.get("gating", {}).get("idle_s", 15.0)),
        "profile_hint": profile.hint,
    }
    last_pub = -1e9

    def publish(ts: float, force: bool = False, **fields):
        nonlocal last_pub
        state.update(fields)
        if force or ts - last_pub >= 0.1:
            snap = dict(state)
            snap["wall_ts"] = time.time()
            write_state(snap)
            last_pub = ts

    publish(now, force=True)
    print("Reader remote running. 🤟 wakes; palm-cover or focus loss sleeps.")
    t0 = now
    last_seq = -1
    last_processed = -1e9
    last_hand_at = -1e9
    epoch_seen = None
    try:
        while True:
            frame, seq, epoch = grabber.wait_new(last_seq, timeout=0.5)
            if frame is None:
                continue
            last_seq = seq
            now = time.monotonic()
            if epoch_seen is None:
                epoch_seen = epoch
            elif epoch != epoch_seen:
                epoch_seen = epoch  # camera reopened: fresh VIDEO tracker
                try:
                    det.close()
                except Exception:
                    pass
                det = HandDetector(max_num_hands=2)
                engine.reset()
                poller.set_hand_bbox(None)

            hand_recent = (now - last_hand_at) < 0.6
            if not hand_recent and now - last_processed < idle_interval:
                continue  # 5 FPS idle poll; burst once a hand appears
            last_processed = now
            ts_ms = int((now - t0) * 1000)
            snap = poller.snapshot()

            if palm.update(float(snap.get("luma", 255.0)), now):
                engine.sleep()
                poller.set_hand_bbox(None)
                publish(now, mode="palm_covered", awake_remaining=0.0,
                        hand_present=False, landmarks=None, hold_pose=None,
                        hold_progress=0.0, hand_count=0,
                        focus_backend=snap.get("focus_backend", ""),
                        error=snap.get("error", ""))
                if _maybe_preview(frame, preview):
                    break
                continue

            focused = bool(snap.get("focused", False))
            if not focused:
                engine.sleep()  # focus loss sleeps until the next wake pose
            hands = det.detect_for_video(frame, ts_ms, mirrored=True)
            hand_count = len(hands)

            if hand_count != 1:
                engine.reset()
                poller.set_hand_bbox(None)
                publish(now, mode="awake" if engine.gate.is_awake(now) else "asleep",
                        awake_remaining=round(engine.gate.remaining(now), 2),
                        hand_present=False, landmarks=None, hand_count=hand_count,
                        gesture="", gesture_score=0.0, confidence=0.0,
                        hold_pose=None, hold_progress=0.0,
                        focus_backend=snap.get("focus_backend", ""),
                        focus_cls=snap.get("focus_cls", ""),
                        object_mass=round(float(snap.get("object_mass", 0.0)), 3),
                        blur=round(float(snap.get("blur", 0.0)), 1),
                        luma=round(float(snap.get("luma", 0.0)), 1),
                        error=snap.get("error", ""))
            else:
                last_hand_at = now
                hand = hands[0]
                xs = [p[0] for p in hand.landmarks]
                ys = [p[1] for p in hand.landmarks]
                hb = (min(xs), min(ys), max(xs), max(ys))
                poller.set_hand_bbox(hb)
                ctx = Context(face_bbox=snap.get("face_bbox"), hand_bbox=hb,
                              object_mass=float(snap.get("object_mass", 0.0)),
                              hand_count=1, blur=float(snap.get("blur", 100.0)),
                              focused=focused, ts=now)
                act = engine.step(hand, ctx, now)
                if act is not None:
                    try:
                        out.emit(act.keys)
                        state["event_seq"] = int(state.get("event_seq", 0)) + 1
                        state["last_event"] = {
                            "seq": state["event_seq"], "type": act.label,
                            "action": act.action, "keys": list(act.keys),
                            "undo": bool(act.undo), "ts": round(now, 3),
                            "wall_ts": time.time()}
                        print(f"-> {'+'.join(act.keys)}"
                              f"{' (undo)' if act.undo else ''}")
                    except Exception as e:
                        state["error"] = f"evdev: {e}"
                hp, prog = engine.rec.hold_progress(now)
                lms = engine.last_landmarks or hand.landmarks
                publish(now, force=act is not None,
                        mode="awake" if engine.gate.is_awake(now) else "asleep",
                        awake_remaining=round(engine.gate.remaining(now), 2),
                        hand_present=True,
                        landmarks=[[round(float(c), 4) for c in p[:3]] for p in lms],
                        hand_count=1, gesture=hand.gesture_name,
                        gesture_score=round(float(hand.gesture_score), 3),
                        confidence=round(float(act.confidence if act is not None
                                               else hand.gesture_score), 3),
                        hold_pose=hp, hold_progress=round(prog, 3),
                        focus_backend=snap.get("focus_backend", ""),
                        focus_cls=snap.get("focus_cls", ""),
                        object_mass=round(float(snap.get("object_mass", 0.0)), 3),
                        blur=round(float(snap.get("blur", 0.0)), 1),
                        luma=round(float(snap.get("luma", 0.0)), 1),
                        error=snap.get("error", ""),
                        event_seq=state.get("event_seq", 0),
                        last_event=state.get("last_event"))

            if _maybe_preview(frame, preview):
                break
    finally:
        poller.stop()
        grabber.stop()
        det.close()
        out.close()
        try:
            cv2.destroyAllWindows()
        except Exception:
            pass


def run_teach(camera: int, seconds: float):
    """Record a few seconds per pose + eating negatives into prototypes."""
    from src.calibration import POSES
    grabber = FrameGrabber(camera)
    grabber.start()
    det = HandDetector(max_num_hands=1)
    smooth = Smoother()
    session = CalibrationSession()
    t0 = time.monotonic()
    print("Teach mode: record small per-user prototypes (saved to "
          f"{THRESHOLDS_PATH}).")
    try:
        for pose in POSES:
            prompt = TEACH_PROMPTS.get(pose, pose)
            ans = input(f"\n[{pose}] {prompt}\n"
                        f"Press Enter to record {seconds:.1f}s (or 's' to skip): ")
            if ans.strip().lower().startswith("s"):
                continue
            start = time.monotonic()
            last_seq = -1
            count = 0
            while time.monotonic() - start < seconds:
                frame, seq, _ = grabber.wait_new(last_seq, timeout=0.2)
                if frame is None:
                    continue
                last_seq = seq
                now = time.monotonic()
                hands = det.detect_for_video(frame, int((now - t0) * 1000),
                                             mirrored=True)
                if len(hands) != 1:
                    smooth.reset()
                    continue
                h = hands[0]
                lm = smooth.update(h.landmarks, now)
                feat = extract(lm, h.handedness,
                               world=h.world_landmarks or None)
                if feat is None:
                    continue
                session.add(pose, feat.feature_vector())
                count += 1
            print(f"  recorded {count} samples for {pose}")
        model = session.build()
        if not model.prototypes:
            print(f"No class had >= {MIN_SAMPLES} samples; not saved.")
            return
        model.save()
        print(f"Saved {len(model.prototypes)} prototype classes "
              f"({', '.join(sorted(model.prototypes))}) to {THRESHOLDS_PATH}")
    finally:
        grabber.stop()
        det.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--camera", type=int, default=None)
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--teach", action="store_true",
                    help="record per-user pose prototypes (and eating negatives)")
    ap.add_argument("--teach-seconds", type=float, default=3.0)
    args = ap.parse_args()
    s = load_settings()
    camera = args.camera
    if camera is None:
        camera = int(s.get("camera", {}).get("device", 0))
    if args.teach:
        run_teach(camera, args.teach_seconds)
        return
    raise SystemExit(run_supervised(child_main, camera, args.preview))


if __name__ == "__main__":
    main()
