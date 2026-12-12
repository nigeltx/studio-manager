"""Renaming a song, and the rename reaching the Deluge (1.54).

Nigel, 12 Dec 2026: *Also, the song name in the app should be read only with an edit button. When I change the
name, a confirmation should be shown because it will rename all references to that id/song in the app and on
the deluge.*

The part that is easy to get wrong is the last four words. A song's ID is in the file names; its NAME is in
the folder names — and `send.target_path` puts a song's pattern in
`PATTERNS/RHYTHMIC/KIT/<the song's whole label>/`, not under its bare ID. So a rename that stops at Drive
leaves the instrument showing the song under its old name, and the next send fills a second folder beside it.
`test_the_card_folder_is_the_songs_whole_label` is the test that pins that down.
"""
from __future__ import annotations

import json
import os

from sm import songrename
from sm.patterns import model as m
from sm.patterns import send
from sm.patterns import songmove

SID, OLD, NEW = "PT02", "Ember Gate", "Night Garden"


def _card_file(path, h="abc"):
    return {"path": path, "hash": h, "size": 10, "mtime": 0.0, "data": b"<x/>", "kind": "kit", "problem": ""}


# ---------------------------------------------------------------- what the card calls a song's folder
def test_the_card_folder_is_the_songs_whole_label(tmp_path):
    """The reason "and on the deluge" is not a slip. `target_path` takes the basename of the song's folder in
    the Patterns library — "PT02 Ember Gate" — so the name is on the card, not just the ID."""
    class Lib:
        song_folders = {SID: str(tmp_path / "Songs" / f"{SID} {OLD}")}
    p = m.pattern_from_dict({"format": m.PATTERN_FORMAT, "schema": 1, "id": f"{SID} DR", "name": "",
                             "part": "drums", "kind": "kit", "bars": 1, "layout": "DRUMS-2", "song": SID,
                             "notes": [[0, 6, "kick", 100, 100, None, None]]})
    p.source = "song"
    assert send.target_path(p, Lib()) == f"PATTERNS/RHYTHMIC/KIT/{SID} {OLD}/{SID} DR.XML"


def test_only_this_songs_folder_is_matched():
    files = [_card_file(f"PATTERNS/RHYTHMIC/KIT/{SID} {OLD}/{SID} DR.XML"),
             _card_file(f"PATTERNS/RHYTHMIC/KIT/{SID}1 Other Song/{SID}1 DR.XML"),
             _card_file("PATTERNS/MELODIC/Psy/Chill/PCBS014 Velvet.XML"),
             _card_file("KITS/SOMETHING.XML")]
    got = [f["path"] for f in songmove.files_for(files, f"{SID} {OLD}")]
    assert got == [f"PATTERNS/RHYTHMIC/KIT/{SID} {OLD}/{SID} DR.XML"]


def test_a_rename_moves_the_files_and_keeps_their_names():
    """A name change does not touch the IDs, so the files keep the names they have — only the folder moves."""
    files = [_card_file(f"PATTERNS/RHYTHMIC/KIT/{SID} {OLD}/{SID} DR.XML"),
             _card_file(f"PATTERNS/MELODIC/{SID} {OLD}/{SID} BS.XML")]
    plan = songmove.plan_move(files, f"{SID} {OLD}", f"{SID} {NEW}")
    assert [(ln.old, ln.path) for ln in plan.lines] == [
        (f"PATTERNS/MELODIC/{SID} {OLD}/{SID} BS.XML", f"PATTERNS/MELODIC/{SID} {NEW}/{SID} BS.XML"),
        (f"PATTERNS/RHYTHMIC/KIT/{SID} {OLD}/{SID} DR.XML",
         f"PATTERNS/RHYTHMIC/KIT/{SID} {NEW}/{SID} DR.XML")]
    assert all(ln.kind == "rename" for ln in plan.lines)


def test_a_genre_change_renames_the_files_too():
    """`change_genre` moves the ID as well, and the ID is in every file name on the card."""
    files = [_card_file(f"PATTERNS/RHYTHMIC/KIT/{SID} {OLD}/{SID} DR Break.XML")]
    plan = songmove.plan_move(files, f"{SID} {OLD}", f"PG05 {OLD}", SID, "PG05")
    assert [(ln.old, ln.path) for ln in plan.lines] == [
        (f"PATTERNS/RHYTHMIC/KIT/{SID} {OLD}/{SID} DR Break.XML",
         f"PATTERNS/RHYTHMIC/KIT/PG05 {OLD}/PG05 DR Break.XML")]


