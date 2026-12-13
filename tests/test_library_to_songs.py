"""Moving the library's own patterns into the songs that use them (1.55).

Nigel, 12 Dec 2026, on what to do with the nineteen patterns already in the library once requests became
song-specific: move the ones a song uses into that song's folder, and get rid of the rest.

**The numbers here are his.** `HIS_CARDS` is what all nine of his song cards actually said after the
12 Dec read on 1.54 — nine songs, 42 clip lines, two near matches and two typed lines — and `HIS_LIBRARY` is
the nineteen patterns on Drive. The one fact the whole feature rests on is in
`test_not_one_of_his_songs_plays_a_library_pattern_exactly`: there is no exact match anywhere, which is why
the strongest evidence available is a line he typed himself.
"""
from __future__ import annotations

import json
import os

import pytest

from sm.patterns import tosongs


# ---------------------------------------------------------------- his real data, 12 Dec 2026
HIS_LIBRARY = [
    "DBDR001", "EDDR001", "EDDR002", "EDDR003", "EDDR004", "EFDR001", "IADR001", "IBDR001",
    "PADR001", "PADR002", "PADR003", "PADR004", "SDDR001", "TMBS001", "TMDR001",
    "WEDR001", "WEDR002", "WEDR003", "WEDR004",
]

# Only the lines that name a library pattern; the rest of his 42 are clips that matched nothing.
HIS_CARDS = [
    ("AD01", "AD01 Drift", []),
    ("DP01", "DP01 Joy", []),
    ("HT01", "HT01 Elektron", [{"id": "", "from": "deluge", "clip": {"n": 6, "notes": 15}}]),
    ("IB01", "IB01 Brainwaves", [{"id": "", "from": "deluge", "clip": {"n": 6, "notes": 201},
                                  "near": {"id": "IBDR001", "score": 0.92}},
                                 {"id": "IBDR001", "not_in_song": True}]),
    ("IE01", "IE01 Emerge", [{"id": "", "from": "deluge", "clip": {"n": 9, "notes": 3}}]),
    ("IM02", "IM02 Electric Choir", [{"id": "", "from": "deluge", "clip": {"n": 8, "notes": 85},
                                      "near": {"id": "WEDR002", "score": 0.933}}]),
    ("PT02", "PT02 Fractal Dawn", [{"id": "", "from": "deluge", "clip": {"n": 7, "notes": 41}}]),
    ("PT03", "PT03 HIgh Cirrus", []),
    ("WE01", "WE01 Palestrina", [{"id": "", "from": "deluge", "clip": {"n": 4, "notes": 13}},
                                 {"id": "WEDR001", "not_in_song": True}]),
]


class _Song:
    def __init__(self, sid, label, lines):
        self.sid, self.label, self.d = sid, label, {"patterns": lines}


def _songs(cards=None):
    return [_Song(*c) for c in (cards if cards is not None else HIS_CARDS)]


class _Pattern:
    def __init__(self, pid, root):
        self.pid, self.part, self.kind = pid, "drums", "kit"
        self.path = os.path.join(root, pid + ".pmpat")


class _Lib:
    def __init__(self, root, pids=None):
        self.root = root
        self.claude = [_Pattern(p, root) for p in (pids if pids is not None else HIS_LIBRARY)]


# ---------------------------------------------------------------- the finding it all rests on
def test_not_one_of_his_songs_plays_a_library_pattern_exactly(tmp_path):
    """Every line on every card is either a clip that matched nothing, a NEAR match, or a pattern he typed
    on and the song does not play. If any song played one exactly, that pattern would have an `id` on a
    `from: deluge` line — and none does. The whole operation exists because of this."""
    exact = [ln for _sid, _label, lines in HIS_CARDS for ln in lines
             if ln.get("from") == "deluge" and ln.get("id")]
    assert exact == []


def test_three_of_his_nineteen_are_named_by_a_song(tmp_path):
    p = tosongs.plan(_Lib(str(tmp_path)), _songs())
    moving = {i.pid: (i.song, i.how) for i in p.to_move}
    assert moving == {"IBDR001": ("IB01", tosongs.TYPED),
                      "WEDR001": ("WE01", tosongs.TYPED),
                      "WEDR002": ("IM02", tosongs.NEAR)}
    assert len(p.to_trash) == 16
    assert len(p.items) == 19


