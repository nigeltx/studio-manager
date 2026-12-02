"""Say where the app is when it stops getting on with something (1.18.4).

Nigel reported the Samples scan stuck on one song three times running (2 Dec 2026). Each time the log said
nothing at all: no error, no crash, no slow read — the job was alive and the screen simply stopped moving.
Reasoning about which lock or which loop it might be got the first two guesses wrong, so this asks the
program itself. A Watchdog is given a beat each time real work happens; if no beat arrives for `seconds` it
writes every thread's stack into the log, once. That names the exact line each thread is sitting on, which
is the thing no amount of reading the source can tell you.

It never interrupts anything and never raises into the work it is watching: the worst it can do is add some
lines to the log.
"""
from __future__ import annotations

import logging
import sys
import threading
import time
import traceback

log = logging.getLogger("sm.stuck")

PATIENCE = 30.0          # seconds of no progress before the app is asked where it is


class Watchdog:
    """Call beat() as work proceeds. Use as a context manager, or start()/stop()."""

    def __init__(self, what: str, seconds: float = PATIENCE):
        self.what, self.seconds = what, seconds
        self._beat = threading.Event()
        self._over = threading.Event()
        self._thread: threading.Thread | None = None
        self.reported = False
        self.where = ""          # what was last being worked on, for the log

    def beat(self, where: str = "") -> None:
        if where:
            self.where = where
        self._beat.set()

    def start(self) -> "Watchdog":
        self._thread = threading.Thread(target=self._watch, name="watchdog", daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self._over.set()
        self._beat.set()

    def __enter__(self):
        return self.start()

    def __exit__(self, *_):
        self.stop()
        return False

    def _watch(self) -> None:
        while not self._over.is_set():
            self._beat.clear()
            if self._beat.wait(self.seconds):
                continue                      # work is happening
            if self._over.is_set() or self.reported:
                continue
            self.reported = True
            try:
                log.error("%s has not moved for %.0f seconds%s. Where every thread is:\n%s",
                          self.what, self.seconds,
                          f" (last: {self.where})" if self.where else "", stacks())
            except Exception:                 # noqa: BLE001 — a watchdog must never make things worse
                pass


def stacks() -> str:
    """Every thread's stack, named, as text."""
    names = {t.ident: t.name for t in threading.enumerate()}
    out = []
    for ident, frame in sys._current_frames().items():
        if names.get(ident) == "watchdog":
            continue
        out.append(f"--- {names.get(ident, '?')} ({ident}) ---")
        out.extend(line.rstrip() for line in traceback.format_stack(frame))
    return "\n".join(out)


class UiPulse:
    """Watch the window from outside it, and say where it is when it stops answering (1.18.5).

    The Watchdog above watches a piece of work and is beaten by the thread doing it. That is no use when the
    work is going fine and it is the WINDOW that has died: the beats keep coming and nothing is reported,
    which is exactly what happened on 2 Dec 2026 — Nigel's window was frozen solid while the card scan was
    getting on with it quite happily, so the only thing on screen was whichever file name had been painted
    last.

    So this is the other way round. A timer on the UI thread marks the time once a second; an ordinary thread
    checks that mark. If the UI thread has not managed to run its timer for `seconds`, every thread's stack
    goes into the log — including the UI thread's, which names the exact line the window is stuck on. It is
    left running for the life of the app: it costs one timer tick a second and says nothing at all unless
    something is wrong.
    """

    def __init__(self, seconds: float = 10.0, every_ms: int = 1000):
        self.seconds, self.every_ms = seconds, every_ms
        self.last = time.time()
        self.reported = False
        self._timer = None
        self._over = threading.Event()

    def start(self) -> "UiPulse":
        from PySide6.QtCore import QTimer
        self._timer = QTimer()
        self._timer.timeout.connect(self._tick)
        self._timer.start(self.every_ms)
        threading.Thread(target=self._watch, name="watchdog", daemon=True).start()
        return self

    def stop(self) -> None:
        self._over.set()

    def _tick(self) -> None:
        self.last = time.time()
        if self.reported:
            log.error("The window is answering again (it was stuck for a while above).")
            self.reported = False

    def _watch(self) -> None:
        while not self._over.wait(1.0):
            late = time.time() - self.last
            if late < self.seconds or self.reported:
                continue
            self.reported = True
            try:
                log.error("The window has not answered for %.0f seconds. Where every thread is:\n%s",
                          late, stacks())
            except Exception:            # noqa: BLE001 — a watchdog must never make things worse
                pass
