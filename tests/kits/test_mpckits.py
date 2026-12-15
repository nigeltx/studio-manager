"""MPC kits in the Kits library (1.39), and the two round-trip fixes that went with them (1.38.1).

The library reads these from the normalization RECORD rather than from a walk, so the first thing worth
asserting is that the card is not needed: every test here builds a record on disk and nothing else.
"""
from __future__ import annotations

import json
import os

import pytest

from sm import genres as _genres
from sm.kits.library import ids as kitids
from sm.kits.library import mpckits as MK
from sm.kits.library import mpcrecord as R
from sm.kits.library import mpcsources as S


TECHNO = "com.akaipro.mpc.expansion.techno"
CDM = "com.akaipro.mpc.expansion.classicdrummachines"


def _record(tmp_path, entries: dict) -> str:
    root = str(tmp_path / "Kits")
    os.makedirs(os.path.join(root, "_Studio Manager"), exist_ok=True)
    with open(R.record_path(root), "w", encoding="utf-8") as f:
        json.dump({"programs": entries}, f)
    return root


def _entry(pack, pid, name, **extra):
    e = {"pack": pack, "pack_id": pid, "name": name, "where": "card",
         "normalized": "2026-12-09 10:40", "by": "app", "standard": "MPC",
         "written_sha1": "0" * 40, "map": {"kick": 1, "snare": 3}, "silent": [],
         "original": f"MPC\\Sources\\Paid\\{pack}\\{name}"}
    e.update(extra)
    return e


# ---------------------------------------------------------------- read without a card
def test_the_list_is_built_from_the_record_so_no_card_is_needed(tmp_path):
    root = _record(tmp_path, {
        f"{TECHNO}/TMMP002 Astral F#m 135.xpm": _entry("Techno", TECHNO, "TMMP002 Astral F#m 135.xpm",
                                                       id="TMMP002"),
        f"{CDM}/KEMP001 SFM 110 Hard 125.xtd": _entry("Classic Drum Machines", CDM,
                                                      "KEMP001 SFM 110 Hard 125.xtd", id="KEMP001"),
    })
    kits = MK.read(root)
    assert [k.kid for k in kits] == ["KEMP001", "TMMP002"], "sorted by pack, then name"
    assert all(k.synth == "mpc" for k in kits)


def test_a_library_with_no_record_yet_is_empty_not_an_error(tmp_path):
    assert MK.read(str(tmp_path / "Kits")) == []
    assert MK.read("") == []


# ---------------------------------------------------------------- what a kit says about itself
def test_the_name_drops_the_id_and_the_extension(tmp_path):
    root = _record(tmp_path, {f"{CDM}/KEMP001 SFM 110 Hard 125.xtd":
                              _entry("Classic Drum Machines", CDM, "KEMP001 SFM 110 Hard 125.xtd",
                                     id="KEMP001")})
    k = MK.read(root)[0]
    assert k.name == "SFM 110 Hard 125"
    assert k.ext == ".xtd"
    assert k.label == k.name


def test_the_genre_comes_from_the_id_not_from_akais_name(tmp_path):
    """After the 1.37 rename Akai's genre field is gone from the file name, and the ID's first two letters
    are the sub-genre — the same reading `mpcids.plan` does."""
    code = next(iter(_genres.SUBS))
    kid = kitids.fmt(code + "MP", 7)
    root = _record(tmp_path, {f"{CDM}/{kid} Some Kit.xtd":
                              _entry("Classic Drum Machines", CDM, f"{kid} Some Kit.xtd", id=kid)})
    k = MK.read(root)[0]
    assert k.code == code
    assert k.genre == _genres.GENRES[code].lower()
    assert k.family == _genres.family_of(code)


def test_a_kit_with_no_id_has_no_genre_rather_than_a_guess(tmp_path):
    """Nigel's `Multi-F9 Neptune Kick`, left undecided on his say-so."""
    root = _record(tmp_path, {f"{CDM}/Multi-F9 Neptune Kick.xpm":
                              _entry("Classic Drum Machines", CDM, "Multi-F9 Neptune Kick.xpm")})
    k = MK.read(root)[0]
    assert k.kid == "" and k.code == "" and k.genre == ""


