"""The window, offscreen: first open, Make song, a sound line, Read Deluge from a card, lists, song sheet."""
import os

import pytest
from PySide6.QtWidgets import QApplication

from tests.conftest import SONG_XML, make_song, make_studio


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
    assert w.studio and len(w.studio.patterns) == 5
    w.current = ("folder", "TR01")                      # a song folder from before the app: Make card
    w._make_current()
    assert w.stack.currentIndex() == 2 and w.card.card.sid == "TR01"
    make_song(w.studio, "PT01")
    w._go_song("PT01")
    assert w.stack.currentIndex() == 2 and w.card.card.sid == "PT01"
    s = w.card.card
    s.sounds().append({"synth": "take5", "origin": "BL024", "role": "pad", "plays_in": ["intro"]})
    w._after_sounds(s)
    assert w.card.sounds.rowCount() == 1 and w.card.sounds.item(0, 1).text() == "PT01A"
    assert w.card.sounds.item(0, 5).text() == "U16-14" and "Sub 15 · Pgm 13" in w.card.sounds.item(0, 6).text()
    files, how = deluge.read(w.settings["deluge"])
    w._deluge_read(files, how)
    assert [x["id"] for x in w.studio.song("PT01").samples()] == ["FX0040", "HO0046", ""]
    w.current = ("deluge",)
    w._show_current()
    assert w.dl_table.rowCount() == 2
    w.show_list("uses:BL024", "x")
    assert w.list.rowCount() == 1
    w.current = ("song", "PT01")
    w._show_current()
    # 1.1: the arrangement is typed on the card
    w.card.arr.setText("Intro 16, Groove A 32, Drop 32")
    w.card._save_fields()
    assert w.studio.song("PT01").arrangement() == [["intro", 16], ["groove-a", 32], ["drop", 32]]
    w.grab().save(str(tmp_path / "card.png"))


def test_sound_dialog_shows_the_patch_slot(win):
    from sm.ui.dialogs import SoundDialog
    w = win
    s = make_song(w.studio, "PT01")
    d = SoundDialog(w, w.studio, s)
    d.synth.setCurrentIndex(d.synth.findData("take5"))
    assert d.list.item(1).data(256) == "BL024"          # the song's own sound (PT01A) at the top
    d.list.setCurrentRow(1)
    assert "U16-14" in d.note.text() and "Sub 15 · Pgm 13" in d.note.text()
    d.find.setText("acid")
    d.list.setCurrentRow(1)
    assert "hasn't seen" in d.note.text()
    d._ok()
    assert d.line["origin"] == "LD011" and "slot" not in d.line


def test_song_sheet(win):
    from sm import sheet
    s = make_song(win.studio, "PT01")
    s.add_pattern("PCBS001")
    p = sheet.write_pdf(s, win.studio)
    assert "PCBS001 Velvet Roll" in sheet.build_html(s, win.studio)
    assert os.path.getsize(p) > 1000 and open(p, "rb").read(5) == b"%PDF-"
    assert b"/Trapped/False\n>>" in open(p, "rb").read(3000)
