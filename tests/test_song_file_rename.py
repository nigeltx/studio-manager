"""The song FILE on the Deluge follows a rename and a genre change (1.65).

Nigel, 17 Dec 2026: *When i read the deluge in the app none of my new songs come in, like sketches*, then
*The song is not being renamed on the deluge*. From 1.54 a rename or a genre change moved the song's PATTERNS
on the card and left `SONGS/ZZ03.XML` where it was, so the sketch that became ER01 matched no card and looked
as if it had never been read. These tests drive the real targets on a real folder, and the window's own paths.
"""
from __future__ import annotations

import os

from sm.patterns import send
from sm.patterns import songmove as M

SID, OLD, NEW = "PT02", "Ember Gate", "Night Garden"


# ---------------------------------------------------------------- the naming rule
def test_the_id_changes_with_its_version_letters():
    assert M.song_file_renamed("ZZ03.XML", "ZZ03", "ER01") == "ER01.XML"
    assert M.song_file_renamed("ZZ03A.XML", "ZZ03", "ER01") == "ER01A.XML"
    assert M.song_file_renamed("zz03 sketch.XML", "ZZ03", "ER01") == "ER01 sketch.XML"


def test_another_songs_file_is_never_touched():
    assert M.song_file_renamed("ZZ031.XML", "ZZ03", "ER01") == "ZZ031.XML"
    assert M.song_file_renamed("ZZ04.XML", "ZZ03", "ER01") == "ZZ04.XML"
    assert not M.of_song("ZZ031.XML", "ZZ03") and M.of_song("ZZ03B.XML", "ZZ03")


def test_a_name_changes_only_where_the_file_carries_it():
    assert M.song_file_renamed(f"{SID} {OLD}.XML", "", "", OLD, NEW) == f"{SID} {NEW}.XML"
    assert M.song_file_renamed(f"{SID}A {OLD}.XML", "", "", OLD, NEW) == f"{SID}A {NEW}.XML"
    assert M.song_file_renamed(f"{SID}.XML", "", "", OLD, NEW) == f"{SID}.XML", "no name in it to change"
    assert M.song_file_renamed(f"{SID} Other.XML", "", "", OLD, NEW) == f"{SID} Other.XML"


# ---------------------------------------------------------------- on a card in a reader
def _card(tmp_path, *names):
    card = tmp_path / "card"
    (card / "SONGS").mkdir(parents=True)
    for n in names:
        (card / "SONGS" / n).write_bytes(f"<song name='{n}'/>".encode())
    return card


def test_the_plan_renames_this_songs_files_and_undo_puts_them_back(tmp_path):
    card = _card(tmp_path, "ZZ03.XML", "ZZ03A.XML", "ZZ031.XML", "PT02.XML")
    t = send.CardTarget(str(card))
    assert t.song_files() == ["PT02.XML", "ZZ03.XML", "ZZ031.XML", "ZZ03A.XML"]
    plan = send.Plan(lines=M.plan_song_files(t, t.song_files(), "ZZ03", "ER01"))
    assert sorted(ln.path for ln in plan.lines) == ["SONGS/ER01.XML", "SONGS/ER01A.XML"]
    send.apply(plan, t)
    assert sorted(os.listdir(card / "SONGS")) == ["ER01.XML", "ER01A.XML", "PT02.XML", "ZZ031.XML"]

    steps = send.undo_plan(send.record(plan))
    files = t.read_all() + send.song_entries(t, [s["src"] for s in steps])
    send.apply_undo(steps, t, files)
    assert [s["result"] for s in steps] == ["done", "done"]
    assert sorted(os.listdir(card / "SONGS")) == ["PT02.XML", "ZZ03.XML", "ZZ031.XML", "ZZ03A.XML"]


def test_undo_leaves_a_song_the_deluge_has_saved_since(tmp_path):
    card = _card(tmp_path, "ZZ03.XML")
    t = send.CardTarget(str(card))
    plan = send.Plan(lines=M.plan_song_files(t, t.song_files(), "ZZ03", "ER01"))
    send.apply(plan, t)
    (card / "SONGS" / "ER01.XML").write_bytes(b"<song>saved again on the Deluge</song>")
    steps = send.undo_plan(send.record(plan))
    send.apply_undo(steps, t, send.song_entries(t, [s["src"] for s in steps]))
    assert steps[0]["result"].startswith("skipped")
    assert (card / "SONGS" / "ER01.XML").exists()


