"""Change a song's genre (1.15, Nigel 1 Dec 2026: "I need to change the genre of EL01 to HT01 (House Tech)").

The case these are written around is his: EL01 is a legacy ID whose code was never a genre at all, its card's
genre field is empty, and its folder holds a recording, a song sheet and a Deluge read all named after it.
"""
from __future__ import annotations

import json
import os

import pytest

from sm import genres
from sm import regenre
from sm import song as S
from sm import studio as ST
from tests.conftest import make_studio, pump_until


def _song(st, sid, name, files=()):
    s = S.new(sid, name, "")
    st._add(s)
    for rel in files:
        p = os.path.join(s.folder, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "wb").write(b"x")
    return st.song(sid)


@pytest.fixture
def studio(tmp_path):
    """A Studio with House › Tech in the genre list, as Nigel's has (he added it before asking for this)."""
    root = make_studio(str(tmp_path / "Studio"))
    table = {code: (genres.family_of(code), genres.sub_of(code)) for code in genres.DEFAULT_GENRES}
    table["HT"] = ("House", "Tech")
    genres.save(os.path.join(root, "Songs", "_Studio Manager", genres.FILE), table)
    yield ST.open_studio(root)


# ---------------------------------------------------------------- planning
def test_the_plan_says_everything_that_would_change(studio):
    s = _song(studio, "EL01", "Elektron",
              ["EL01 Elektron.WAV", "Sheets/EL01 song sheet.pdf", "Deluge/El01 2026-11-27 1650.XML",
               "Recordings/EL01 Elektron.WAV", "notes.txt"])
    p = regenre.plan(studio, s, "HT")
    assert p.ok and p.new_id == "HT01" and p.genre == "House › Tech"
    assert os.path.basename(p.folder_to) == "HT01 Elektron"
    moved = {os.path.basename(a): os.path.basename(b) for a, b in p.files}
    assert moved == {"EL01 Elektron.WAV": "HT01 Elektron.WAV",
                     "EL01 song sheet.pdf": "HT01 song sheet.pdf",
                     "El01 2026-11-27 1650.XML": "HT01 2026-11-27 1650.XML"}   # whatever case the ID was in
    assert "notes.txt" not in moved                       # a file that isn't named after the song is left alone
    assert "EL01 becomes HT01" in p.summary()
    assert studio.song("EL01") is not None                # planning changes nothing


def test_a_plan_that_cannot_run_says_why(studio):
    s = _song(studio, "EL01", "Elektron")
    # ZZ is the sketch genre since 1.51, so the unknown code here is QQ
    assert "isn't one of your genres" in regenre.plan(studio, s, "QQ").problems[0]
    pt = _song(studio, "PT01", "Obsidian Current")
    assert "already Psy › Trance" in regenre.plan(studio, pt, "PT").problems[0]
    with pytest.raises(S.SongError):
        regenre.run(studio, regenre.plan(studio, s, "QQ"))


def test_a_folder_already_in_the_way_stops_it(studio):
    s = _song(studio, "EL01", "Elektron")
    os.makedirs(os.path.join(studio.songs_dir, "HT01 Elektron"))
    p = regenre.plan(studio, s, "HT")
    assert not p.ok and "already a folder" in p.problems[0]


