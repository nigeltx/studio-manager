"""0.5, the Patterns section (spec section 11): the Pattern Manager's database copied in, the section inside the
window, the set's song and Make song, a card's pattern opened in Patterns, the next free ID, the Deluge shared."""
import os
import sqlite3
import time

import pytest
from PySide6.QtWidgets import QApplication

from sm import patchlinks
from tests.conftest import make_studio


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
    w.show_section("patterns")
    p = w.patterns
    assert p is not None and w.sections.currentWidget() is p and not w.tb.isVisible()
    assert p.settings["library_root"] == os.path.join(w.settings["studio_root"], "Patterns")
    assert _wait(lambda: p.lib is not None and not p.scanning and p.lib.set("PC01"))
    # PC01 is a sketch: Make song from Patterns gives it a card
    p.tree.setCurrentItem(p._find_item(("set", "PC01")))
    assert _wait(lambda: "Make song" in p.song_lbl.text())
    p.song_lbl.linkActivated.emit("make:PC01")
    assert w.studio.song("PC01") is not None
    assert "Song: " in p.song_lbl.text() and "PC01 Velvet Dusk" in p.song_lbl.text()
    p.song_lbl.linkActivated.emit("open:PC01")
    assert w.sections.currentIndex() == 0 and w.current == ("song", "PC01")
    # a cell of the card's pattern grid opens that pattern in Patterns
    pat = p.lib.set("PC01").patterns[1]
    w.open_pattern("PC01", pat.pid)
    assert _wait(lambda: p.current is not None and p.current.pid == pat.pid)
    assert w.sections.currentWidget() is p
    # Request a set names the next free ID
    assert p.hooks.next_id("Psychill") == "PC02" and p.hooks.next_id("Psytrance") == "PT02"
    # the Deluge, one section at a time
    assert w.take_deluge("songs") and p.reading
    w.give_deluge("songs")
    assert not p.reading
    p.reading = True
    assert w.deluge_user == "patterns" and not w.take_deluge("songs")
    p.reading = False
    assert w.deluge_user is None


def test_card_pattern_grid_carries_pattern_ids(win):
    w = win
    s = w.studio.make_song("PC01")
    w.current = ("song", "PC01")
    w._show_current()
    got = []
    w.card.open_pattern.disconnect()
    w.card.open_pattern.connect(lambda sid, pid: got.append((sid, pid)))
    t = w.card.patterns
    cell = next((r, c) for r in range(t.rowCount()) for c in range(1, t.columnCount())
                if t.item(r, c) and t.item(r, c).data(256))
    w.card._pattern_clicked(*cell)
    assert got and got[0][0] == "PC01" and got[0][1].startswith("PC01 ")
    assert not w.card.open_set.isHidden() and s.sid == "PC01"


def test_song_smart_lists_in_patterns(win):
    """1.0.1: SMART LISTS › Sets with a song / Sketches, with counts, as Patches and Samples list theirs."""
    w = win
    w.show_section("patterns")
    p = w.patterns
    assert _wait(lambda: p.lib is not None and not p.scanning and p.lib.set("PC01"))
    with_song, sketches = p._find_item(("songs", "with")), p._find_item(("songs", "sketch"))
    assert with_song.text(0) == "Sets with a song  (0)" and sketches.text(0) == "Sketches  (1)"     # PC01
    p.tree.setCurrentItem(p._find_item(("set", "PC01")))
    assert _wait(lambda: "Make song" in p.song_lbl.text())
    p.song_lbl.linkActivated.emit("make:PC01")
    assert p._find_item(("songs", "with")).text(0) == "Sets with a song  (1)"
    p.tree.setCurrentItem(p._find_item(("songs", "with")))
    assert _wait(lambda: p.head.text() == "Sets with a song")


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
