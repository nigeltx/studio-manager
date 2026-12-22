"""1.71.1 (Nigel, 22 Dec 2026): New song stopped with "'NewSongDialog' object has no attribute 'idl'".

Filling the sub-genres writes the song ID, and the label it writes on was made after them. No test opened the
real dialog, so nothing caught it. These do, both ways the window opens it, and then make a song."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QDialog

from sm import studio as ST
from sm.ui.dialogs import NewSongDialog
from tests.conftest import make_studio


def _app():
    return QApplication.instance() or QApplication([])


def test_new_song_dialog_opens_and_shows_the_next_id(tmp_path):
    _app()
    st = ST.open_studio(make_studio(str(tmp_path / "Studio")))
    d = NewSongDialog(None, st)
    assert d.code == "PG" and st.next_id("PG") in d.idl.text()
    d.family.setCurrentIndex(d.family.findData("T"))        # another genre: its sub-genres, and its own number
    assert d.code and d.code[0] == "T" and st.next_id(d.code) in d.idl.text()
    d.genre.setCurrentIndex(d.genre.count() - 1)
    assert st.next_id(d.code) in d.idl.text()
    d.deleteLater()


def test_make_card_opens_it_with_the_folders_name(tmp_path):
    _app()
    st = ST.open_studio(make_studio(str(tmp_path / "Studio")))
    d = NewSongDialog(None, st, name="Ember Gate", title="Make card for ember gate")
    assert d.name.text() == "Ember Gate" and d.windowTitle() == "Make card for ember gate"
    d.deleteLater()


def test_new_song_from_the_window_makes_the_song(tmp_path, monkeypatch):
    app = _app()
    from sm.settings import Settings
    from sm.ui.main_window import MainWindow
    root = make_studio(str(tmp_path / "Studio"))
    s = Settings.load()
    s.update({"studio_root": root, "first_run_done": True, "one_oh_done": True, "update_check": "manual"})
    w = MainWindow(s)
    w.show(); app.processEvents()
    want = w.studio.next_id("PG")
    monkeypatch.setattr(NewSongDialog, "exec", lambda self: (self.name.setText("Test Gate"), QDialog.Accepted)[-1])
    w.new_song()
    assert w.current == ("song", want) and w.studio.song(want) is not None
    w.close()