def test_the_plan_says_which_evidence_each_one_rests_on(tmp_path):
    """The two grades are not equally strong and the plan has to show which is which, because one is his own
    association and the other is the matcher's guess."""
    by = {i.pid: i for i in tosongs.plan(_Lib(str(tmp_path)), _songs()).items}
    assert by["IBDR001"].why == "on the song's card"
    assert by["WEDR002"].why == "a clip on the song is close to it (93%)"
    assert by["PADR001"].why == "no song names it"


def test_not_in_song_still_counts_as_his_own_association(tmp_path):
    """`not_in_song` means the song does not PLAY it — a fact about the clips, not a retraction of the line
    he typed. WEDR001 is on WE01's card with nothing else to go on, and it moves."""
    only = [c for c in HIS_CARDS if c[0] == "WE01"]
    p = tosongs.plan(_Lib(str(tmp_path), ["WEDR001"]), _songs(only))
    assert [(i.pid, i.song, i.how) for i in p.to_move] == [("WEDR001", "WE01", tosongs.TYPED)]


def test_a_typed_line_beats_a_near_match_for_the_same_pattern(tmp_path):
    """IBDR001 is both on IB01's card and the near match for one of its clips. It must not depend on which
    line was read first, and the stronger evidence has to be the one reported."""
    cards = [("ZZ01", "ZZ01 Sketch", [{"id": "", "from": "deluge", "near": {"id": "IBDR001", "score": 0.8}}]),
             ("IB01", "IB01 Brainwaves", [{"id": "IBDR001", "not_in_song": True}])]
    for order in (cards, list(reversed(cards))):
        got = tosongs.refs_from_cards(_songs(order))["IBDR001"]
        assert (got[0], got[2]) == ("IB01", tosongs.TYPED)


def test_a_pattern_no_song_names_goes_to_the_trash(tmp_path):
    p = tosongs.plan(_Lib(str(tmp_path), ["PADR003"]), _songs())
    assert [i.pid for i in p.to_trash] == ["PADR003"]
    assert p.to_move == []


def test_the_plan_touches_nothing(tmp_path):
    root = str(tmp_path)
    lib = _Lib(root)
    for pat in lib.claude:
        open(pat.path, "w").close()
    before = sorted(os.listdir(root))
    tosongs.plan(lib, _songs())
    assert sorted(os.listdir(root)) == before


def test_the_summary_counts_both_halves(tmp_path):
    assert tosongs.plan(_Lib(str(tmp_path)), _songs()).summary() == \
        "3 patterns move into song folders; 16 go to the library's trash."


# ---------------------------------------------------------------- running it
def _real_lib(root):
    """A library of real .pmpat files, so `make_song_copy` has something it can actually read."""
    from sm.patterns import library as L
    from sm.patterns import model as m
    folder = os.path.join(root, L.CLAUDE, "IDM", "Braindance", "Drums")
    os.makedirs(folder, exist_ok=True)
    pats = []
    for n, (pid, name) in enumerate((("IBDR001", "Ratchet Glass"), ("PADR003", "Cave Echo"))):
        d = {"format": m.PATTERN_FORMAT, "schema": 1, "id": pid, "name": name, "part": "drums",
             "kind": "kit", "bars": 1, "layout": "DRUMS-3", "genre": "idm braindance",
             "notes": [[t * 24, 6, "kick", 100, 100, None, None] for t in range(n + 1)]}
        path = os.path.join(folder, f"{pid} {name}" + m.PATTERN_EXT)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(d, f)
        pats.append(m.load_pattern(path))
    lib = _Lib(root, [])
    lib.claude = pats
    return lib


def test_a_moved_pattern_becomes_the_songs_own_and_keeps_where_it_came_from(tmp_path):
    """`library.make_song_copy` renames it `IB01 DR` and sets `from` to the library ID, so the provenance
    survives a move that changes the name it is known by."""
    from sm.patterns import model as m
    root = str(tmp_path / "Patterns")
    lib = _real_lib(root)
    gone = []
    p = tosongs.plan(lib, _songs())
    tosongs.run(lib, p, gone.extend)
    made = os.path.join(root, "Songs", "IB01 Brainwaves", "IB01 DR" + m.PATTERN_EXT)
    assert os.path.isfile(made)
    got = m.load_pattern(made)
    assert got.pid == "IB01 DR" and got.origin == "IBDR001" and got.song == "IB01"
    assert len(gone) == 2, "the original and the one nothing names both go to the trash"
    assert sorted(os.path.basename(x) for x in gone) == \
        ["IBDR001 Ratchet Glass.pmpat", "PADR003 Cave Echo.pmpat"]


