"""The window, offscreen: first open, Make song, a sound line, Read Deluge from a card, lists, song sheet."""
import os

import pytest
from PySide6.QtWidgets import QApplication

from tests.conftest import SONG_XML, make_studio


@pytest.fixture
def win(tmp_path):
    app = QApplication.instance() or QApplication([])
    from sm.settings import Settings
    from sm.ui.main_window import MainWindow
    root = make_studio(str(tmp_path / "Studio"))
    card = tmp_path / "card"
    (card / "SONGS").mkdir(parents=True)
    (card / "SAMPLES").mkdir()
    (card / "SONGS" / "PT01.XML").write_bytes(SONG_XML)
    (card / "SONGS" / "SONG001.XML").write_bytes(b"<song></song>")
    s = Settings.load()
    s.update({"studio_root": root, "first_run_done": True, "deluge": str(card), "update_check": "manual"})
    w = MainWindow(s)
    w.show()
    app.processEvents()
    yield w
    w.close()


def test_window_make_song_sound_and_read(win, tmp_path):
    from sm import deluge
    w = win
    assert w.studio and len(w.studio.sketches()) == 3
    w.current = ("sketch", "PT01")
    w._make_current()
    assert w.stack.currentIndex() == 2 and w.card.card.sid == "PT01"
    s = w.card.card
    s.sounds().append({"synth": "take5", "origin": "LD011", "role": "lead", "plays_in": ["drop"]})
    w._after_sounds(s)
    assert s.sounds()[0]["slot"] == [16, 14] and w.card.sounds.rowCount() == 1
    assert "Sub 15 · Pgm 13" in w.card.sounds.item(0, 6).text()
    files, how = deluge.read(w.settings["deluge"])
    w._deluge_read(files, how)
    assert [x["id"] for x in w.studio.song("PT01").samples()] == ["FX0040", "HO0046", ""]
    w.current = ("deluge",)
    w._show_current()
    assert w.dl_table.rowCount() == 2
    w.show_list("uses:LD011", "x")
    assert w.list.rowCount() == 1
    w.current = ("song", "PT01")
    w._show_current()
    w.grab().save(str(tmp_path / "card.png"))


def test_sound_dialog_plans_and_checks_slots(win):
    from sm.ui.dialogs import SoundDialog
    w = win
    s = w.studio.make_song("PG03")
    d = SoundDialog(w, w.studio, s)
    d.synth.setCurrentIndex(d.synth.findData("take5"))
    d.find.setText("choir")
    assert d.list.count() == 2                           # "— choose a patch" + PD003
    d.list.setCurrentRow(1)
    d.slot.setText("U16-16")
    assert "init" in d.note.text()
    d.slot.setText("U12-03")
    assert "Sub 11 · Pgm 2" in d.note.text()
    d._ok()
    assert d.line["origin"] == "PD003" and d.line["slot"] == [12, 3]


def test_song_sheet(win):
    from sm import sheet
    s = win.studio.make_song("PT01")
    p = sheet.write_pdf(s, win.studio)
    assert os.path.getsize(p) > 1000 and open(p, "rb").read(5) == b"%PDF-"
    assert b"/Trapped/False\n>>" in open(p, "rb").read(3000)


def test_set_programs_from_the_card(win, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from sm import deluge
    from tests.conftest import DATA
    w = win
    card = w.settings["deluge"]
    data = open(os.path.join(DATA, "real_pt01.XML"), "rb").read()
    with open(os.path.join(card, "SONGS", "PT01.XML"), "wb") as f:
        f.write(data)
    w.current = ("sketch", "PT01")
    w._make_current()
    s = w.card.card
    s.sounds().append({"synth": "take5", "origin": "LD011", "role": "lead", "plays_in": ["intro"]})
    w._after_sounds(s)
    files, how = deluge.read(card)
    w._deluge_read(files, how)
    assert w.card.set_prog.isEnabled()
    clicked = {}

    def fake_exec(box):
        clicked["text"] = box.informativeText()
        box.done(0)
        for b in box.buttons():
            if b.text() == "Write":
                box.clickedButton = lambda b=b: b
        return 0
    monkeypatch.setattr(QMessageBox, "exec", fake_exec)
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    w.set_programs()
    from PySide6.QtCore import QThreadPool
    from PySide6.QtWidgets import QApplication
    for _ in range(50):
        QThreadPool.globalInstance().waitForDone(100)
        QApplication.processEvents()
    assert "Sub 15 · Pgm 13" in clicked["text"]
    assert b'midiPGM="13"' in open(os.path.join(card, "SONGS", "PT01.XML"), "rb").read()
    assert not any("TAKE 5" in c for c in deluge.program_checks(w.studio.song("PT01")))


def test_prepare_song_from_the_card(win, tmp_path, monkeypatch):
    from PySide6.QtCore import QThreadPool
    from PySide6.QtWidgets import QApplication, QMessageBox
    from sm import prepare as P
    from tests.fake_synths import FakeSub37, FakeTake5
    from tests.test_prepare import T5, _setup
    w = win
    s, _ = _setup(w.studio, tmp_path)
    w._go_song(s.sid)
    t5 = FakeTake5(T5)
    real = P.make_plan
    monkeypatch.setattr(P, "make_plan", lambda card, studio: real(card, studio, {"take5": t5, "sub37": FakeSub37()}.get))
    shown = []

    def fake_exec(box):
        shown.append(box.informativeText())
        for b in box.buttons():
            if b.text() == "Write":
                box.clickedButton = lambda b=b: b
        return 0
    monkeypatch.setattr(QMessageBox, "exec", fake_exec)
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: shown.append(a[2] if len(a) > 2 else ""))
    w.prepare_song()
    for _ in range(60):
        QThreadPool.globalInstance().waitForDone(100)
        QApplication.processEvents()
    assert "PT01A" in shown[0] and any(x.startswith("Done.") for x in shown[1:])
    card = w.card.card
    assert w.card.sounds.item(0, 7).text().startswith("● on the synth")
    assert all(x.get("hash") for x in card.sounds() if x["synth"] in ("take5", "sub37"))
