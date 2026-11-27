"""Supervisor: inference runs in a child process; native crash or
camera loss restarts it with backoff. Systemd provides the outer loop.
"""
from __future__ import annotations
import multiprocessing as mp
import time


def run_supervised(target, *args, max_restarts: int = 20,
                   base_delay: float = 2.0):
    restarts = 0
    delay = base_delay
    while restarts <= max_restarts:
        proc = mp.Process(target=target, args=args)
        proc.start()
        proc.join()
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
