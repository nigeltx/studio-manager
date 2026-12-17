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


# ---------------------------------------------------------------- the naming rule (1.66)
def test_a_song_file_is_its_id_and_its_name():
    assert M.deluge_song_name("ZZ03.XML", "ER01", "Iridium") == "ER01 Iridium.XML"
    assert M.deluge_song_name("ZZ03A.XML", "ER01", "Iridium") == "ER01A Iridium.XML", "version letter kept"
    assert M.deluge_song_name("zz03 sketch.XML", "ER01", "Iridium") == "ER01 Iridium.XML"
    assert M.deluge_song_name(f"{SID}.XML", SID, NEW) == f"{SID} {NEW}.XML"
    assert M.deluge_song_name(f"{SID} {OLD}.XML", SID, NEW) == f"{SID} {NEW}.XML"
    assert M.deluge_song_name(f"{SID} {NEW}.XML", SID, NEW) == f"{SID} {NEW}.XML"


def test_the_whole_name_fits_and_an_unsafe_character_does_not_reach_the_card():
    long = "A Very Long Song Name That Goes On And On Past Forty Characters"
    assert M.deluge_song_name("PT02.XML", "PT02", long) == f"PT02 {long}.XML"
    assert "/" not in M.deluge_song_name("PT02.XML", "PT02", "Night/Day")
    assert len(M.deluge_song_name("PT02.XML", "PT02", "x" * 400)) <= M.MAX_STEM + 4


def test_a_file_with_no_song_id_is_left_alone():
    assert M.deluge_song_name("SONG001.XML", "ER01", "Iridium") == "SONG001.XML"


def test_another_songs_file_is_never_touched():
    assert not M.of_song("ZZ031.XML", "ZZ03") and M.of_song("ZZ03B.XML", "ZZ03")
    assert not M.of_song("ZZ04.XML", "ZZ03")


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
    plan = send.Plan(lines=M.plan_song_files(t, t.song_files(), "ZZ03", "ER01", "Iridium"))
    assert sorted(ln.path for ln in plan.lines) == ["SONGS/ER01 Iridium.XML", "SONGS/ER01A Iridium.XML"]
    send.apply(plan, t)
    assert sorted(os.listdir(card / "SONGS")) == ["ER01 Iridium.XML", "ER01A Iridium.XML", "PT02.XML", "ZZ031.XML"]

    steps = send.undo_plan(send.record(plan))
    files = t.read_all() + send.song_entries(t, [s["src"] for s in steps])
    send.apply_undo(steps, t, files)
    assert [s["result"] for s in steps] == ["done", "done"]
    assert sorted(os.listdir(card / "SONGS")) == ["PT02.XML", "ZZ03.XML", "ZZ031.XML", "ZZ03A.XML"]


def test_undo_leaves_a_song_the_deluge_has_saved_since(tmp_path):
    card = _card(tmp_path, "ZZ03.XML")
    t = send.CardTarget(str(card))
    plan = send.Plan(lines=M.plan_song_files(t, t.song_files(), "ZZ03", "ER01", "Iridium"))
    send.apply(plan, t)
    (card / "SONGS" / "ER01 Iridium.XML").write_bytes(b"<song>saved again on the Deluge</song>")
    steps = send.undo_plan(send.record(plan))
    send.apply_undo(steps, t, send.song_entries(t, [s["src"] for s in steps]))
    assert steps[0]["result"].startswith("skipped")
    assert (card / "SONGS" / "ER01 Iridium.XML").exists()


def test_a_name_already_taken_fails_rather_than_overwrites(tmp_path):
    card = _card(tmp_path, "ZZ03.XML", "ER01 Iridium.XML")
    t = send.CardTarget(str(card))
    plan = send.Plan(lines=M.plan_song_files(t, t.song_files(), "ZZ03", "ER01", "Iridium"))
    send.apply(plan, t)
    assert plan.lines[0].result.startswith("failed")
    assert (card / "SONGS" / "ER01 Iridium.XML").read_bytes() == b"<song name='ER01 Iridium.XML'/>"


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
    assert [(a, b) for a, b, _ in got] == [("PT02.XML", "PT02 Fractal Dawn.XML"),
                                            ("ZZ03 SKETCH.XML", "EI01 Iridium.XML"),
                                            ("ZZ04.XML", "ZZ04 Fog.XML")], "one new name, given once"


def test_catch_up_names_a_file_whose_id_still_has_a_card_after_that_card():
    got = M.catch_up(["ZZ03.XML"], H, {"ZZ03": "Back again", "EI01": "Iridium"})
    assert [(a, b) for a, b, _ in got] == [("ZZ03.XML", "ZZ03 Back again.XML")]


def test_catch_up_says_nothing_when_every_file_is_already_right():
    assert M.catch_up(["EI01 Iridium.XML", "EI01A Iridium.XML"], H, {"EI01": "Iridium"}) == []


def test_catch_up_never_plans_onto_a_name_already_there():
    assert M.catch_up(["ZZ03.XML", "EI01 Iridium.XML"], H, {"EI01": "Iridium"}) == []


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
                           sid=SID, song_name=OLD)
    assert pump_until(app, lambda: said, 20)
    assert said[0][0] and "song file" in said[0][1]
    assert sorted(os.listdir(card / "SONGS")) == [f"PG05 {OLD}.XML", f"PG05A {OLD}.XML"]
    w.close()


def test_read_deluge_offers_to_catch_up(tmp_path, monkeypatch):
    from tests.conftest import pump_until
    card = _card(tmp_path, "ZZ03.XML")
    app, w = _window(tmp_path, monkeypatch, card)
    w.studio.journal("change genre", f"ZZ03 -> {SID}", "")

    class F:
        path = "SONGS/ZZ03.XML"
    w._offer_song_file_fixes([F()])
    assert pump_until(app, lambda: (card / "SONGS" / f"{SID} {OLD}.XML").exists(), 20)
    w.close()