def test_a_longer_id_that_merely_starts_the_same_is_left_alone():
    """The same rule `regenre._renamed` keeps: what follows the ID must end the name or separate from it."""
    assert songmove._renamed(f"{SID}1 DR.XML", SID, "PG05") == f"{SID}1 DR.XML"
    assert songmove._renamed(f"{SID} DR.XML", SID, "PG05") == "PG05 DR.XML"
    assert songmove._renamed(f"{SID}.XML", SID, "PG05") == "PG05.XML"


def test_renaming_to_the_same_folder_plans_nothing():
    files = [_card_file(f"PATTERNS/RHYTHMIC/KIT/{SID} {OLD}/{SID} DR.XML")]
    assert songmove.plan_move(files, f"{SID} {OLD}", f"{SID} {OLD}").lines == []


def test_the_plan_is_rename_lines_so_undo_and_history_already_work():
    """Not a new write path: `send._apply_line` handles `rename`, `send.record` records it and
    `send.undo_plan` reverses it. A fourth mover for the card would have been the thing to avoid."""
    files = [_card_file(f"PATTERNS/RHYTHMIC/KIT/{SID} {OLD}/{SID} DR.XML")]
    plan = songmove.plan_move(files, f"{SID} {OLD}", f"{SID} {NEW}")
    for ln in plan.lines:
        ln.result = "done"                       # as `send.apply` leaves it
    rec = send.record(plan)
    steps = send.undo_plan(rec)
    assert steps and steps[0]["action"] == "rename back"
    assert steps[0]["src"] == f"PATTERNS/RHYTHMIC/KIT/{SID} {NEW}/{SID} DR.XML"
    assert steps[0]["dst"] == f"PATTERNS/RHYTHMIC/KIT/{SID} {OLD}/{SID} DR.XML"
    assert all(ln.kind in send.WROTE for ln in plan.lines), "a rename counts as having written to the card"


# ---------------------------------------------------------------- the Drive half
def _song(st, sid, name, files=()):
    """A real song in the Studio — card, folder and all. The conftest fixture lays down two bare FOLDERS and
    no cards, so a test that reached for `studio.songs[0]` skipped itself and proved nothing."""
    from sm import song as S
    s = S.new(sid, name, "")
    st._add(s)
    for rel in files:
        path = os.path.join(s.folder, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "wb").write(b"x")
    return st.song(sid)


def test_a_name_needs_to_be_a_name(studio):
    s = _song(studio, SID, OLD)
    assert not songrename.plan(studio, s, "   ").ok
    assert not songrename.plan(studio, s, OLD).ok, "already called that"


def test_the_characters_a_folder_cannot_hold_are_dropped():
    assert songrename.tidy('Night: Garden?') == "Night Garden"
    assert songrename.tidy("  Night Garden . ") == "Night Garden"


def test_the_plan_touches_nothing(studio):
    s = _song(studio, SID, OLD)
    before = sorted(os.listdir(os.path.dirname(s.folder)))
    songrename.plan(studio, s, NEW)
    assert sorted(os.listdir(os.path.dirname(s.folder))) == before


def test_the_song_folder_and_every_librarys_copy_folder_move(studio):
    s = _song(studio, SID, OLD)
    root = os.path.dirname(studio.songs_dir)
    copies = os.path.join(root, "Patterns", "Songs", f"{s.sid} {s.name}".strip())
    os.makedirs(copies, exist_ok=True)
    with open(os.path.join(copies, f"{s.sid} DR.pmpat"), "w", encoding="utf-8") as f:
        json.dump({"format": m.PATTERN_FORMAT, "schema": 1, "id": f"{s.sid} DR", "name": "G",
                   "part": "drums", "kind": "kit", "bars": 1, "layout": "DRUMS-2",
                   "notes": [[0, 6, "kick", 100, 100, None, None]]}, f)
    plan = songrename.plan(studio, s, NEW)
    assert plan.ok, plan.problems
    assert [what for what, _f, _t in plan.copies] == ["Patterns"]
    songrename.run(studio, plan)
    assert os.path.isdir(os.path.join(root, "Patterns", "Songs", f"{s.sid} {NEW}"))
    assert not os.path.isdir(copies)
    assert os.path.isdir(plan.folder_to) and not os.path.isdir(plan.folder_from)
    assert s.name == NEW


def test_the_files_inside_are_not_renamed(studio):
    """They are named after the ID, which a rename does not change. A name change moves folders and rewrites
    one field; that is the whole of it."""
    s = _song(studio, SID, OLD, [f"{SID} 2026-12-12.XML", "Sheets/PT02 song sheet.pdf"])
    plan = songrename.plan(studio, s, NEW)
    songrename.run(studio, plan)
    assert os.path.isfile(os.path.join(plan.folder_to, f"{SID} 2026-12-12.XML"))
    assert os.path.isfile(os.path.join(plan.folder_to, "Sheets", "PT02 song sheet.pdf"))


