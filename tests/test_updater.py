"""The self-update (1.14.1, Nigel 1 Dec 2026: "When I updated it crashed").

What went wrong: the app started Setup and quit in the same breath. Windows can't replace an executable that is
still running, so Setup replaced some files, gave up on the rest and never brought the app back — and nothing
said so. The next start was still the old version, with a half-written program folder and a log that showed no
sign of the new one having run at all.

Two fixes, one test each: Setup is given a moment to start after we are gone, and the app remembers what the
update was meant to make it so the next start can say plainly that it didn't take.
"""
from __future__ import annotations

import os

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox, QWidget

from sm import updater


@pytest.fixture(scope="module")
def app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


def test_setup_is_started_after_we_are_gone_and_writes_a_log(monkeypatch, tmp_path):
    """The installer must not start while we are still running — that is the race that lost the update."""
    seen = {}

    def fake_popen(cmd, **kw):
        seen["cmd"] = cmd
        seen["kw"] = kw
        return object()

    monkeypatch.setattr(updater.sys, "platform", "win32")
    monkeypatch.setattr(updater.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(updater.subprocess, "DETACHED_PROCESS", 8, raising=False)
    monkeypatch.setattr(updater.subprocess, "CREATE_NEW_PROCESS_GROUP", 512, raising=False)
    setup = str(tmp_path / "StudioManager-Setup-1.14.1.exe")
    log = updater.run_installer(setup, wait=2)
    cmd = seen["cmd"]
    assert isinstance(cmd, str) and cmd.startswith("cmd /c ping")          # waits first, then runs Setup
    assert setup in cmd and "/SILENT" in cmd and "/CLOSEAPPLICATIONS" in cmd
    assert log and f"/LOG={log}" in cmd and log.endswith("setup.log")      # and leaves a record to read after
    assert seen["kw"]["creationflags"] == 8 | 512


def test_a_silent_update_that_did_not_take_is_said_plainly(app, monkeypatch, tmp_path):
    """The heart of it: next start, still the old version — the app tells you, and offers the installer."""
    store = {}
    win = QWidget()
    m = updater.UpdateManager(win, "Studio Manager", "nigeltx/studio-manager", "StudioManager-Setup-",
                              "1.13.1", store.get, store.__setitem__)
    setup = tmp_path / "StudioManager-Setup-1.14.0.exe"
    setup.write_bytes(b"MZ")
    store["update_pending"] = f"1.14.0|{setup}"

    shown = {}
    opened = []

    def fake_exec(self):
        shown["text"] = self.text()
        shown["buttons"] = [b.text() for b in self.buttons()]
        self.setClickedButtonForTest = None
        return 0

    monkeypatch.setattr(QMessageBox, "exec", fake_exec)
    monkeypatch.setattr(QMessageBox, "clickedButton", lambda self: None)
    monkeypatch.setattr(os, "startfile", lambda p: opened.append(p), raising=False)
    m.check_last_update()
    assert "didn't finish" in shown["text"] and "1.14.0" in shown["text"] and "1.13.1" in shown["text"]
    assert "Run the installer" in shown["buttons"]
    assert store["update_pending"] == ""                 # asked once, not every start from now on
    win.deleteLater()


def test_an_update_that_worked_says_nothing(app, monkeypatch, tmp_path):
    store = {"update_pending": "1.14.0|" + str(tmp_path / "setup.exe")}
    win = QWidget()
    m = updater.UpdateManager(win, "Studio Manager", "nigeltx/studio-manager", "StudioManager-Setup-",
                              "1.14.0", store.get, store.__setitem__)        # we are the version it wanted
    called = []
    monkeypatch.setattr(QMessageBox, "exec", lambda self: called.append(1))
    m.check_last_update()
    assert not called and store["update_pending"] == ""
    win.deleteLater()


def test_nothing_pending_asks_nothing(app, monkeypatch):
    win = QWidget()
    m = updater.UpdateManager(win, "Studio Manager", "nigeltx/studio-manager", "StudioManager-Setup-",
                              "1.14.0", {}.get, lambda k, v: None)
    called = []
    monkeypatch.setattr(QMessageBox, "exec", lambda self: called.append(1))
    m.check_last_update()
    assert not called
    win.deleteLater()