def test_nothing_is_removed_by_this_module_itself(tmp_path):
    """Everything goes through `sm/deletion.py`, passed in — so Undo stays the one way back and this cannot
    become a second thing that takes files out of a library."""
    src = open(os.path.join(os.path.dirname(tosongs.__file__), "tosongs.py"), encoding="utf-8").read()
    for bad in ("os.remove", "os.unlink", "shutil.rmtree", "os.rmdir"):
        assert bad not in src


def test_the_copies_are_made_before_anything_is_removed(tmp_path):
    """A failure part-way has to leave the library whole with a few extra song copies in it, never patterns
    that are in neither place."""
    root = str(tmp_path / "Patterns")
    lib = _real_lib(root)
    seen = {}

    def delete(paths):
        seen["at_delete"] = os.path.isfile(
            os.path.join(root, "Songs", "IB01 Brainwaves", "IB01 DR.pmpat"))
    tosongs.run(lib, tosongs.plan(lib, _songs()), delete)
    assert seen["at_delete"] is True


def test_an_unticked_item_is_left_alone(tmp_path):
    root = str(tmp_path / "Patterns")
    lib = _real_lib(root)
    p = tosongs.plan(lib, _songs())
    for i in p.items:
        i.tick = False
    gone = []
    tosongs.run(lib, p, gone.extend)
    assert gone == []
    assert not os.path.isdir(os.path.join(root, "Songs"))


# ---------------------------------------------------------------- what it leaves on the card
def test_it_says_what_it_leaves_behind_on_the_deluge(tmp_path):
    """A moved pattern's file is still on the card under its old name in its genre folder, and so are the
    trashed ones. Said rather than fixed — sending the moved ones again is what puts them right."""
    p = tosongs.plan(_Lib(str(tmp_path)), _songs())
    files = [{"path": "PATTERNS/RHYTHMIC/KIT/IDM/Braindance/IBDR001 Ratchet Glass.XML"},
             {"path": "PATTERNS/RHYTHMIC/KIT/Psy/Ambient/PADR003 Cave Echo.XML"},
             {"path": "PATTERNS/RHYTHMIC/KIT/PT02 Fractal Dawn/PT02 DR.XML"}]
    got = tosongs.stale_on_card(p, files)
    assert got == ["PATTERNS/RHYTHMIC/KIT/IDM/Braindance/IBDR001 Ratchet Glass.XML",
                   "PATTERNS/RHYTHMIC/KIT/Psy/Ambient/PADR003 Cave Echo.XML"]


def test_a_longer_id_that_merely_starts_the_same_is_not_claimed(tmp_path):
    p = tosongs.plan(_Lib(str(tmp_path), ["IBDR001"]), _songs())
    files = [{"path": "PATTERNS/RHYTHMIC/KIT/IDM/IBDR0011 Something Else.XML"}]
    assert tosongs.stale_on_card(p, files) == []


@pytest.mark.parametrize("name", ["IBDR001.XML", "IBDR001 Ratchet Glass.XML", "IBDR001_old.XML"])
def test_the_card_file_is_matched_however_it_is_named(tmp_path, name):
    p = tosongs.plan(_Lib(str(tmp_path), ["IBDR001"]), _songs())
    assert tosongs.stale_on_card(p, [{"path": "PATTERNS/RHYTHMIC/KIT/" + name}]) == \
        ["PATTERNS/RHYTHMIC/KIT/" + name]