def test_a_name_already_taken_fails_rather_than_overwrites(tmp_path):
    card = _card(tmp_path, "ZZ03.XML", "ER01.XML")
    t = send.CardTarget(str(card))
    plan = send.Plan(lines=M.plan_song_files(t, t.song_files(), "ZZ03", "ER01"))
    send.apply(plan, t)
    assert plan.lines[0].result.startswith("failed")
    assert (card / "SONGS" / "ER01.XML").read_bytes() == b"<song name='ER01.XML'/>"


# ---------------------------------------------------------------- catching up from the history
H = ["2026-12-17 10:00:00\tchange genre\tER01 -> EI01\tx",
     "2026-12-16 10:00:00\tchange genre\tZZ03 -> ER01\tx",
     "2026-12-15 10:00:00\trename song\tZZ03: “Sketch” -> “Iridium”\tx",
     "2026-12-15 09:00:00\tread deluge\tPT02\tUSB"]


def test_id_changes_are_followed_through():
    assert M.id_changes(H) == {"ZZ03": "EI01", "ER01": "EI01"}


def test_catch_up_names_only_files_behind_a_live_card():
    names = ["ZZ03.XML", "ZZ03 SKETCH.XML", "ZZ04.XML", "PT02.XML"]
    got = M.catch_up(names, H, {"EI01": "Iridium", "PT02": "Fractal Dawn", "ZZ04": "Fog"})
    assert [(a, b) for a, b, _ in got] == [("ZZ03.XML", "EI01.XML"), ("ZZ03 SKETCH.XML", "EI01 Iridium.XML")]


def test_catch_up_leaves_a_file_whose_id_still_has_a_card():
    assert M.catch_up(["ZZ03.XML"], H, {"ZZ03": "Back again", "EI01": "Iridium"}) == []


def test_catch_up_never_plans_onto_a_name_already_there():
    assert M.catch_up(["ZZ03.XML", "EI01.XML"], H, {"EI01": "Iridium"}) == []


# ---------------------------------------------------------------- through the window
def _window(tmp_path, monkeypatch, card):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox
    from sm.settings import Settings
    from sm.ui.main_window import MainWindow
    from tests.conftest import make_studio
    import sm.studio as ST
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: (NEW, True)))
    root = make_studio(str(tmp_path / "Studio"))
    st = ST.open_studio(root)
    from sm import song as S
    st._add(S.new(SID, OLD, ""))
    s = Settings.load()
    s.update({"studio_root": root, "first_run_done": True, "one_oh_done": True,
              "deluge": str(card), "update_check": "manual"})
    w = MainWindow(s)
    w.show()
    app.processEvents()
    return app, w


def test_renaming_from_the_window_renames_the_song_file(tmp_path, monkeypatch):
    from tests.conftest import pump_until
    card = _card(tmp_path, f"{SID} {OLD}.XML")
    app, w = _window(tmp_path, monkeypatch, card)
    w.rename_song(SID)
    assert pump_until(app, lambda: (card / "SONGS" / f"{SID} {NEW}.XML").exists(), 20)
    assert pump_until(app, lambda: w.studio.song(SID).name == NEW, 20)
    w.close()


def test_a_genre_change_on_the_card_renames_the_song_file(tmp_path, monkeypatch):
    from tests.conftest import pump_until
    card = _card(tmp_path, "PT02.XML", "PT02A.XML")
    app, w = _window(tmp_path, monkeypatch, card)
    pw = w._patterns_window()
    said = []
    pw.rename_song_on_card(f"{SID} {OLD}", f"PG05 {OLD}", SID, "PG05", then=lambda ok, msg: said.append((ok, msg)),
                           sid=SID)
    assert pump_until(app, lambda: said, 20)
    assert said[0][0] and "song file" in said[0][1]
    assert sorted(os.listdir(card / "SONGS")) == ["PG05.XML", "PG05A.XML"]
    w.close()


def test_read_deluge_offers_to_catch_up(tmp_path, monkeypatch):
    from tests.conftest import pump_until
    card = _card(tmp_path, "ZZ03.XML")
    app, w = _window(tmp_path, monkeypatch, card)
    w.studio.journal("change genre", f"ZZ03 -> {SID}", "")

    class F:
        path = "SONGS/ZZ03.XML"
    w._offer_song_file_fixes([F()])
    assert pump_until(app, lambda: (card / "SONGS" / f"{SID}.XML").exists(), 20)
    w.close()
