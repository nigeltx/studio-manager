"""Request a patch and the Sub 37 patch page (1.10, spec 20.4 and 20.6), driven offscreen."""
from __future__ import annotations

import json
import os

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from sm.patches.library import patchrequest as request
from sm.patches.library import sub37 as S
from sm.patches.library import sub37send as W
from sm.patches.library.formats import S37_BUFFER, S37_PRESET, split_sysex
from sm.patches.ui.sub37_ui import RequestPatchDialog, Sub37Page

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def presets():
    with open(os.path.join(HERE, "data", "sub37_presets.syx"), "rb") as fh:
        return split_sysex(fh.read())


class FakeDev:
    def __init__(self, playing):
        self.buffer = S.data_of(playing)
        self.presets = {}
        self.selected = None
        self.sent = []

    def send(self, msg):
        m = bytes(msg)
        self.sent.append(m)
        if len(m) == 756 and m[3] == S37_PRESET:
            self.presets[(m[5] << 7) | m[6]] = S.data_of(m)
        elif len(m) == 756 and m[3] == S37_BUFFER:
            self.buffer = S.data_of(m)

    def request(self, msg, test, timeout=2.0):
        return S.message(self.buffer, S37_BUFFER) if bytes(msg) == W.REQ_BUFFER else None


class FakeSession:
    def __init__(self, dev=None):
        self.dev = dev

    def device(self, synth):
        return self.dev if synth == "sub37" else None


def write_recipe(tmp_path, **over):
    d = {"format": "studio-manager-patch", "schema": 1, "id": "BS219", "name": "Tar Pit", "synth": "sub37",
         "type": "bass", "revision": 1, "for": "a 145 BPM goa bass that leaves room for the kick",
         "values": {"Filter Cutoff": 4200, "Filter Resonance": 2600, "A EG Decay": 2600}}
    d.update(over)
    p = tmp_path / "BS219 Tar Pit.patch.json"
    p.write_text(json.dumps(d), encoding="utf-8")
    return str(p)


# ---------------------------------------------------------------- Request a patch

def test_the_request_names_the_next_free_id(app):
    d = RequestPatchDialog(None, next_id=lambda t: "BS219", songs=[("PG04", "PG04 Ember Gate")])
    d.character.setText("dark, rubbery")
    text = d.out.toPlainText()
    assert "Use ID BS219." in text and "Character: dark, rubbery" in text
    assert "Sources\\AI\\Claude" in text                      # the AI source, not a side door
    d.deleteLater()


def test_the_request_wired_to_a_real_database(app, tmp_path):
    """1.12.1: the same wiring MainWindow uses — the real ids.next_free, not a stub. 1.12.0's Request a patch
    crashed here and the stubs above could not see it, so every type the combo offers is asked for real."""
    from sm.patches.library import ids
    from sm.patches.library.db import DB
    from sm.patches.library import ptypes
    db = DB(str(tmp_path / "l.db"))
    d = RequestPatchDialog(None, next_id=lambda t: ids.next_free(db, t), songs=[])
    for i in range(d.type.count()):
        d.type.setCurrentIndex(i)
        name = d.type.currentText()
        want = ids.CODES.get(name, ids.CODES[ptypes.UNKNOWN])
        assert f"Use ID {want}001." in d.out.toPlainText(), name
    d.deleteLater()
    db.con.close()


def test_a_request_for_a_song_goes_to_the_song_folder(app):
    d = RequestPatchDialog(None, next_id=lambda t: "BS219", songs=[("PG04", "PG04 Ember Gate")])
    d.song.setCurrentIndex(1)
    text = d.out.toPlainText()
    assert "For song PG04" in text and "Songs\\PG04" in text
    d.deleteLater()


def test_a_revision_keeps_its_id(app):
    d = RequestPatchDialog(None, next_id=lambda t: "BS220", patches=["BS219 Tar Pit"])
    d.kind.setCurrentIndex(1)
    text = d.out.toPlainText()
    assert "revise" in text.lower() and "Keep its ID" in text and "BS220" not in text
    d.deleteLater()


def test_the_slot_is_named_the_way_the_synth_names_it(app):
    d = RequestPatchDialog(None, next_id=lambda t: "BS219")
    d.slot.setCurrentIndex(1 + 255)
    assert "preset 16-16 selected" in d.out.toPlainText()
    d.deleteLater()


# ---------------------------------------------------------------- the page

def test_the_page_shows_what_the_recipe_sets(app, tmp_path, presets):
    page = Sub37Page(FakeSession(FakeDev(presets[1])))
    page.show_recipe(write_recipe(tmp_path))
    assert "BS219 Tar Pit" in page.title.text()
    assert "3 parameters set" in page.sub.text()
    assert page.table.rowCount() == 3
    assert page.build_btn.isEnabled()
    page.deleteLater()