# ---------------------------------------------------------------- doing it
def test_the_song_folder_card_and_files_all_follow(studio):
    s = _song(studio, "EL01", "Elektron",
              ["EL01 Elektron.WAV", "Sheets/EL01 song sheet.pdf", "Deluge/El01 2026-11-27 1650.XML"])
    s.d["master"] = "EL01 Elektron.WAV"
    s.d["bpm"] = 125
    s.save()
    regenre.run(studio, regenre.plan(studio, s, "HT"))

    folder = os.path.join(studio.songs_dir, "HT01 Elektron")
    assert os.path.isdir(folder) and not os.path.isdir(os.path.join(studio.songs_dir, "EL01"))
    assert os.path.isfile(os.path.join(folder, "HT01.song"))
    assert not os.path.isfile(os.path.join(folder, "EL01.song"))
    assert os.path.isfile(os.path.join(folder, "HT01 Elektron.WAV"))
    assert os.path.isfile(os.path.join(folder, "Sheets", "HT01 song sheet.pdf"))
    assert os.path.isfile(os.path.join(folder, "Deluge", "HT01 2026-11-27 1650.XML"))

    again = ST.open_studio(studio.root)
    moved = again.song("HT01")
    assert moved is not None and again.song("EL01") is None
    assert moved.name == "Elektron" and moved.d["bpm"] == 125          # nothing else about the song changed
    assert moved.genre_family == "House" and moved.subgenre == "Tech"  # and it now says its genre in words
    assert moved.d["master"] == "HT01 Elektron.WAV"                    # the master points at the renamed file


def test_the_old_number_is_never_handed_out_again(studio):
    s = _song(studio, "EL01", "Elektron")
    regenre.run(studio, regenre.plan(studio, s, "HT"))
    reg = json.load(open(os.path.join(studio.own_dir, "ids.json"), encoding="utf-8"))
    assert reg["last"]["HT"] == 1 and reg["last"]["EL"] == 1      # EL01 stays used, so it can't mean another song
    again = ST.open_studio(studio.root)
    assert again.next_id("HT") == "HT02" and again.next_id("EL") == "EL02"
    assert any("EL01 -> HT01" in h for h in again.history())


def test_the_other_libraries_song_copies_move_too(studio):
    """Each library names the song's folder after the SONG, not after its ID alone (songcopy.folder_for and its
    equivalents keep any folder whose name starts with the ID), so that is what the test builds. Building bare-ID
    folders here is what let 1.1-1.29 ship a Change genre that found no copies at all."""
    s = _song(studio, "EL01", "Elektron")
    made = []
    for rel, name in ((os.path.join("Patterns", "Songs", "EL01 Elektron"), "EL01 DR.pmpat"),
                      (os.path.join("Samples", "Songs", "EL01 Elektron"), "EL01 KK.wav"),
                      (os.path.join("Patches", "Take 5", "Songs", "EL01 Elektron"), "EL01A.syx"),
                      (os.path.join("Kits", "Deluge", "Songs", "EL01 Elektron"), "EL01 kit.json")):
        d = os.path.join(studio.root, rel)
        os.makedirs(d)
        open(os.path.join(d, name), "wb").write(b"x")
        made.append((d, name))
    p = regenre.plan(studio, s, "HT")
    assert len(p.copies) == 4
    regenre.run(studio, p)
    for d, name in made:
        new_d = os.path.join(os.path.dirname(d), "HT01 Elektron")     # the song's name stays on the folder
        assert not os.path.isdir(d) and os.path.isdir(new_d)
        assert os.listdir(new_d) == [name.replace("EL01", "HT01")]    # the files inside follow as well


def test_a_bare_id_copy_folder_still_moves(studio):
    """An older folder named after the ID alone is found and renamed the same way."""
    s = _song(studio, "EL01", "Elektron")
    d = os.path.join(studio.root, "Patterns", "Songs", "EL01")
    os.makedirs(d)
    open(os.path.join(d, "EL01 DR.pmpat"), "wb").write(b"x")
    p = regenre.plan(studio, s, "HT")
    assert len(p.copies) == 1
    regenre.run(studio, p)
    assert os.path.isdir(os.path.join(studio.root, "Patterns", "Songs", "HT01"))


def test_a_copy_folder_for_another_song_is_left_alone(studio):
    """'EL012 Other' is a different song, so the ID must match only up to a separator."""
    s = _song(studio, "EL01", "Elektron")
    for n in ("EL012 Other", "EL0 Older"):
        os.makedirs(os.path.join(studio.root, "Patterns", "Songs", n))
    assert regenre.plan(studio, s, "HT").copies == []