def test_the_id_is_read_off_the_name_when_the_entry_has_none(tmp_path):
    """How a second PC agrees, and how a kit survives a revert that dropped its entry."""
    root = _record(tmp_path, {f"{CDM}/KEMP001 SFM 110 Hard 125.xtd":
                              _entry("Classic Drum Machines", CDM, "KEMP001 SFM 110 Hard 125.xtd")})
    assert MK.read(root)[0].kid == "KEMP001"


def test_the_source_is_the_pack(tmp_path):
    root = _record(tmp_path, {f"{TECHNO}/TMMP002 Astral.xpm":
                              _entry("Techno", TECHNO, "TMMP002 Astral.xpm", id="TMMP002")})
    k = MK.read(root)[0]
    assert k.kind == "pack" and k.who == "Techno"
    assert k.source_label == "Techno", "the title says it; 'Pack › Techno' would only be longer"


def test_an_mpc_kit_has_no_folder_and_no_rows(tmp_path):
    """Both are load-bearing: Delete works on a folder, and the Deluge kit page renders rows. An MPC kit is
    Akai's file on the card and the app never removes it."""
    root = _record(tmp_path, {f"{TECHNO}/TMMP002 Astral.xpm":
                              _entry("Techno", TECHNO, "TMMP002 Astral.xpm", id="TMMP002")})
    k = MK.read(root)[0]
    assert k.folder == "" and k.rows == [] and k.song == "" and k.problem == ""


# ---------------------------------------------------------------- state
def test_state_reports_what_the_record_knows_and_never_claims_the_card_agrees(tmp_path):
    root = _record(tmp_path, {
        f"{TECHNO}/A.xpm": _entry("Techno", TECHNO, "A.xpm"),
        f"{TECHNO}/B.xpm": _entry("Techno", TECHNO, "B.xpm", silent=["shaker", "rim"]),
        f"{TECHNO}/C.xpm": _entry("Techno", TECHNO, "C.xpm", normalized=""),
    })
    by = {k.name: k.state for k in MK.read(root)}
    assert by["A"] == "Normalized · 2 of 2"
    assert by["B"] == "Normalized · 2 of 4", "voices placed, not silent — 450 of Nigel's 454 are silent"
    assert by["C"] == "Not normalized"
    assert "ok" not in " ".join(by.values()).lower(), \
        "'ok' is mpcrecord.state_of's word and has to be earned against the card"


# ---------------------------------------------------------------- the two views
def test_the_pack_view_groups_by_pack(tmp_path):
    root = _record(tmp_path, {
        f"{TECHNO}/A.xpm": _entry("Techno", TECHNO, "A.xpm"),
        f"{TECHNO}/B.xpm": _entry("Techno", TECHNO, "B.xpm"),
        f"{CDM}/C.xtd": _entry("Classic Drum Machines", CDM, "C.xtd"),
    })
    packs = MK.by_pack(MK.read(root))
    assert sorted(packs) == ["Classic Drum Machines", "Techno"]
    assert len(packs["Techno"]) == 2


def test_sources_groups_packs_by_how_they_were_acquired(tmp_path):
    root = _record(tmp_path, {
        f"{TECHNO}/A.xpm": _entry("Techno", TECHNO, "A.xpm"),
        f"{CDM}/C.xtd": _entry("Classic Drum Machines", CDM, "C.xtd"),
    })
    kinds = MK.packs_by_kind(MK.read(root), kits_root=root)
    assert set(kinds["paid"]) == {"Techno"}
    # Classic Drum Machines ships with the instrument (1.43), so it groups under Factory. The point of the
    # test is the grouping, not which tier these two land in.
    assert set(kinds["factory"]) == {"Classic Drum Machines"}
    assert "free" not in kinds


def test_an_unplaced_pack_is_grouped_on_its_own_rather_than_guessed(tmp_path):
    root = _record(tmp_path, {"com.akaipro.mpc.expansion.boughtlater/A.xtd":
                              _entry("Bought Later", "com.akaipro.mpc.expansion.boughtlater", "A.xtd")})
    kinds = MK.packs_by_kind(MK.read(root), kits_root=root)
    assert set(kinds) == {""}, "guessing an acquisition would file a paid pack under Free"


