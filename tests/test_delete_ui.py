"""Delete… driven through the real window (1.30).

`tests/test_delete_section.py` reads the source; this one builds the Songs window, opens the song's right-click
menu and presses Delete, so a missing import or a wrong argument inside those methods fails here rather than on
Nigel's PC.
"""
from __future__ import annotations

import os

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from tests.conftest import make_studio
from sm import deletion as D

ROLE = Qt.UserRole


@pytest.fixture
def win(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    from sm.settings import Settings
    from sm.ui.main_window import MainWindow
    from sm.studio import open_studio
    root = make_studio(str(tmp_path / "Studio"))
    from sm.samples.library import layout
    layout.make_library(os.path.join(root, "Samples"))
    open_studio(root).new_song("PC", "Velvet Dusk").save()      # before the window, so it reads it on the way up
    s = Settings.load()
    s.update({"studio_root": root, "first_run_done": True, "deluge": str(tmp_path / "nocard"),
              "update_check": "manual"})
    w = MainWindow(s)
    w.show()
    app.processEvents()
    yield w
    w.close()


def song_item(w):
    def walk(it):
        for i in range(it.childCount()):
            c = it.child(i)
            yield c
            yield from walk(c)
    for i in range(w.tree.topLevelItemCount()):
        top = w.tree.topLevelItem(i)
        for it in [top, *walk(top)]:
            d = it.data(0, ROLE)
            if d and d[0] == "song":
                return it
    return None


def a_song(w):
    s = w.studio.song("PC01")
    assert s is not None and s.folder, "the fixture's song is not in the window"
    return s


def test_the_song_is_in_the_tree_to_be_right_clicked(win):
    s = a_song(win)
    assert song_item(win) is not None, "no song in the tree"
    assert os.path.isdir(s.folder)


def test_deleting_the_song_moves_it_to_the_trash(win, monkeypatch):
    s = a_song(win)
    folder, root = s.folder, win.settings["studio_root"]
    from sm.ui import delete_dialog as DD
    monkeypatch.setattr(DD, "confirm", lambda parent, plan: True)
    win.delete_song(s.sid)
    QApplication.instance().processEvents()

    assert not os.path.isdir(folder)
    recs = D.history(root)
    assert len(recs) == 1 and recs[0].title == s.label
    assert win.studio.song(s.sid) is None               # and the window has read the folder again


def test_undo_from_history_puts_it_back(win, monkeypatch):
    s = a_song(win)
    folder, root = s.folder, win.settings["studio_root"]
    from sm.ui import delete_dialog as DD
    monkeypatch.setattr(DD, "confirm", lambda parent, plan: True)
    win.delete_song(s.sid)
    assert not os.path.isdir(folder)

    assert D.undo(root, D.history(root)[0]) == []
    win.rescan()
    assert os.path.isdir(folder)
    assert D.history(root)[0].undone
    assert win.studio.song(s.sid) is not None


def test_the_number_is_still_used_after_a_delete(win, monkeypatch):
    """The point of keeping ids.json alone: the next song gets PC02, never PC01 again."""
    s = a_song(win)
    from sm.ui import delete_dialog as DD
    monkeypatch.setattr(DD, "confirm", lambda parent, plan: True)
    win.delete_song(s.sid)
    assert win.studio.next_id("PC") == "PC02"


def test_a_cancelled_delete_does_nothing(win, monkeypatch):
    s = a_song(win)
    from sm.ui import delete_dialog as DD
    monkeypatch.setattr(DD, "confirm", lambda parent, plan: False)
    win.delete_song(s.sid)
    assert os.path.isdir(s.folder) and D.history(win.settings["studio_root"]) == []
