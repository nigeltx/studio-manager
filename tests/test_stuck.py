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


# ------------------------------------------------- the dump that works when Python itself is wedged (1.18.6)
def test_the_native_dump_file_is_opened_and_armed(tmp_path, monkeypatch):
    import faulthandler

    monkeypatch.setattr("sm.logs.log_dir", lambda: str(tmp_path))
    armed = []
    monkeypatch.setattr(faulthandler, "dump_traceback_later",
                        lambda t, repeat=False, file=None, exit=False: armed.append((t, file)))
    monkeypatch.setattr(faulthandler, "cancel_dump_traceback_later", lambda: None)
    pulse = stuck.UiPulse(seconds=12.0)
    pulse._open_dump()
    pulse._renew()
    assert (tmp_path / "frozen.txt").exists(), "it must write beside sm.log"
    assert armed and armed[0][0] == 12.0, "and arm the native timer for that long"


def test_each_tick_pushes_the_native_timer_back(tmp_path, monkeypatch):
    """Otherwise it would fire every time regardless, which is noise rather than a diagnosis."""
    import faulthandler

    monkeypatch.setattr("sm.logs.log_dir", lambda: str(tmp_path))
    calls = {"armed": 0, "cancelled": 0}
    monkeypatch.setattr(faulthandler, "dump_traceback_later",
                        lambda t, repeat=False, file=None, exit=False: calls.__setitem__("armed", calls["armed"] + 1))
    monkeypatch.setattr(faulthandler, "cancel_dump_traceback_later",
                        lambda: calls.__setitem__("cancelled", calls["cancelled"] + 1))
    pulse = stuck.UiPulse(seconds=12.0)
    pulse._open_dump()
    for _ in range(4):
        pulse._tick()
    assert calls["armed"] == 4 and calls["cancelled"] == 4


def test_a_diagnostic_that_cannot_start_never_stops_the_app(monkeypatch):
    monkeypatch.setattr("sm.logs.log_dir", lambda: "/definitely/not/a/folder")
    pulse = stuck.UiPulse()
    pulse._open_dump()           # must not raise
    assert pulse._dump is None
    pulse._renew()               # and must do nothing rather than blow up
    pulse.stop()


def test_faulthandler_really_dumps_with_the_lock_held(tmp_path):
    """The claim the whole thing rests on, checked rather than assumed: while the interpreter's global lock is
    held inside one long C call, Python threads stop — and faulthandler still writes the stacks.

    math.factorial is used rather than a ctypes trick because it is one C call on every platform and takes the
    lock for its whole duration. The first try used ctypes.PyDLL(None).usleep, which does not exist on
    Windows and failed the build.
    """
    import math
    import faulthandler

    path = tmp_path / "frozen.txt"
    ticks = []

    def ticker():
        for _ in range(400):
            ticks.append(1)
            time.sleep(0.02)

    threading.Thread(target=ticker, daemon=True).start()
    time.sleep(0.2)
    with open(path, "w", encoding="utf-8") as f:
        faulthandler.dump_traceback_later(0.5, repeat=False, file=f, exit=False)
        before = len(ticks)
        math.factorial(600000)          # about two seconds, and the lock is held for all of it
        during = len(ticks) - before
        faulthandler.cancel_dump_traceback_later()
    assert during <= 3, f"the lock should have been held, but the Python thread ticked {during} times"
    assert "Timeout" in path.read_text(), "faulthandler must still have written the stacks"