# ---------------------------------------------------------------- 1.38.1: the revert round trip
def _program(path: str, body: bytes = b"<MPCVObject><Program/></MPCVObject>") -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(body)
    return path


def test_normalizing_again_restores_the_id_from_the_file_name(tmp_path):
    """Revert drops the whole entry, so a kit reverted and normalized again came back with no ID — which is
    what happened to Nigel's KAMP002 on 9 Dec, the first time Revert ran after the rename."""
    from sm.kits.library import mpcnorm as N
    root = str(tmp_path / "Kits")
    p = _program(str(tmp_path / "card" / "Techno" / "KAMP002 BFD Funk Kit 103.xtd"))
    rec = R.Record(root)
    plan = N.Plan(p, pack="Techno")
    entry = rec.put(plan, p, where="card")
    assert entry["id"] == "KAMP002"


def test_a_name_with_no_id_in_it_gets_no_id(tmp_path):
    from sm.kits.library import mpcnorm as N
    root = str(tmp_path / "Kits")
    p = _program(str(tmp_path / "card" / "Techno" / "Acoustic-Kit-BFD Funk Kit 103.xtd"))
    entry = R.Record(root).put(N.Plan(p, pack="Techno"), p)
    assert not entry.get("id")


def test_keeping_an_original_again_under_the_id_name_does_not_make_a_second_copy(tmp_path):
    """The 9 Dec duplicate: Revert puts Akai's bytes back over a file now named by ID, so normalizing again
    looked for `KAMP002 …` beside the kept `Acoustic-Kit-…`, missed, and saved the same bytes twice."""
    root = str(tmp_path / "Kits")
    rec = R.Record(root)
    akai = _program(str(tmp_path / "card" / "Acoustic-Kit-BFD Funk Kit 103.xtd"))
    first = rec.keep_original(akai, "Acoustic Drum Tools", TECHNO)

    renamed = _program(str(tmp_path / "card" / "KAMP002 BFD Funk Kit 103.xtd"))   # same bytes, ID name
    again = rec.keep_original(renamed, "Acoustic Drum Tools", TECHNO)

    assert again == first, "the kept original is reused, not duplicated under the new name"
    folder = os.path.dirname(os.path.join(root, first))
    assert os.listdir(folder) == ["Acoustic-Kit-BFD Funk Kit 103.xtd"]


def test_a_genuinely_different_kit_is_still_kept(tmp_path):
    """The skip is only ever taken on identical bytes, so nothing can be lost to a name that merely looks
    alike — a wrong original would make Revert restore the wrong kit."""
    root = str(tmp_path / "Kits")
    rec = R.Record(root)
    a = _program(str(tmp_path / "card" / "Kit A.xtd"), b"<MPCVObject>A</MPCVObject>")
    b = _program(str(tmp_path / "card" / "Kit B.xtd"), b"<MPCVObject>B</MPCVObject>")
    rec.keep_original(a, "Techno", TECHNO)
    kept_b = rec.keep_original(b, "Techno", TECHNO)
    folder = os.path.dirname(os.path.join(root, kept_b))
    assert sorted(os.listdir(folder)) == ["Kit A.xtd", "Kit B.xtd"]
    with open(os.path.join(root, kept_b), "rb") as f:
        assert f.read() == b"<MPCVObject>B</MPCVObject>"


def test_akais_copy_still_wins_when_the_same_name_comes_back(tmp_path):
    """Unchanged from before: the first copy is the one Akai shipped and is never replaced."""
    root = str(tmp_path / "Kits")
    rec = R.Record(root)
    p = _program(str(tmp_path / "card" / "Kit.xtd"), b"<MPCVObject>akai</MPCVObject>")
    kept = rec.keep_original(p, "Techno", TECHNO)
    _program(p, b"<MPCVObject>the app's own output, longer</MPCVObject>")
    assert rec.keep_original(p, "Techno", TECHNO) == kept
    with open(os.path.join(root, kept), "rb") as f:
        assert f.read() == b"<MPCVObject>akai</MPCVObject>"


