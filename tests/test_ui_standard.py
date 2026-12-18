"""1.2 (Nigel's UI review, 29 Nov 2026): one look and one set of habits in every section."""
import os

import pytest
from PySide6.QtWidgets import QApplication, QTableWidget

from tests.conftest import make_song, make_studio


@pytest.fixture
def win(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    from PySide6.QtWidgets import QMessageBox
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.No))
    from sm.samples.library import layout
    from sm.settings import Settings
    from sm.ui.main_window import MainWindow
    root = make_studio(str(tmp_path / "Studio"))
    layout.make_library(os.path.join(root, "Samples"))
    s = Settings.load()
    s.update({"studio_root": root, "first_run_done": True, "deluge": str(tmp_path / "nocard"), "update_check": "manual"})
    w = MainWindow(s)
    w.show()
    app.processEvents()
    yield w
    w.close()


def test_words_and_state(tmp_path):
    from sm.ui import style
    assert style.plural(1, "song") == "1 song" and style.plural(2, "song") == "2 songs"
    assert style.plural(1, "patch", "patches") == "1 patch" and style.plural(1200, "patch", "patches") == "1,200 patches"
    assert "No audio output" in style.friendly("Audio output unavailable: PortAudio library not found")
    assert style.friendly("MIDI ports could not be listed: MidiInAlsa::initialize") == "No MIDI ports found"
    assert style.counted("Unrated", 5) == "Unrated  (5)" and style.counted("Unrated", None) == "Unrated"
    style.ui_set("last", {"section": "patches", "song": "PT01"})
    style._ui = None                                           # read again from the file
    assert style.ui_get("last")["song"] == "PT01"


def test_columns_are_remembered():
    QApplication.instance() or QApplication([])
    from sm.ui import style
    t = QTableWidget(0, 3)
    style.table(t)
    style.remember_columns(t, "test.list")
    t.setColumnWidth(0, 173)
    from PySide6.QtCore import QTimer
    timers = t.findChildren(QTimer)
    assert timers
    timers[0].timeout.emit()
    t2 = QTableWidget(0, 3)
    style.remember_columns(t2, "test.list")
    assert t2.columnWidth(0) == 173
    t3 = QTableWidget(0, 5)                                    # another number of columns: the saved state is ignored
    style.remember_columns(t3, "test.list")
    assert t3.columnWidth(0) != 173


def test_stars():
    QApplication.instance() or QApplication([])
    from sm.ui import style
    st = style.Stars()
    got = []
    st.changed.connect(got.append)
    st.btns[3].click()
    assert got == [4] and st.value == 4 and [b.text() for b in st.btns] == ["★"] * 4 + ["☆"]
    st.clear_btn.click()
    assert got == [4, 0] and st.value == 0


def _heads(tree):
    return [tree.topLevelItem(i).text(0).split("  ")[0].replace(" 🔒", "").strip()
            for i in range(tree.topLevelItemCount())]


def test_every_section_has_the_same_frame(win):
    """The rail doesn't move, each toolbar has Rescan, search and Save as smart list, and each left pane is headed
    LIBRARY … TARGETS … SMART LISTS."""
    app = QApplication.instance()
    w = win
    make_song(w.studio, "PT01")
    rail_y = w.rail_songs.mapTo(w, w.rail_songs.rect().topLeft()).y()
    assert _heads(w.tree) == ["LIBRARY", "STATUS", "TARGETS", "SMART LISTS"]
    for key in ("patterns", "patches", "kits", "samples"):
        if key == "patches":
            pw = w._patches_window()
            pw.db.set_setting("reorganize_offered", "1")
        w.show_section(key)
        sec = getattr(w, key)
        import time
        for _ in range(100):                                   # a section reads its library in the background
            app.processEvents()
            if sec.tree.topLevelItemCount() >= 4:
                break
            time.sleep(0.05)
        assert w.rail_songs.mapTo(w, w.rail_songs.rect().topLeft()).y() == rail_y
        heads = _heads(sec.tree)
        assert heads[0] == "LIBRARY" and heads[-1] == "SMART LISTS" and "TARGETS" in heads and "SOURCES" in heads, heads
        from PySide6.QtWidgets import QToolBar
        acts = [a.text() for tb in sec.findChildren(QToolBar) for a in tb.actions()]
        assert "Reload library" in acts and "History" not in acts and not any("Help" in a for a in acts), acts
        assert sec.search.placeholderText().startswith("Search")
    w.show_section("songs")
    assert w.rail_songs.mapTo(w, w.rail_songs.rect().topLeft()).y() == rail_y


def test_back_returns_to_the_card(win):
    w = win
    make_song(w.studio, "PT01")
    w._go_song("PT01")
    assert not w.back_btn.isEnabled()
    w.open_pattern("PCDR001")
    assert w._section_on_screen() == "patterns" and w.back_btn.isEnabled()
    w.go_back()
    assert w._section_on_screen() == "songs" and w.current == ("song", "PT01") and not w.back_btn.isEnabled()
    w.open_patch("PD003")
    w.open_song("PT01")                                        # a link back from Patches is a step too
    w.go_back()
    assert w._section_on_screen() == "patches"
    w.go_back()
    assert w._section_on_screen() == "songs"


def test_the_place_is_remembered(win):
    from sm.ui import style
    w = win
    make_song(w.studio, "PT01")
    w._go_song("PT01")
    w.close()
    assert style.ui_get("last") == {"section": "songs", "song": "PT01"}
    assert style.ui_get("window") == [w.width(), w.height()]
    w.current = None
    w._restore_place()
    assert w.current == ("song", "PT01")
