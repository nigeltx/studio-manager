"""0.5, the Patterns section (spec section 11): the Pattern Manager's database copied in, the section inside the
window, the set's song and Make song, a card's pattern opened in Patterns, the next free ID, the Deluge shared."""
import os
import sqlite3
import time

import pytest
from PySide6.QtWidgets import QApplication

from sm import patchlinks
from tests.conftest import make_song, make_studio


def _wait(cond, secs=10):
    app = QApplication.instance()
    end = time.time() + secs
    while time.time() < end:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_first_start_copies_the_pattern_manager(tmp_path):
    old, new = tmp_path / "PatternManager", tmp_path / "new"
    old.mkdir()
    from sm.patterns.db import DB
    db = DB(str(old / "library.db"))
    db.set_meta("PC01", rating=4)
    db.close()
    (old / "settings.json").write_text('{"deluge": "usb"}')
    assert patchlinks.patterns_need_copy(str(new), str(old))
    patchlinks.copy_patterns(str(new), str(old))
    assert not patchlinks.patterns_need_copy(str(new), str(old))
    assert os.path.exists(new / "settings.json")
    assert sqlite3.connect(str(new / "library.db")).execute("SELECT COUNT(*) FROM meta").fetchone()[0] == 1


@pytest.fixture
def win(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    from PySide6.QtWidgets import QMessageBox
    for name in ("information", "warning", "question"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.Ok))
    from sm.settings import Settings
    from sm.ui.main_window import MainWindow
    root = make_studio(str(tmp_path / "Studio"))
    s = Settings.load()
    s.update({"studio_root": root, "first_run_done": True, "deluge": str(tmp_path / "nocard"), "update_check": "manual"})
    w = MainWindow(s)
    w.show()
    app.processEvents()
    yield w
    w.close()


def test_patterns_section_in_the_window(win):
    w = win
    make_song(w.studio, "PC01")
    w.show_section("patterns")
    p = w.patterns
    assert p is not None and w.sections.currentWidget() is p and not w.tb.isVisible()
    assert p.settings["library_root"] == os.path.join(w.settings["studio_root"], "Patterns")
    assert _wait(lambda: p.lib is not None and not p.scanning and p.lib.find("PCBS001"))
    # 1.1: Make a song copy from Patterns puts the copy on the song's card
    w.current = ("song", "PC01")
    pid = p.make_song_copy(p.lib.find("PCDR001"), "PC01")
    assert pid == "PC01 DR"
    card = w.studio.song("PC01")
    assert card.patterns() == [{"id": "PC01 DR", "from": "PCDR001"}]
    assert _wait(lambda: not p.scanning and p.lib.find("PC01 DR"))
    assert "PC01 Velvet Dusk" in p.used_in.text() or p.hooks.songs_using("PC01 DR")
    # a line of the card's Patterns list opens that pattern in Patterns
    w.show_section("songs")
    w.open_pattern("PCBS001")
    assert _wait(lambda: p.current is not None and p.current.pid == "PCBS001")
    assert w.sections.currentWidget() is p
    # Request patterns names the next free IDs
    assert p.db.next_ids("PCBS", 2) == ["PCBS002", "PCBS003"]
    # the Deluge, one section at a time
    assert w.take_deluge("songs") and p.reading
    w.give_deluge("songs")
    assert not p.reading
    p.reading = True
    assert w.deluge_user == "patterns" and not w.take_deluge("songs")
    p.reading = False
    assert w.deluge_user is None


def test_card_patterns_list(win, monkeypatch):
    """1.1 (spec 4.3): the card lists its patterns; Add pattern… picks from the library; a line opens its pattern."""
    w = win
    s = make_song(w.studio, "PC01")
    s.add_pattern("PCBS001")
    s.save()
    w.current = ("song", "PC01")
    w._show_current()
    t = w.card.patterns
    assert t.rowCount() == 1 and t.item(0, 0).text() == "PCBS001 Velvet Roll" and t.item(0, 6).text() == "yes"
    got = []
    w.card.open_pattern.disconnect()
    w.card.open_pattern.connect(got.append)
    w.card._pattern_clicked(0, 0)
    assert got == ["PCBS001"]
    from sm.ui import dialogs as D
    Real = D.PatternPickDialog

    class Pick:
        def __init__(self, *a): self.result_value = ["PCLD001", "PCDR001"]
        def exec(self): return 1
    monkeypatch.setattr(D, "PatternPickDialog", Pick)
    w._card_action("addpattern")
    assert [x["id"] for x in s.patterns()] == ["PCBS001", "PCLD001", "PCDR001"]
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    w.card.patterns.selectRow(1)
    w._card_action("removepattern")
    assert [x["id"] for x in s.patterns()] == ["PCBS001", "PCDR001"]
    real = Real(w, w.studio, s)
    assert real.t.rowCount() == 3 and real.t.item(0, 1).text() in ("Psy Chill", "Psychill")


def test_song_smart_lists_in_patterns(win):
    """SMART LISTS › In a song / In no song / Song copies, with counts, as Patches and Samples list theirs."""
    w = win
    s = make_song(w.studio, "PC01")
    s.add_pattern("PCBS001")
    s.save()
    w.show_section("patterns")
    p = w.patterns
    assert _wait(lambda: p.lib is not None and not p.scanning and p.lib.find("PCBS001"))
    p._fill_tree()
    assert p._find_item(("smart", "In a song", "insong", True)).text(0) == "In a song  (1)"
    assert p._find_item(("smart", "In no song", "innosong", True)).text(0) == "In no song  (4)"
    assert p._find_item(("smart", "Song copies", "songcopy", True)).text(0) == "Song copies  (0)"
    p.tree.setCurrentItem(p._find_item(("smart", "In a song", "insong", True)))
    assert _wait(lambda: p.head.text() == "In a song") and p.current.pid == "PCBS001"


def test_back_to_songs_reads_only_the_libraries(win, monkeypatch):
    """1.0.1: coming back to Songs re-reads the patch and sample lists from the databases, not the whole Studio."""
    w = win
    w.show_section("patterns")
    full = []
    monkeypatch.setattr(w, "rescan", lambda: full.append(1))
    w.patch_db.con.execute("UPDATE patch SET name='Glass Choir 2' WHERE hash='p1'"); w.patch_db.con.commit()
    w.show_section("songs")
    assert not full and w.studio.patch("PD003")["name"] == "Glass Choir 2"


def test_one_deluge_setting(win):
    """1.0.1: Samples' Card box starts from Settings' Deluge, and choosing another way there changes Settings."""
    w = win
    sw = w._samples_window()
    assert sw.settings["last_card"] == w.settings["deluge"]
    sw.hooks.deluge_chosen("usb")
    assert w.settings["deluge"] == "usb"
    assert "Deluge USB" in w.pill.text()