def test_a_recipe_that_will_not_build_says_so_and_the_button_is_off(app, tmp_path, presets):
    page = Sub37Page(FakeSession(FakeDev(presets[1])))
    page.show_recipe(write_recipe(tmp_path, values={"Wobble Depth": 7}))
    assert "won't build" in page.note.text() and "Wobble Depth" in page.note.text()
    assert not page.build_btn.isEnabled()
    page.deleteLater()


def test_what_is_in_the_slot_is_named_before_anything_is_written(app, tmp_path, presets):
    page = Sub37Page(FakeSession(FakeDev(presets[1])))
    page.show_recipe(write_recipe(tmp_path))
    page.read_slot()
    assert "BRASH B@SS" in page.note.text() and "stop here" in page.note.text()
    page.deleteLater()


def test_audition_stores_nothing(app, tmp_path, presets):
    dev = FakeDev(presets[1])
    page = Sub37Page(FakeSession(dev))
    page.show_recipe(write_recipe(tmp_path))
    page.audition()
    assert dev.presets == {} and "Nothing has been stored" in page.note.text()
    assert S.name_get(dev.buffer) == "Tar Pit"
    page.deleteLater()


def test_build_asks_first_and_a_no_writes_nothing(app, tmp_path, presets, monkeypatch):
    dev = FakeDev(presets[1])
    page = Sub37Page(FakeSession(dev))
    page.show_recipe(write_recipe(tmp_path))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Cancel))
    page.build()
    assert dev.presets == {} and page.last is None
    page.deleteLater()


def test_build_stores_into_the_slot_and_reads_it_back(app, tmp_path, presets, monkeypatch):
    dev = FakeDev(presets[1])
    page = Sub37Page(FakeSession(dev))
    page.show_recipe(write_recipe(tmp_path))
    page.slot.setCurrentIndex(255)
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Ok))
    page.build()
    assert 255 in dev.presets
    assert S.name_get(dev.presets[255]) == "Tar Pit"
    assert "read back byte for byte" in page.note.text()
    assert page.back_btn.isEnabled() and page.check_btn.isEnabled()
    page.deleteLater()


def test_put_it_back_restores_the_sound_that_was_there(app, tmp_path, presets, monkeypatch):
    dev = FakeDev(presets[1])
    page = Sub37Page(FakeSession(dev))
    page.show_recipe(write_recipe(tmp_path))
    page.slot.setCurrentIndex(255)
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Ok))
    page.build()
    page.put_back()
    assert S.name_get(dev.presets[255]) == "BRASH B@SS"
    assert "is back in preset 16-16" in page.note.text()
    assert not page.back_btn.isEnabled()
    page.deleteLater()


def test_a_synth_that_is_not_there_is_said_so(app, tmp_path, presets, monkeypatch):
    page = Sub37Page(FakeSession(None))
    page.show_recipe(write_recipe(tmp_path))
    seen = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: seen.append(a)))
    page.build()
    assert seen and page.last is None
    page.deleteLater()


def test_the_page_looks_right(app, tmp_path, presets):
    """Offscreen screenshot, so the layout is looked at rather than assumed (repo rule)."""
    page = Sub37Page(FakeSession(FakeDev(presets[1])))
    page.resize(900, 520)
    page.show_recipe(write_recipe(tmp_path))
    page.show()
    app.processEvents()
    out = tmp_path / "sub37_page.png"
    assert page.grab().save(str(out))
    assert out.stat().st_size > 3000
    page.deleteLater()


# ---------------------------------------------------------------- the bool Qt hands a slot

def test_the_dialog_survives_the_bool_qt_hands_a_slot(app):
    """1.11.1: Request a patch… failed on the installed app with "setCurrentText called with (bool)".

    QAction.triggered hands a bool — whether the action is checked — to any slot that will take one, so
    request_patch(ptype="Bass") got False as the patch type. The wiring is a lambda now, and the dialog
    shrugs off a bad type as well, because one of those two can always be got wrong again."""
    for bad in (False, True, None, 0):
        d = RequestPatchDialog(None, next_id=lambda t: "BS219", ptype=bad)
        assert d.type.currentText() in request.TYPES
        assert "Use ID BS219." in d.out.toPlainText()
        d.deleteLater()


def test_a_type_it_knows_is_used(app):
    d = RequestPatchDialog(None, next_id=lambda t: "BS219", ptype="Pad")
    assert d.type.currentText() == "Pad"
    d.deleteLater()
