"""Supervisor, background camera grabber, camera monitor."""
from __future__ import annotations
import multiprocessing as mp
import threading
import time


def run_supervised(target, *args, max_restarts: int = 20,
                   base_delay: float = 2.0):
    restarts = 0
    delay = base_delay
    while restarts <= max_restarts:
        proc = mp.Process(target=target, args=args, daemon=True)
        proc.start()
        try:
            proc.join()
        except KeyboardInterrupt:
            proc.terminate()
            proc.join(timeout=2.0)
            return 0
        code = proc.exitcode
        if code == 0:
            return code
        restarts += 1
        time.sleep(min(delay, 30))
        delay *= 2
    return 1


class CameraMonitor:
    """Counts consecutive grab failures; re-enumerate /dev/video*."""

    def __init__(self, fail_limit: int = 30):
        self.fail_limit = fail_limit
        self.fails = 0

    def note(self, ok: bool) -> str:
        if ok:
            self.fails = 0
            return "ok"
        self.fails += 1
        if self.fails >= self.fail_limit:
            self.fails = 0
            return "reopen"
        return "retry"


class FrameGrabber:
    """Capture thread: keeps only the newest flipped frame + seq/epoch.

    Blocking camera reads never stall inference or the focus poller.
    Frames are published under a condition; consumers copy on read.
    """

    def __init__(self, camera: int = 0, width: int = 640, height: int = 480,
                 cap_factory=None, fail_limit: int = 30):
        self.camera = camera
        self.width = width
        self.height = height
        self._cap_factory = cap_factory
        self._monitor = CameraMonitor(fail_limit)
        self._cond = threading.Condition()
        self._frame = None
        self._seq = 0
        self._epoch = 0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def _open(self):
        if self._cap_factory is not None:
            return self._cap_factory(self.camera)
        import cv2
        cap = cv2.VideoCapture(self.camera)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        return cap

    def _release(self, cap):
        try:
            if cap is not None:
                cap.release()
        except Exception:
            pass

    def start(self):
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="frame-grabber",
                                        daemon=True)
        self._thread.start()

    def _run(self):
        import cv2
        cap = self._open()
        try:
            while not self._stop.is_set():
                ok, frame = cap.read()
                if self._monitor.note(ok) == "reopen":
                    self._release(cap)
                    with self._cond:
                        self._epoch += 1
                        self._frame = None
                        self._cond.notify_all()
                    time.sleep(0.5)
                    cap = self._open()
                    continue
                if not ok or frame is None:
                    time.sleep(0.05)
                    continue
                frame = cv2.flip(frame, 1)
                with self._cond:
                    self._frame = frame
                    self._seq += 1
                    self._cond.notify_all()
        finally:
            self._release(cap)

    def latest(self):
        with self._cond:
            if self._frame is None:
                return None, self._seq, self._epoch
            return self._frame.copy(), self._seq, self._epoch

    def wait_new(self, last_seq: int, timeout: float = 0.5):
        with self._cond:
            self._cond.wait_for(
                lambda: self._seq != last_seq or self._stop.is_set(),
                timeout=timeout)
            if self._frame is None or self._seq == last_seq:
                return None, self._seq, self._epoch
            return self._frame.copy(), self._seq, self._epoch

    def stop(self):
        self._stop.set()
        with self._cond:
            self._cond.notify_all()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
