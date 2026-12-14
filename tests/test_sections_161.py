"""1.61: a section is one pattern per part, with no letters, and a section can be taken out of a song.

Nigel, 13 Dec 2026: *It's too difficult to keep track of variations on requests. I just want the request to
nail a section, then update the section either by a request or by the deluge section changing. So no more
A, B, C. I also want the ability to remove a section entirely.* For the sections 1.60 had already lettered:
*keep the latest*. Removing a section keeps its clips on the Deluge.
"""
from __future__ import annotations

import json
import os
import time

from sm import deletion as D
from sm import migrations
from sm import song as S
from sm.patterns import library as L


def _pat(folder, pid, section, when, **extra):
    d = {"format": "pattern-manager-pattern", "schema": 1, "id": pid, "name": section, "part": "drums",
         "kind": "kit", "bars": 4, "layout": "DRUMS-3", "section": section, "song": pid.split()[0],
         "notes": [[0, 24, "kick", 100, 100, None, None]], **extra}
    path = os.path.join(folder, pid + ".pmpat")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(d, fh)
    os.utime(path, (when, when))
    return path


def _studio(tmp_path):
    root = str(tmp_path)
    pf = os.path.join(root, "Patterns", "Songs", "PT02 Fractal Dawn")
    os.makedirs(pf)
    now = time.time()
    _pat(pf, "PT02 DR Intro A", "Intro A", now - 300)
    _pat(pf, "PT02 DR Intro B", "Intro B", now - 100)       # the latest Intro
    _pat(pf, "PT02 DR Intro C", "Intro C", now - 200)
    _pat(pf, "PT02 BS Chorus A", "Chorus A", now - 50, part="bass")
    _pat(pf, "PT02 DR Groove A", "Groove A", now - 50)       # not one of the app's sections: never lettered
    with open(os.path.join(pf, "feedback.json"), "w", encoding="utf-8") as fh:
        json.dump({"song": "PT02", "patterns": {"PT02 DR Intro B": {"verdict": "kept", "why": "tight"}},
                   "gone": {}}, fh)
    sf = os.path.join(root, "Songs", "PT02 Fractal Dawn")
    os.makedirs(sf)
    card = S.new("PT02", "Fractal Dawn", "PT")
    card.d["patterns"] = [{"id": "PT02 DR Intro A"}, {"id": "PT02 DR Intro B"}, {"id": "PT02 BS Chorus A"},
                          {"id": "", "clip": {"n": 1}, "near": {"id": "PT02 DR Intro B", "score": 0.9}},
                          {"id": "", "clip": {"n": 2}, "near": {"id": "PT02 DR Intro A", "score": 0.8}}]
    card.save(os.path.join(sf, "PT02.song"))
    return root, pf, os.path.join(sf, "PT02.song")


def test_the_latest_lettered_section_becomes_the_plain_one(tmp_path):
    root, pf, cardp = _studio(tmp_path)
    said = L.unletter_sections(root)
    have = sorted(f for f in os.listdir(pf) if f.endswith(".pmpat"))
    assert have == ["PT02 BS Chorus.pmpat", "PT02 DR Groove A.pmpat", "PT02 DR Intro.pmpat"]
    d = json.load(open(os.path.join(pf, "PT02 DR Intro.pmpat"), encoding="utf-8"))
    assert d["id"] == "PT02 DR Intro" and d["section"] == "Intro" and d["name"] == "Intro"
    assert d["notes"] and d["layout"] == "DRUMS-3", "everything but the ID, name and section is kept"
    assert any("PT02 DR Intro B is now PT02 DR Intro" in x for x in said)
    fb = json.load(open(os.path.join(pf, "feedback.json"), encoding="utf-8"))
    assert fb["patterns"]["PT02 DR Intro"]["why"] == "tight", "his verdict follows the pattern"


def test_the_older_ones_go_to_the_trash_where_undo_can_find_them(tmp_path):
    root, pf, _ = _studio(tmp_path)
    L.unletter_sections(root)
    recs = D.history(root)
    assert recs and sorted(os.path.basename(m["rel"]) for m in recs[0].moves) == \
        ["PT02 DR Intro A.pmpat", "PT02 DR Intro C.pmpat"]
    assert not D.undo(root, recs[0])
    assert os.path.exists(os.path.join(pf, "PT02 DR Intro A.pmpat"))


def test_the_card_follows_the_ids(tmp_path):
    root, _, cardp = _studio(tmp_path)
    L.unletter_sections(root)
    lines = S.load(cardp).patterns()
    assert [x["id"] for x in lines] == ["PT02 DR Intro", "PT02 BS Chorus", "", ""]
    assert lines[2]["near"]["id"] == "PT02 DR Intro"
    assert "near" not in lines[3], "a clip that was closest to a deleted pattern no longer points at it"