def test_a_copy_folder_already_there_stops_the_whole_thing(studio):
    s = _song(studio, "EL01", "Elektron")
    for sid in ("EL01 Elektron", "HT01 Something Else"):
        os.makedirs(os.path.join(studio.root, "Patterns", "Songs", sid))
    p = regenre.plan(studio, s, "HT")
    assert not p.ok and "Patterns already has a folder" in p.problems[0]
    with pytest.raises(S.SongError):
        regenre.run(studio, p)
    assert os.path.isdir(os.path.join(studio.songs_dir, "EL01 Elektron"))      # nothing moved


def test_a_song_with_no_name_keeps_a_bare_folder(studio):
    s = _song(studio, "EL01", "")
    regenre.run(studio, regenre.plan(studio, s, "HT"))
    assert os.path.isdir(os.path.join(studio.songs_dir, "HT01"))


# ---------------------------------------------------------------- the window
def test_change_genre_from_the_window(tmp_path, monkeypatch):
    """1.15: the dialog plans first and says what it will do, and the song is renamed only when you say yes."""
    import os as _os
    _os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
    app = QApplication.instance() or QApplication([])
    for n in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, n, staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.No))
    from sm.settings import Settings
    from sm.ui.dialogs import ChangeGenreDialog
    from sm.ui.main_window import MainWindow

    root = make_studio(str(tmp_path / "Studio"))
    table = {c: (genres.family_of(c), genres.sub_of(c)) for c in genres.DEFAULT_GENRES}
    table["HT"] = ("House", "Tech")
    genres.save(os.path.join(root, "Songs", "_Studio Manager", genres.FILE), table)
    st = ST.open_studio(root)
    _song(st, "EL01", "Elektron", ["EL01 Elektron.WAV", "Sheets/EL01 song sheet.pdf"])

    # 1.54: the genre change now moves the song's folder on the Deluge too, and it reads the card BEFORE it
    # touches Drive — so this needs a card it can actually reach. An empty one is enough: the song has no
    # patterns on it, so the card plan is empty and the Drive half is what this test is about.
    card = tmp_path / "card"
    (card / "PATTERNS" / "RHYTHMIC" / "KIT").mkdir(parents=True)
    s = Settings.load()
    s.update({"studio_root": root, "first_run_done": True, "one_oh_done": True,
              "deluge": str(card), "update_check": "manual"})
    w = MainWindow(s)
    w.show(); app.processEvents()

    song = w.studio.song("EL01")
    d = ChangeGenreDialog(w, w.studio, song)
    d.family.setCurrentIndex(d.family.findData("H"))
    d.genre.setCurrentIndex(d.genre.findData("HT"))
    text = d.note.text()
    assert "EL01</b> becomes <b>HT01" in text and "HT01 Elektron" in text
    assert "2 files named after the song are renamed" in text
    assert "never given to another song" in text
    from PySide6.QtWidgets import QDialogButtonBox
    assert d.bb.button(QDialogButtonBox.Ok).isEnabled() and d.chosen().new_id == "HT01"
    d.deleteLater()

    monkeypatch.setattr(ChangeGenreDialog, "exec", lambda self: (self.family.setCurrentIndex(
        self.family.findData("H")), self.genre.setCurrentIndex(self.genre.findData("HT")),
        QDialog.Accepted)[-1])
    w.change_genre("EL01")
    assert pump_until(app, lambda: w.studio.song("HT01") is not None, 20), \
        "the Deluge is read on a background job before Drive is touched"
    assert w.studio.song("HT01") is not None and w.studio.song("EL01") is None
    assert w.current == ("song", "HT01")                       # and it opens the card it has just renamed
    assert os.path.isdir(os.path.join(w.studio.songs_dir, "HT01 Elektron"))
    assert all(w.watch[k].dirty for k in ("patches", "patterns", "kits", "samples"))
    w.close()


