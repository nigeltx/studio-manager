"""The watchdog that says where the app is when it stops (1.18.4).

Written because the Samples scan stopped dead on one song three times running with nothing in the log at
all, and reading the source produced two wrong guesses. It must do three things: report when no beat
arrives, stay quiet when beats do arrive, and never get in the way of the work it watches.
"""
from __future__ import annotations

import logging
import threading
import time

from sm import stuck


def test_it_reports_when_nothing_happens(caplog):
    with caplog.at_level(logging.ERROR, logger="sm.stuck"):
        with stuck.Watchdog("The test", seconds=0.05) as dog:
            dog.beat("SONGS/HT01.XML")
            time.sleep(0.4)
    assert "has not moved" in caplog.text
    assert "SONGS/HT01.XML" in caplog.text, "it should say what was last being worked on"
    assert "test_it_reports_when_nothing_happens" in caplog.text, "and name the line each thread sits on"


def test_it_stays_quiet_while_work_is_happening(caplog):
    with caplog.at_level(logging.ERROR, logger="sm.stuck"):
        with stuck.Watchdog("The test", seconds=0.3) as dog:
            for _ in range(8):
                dog.beat()
                time.sleep(0.05)
    assert caplog.text == ""


def test_it_reports_once_not_over_and_over(caplog):
    with caplog.at_level(logging.ERROR, logger="sm.stuck"):
        with stuck.Watchdog("The test", seconds=0.05):
            time.sleep(0.5)
    assert caplog.text.count("has not moved") == 1


def test_stopping_ends_the_thread():
    before = threading.active_count()
    dog = stuck.Watchdog("The test", seconds=5).start()
    dog.stop()
    dog._thread.join(timeout=2)
    assert not dog._thread.is_alive()
    assert threading.active_count() <= before + 1


def test_the_stacks_name_the_threads():
    out = stuck.stacks()
    assert "MainThread" in out and "test_the_stacks_name_the_threads" in out
    assert "watchdog" not in out, "the watchdog's own stack is noise"


def test_a_broken_logger_cannot_break_the_work(monkeypatch):
    """A watchdog must never be the reason something fails."""
    monkeypatch.setattr(stuck, "stacks", lambda: 1 / 0)
    with stuck.Watchdog("The test", seconds=0.05):
        time.sleep(0.3)      # must not raise anywhere


# ---------------------------------------------------------------- watching the window (1.18.5)
def test_the_ui_pulse_reports_a_frozen_window(caplog):
    """The case the Watchdog above cannot see: the work is fine and the WINDOW has stopped."""
    pulse = stuck.UiPulse(seconds=0.1)
    pulse.last = time.time() - 5            # as if the UI thread had not run its timer for five seconds
    with caplog.at_level(logging.ERROR, logger="sm.stuck"):
        threading.Thread(target=pulse._watch, daemon=True).start()
        time.sleep(1.4)
        pulse.stop()
    assert "has not answered" in caplog.text
    assert "MainThread" in caplog.text, "the window's own stack is the whole point"


def test_the_ui_pulse_is_quiet_while_the_window_answers(caplog):
    pulse = stuck.UiPulse(seconds=2.0)
    with caplog.at_level(logging.ERROR, logger="sm.stuck"):
        threading.Thread(target=pulse._watch, daemon=True).start()
        for _ in range(6):
            pulse._tick()
            time.sleep(0.2)
        pulse.stop()
    assert caplog.text == ""


def test_it_says_when_the_window_comes_back(caplog):
    pulse = stuck.UiPulse(seconds=0.1)
    pulse.reported = True
    with caplog.at_level(logging.ERROR, logger="sm.stuck"):
        pulse._tick()
    assert "answering again" in caplog.text
    assert pulse.reported is False