def test_it_runs_once_and_then_does_nothing(tmp_path):
    root, pf, cardp = _studio(tmp_path)
    L.unletter_sections(root)
    before = (sorted(os.listdir(pf)), open(cardp, encoding="utf-8").read())
    assert L.unletter_sections(root) == []
    assert (sorted(os.listdir(pf)), open(cardp, encoding="utf-8").read()) == before


def test_a_plain_section_already_there_is_never_overwritten(tmp_path):
    root, pf, _ = _studio(tmp_path)
    _pat(pf, "PT02 DR Intro", "Intro", time.time())
    said = L.unletter_sections(root)
    assert os.path.exists(os.path.join(pf, "PT02 DR Intro B.pmpat"))
    assert any("already there" in x for x in said)


def test_it_is_a_migration_step():
    assert any(fn.__name__ == "_unletter_sections" for _, fn in migrations.STEPS)
    assert migrations.STEPS[-1][1].__name__ == "_unletter_sections"


# ---------------------------------------------------------------- remove a section
def test_removing_a_section_takes_its_lines_and_its_arrangement_entries():
    card = S.new("PT02", "Fractal Dawn", "PT")
    card.d["patterns"] = [{"id": "PT02 DR Intro"}, {"id": "PT02 BS Intro"}, {"id": "PT02 DR Chorus"},
                          {"id": "", "clip": {"n": 1, "section": "Intro"}}]
    card.d["arrangement"] = [["intro", 16], ["chorus", 32], ["intro-a", 8]]
    card.d["section_names"] = {"intro": "Intro", "chorus": "Chorus", "intro-a": "Intro A"}
    assert S.remove_section(card, "Intro", ["PT02 DR Intro", "PT02 BS Intro"])
    assert [x["id"] for x in card.patterns()] == ["PT02 DR Chorus", ""], \
        "an unmatched clip stays: it is still in the Deluge song"
    assert card.arrangement() == [["chorus", 32]]
    assert card.section_names() == {"chorus": "Chorus"}
    assert not S.remove_section(card, "Intro", []), "nothing left to take"


def test_a_section_of_his_own_is_not_taken_with_a_lettered_one():
    card = S.new("PT02", "Fractal Dawn", "PT")
    card.d["arrangement"] = [["groove-a", 16], ["groove", 8]]
    card.d["section_names"] = {"groove-a": "Groove A", "groove": "Groove"}
    S.remove_section(card, "Groove A", [])
    assert card.arrangement() == [["groove", 8]]


def test_remove_section_never_writes_the_deluge():
    """His choice: the clips stay. The Patterns window's remove goes through the delete path and the card
    hook, and nothing in it sends or writes to the instrument."""
    import inspect
    from sm.patterns.ui.main_window import MainWindow as W
    src = inspect.getsource(W.remove_section)
    assert "do_delete" in src and "remove_section" in src
    for bad in ("send_patterns", "usb", "deluge_xml", "CardTarget", "UsbTarget", "os.remove"):
        assert bad not in src


def test_the_window_removes_every_part_of_a_section_and_nothing_else(tmp_path, monkeypatch):
    """Driven through the real Patterns window and the real delete path; only the confirmation is answered."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from sm.patterns.db import DB
    from sm.patterns.ui.main_window import MainWindow
    from sm.ui import delete_dialog as DD
    root = str(tmp_path)
    pf = os.path.join(root, "Patterns", "Songs", "PT02 Fractal Dawn")
    os.makedirs(pf)
    now = time.time()
    _pat(pf, "PT02 DR Intro", "Intro", now)
    _pat(pf, "PT02 BS Intro", "Intro", now, part="bass")
    _pat(pf, "PT02 DR Chorus", "Chorus", now)
    db = DB(str(tmp_path / "library.db"))
    lib = L.scan(os.path.join(root, "Patterns"), db)
    w = MainWindow(settings={"library_root": os.path.join(root, "Patterns")}, db=db)
    w.lib, w.db = lib, db
    told = []

    class Hooks:
        def song_label(self, sid):
            return "PT02 Fractal Dawn"

        def remove_section(self, sid, sec, pids):
            told.append((sid, sec, sorted(pids)))
    w.hooks = Hooks()
    monkeypatch.setattr(DD, "studio_root", lambda _w: root)
    monkeypatch.setattr(DD, "confirm", lambda _w, _plan: True)
    monkeypatch.setattr(w, "scan", lambda *a, **k: None)
    assert w._sections_of("PT02") == ["Intro", "Chorus"]
    assert w.remove_section("PT02", "Intro") is True
    assert sorted(f for f in os.listdir(pf) if f.endswith(".pmpat")) == ["PT02 DR Chorus.pmpat"]
    assert told == [("PT02", "Intro", ["PT02 BS Intro", "PT02 DR Intro"])]
    assert not db.verdict("PT02 DR Intro")["verdict"], "taking a section out is not a verdict on it"
    assert D.history(root)[0].moves, "Undo can put it back"
    w.close()