def test_the_card_shows_the_genre_with_a_button(tmp_path, monkeypatch):
    """1.16 (Nigel: "I also need to see the song genre … read only, with a button next to it that says Change
    Genre"). A code the genre list doesn't know is not a genre: EL01 says so rather than guessing "Electro"
    from its first letter."""
    import os as _os
    _os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QMessageBox
    app = QApplication.instance() or QApplication([])
    for n in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, n, staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.No))
    from sm.settings import Settings
    from sm.ui.main_window import MainWindow

    root = make_studio(str(tmp_path / "Studio"))
    st = ST.open_studio(root)
    _song(st, "EL01", "Elektron")
    st._add(S.new("PT01", "Obsidian Current", "psy trance"))
    s = Settings.load()
    s.update({"studio_root": root, "first_run_done": True, "one_oh_done": True,
              "deluge": str(tmp_path / "nocard"), "update_check": "manual"})
    w = MainWindow(s)
    w.show(); app.processEvents()

    w._go_song("PT01"); app.processEvents()
    assert w.card.genre.text() == "Psy › Trance"
    w._go_song("EL01"); app.processEvents()
    assert w.card.genre.text().startswith("No genre yet") and "EL isn't one of your genres" in w.card.genre.text()
    assert w.card.genre_btn.text() == "Change Genre" and not w.card.genre.isEnabled() is False  # a label, not a field

    asked = []
    monkeypatch.setattr(type(w), "change_genre", lambda self, sid=None: asked.append(sid))
    w.card.genre_btn.click()
    app.processEvents()
    assert asked == ["EL01"]                                  # the button opens it for the card you are on
    w.close()


def test_a_genre_change_refuses_when_the_deluge_cannot_be_reached(tmp_path, monkeypatch):
    """1.54, Nigel's choice: refuse until the Deluge is connected. The ID is in the card's file names and the
    song's label is its folder, so a change that stops at Drive leaves the instrument naming a song nothing in
    the library has — and the next send fills a second folder beside it. Reading the card FIRST is what makes
    the common failure (it isn't plugged in) change nothing at all, rather than half."""
    import os as _os
    _os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
    app = QApplication.instance() or QApplication([])
    said = []
    monkeypatch.setattr(QMessageBox, "warning",
                        staticmethod(lambda *a, **k: (said.append(a), QMessageBox.Ok)[-1]))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    from sm.settings import Settings
    from sm.ui.dialogs import ChangeGenreDialog
    from sm.ui.main_window import MainWindow

    root = make_studio(str(tmp_path / "Studio"))
    table = {c: (genres.family_of(c), genres.sub_of(c)) for c in genres.DEFAULT_GENRES}
    table["HT"] = ("House", "Tech")
    genres.save(os.path.join(root, "Songs", "_Studio Manager", genres.FILE), table)
    st = ST.open_studio(root)
    _song(st, "EL01", "Elektron", ["EL01 Elektron.WAV"])

    s = Settings.load()
    s.update({"studio_root": root, "first_run_done": True, "one_oh_done": True,
              "deluge": str(tmp_path / "nocard"), "update_check": "manual"})      # no card there
    w = MainWindow(s)
    w.show(); app.processEvents()
    monkeypatch.setattr(ChangeGenreDialog, "exec", lambda self: (self.family.setCurrentIndex(
        self.family.findData("H")), self.genre.setCurrentIndex(self.genre.findData("HT")),
        QDialog.Accepted)[-1])
    w.change_genre("EL01")
    assert pump_until(app, lambda: bool(said), 20), "it should say why, not fail silently"
    assert w.studio.song("EL01") is not None, "nothing on Drive was touched"
    assert w.studio.song("HT01") is None
    assert os.path.isdir(os.path.join(w.studio.songs_dir, "EL01 Elektron"))
    w.close()
