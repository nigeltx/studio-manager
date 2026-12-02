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