def test_the_id_is_never_touched(studio):
    s = _song(studio, SID, OLD)
    sid, reg = s.sid, dict(getattr(studio, "folders", {}))
    plan = songrename.plan(studio, s, NEW)
    songrename.run(studio, plan)
    assert s.sid == sid and s.d["id"] == sid
    assert set(reg) <= set(studio.folders), "no ID is minted and none is freed"


def test_two_songs_may_not_share_a_name(studio):
    """Not fatal in principle — the ID identifies a song — but two folders called the same thing makes every
    list in the app ambiguous to read, and he is the one reading them."""
    a = _song(studio, SID, OLD)
    b = _song(studio, "PG05", NEW)
    p = songrename.plan(studio, a, b.name)
    assert not p.ok and b.sid in p.problems[0]


def test_the_summary_says_what_moves(studio):
    s = _song(studio, SID, OLD)
    plan = songrename.plan(studio, s, NEW)
    plan.card = songmove.plan_move([_card_file(f"PATTERNS/RHYTHMIC/KIT/{s.sid} {s.name}/{s.sid} DR.XML")],
                                   f"{s.sid} {s.name}", f"{s.sid} {NEW}")
    text = plan.summary()
    assert NEW in text and "the song's folder becomes" in text
    assert "1 pattern file move on the Deluge" in text


# ---------------------------------------------------------------- end to end, through the window
def test_renaming_from_the_window_moves_drive_and_the_card(tmp_path, monkeypatch):
    """The path he actually uses, driven rather than described: a real card folder with a real pattern file
    in it, the real `rename_song` on the real window, and the card checked afterwards.

    A harness that handed the rename its answer would prove nothing about the one function that touches the
    instrument — the rule `seps_for` cost a release to learn in 1.34.2.
    """
    import os as _os
    _os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox
    from sm.settings import Settings
    from sm.ui.main_window import MainWindow
    from tests.conftest import make_studio, pump_until
    import sm.studio as ST

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: (NEW, True)))

    root = make_studio(str(tmp_path / "Studio"))
    st = ST.open_studio(root)
    _song(st, SID, OLD)

    card = tmp_path / "card"
    folder = card / "PATTERNS" / "RHYTHMIC" / "KIT" / f"{SID} {OLD}"
    folder.mkdir(parents=True)
    (folder / f"{SID} DR.XML").write_bytes(b"<kit/>")

    s = Settings.load()
    s.update({"studio_root": root, "first_run_done": True, "one_oh_done": True,
              "deluge": str(card), "update_check": "manual"})
    w = MainWindow(s)
    w.show(); app.processEvents()
    w.rename_song(SID)
    assert pump_until(app, lambda: (card / "PATTERNS" / "RHYTHMIC" / "KIT" / f"{SID} {NEW}").is_dir(), 20), \
        "the song's folder should have moved on the card"
    assert (card / "PATTERNS" / "RHYTHMIC" / "KIT" / f"{SID} {NEW}" / f"{SID} DR.XML").is_file(), \
        "and the pattern keeps its name: the ID did not change"
    assert pump_until(app, lambda: w.studio.song(SID) is not None
                      and w.studio.song(SID).name == NEW, 20), "and then Drive"
    assert os.path.isdir(os.path.join(w.studio.songs_dir, f"{SID} {NEW}"))
    assert not os.path.isdir(os.path.join(w.studio.songs_dir, f"{SID} {OLD}"))
    w.close()


def test_renaming_refuses_when_the_deluge_cannot_be_reached(tmp_path, monkeypatch):
    """Nigel's choice, and the reason the card goes first: the common failure is that it isn't plugged in,
    and then nothing at all has happened."""
    import os as _os
    _os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox
    from sm.settings import Settings
    from sm.ui.main_window import MainWindow
    from tests.conftest import make_studio, pump_until
    import sm.studio as ST

    app = QApplication.instance() or QApplication([])
    said = []
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "warning",
                        staticmethod(lambda *a, **k: (said.append(a), QMessageBox.Ok)[-1]))
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: (NEW, True)))

    root = make_studio(str(tmp_path / "Studio"))
    st = ST.open_studio(root)
    _song(st, SID, OLD)
    s = Settings.load()
    s.update({"studio_root": root, "first_run_done": True, "one_oh_done": True,
              "deluge": str(tmp_path / "nocard"), "update_check": "manual"})
    w = MainWindow(s)
    w.show(); app.processEvents()
    w.rename_song(SID)
    assert pump_until(app, lambda: bool(said), 20), "it should say why, not fail silently"
    assert w.studio.song(SID).name == OLD, "nothing on Drive was touched"
    assert os.path.isdir(os.path.join(w.studio.songs_dir, f"{SID} {OLD}"))
    w.close()