# ---------------------------------------------------------------- end to end, through the window
def test_moving_the_library_from_the_window(tmp_path, monkeypatch):
    """The real action on the real window against his real cards, with only the dialog's answer stubbed.

    A harness that called `tosongs.run` directly would prove nothing about the one function he presses — the
    rule 1.34.2 cost a release to learn.
    """
    import os as _os
    _os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
    from sm import song as S
    from sm import studio as ST
    from sm.patterns import library as L
    from sm.patterns import model as m
    from sm.patterns.ui import tosongs_ui
    from sm.settings import Settings
    from sm.ui.main_window import MainWindow
    from tests.conftest import make_studio, pump_until

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(tosongs_ui.ToSongsDialog, "exec", lambda self: QDialog.Accepted)

    root = make_studio(str(tmp_path / "Studio"))
    # His genres, which the built-in list has not got. A pattern whose genre code this install does not
    # know is a `problem` and never reaches `lib.claude` at all — so without these, three of the four would
    # be invisible to the plan and the test would quietly prove nothing.
    from sm import genres
    table = {c: (genres.family_of(c), genres.sub_of(c)) for c in genres.DEFAULT_GENRES}
    table.update({"IB": ("IDM", "Braindance"), "WE": ("Downtempo", "Ethnic"), "PA": ("Psy", "Ambient"),
                  "IM": ("IDM", "Melodic"), "IE": ("IDM", "Ethereal"), "AD": ("Ambient", "Drone"),
                  "DP": ("Downtempo", "Pop"), "HT": ("House", "Tech")})
    genres.save(os.path.join(root, "Songs", "_Studio Manager", genres.FILE), table)

    st = ST.open_studio(root)          # genres first: the Studio reads the list when it opens
    for sid, label, lines in HIS_CARDS:
        s = S.new(sid, label.split(" ", 1)[1] if " " in label else "", "")
        st._add(s)
        card = st.song(sid)
        card.d["patterns"] = [dict(x) for x in lines]
        card.save()

    pats = os.path.join(root, "Patterns")
    # distinct notes per pattern: four with the same notes share one content hash and the scan keeps one.
    # Each goes in the folder its own genre code names, as the library's own rule requires.
    where = {"IBDR001": ("IDM", "Braindance"), "WEDR001": ("Downtempo", "Ethnic"),
             "WEDR002": ("Downtempo", "Ethnic"), "PADR003": ("Psy", "Ambient")}
    for n, pid in enumerate(("IBDR001", "WEDR001", "WEDR002", "PADR003")):
        fam, sub = where[pid]
        folder = os.path.join(pats, L.CLAUDE, fam, sub, "Drums")
        os.makedirs(folder, exist_ok=True)
        d = {"format": m.PATTERN_FORMAT, "schema": 1, "id": pid, "name": "X", "part": "drums",
             "kind": "kit", "bars": 1, "layout": "DRUMS-3", "genre": f"{fam.lower()} {sub.lower()}",
             "notes": [[t * 24, 6, "kick", 100, 100, None, None] for t in range(n + 1)]}
        with open(os.path.join(folder, pid + " X" + m.PATTERN_EXT), "w", encoding="utf-8") as f:
            json.dump(d, f)

    cfg = Settings.load()
    cfg.update({"studio_root": root, "first_run_done": True, "one_oh_done": True,
                "deluge": str(tmp_path / "nocard"), "update_check": "manual"})
    w = MainWindow(cfg)
    w.show(); app.processEvents()
    pw = w._patterns_window()
    assert pump_until(app, lambda: pw.lib is not None and not pw.scanning, 20), "the library should scan"
    # the four written above plus whatever `make_studio` seeds — all of the seeded ones are named by no
    # song, so they go to the trash with the rest, which is exactly the shape of his own library
    seeded = len(pw.lib.claude) - 4
    assert seeded >= 1, "make_studio seeds a few patterns of its own"

    pw.move_library_into_songs()
    assert pump_until(app, lambda: os.path.isdir(os.path.join(pats, "Songs")), 20)

    assert os.path.isfile(os.path.join(pats, "Songs", "IB01 Brainwaves", "IB01 DR" + m.PATTERN_EXT))
    assert os.path.isfile(os.path.join(pats, "Songs", "WE01 Palestrina", "WE01 DR" + m.PATTERN_EXT))
    assert os.path.isfile(os.path.join(pats, "Songs", "IM02 Electric Choir", "IM02 DR" + m.PATTERN_EXT))
    assert not os.path.isdir(os.path.join(pats, "Songs", "PT02 Fractal Dawn")), "nothing names PADR003"
    left = [f for _d, _s, fs in os.walk(os.path.join(pats, L.CLAUDE)) for f in fs
            if f.endswith(m.PATTERN_EXT)]
    assert left == [], "every original left its genre folder"

    from sm import deletion as D
    recs = D.history(root)
    assert recs and recs[0].moves, "it went to the library's trash, with a record Undo can use"
    assert len(recs[0].moves) == 4 + seeded, "three originals, one nothing names, and the seeded ones"
    w.close()