# ---------------------------------------------------------------- the window, driven for real
# The 1.34.3 rule: a UI harness must drive the function that reads the data, not be handed its answer.
# So these build a record on disk, open the real Kits window, and call its real scan.
@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _window(tmp_path, entries: dict):
    from sm.kits.library import layout as L
    from sm.kits.ui.main_window import MainWindow
    root = _record(tmp_path, entries)
    L.make_library(root)
    w = MainWindow(root)
    w.scan()
    return w, root


def _tree_rows(w) -> list:
    out = []

    def walk(it, depth=0):
        out.append((depth, it.text(0)))
        for i in range(it.childCount()):
            walk(it.child(i), depth + 1)
    for i in range(w.tree.topLevelItemCount()):
        walk(w.tree.topLevelItem(i))
    return out


def test_the_window_lists_mpc_kits_under_library_and_sources(qapp, tmp_path):
    code = next(iter(_genres.SUBS))
    kid = kitids.fmt(code + "MP", 1)
    w, _root = _window(tmp_path, {
        f"{TECHNO}/{kid} Astral.xpm": _entry("Techno", TECHNO, f"{kid} Astral.xpm", id=kid),
        f"{CDM}/C.xtd": _entry("Classic Drum Machines", CDM, "C.xtd"),
    })
    assert len(w.kits) == 2
    text = [t for _d, t in _tree_rows(w)]
    assert any(t.startswith("MPC") for t in text), "the instrument is in the tree"
    assert any("Techno" in t for t in text), "its packs hang under SOURCES"
    assert any(t.startswith("All kits  (2)") for t in text)


def test_the_list_shows_the_pack_and_the_state(qapp, tmp_path):
    w, _root = _window(tmp_path, {
        f"{TECHNO}/A.xpm": _entry("Techno", TECHNO, "A.xpm", silent=["rim"]),
    })
    w.refresh()
    headers = [w.table.horizontalHeaderItem(c).text() for c in range(w.table.columnCount())]
    assert headers[-1] == "State"
    row = [w.table.item(0, c).text() for c in range(w.table.columnCount())]
    assert "Techno" in row and "Normalized · 2 of 3" in row


def test_choosing_an_mpc_kit_opens_the_mpc_page_not_the_deluge_one(qapp, tmp_path):
    code = next(iter(_genres.SUBS))
    kid = kitids.fmt(code + "MP", 1)
    w, _root = _window(tmp_path, {
        f"{TECHNO}/{kid} Astral.xpm": _entry("Techno", TECHNO, f"{kid} Astral.xpm", id=kid,
                                             map={"kick": 1, "snare": 3}, silent=["shaker"]),
    })
    w.refresh()
    w.show_kit(w.rows[0])
    assert w.center.currentWidget() is w.mpcview
    assert kid in w.mpcview.title.text() and "Astral" in w.mpcview.title.text()
    assert w.mpcview.table.rowCount() > 0, "the standard's voices are listed"
    assert "shaker" in w.mpcview.note.text()


def test_the_mpc_page_puts_each_voice_on_its_pad(qapp, tmp_path):
    from sm.kits.ui.mpckitview import pad_label
    assert pad_label(1) == ("A01", "A")
    assert pad_label(16) == ("A16", "A")
    assert pad_label(17) == ("B01", "B")
    assert pad_label(128) == ("H16", "H")
    assert pad_label(0)[0] == "—" and pad_label(129)[0] == "—"

    w, _root = _window(tmp_path, {
        f"{TECHNO}/A.xpm": _entry("Techno", TECHNO, "A.xpm", map={"kick": 1, "snare": 17}),
    })
    w.refresh()
    w.show_kit(w.rows[0])
    cells = {}
    for r in range(w.mpcview.table.rowCount()):
        cells[w.mpcview.table.item(r, 0).text()] = w.mpcview.table.item(r, 2).text()
    assert cells.get("kick") == "A01"
    assert cells.get("snare") == "B01"


