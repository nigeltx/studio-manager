"""Grabbing a pattern off the Syntakt as a kit (1.17, Nigel 1 Dec 2026: "I need the ability to make a pattern
on the Syntakt and grab it as a kit"), and refreshing a kit that has drifted from what the synth has."""
from __future__ import annotations

import os

import pytest
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from sm.kits.library import kits as K
from sm.kits.library import layout as L
from sm.kits.library import recipe as R
from tests.kits.test_kits import FakeSyntakt, REAL_KIT

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A05 = open(os.path.join(HERE, "data", "syntakt_a05_kit.syx"), "rb").read()


@pytest.fixture(scope="module")
def app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


# ---------------------------------------------------------------- reading what's selected
def test_reading_what_is_selected_sends_nothing_first():
    """The pattern you are looking at is the one that is read, and the Syntakt is left exactly as it was."""
    dev = FakeSyntakt()
    read = K.read_selected(dev)
    assert all(not isinstance(m, list) for m in dev.sent)     # no program change: only the two requests
    assert read["slot"] == "A01" and len(read["sounds"]) == 12


def test_the_reply_says_which_slot_it_came_from():
    assert K.slot_of(K.position_of(REAL_KIT)) == "A01"
    assert K.slot_of(K.position_of(A05)) == "A05"
    assert K.slot_of(0) == "A01" and K.slot_of(127) == "H16" and K.slot_of(16) == "B01"
    for bad in (-1, 128, 999):
        with pytest.raises(ValueError):
            K.slot_of(bad)
    with pytest.raises(K.KitReadError):
        K.position_of(b"\xf0\x01\xf7")


def test_a_free_slot_is_found_for_a_grab_onto_a_taken_one(tmp_path):
    root = str(tmp_path / "Kits")
    K.seed(root)                                              # A01-A06 and B01 are taken
    here = K.scan(root)
    assert K.first_free_slot(here) == "H01"                   # the audition bank first
    full = [K.Kit(f"H{n:02d}", f"k{n}") for n in range(1, 17)]
    assert K.first_free_slot(here + full) == "A07"


# ---------------------------------------------------------------- keeping it
def test_grabbing_writes_a_kit_you_can_send_again(app, tmp_path, monkeypatch):
    from sm.kits.ui import grab as G
    root = str(tmp_path / "Kits")
    L.make_library(root)

    def answer(self):
        self.name.setText("Warehouse")
        self.family.setCurrentIndex(self.family.findData("P"))
        self.genre.setCurrentIndex(self.genre.findData("PC"))
        return QDialog.Accepted

    monkeypatch.setattr(G.GrabDialog, "exec", answer)
    kit = G.grab(FakeSyntakt(), root, songs=[("PG04", "PG04 Ember Gate")])
    assert kit is not None and kit.name == "Warehouse" and kit.slot == "A01"
    assert kit.code == "PC" and kit.kind == "user" and kit.kid == "PCSY001"
    assert os.path.isdir(os.path.join(L.user_dir(root, "syntakt"), "A01 Warehouse"))
    assert os.path.isdir(os.path.join(kit.folder, "Read"))    # what the synth said is kept as well

    found = K.scan(root)
    again = next(k for k in found if k.kid == kit.kid)
    assert len(again.tracks) == 12
    # and it is a kit the app can send back — the path Send kit uses, not the by-hand control changes
    pattern = open(os.path.join(HERE, "data", "syntakt_pattern_68.syx"), "rb").read()
    out, notes = R.build(K.unpack7(pattern[10:-5]), again)
    assert out and not notes


def test_grabbing_into_a_song(app, tmp_path, monkeypatch):
    from sm.kits.ui import grab as G
    root = str(tmp_path / "Kits")
    L.make_library(root)

    def answer(self):
        self.name.setText("PG04 Kit")
        self.where.setCurrentIndex(self.where.findText("PG04 Ember Gate — the song's own kit"))
        return QDialog.Accepted

    monkeypatch.setattr(G.GrabDialog, "exec", answer)
    kit = G.grab(FakeSyntakt(), root, songs=[("PG04", "PG04 Ember Gate")])
    assert kit.kind == "songs" and kit.who == "PG04"
    assert os.path.isdir(os.path.join(L.songs_dir(root, "syntakt", "PG04"), "A01 PG04 Kit"))


def test_a_grab_onto_a_slot_already_used_moves_to_a_free_one(app, tmp_path, monkeypatch):
    from sm.kits.ui import grab as G
    root = str(tmp_path / "Kits")
    K.seed(root)                                              # A01 is the Psydub kit
    monkeypatch.setattr(G.GrabDialog, "exec", lambda self: QDialog.Accepted)
    kit = G.grab(FakeSyntakt(), root)
    assert kit.slot == "H01"                                  # not on top of A01 Psydub
    assert len([k for k in K.scan(root) if k.slot == "A01"]) == 1


def test_saying_no_writes_nothing(app, tmp_path, monkeypatch):
    from sm.kits.ui import grab as G
    root = str(tmp_path / "Kits")
    L.make_library(root)
    monkeypatch.setattr(G.GrabDialog, "exec", lambda self: QDialog.Rejected)
    assert G.grab(FakeSyntakt(), root) is None
    assert K.scan(root) == []


def test_the_syntakt_not_answering_is_said_plainly(app, tmp_path):
    from sm.kits.ui import grab as G
    root = str(tmp_path / "Kits")
    L.make_library(root)
    with pytest.raises(K.KitReadError, match="didn't answer"):
        G.grab(FakeSyntakt(reply=None), root)


# ---------------------------------------------------------------- refreshing one that drifted
def test_get_from_syntakt_offers_what_changed(app, tmp_path, monkeypatch):
    """A kit tweaked on the synth no longer matches its kit.json; the page says what changed and can take it."""
    from sm.kits.ui.main_window import MainWindow
    for n in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, n, staticmethod(lambda *a, **k: QMessageBox.Ok))
    root = str(tmp_path / "Kits")
    w = MainWindow(root)
    w.scan()
    kit = next(k for k in w.kits if k.slot == "A01")
    before = [dict(t) for t in kit.tracks]
    w.show_kit(kit)
    kv = w.view

    shown = {}
    monkeypatch.setattr(QMessageBox, "exec", lambda self: shown.update(
        {"text": self.text(), "detail": self.detailedText(),
         "buttons": [b.text() for b in self.buttons()]}) or 0)
    monkeypatch.setattr(QMessageBox, "clickedButton", lambda self: self.buttons()[0])   # "Update the kit"

    class Drv:
        channel = 14
        dev = FakeSyntakt(reply=A05)                          # the synth has A05's sounds, not A01's

    class Sess:
        drivers = {"syntakt": Drv()}
        def ready(self, k): return True
        def log(self, t): pass

    kv.session = Sess()
    kv.get()
    assert "not what the kit says" in shown["text"] and "→" in shown["detail"]
    assert "Update the kit" in shown["buttons"][0]
    after = next(k for k in K.scan(root) if k.kid == kit.kid)
    assert [t["machine"] for t in after.tracks] != [t["machine"] for t in before]
    assert "updated from the Syntakt" in kv.status.text()
    w.deleteLater()
