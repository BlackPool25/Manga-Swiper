"""Background context poller: focus, blur/luma, face bbox, object mass.

All slow calls (D-Bus focus queries, MediaPipe face/object inference,
Laplacian blur) run here on their own timers, never on the event path.
"""
from __future__ import annotations
import threading
import time

from .focus import DEFAULT_CLASSES, active_window, is_reader_focused


class ContextPoller(threading.Thread):
    def __init__(self, grabber, *, classes=DEFAULT_CLASSES,
                 title_contains: str | None = None, face_enabled: bool = True,
                 object_veto: bool = True, object_threshold: float = 0.4,
                 face_interval: float = 0.4, focus_interval: float = 0.5,
                 blur_interval: float = 0.25, object_interval: float = 0.5):
        super().__init__(name="context-poller", daemon=True)
        self._grabber = grabber
        self._classes = tuple(classes) if classes else DEFAULT_CLASSES
        self._title_contains = title_contains or None
        self._face_enabled = face_enabled
        self._object_veto = object_veto
        self._object_threshold = object_threshold
        self._face_interval = face_interval
        self._focus_interval = focus_interval
        self._blur_interval = blur_interval
        self._object_interval = object_interval
        self._lock = threading.Lock()
        self._snap = {
            "focused": False, "focus_cls": "", "focus_title": "",
            "focus_backend": "unknown", "face_bbox": None,
            "blur": 100.0, "luma": 255.0, "object_mass": 0.0, "error": "",
        }
        self._hand_bbox = None
        self._face = None
        self._object = None
        self._face_failed = False
        self._object_failed = False
        self._stop = threading.Event()
        self._t0 = time.monotonic()

    def set_hand_bbox(self, bbox):
        with self._lock:
            self._hand_bbox = bbox

    def snapshot(self) -> dict:
        with self._lock:
            return dict(self._snap)

    def stop(self):
        self._stop.set()

    def run(self):
        import cv2
        last_seq = -1
        t_blur = t_face = t_focus = t_obj = 0.0
        opencv_ts = 0.0
        while not self._stop.is_set():
            frame, seq, _ = self._grabber.wait_new(last_seq, timeout=0.1)
            if frame is None:
                if seq == last_seq:
                    time.sleep(0.02)
                last_seq = seq
                continue
            last_seq = seq
            now = time.monotonic()
            updates: dict = {}
            if now - t_blur >= self._blur_interval:
                t_blur = now
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                updates["luma"] = float(gray.mean())
                updates["blur"] = float(cv2.Laplacian(gray, cv2.CV_64F).var())
            if self._face_enabled and now - t_face >= self._face_interval:
                t_face = now
                if not self._face_failed:
                    try:
                        if self._face is None:
                            from .presence import FaceDetector
                            self._face = FaceDetector()
                        opencv_ts = max(opencv_ts + 1.0, (now - self._t0) * 1000.0)
                        boxes = self._face.detect(frame, int(opencv_ts))
                        updates["face_bbox"] = boxes[0] if boxes else None
                    except Exception as e:  # fail open, keep other context
                        self._face_failed = True
                        updates["face_bbox"] = None
                        updates["error"] = f"face: {e}"
            if now - t_focus >= self._focus_interval:
                t_focus = now
                try:
                    info = active_window()
                    focused = bool(info.cls) and is_reader_focused(
                        self._classes, self._title_contains, info)
                    updates.update(
                        focused=focused, focus_cls=info.cls,
                        focus_title=info.title, focus_backend=info.backend)
                except Exception as e:
                    updates.update(focused=False, error=f"focus: {e}")
            if self._object_veto and now - t_obj >= self._object_interval:
                t_obj = now
                with self._lock:
                    hb = self._hand_bbox
                if hb and not self._object_failed:
                    try:
                        if self._object is None:
                            from .object_detector import ObjectDetector
                            self._object = ObjectDetector(
                                score_threshold=self._object_threshold)
                        from .object_detector import hand_object_mass
                        dets = self._object.detect(frame)
                        updates["object_mass"] = hand_object_mass(hb, dets)
                    except Exception as e:
                        self._object_failed = True
                        updates["object_mass"] = 0.0
                        updates["error"] = f"object: {e}"
                elif not hb:
                    updates["object_mass"] = 0.0
            if updates:
                with self._lock:
                    self._snap.update(updates)
        for det in (self._face, self._object):
            try:
                if det is not None:
                    det.close()
            except Exception:
                pass