def test_an_mpc_kit_cannot_be_deleted_from_the_library(qapp, tmp_path):
    w, _root = _window(tmp_path, {f"{TECHNO}/A.xpm": _entry("Techno", TECHNO, "A.xpm")})
    w.refresh()
    w.table.selectRow(0)
    # 1.63: asked of the menu the window really builds, not of its source text - the old check read the
    # source for one spelling of the guard, and the guard had to grow when built kits became deletable.
    from PySide6.QtWidgets import QMenu
    from sm.kits.ui import main_window as KW
    seen = {}

    class Menu(QMenu):
        def exec(self, *_a):
            seen.update({a.text(): a.isEnabled() for a in self.actions() if a.text()})
    orig = KW.QMenu
    KW.QMenu = Menu
    try:
        w._table_menu(w.table.viewport().rect().center())
    finally:
        KW.QMenu = orig
    assert seen.get("Delete from the library…") is False, seen
    assert all(k.folder == "" for k in w.kits), "nothing for a delete plan to act on either"


def test_the_deluge_smart_lists_do_not_fill_with_mpc_kits(qapp, tmp_path):
    w, _root = _window(tmp_path, {
        f"{TECHNO}/A.xpm": _entry("Techno", TECHNO, "A.xpm"),
        f"{TECHNO}/B.xpm": _entry("Techno", TECHNO, "B.xpm", silent=["rim"]),
    })
    assert w._filter({"smart": "nosong"}) == [], "'in no song' is a question about Deluge kits"
    assert w._filter({"smart": "offstandard"}) == [], "DRUMS-3 is judged from a Deluge kit's rows"
    assert len(w._filter({"smart": "thin"})) == 2, "both place only two voices"
    assert len(w._filter({"smart": "noid"})) == 2


def test_opening_the_mpc_target_row_is_matched_on_data_not_on_its_label(qapp, tmp_path):
    """1.39 put a count after "MPC", and a label is not an identity."""
    w, _root = _window(tmp_path, {f"{TECHNO}/A.xpm": _entry("Techno", TECHNO, "A.xpm")})
    found = []

    from PySide6.QtCore import Qt

    def walk(it):
        d = it.data(0, Qt.UserRole) or {}
        if d.get("opens") == "mpc":
            found.append(it.text(0))
        for i in range(it.childCount()):
            walk(it.child(i))
    for i in range(w.tree.topLevelItemCount()):
        walk(w.tree.topLevelItem(i))
    assert found and found[0].startswith("MPC  (1)")


def test_thin_means_too_few_voices_to_carry_a_beat(tmp_path):
    """Kick, snare, two hats and a clap is five, and that is the floor before a pattern plays as anything."""
    full = {v: i + 1 for i, v in enumerate(
        ["kick", "snare", "chat", "ohat", "clap", "rim", "perc"])}
    root = _record(tmp_path, {
        f"{TECHNO}/Rich.xpm": _entry("Techno", TECHNO, "Rich.xpm", map=full),
        f"{TECHNO}/Bare.xpm": _entry("Techno", TECHNO, "Bare.xpm", map={"kick": 1, "snare": 3}),
        f"{TECHNO}/Edge.xpm": _entry("Techno", TECHNO, "Edge.xpm",
                                     map={v: i + 1 for i, v in enumerate(
                                         ["kick", "snare", "chat", "ohat", "clap"])}),
    })
    by = {k.name: k for k in MK.read(root)}
    assert by["Bare"].thin and by["Bare"].placed == 2
    assert not by["Edge"].thin, "exactly five is enough"
    assert not by["Rich"].thin


def test_an_id_whose_code_this_install_does_not_know_is_not_called_ungenred(tmp_path):
    """A second PC with a stale genres.json. The kit has a genre — the list just hasn't caught up — so
    showing the code beats claiming it has none."""
    # 1.51: ZZ is the sketch genre now, so QQ is the code this install does not know
    root = _record(tmp_path, {f"{TECHNO}/QQMP001 Kit.xpm":
                              _entry("Techno", TECHNO, "QQMP001 Kit.xpm", id="QQMP001")})
    k = MK.read(root)[0]
    assert k.code == "QQ"
    assert k.family == "QQ", "not 'No genre yet'"
