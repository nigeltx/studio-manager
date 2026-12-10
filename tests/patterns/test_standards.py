"""1.20: drum mapping standards.

Nigel, 3 December 2026: *I was thinking of the software mapping of patterns to device drum kits* … *like a
standard like drum2 and GM, so each pattern would have a specific mapping* … *a pattern may have multiple
devices, so each pattern has one or more translation standards* … *the library original needs to remain the
original name* (that last one is 1.19.2; here the equivalent rule is that a pattern is written once, in its own
standard, and the translation happens on the way out).
"""
import json
import os

import pytest

from sm.patterns import model as m
from sm.patterns import standards as S


def _pat(notes, layout="DRUMS-2", suits=()):
    d = {"format": "pattern-manager-pattern", "schema": 1, "id": "PCDR001", "name": "T", "part": "drums",
         "kind": "kit", "bars": 1, "genre": "psychill", "layout": layout,
         "notes": [[0, 6, n, 100, 100, None, None] for n in notes]}
    if suits:
        d["standards"] = list(suits)
    return d


# ---------------------------------------------------------------- the registry
def test_the_built_in_standards_are_the_ones_we_said():
    a = S.load()
    assert set(a) == {"DRUMS-1", "DRUMS-2", "GM1", "MPC", "TR-8S"}, \
        "Syntakt Kits went in 1.26; MPC DRUMS-2 arrived in 1.33; TR-8S in 1.44"
    assert a["DRUMS-2"]["written_in"] is True
    assert S.names(a)[0] == "DRUMS-2"                     # what the library is written in comes first


def test_gm1_is_general_midi_level_1():
    gm = S.load()["GM1"]
    assert gm["positions"] == 47                           # notes 35 to 81 inclusive
    assert all(35 <= n <= 81 for n in gm["places"].values())
    assert gm["places"]["kick"] == 36 and gm["places"]["snare"] == 38 and gm["places"]["chat"] == 42
    assert 82 in gm["accepts"], "82 is the GS shaker: tolerated on the way in, never sent"
    assert 82 not in gm["places"].values()


def test_gm_has_no_home_for_the_rumble_or_trig():
    """Nigel: *Kick 2 would be the rumble slot*. A rumble is a sustained sub, and GM has no such thing — so it
    is named as unplaceable with the reason, not put on the acoustic bass drum."""
    gm = S.load()["GM1"]
    assert S.place(gm, "kick2") is None
    assert "sustained sub" in S.why_not(gm, "kick2")
    assert S.place(gm, "trig") is None and "not a drum" in S.why_not(gm, "trig")
    # of DRUMS-2's sixteen voices, thirteen place: all but the rumble, the vocal and TRIG
    d2 = [S.voice_of(S.load()["DRUMS-2"], n) for n in S.row_names(S.load()["DRUMS-2"])]
    assert [v for v in d2 if S.place(gm, v) is None] == ["kick2", "vocal", "trig"]
    assert "all percussion" in S.why_not(gm, "vocal")
    assert len([v for v in d2 if S.place(gm, v) is not None]) == 13


def test_a_voice_can_be_shared_and_that_is_not_a_gap():
    d2 = S.load()["DRUMS-2"]
    assert S.place(d2, "perc") == S.place(d2, "perc2") == S.place(d2, "perc3")
    assert set(S.shared(d2, "perc")) == {"perc2", "perc3"}
    assert S.unplaced(["perc2"], d2) == {}


TRACKS = {"kind": "tracks", "device": "a machine with one voice per track", "positions": 12,
          "about": "A tracks standard of the tests' own: 1.26 removed the only built-in that used this kind.",
          "places": {"kick": [9, 60], "snare": [10, 60], "tomm": [8, 55], "rim": [11, 60], "chat": [12, 60]},
          "cant": {"trig": "a track takes no notes of its own"}}


def test_each_standard_says_where_a_voice_lands_in_its_own_terms():
    a = S.load()
    assert S.text(a["DRUMS-2"], "kick") == "row 1"          # the card counts rows from 1, as the Deluge does
    assert S.text(a["GM1"], "chat") == "note 42"
    assert S.text(TRACKS, "tomm") == "track 8 · note 55"
    assert S.text(TRACKS, "kick") == "track 9"             # note 60 is the default and goes unsaid
    assert S.text(a["GM1"], "kick2") == ""


def test_the_vocabulary_is_wider_than_any_one_layout():
    """An MPC drum program holds 128 pads, so the vocabulary is the union, not DRUMS-2's fifteen."""
    a = S.load()
    assert len(S.VOICES) > len(S.row_names(a["DRUMS-2"]))
    assert "perc2" in S.VOICE_LABELS and "click" in S.VOICE_LABELS


def test_old_row_names_still_read():
    """Every pattern written before 1.1 calls the mid tom "tom" and the perc rows "fx1".."fx3"."""
    d1 = S.load()["DRUMS-1"]
    assert S.row_names(d1)[5] == "tom" and S.voice_of(d1, "tom") == "tomm"
    assert S.voice_of(d1, "fx2") == "perc2"
    assert S.voice_of(d1, "kick") == "kick"


def test_a_notes_standard_can_be_a_deluge_kit_and_a_tracks_one_cannot():
    a = S.load()
    assert S.is_deluge_kit(a["DRUMS-2"]) and S.is_deluge_kit(a["GM1"])
    assert not S.is_deluge_kit(TRACKS)
    assert S.row_for(a["GM1"], "kick") == 1                 # base 35, so note 36 is the second row
    assert S.row_for(a["DRUMS-2"], "ride") == 13


def test_mine_is_kept_on_drive_and_wins(tmp_path):
    root = str(tmp_path)
    os.makedirs(os.path.join(root, "Patterns", "_Studio Manager"))
    mine = {"MPC Kit": {"kind": "pads", "device": "Akai MPC", "positions": 128,
                        "places": {"kick": 1, "snare": 2}, "cant": {}}}
    S.save(root, mine)
    a = S.load(root)
    assert "MPC Kit" in a and a["MPC Kit"]["mine"] is True
    assert set(a) == {"DRUMS-1", "DRUMS-2", "GM1", "MPC", "TR-8S"} | {"MPC Kit"}
    # a built-in corrected here is the one that counts, so a fix survives the next release
    S.save(root, {"GM1": {"kind": "notes", "device": "a General MIDI kit", "base": 36,
                          "places": {"kick": 36}, "cant": {}}})
    assert S.load(root)["GM1"]["base"] == 36


def test_parse_reads_a_cell_in_the_standards_own_words():
    a = S.load()
    assert S.parse(a["DRUMS-2"], "row 3") == 2
    assert S.parse(a["GM1"], "note 42") == 42
    assert S.parse(TRACKS, "track 8 · note 55") == [8, 55]
    assert S.parse(TRACKS, "11") == [11, 60]
    assert S.parse(a["DRUMS-2"], "") is None


def test_set_place_takes_a_voice_out_with_its_reason():
    a = S.load()
    gm = a["GM1"]
    S.set_place(gm, "crash", None, "my kit has no crash")
    assert S.place(gm, "crash") is None and S.why_not(gm, "crash") == "my kit has no crash"
    assert gm["mine"] is True
    S.set_place(gm, "crash", 49)
    assert S.place(gm, "crash") == 49 and "crash" not in gm["cant"]


# ---------------------------------------------------------------- the model's tables
def test_the_models_tables_are_built_from_the_registry():
    """LAYOUTS, SYNTAKT and D1_TO_D2 are views over the standards now, and must still be exactly what they were."""
    assert m.LAYOUTS["DRUMS-1"][0] == ["kick", "snare", "clap", "chat", "ohat", "tom", "ride", "shaker", "trig",
                                       "fx1", "fx2", "fx3", "click"]
    assert m.LAYOUTS["DRUMS-1"][1][5] == "Tom / zap"
    assert m.LAYOUTS["DRUMS-2"][0][:4] == ["kick", "kick2", "snare", "rim"]
    assert m.LAYOUTS["DRUMS-2"][1][1] == "Kick 2 (rumble)"
    assert m.D1_TO_D2 == {"kick": "kick", "snare": "snare", "clap": "clap", "chat": "chat", "ohat": "ohat",
                          "tom": "tomm", "ride": "ride", "shaker": "shaker", "trig": "trig", "fx1": "perc",
                          "fx2": "perc", "fx3": "perc", "click": "kick"}
    assert m.SYNTAKT == {}, "1.26: the Syntakt table went with the standard that filled it"


def test_editing_a_standard_rebuilds_them():
    """1.26: this used to prove the Syntakt demo followed the standard rather than a table in the code. With
    that gone, what is left to prove is the same thing for the layouts: an edit reaches the built tables."""
    assert m.D1_TO_D2["tom"] == "tomm", "DRUMS-1's one tom row lands on DRUMS-2's mid tom"
    try:
        S.set_place(m.STANDARDS["DRUMS-2"], "tomm", 11)     # where the low tom is
        m.rebuild_from_standards()
        assert m.D1_TO_D2["tom"] == "toml", "the built table followed the edit, not a table in the code"
    finally:
        S.set_place(m.STANDARDS["DRUMS-2"], "tomm", 10)
        m.rebuild_from_standards()
    assert m.D1_TO_D2["tom"] == "tomm"


# ---------------------------------------------------------------- what a pattern declares
def test_a_pattern_keeps_the_standards_it_suits():
    p = m.pattern_from_dict(_pat(["kick", "chat"], suits=["GM1", "MPC Factory"]))
    assert p.kit_layout == "DRUMS-2" and p.suits == ["GM1", "MPC Factory"]
    d = m.pattern_to_dict(m.Pattern(**{**p.__dict__, "data": {}, "_hash": ""}))
    assert d["standards"] == ["GM1", "MPC Factory"] and d["layout"] == "DRUMS-2"


def test_the_checker_warns_about_a_voice_a_declared_standard_would_lose():
    errs, warns = m.check_pattern(_pat(["kick", "kick2"], suits=["GM1"]))
    assert not errs
    assert warns == ["GM1 leaves out kick 2 (rumble)"]


def test_the_checker_refuses_a_standard_it_does_not_know():
    errs, _w = m.check_pattern(_pat(["kick"], suits=["DRUMS-9"]))
    assert errs and "unknown standard 'DRUMS-9'" in errs[0]


def test_a_standard_that_cannot_take_the_kick_is_an_error_not_a_warning():
    m.STANDARDS["No Kick"] = {"kind": "rows", "device": "test", "positions": 2,
                              "places": {"snare": 0}, "cant": {"kick": "this test has no kick row"}}
    try:
        errs, _w = m.check_pattern(_pat(["kick", "snare"], suits=["No Kick"]))
        assert errs and "no place for the kick" in errs[0] and "this test has no kick row" in errs[0]
        # a pattern without a kick is fine on it
        assert m.check_pattern(_pat(["snare"], suits=["No Kick"])) == ([], [])
    finally:
        m.STANDARDS.pop("No Kick")


def test_voices_of_reads_a_pattern_in_its_own_standard():
    p = m.pattern_from_dict(_pat(["kick", "fx2", "tom"], layout="DRUMS-1"))
    assert m.voices_of(p) == ["kick", "perc2", "tomm"]


# ---------------------------------------------------------------- the translation at the seam
def test_a_send_to_its_own_standard_is_unchanged():
    p = m.pattern_from_dict(_pat(["kick", "chat"]))
    assert m.deluge_xml(p) == m.deluge_xml(p, "DRUMS-2")


def test_translating_to_another_standard_moves_the_rows():
    p = m.pattern_from_dict(_pat(["kick", "chat"]))
    rows, left = m.translated_rows(p, "GM1")
    assert left == {}
    assert sorted(rows) == [S.row_for(m.STANDARDS["GM1"], "kick"), S.row_for(m.STANDARDS["GM1"], "chat")]
    assert 'yDisplay="7"' in m.deluge_xml(p, "GM1")        # the closed hat: note 42, base 35


def test_a_voice_with_no_place_is_left_out_and_named():
    p = m.pattern_from_dict(_pat(["kick", "kick2", "chat"]))
    rows, left = m.translated_rows(p, "GM1")
    assert list(left) == ["kick2"] and "sustained sub" in left["kick2"]
    assert len(rows) == 2, "the rumble's notes are not written somewhere else"


def test_a_standard_that_is_not_a_deluge_kit_is_refused():
    """1.26 left no built-in of the `tracks` kind, so the test registers one: the refusal is a rule about the
    kind, not about any particular device."""
    p = m.pattern_from_dict(_pat(["kick"]))
    m.STANDARDS["Test Tracks"] = dict(TRACKS)
    try:
        with pytest.raises(m.PatternFileError) as e:
            m.translated_rows(p, "Test Tracks")
        assert "not a Deluge kit" in str(e.value)
    finally:
        m.STANDARDS.pop("Test Tracks", None)
    with pytest.raises(m.PatternFileError):
        m.translated_rows(p, "nonsense")


def test_the_send_plan_names_what_a_translation_leaves_out():
    from sm.patterns import send

    class Lib:
        root = ""
        old_hashes: dict = {}

        @staticmethod
        def patterns():
            return []

    p = m.pattern_from_dict(_pat(["kick", "kick2", "chat"]))
    p.genre = "psychill"
    plan = send.make_plan([p], [], Lib(), "GM1")
    assert plan.standards == ["GM1"]
    assert len(plan.lines) == 1 and plan.lines[0].kind == "new"
    assert "no place in the target for: kick 2 (rumble)" in plan.lines[0].note


def test_the_send_blocks_a_pattern_that_would_lose_its_kick():
    from sm.patterns import send

    class Lib:
        root = ""
        old_hashes: dict = {}

        @staticmethod
        def patterns():
            return []

    m.STANDARDS["No Kick"] = {"kind": "rows", "device": "test", "positions": 2,
                              "places": {"snare": 0, "chat": 1}, "cant": {"kick": "this test has no kick row"}}
    try:
        p = m.pattern_from_dict(_pat(["kick", "chat"]))
        p.genre = "psychill"
        plan = send.make_plan([p], [], Lib(), "No Kick")
        assert plan.lines[0].kind == "blocked" and not plan.lines[0].tick
        assert "no place for the kick" in plan.lines[0].note
    finally:
        m.STANDARDS.pop("No Kick")


# ---------------------------------------------------------------- the printed card
def test_the_printed_card_holds_the_grid_and_the_reasons(tmp_path):
    from sm.patterns import mapsheet
    html = mapsheet.build_html(m.STANDARDS, m.pattern_from_dict(_pat(["kick", "kick2"])))
    assert "Drum mapping standards" in html
    for name in m.STANDARDS:
        assert name in html
    assert "row 1" in html and "note 36" in html
    assert "sustained sub" in html, "the reason a standard cannot express a voice is printed, not left blank"
    assert "left out" in html, "the selected pattern's losses are marked"


def test_the_printed_card_is_a_pdf(tmp_path):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from sm.patterns import mapsheet
    path = mapsheet.write(m.STANDARDS, str(tmp_path))
    assert os.path.isfile(path) and open(path, "rb").read(5) == b"%PDF-"
    assert path.endswith(os.path.join("Patterns", "Drum mapping standards.pdf"))


# ---------------------------------------------------------------- 1.21: one pattern, two standards, two files
#
# Nigel, 3 December 2026: *How are the patterns sent to the deluge differentiated by configuration, such as the
# same pattern for both DRUMS-2 and GM1* — they were not. The standard was in neither the name nor the identity,
# so both versions wanted one file, and the hash the plan compared was the pattern's own rather than the written
# file's. He chose the standard in the file name.
def _lib(patterns, old=None):
    class Lib:
        root = ""
        old_hashes = dict(old or {})
        song_folders: dict = {}
        retired: tuple = ()

        @staticmethod
        def patterns():
            return list(patterns)

        @staticmethod
        def by_hash():
            return {q.hash: q for q in patterns}

        @staticmethod
        def translated_index():
            out = {}
            for q in patterns:
                for h, std in m.all_translated_hashes(q).items():
                    out.setdefault(h, (q, std))
            return out

        @staticmethod
        def find(pid):
            return next((q for q in patterns if q.pid == pid), None)
    return Lib()


def _drum(layout="DRUMS-2", voices=("kick", "snare", "chat")):
    p = m.pattern_from_dict(_pat(list(voices), layout=layout))
    p.source = "claude"
    p.genre = "psychill"
    return p


def _file(path, h, data=b"<pattern/>"):
    return {"path": path, "hash": h, "size": len(data), "mtime": 0.0, "data": data, "kind": "kit", "problem": ""}


def test_translated_hash_is_what_the_written_file_really_hashes_to():
    """The identity of a translated file is worked out without writing it, so it must agree with the round trip
    exactly — otherwise the plan's matching quietly drifts from what is on the card."""
    for layout, voices in (("DRUMS-2", ("kick", "snare", "chat", "ohat", "clap", "rim", "ride", "perc")),
                           ("DRUMS-1", ("kick", "snare", "clap", "chat", "ohat", "tom", "ride", "shaker"))):
        p = _drum(layout, voices)
        for std in m.kit_standards():
            want = m.read_deluge(m.deluge_xml(p, std).encode(), p.pid, "kit").hash
            assert m.translated_hash(p, std) == want, f"{layout} -> {std}"


def test_only_a_deluge_kit_standard_can_be_sent():
    assert sorted(m.kit_standards()) == ["DRUMS-1", "DRUMS-2", "GM1", "MPC", "TR-8S"]
    assert "Syntakt Kits" not in m.kit_standards(), "the Syntakt's tracks are not Deluge kit rows"


def test_a_translation_carries_the_standard_in_its_name_and_the_original_does_not():
    from sm.patterns import send
    p = _drum()
    lib = _lib([p])
    plain = send.target_path(p, lib, "DRUMS-2")
    assert plain == send.target_path(p, lib), "a pattern in its own standard keeps the name it has always had"
    assert plain.endswith(f"{p.label}.XML")
    assert send.target_path(p, lib, "GM1").endswith(f"{p.label} GM1.XML")
    assert send.target_path(p, lib, "DRUMS-1").endswith(f"{p.label} DRUMS-1.XML")


def test_a_melodic_pattern_is_never_renamed_by_the_send_standard():
    from sm.patterns import send
    d = _pat(["kick"])
    d.update(kind="melodic", part="bass", id="PCBS001", notes=[[0, 6, 60, 100, 100, None, None]])
    d.pop("layout")
    p = m.pattern_from_dict(d)
    p.source = "claude"
    lib = _lib([p])
    assert send.target_path(p, lib, "GM1") == send.target_path(p, lib), "a standard maps drums, not notes"


def test_sending_as_gm1_writes_its_own_file_instead_of_calling_the_drums_2_one_up_to_date():
    """1.21's bug was that a GM1 send over a DRUMS-2 file compared the library's hash against the file's,
    called it up to date and wrote NOTHING. What it writes changed in 1.33.3 - one ticked standard takes the
    plain name, so this is a replace rather than a second file - but it must still write."""
    from sm.patterns import send
    p = _drum()
    lib = _lib([p])
    plain = send.target_path(p, lib, "DRUMS-2")
    card = [_file(plain, m.translated_hash(p, "DRUMS-2"))]
    line = send.make_plan([p], card, lib, "GM1").lines[0]
    assert line.kind == "replace" and line.path == plain, "one standard: the GM1 file takes the plain name"
    assert line.hash == m.translated_hash(p, "GM1"), "and it is the GM1 file that gets written"
    assert send.make_plan([p], card, lib, "DRUMS-2").lines[0].kind == "uptodate"


def test_two_ticked_standards_still_put_two_files_on_the_card():
    """1.33.3: the suffix is for telling two files apart, so it appears exactly when there are two. This is
    the arrangement 1.21 was written for, and it has to keep working the moment a second standard is ticked."""
    from sm.patterns import deluge as dl
    from sm.patterns import send
    p = _drum()
    lib = _lib([p])
    both = ["DRUMS-2", "GM1"]
    paths = [ln.path for ln in send.make_plan([p], [], lib, both).lines]
    assert sorted(os.path.basename(x) for x in paths) == [f"{p.label} GM1.XML", f"{p.label}.XML"]
    card = [_file(send.target_path(p, lib, s, many=True), m.translated_hash(p, s)) for s in both]
    assert [ln.kind for ln in send.make_plan([p], card, lib, both).lines] == ["uptodate", "uptodate"]
    states = dl.match(card, lib)
    assert [v[0] for v in states.values()] == ["current", "current"]
    assert all(v[1].pid == p.pid for v in states.values()), "both files are named as that pattern, not as yours"
    assert dl.states_by_pattern(card, lib) == {p.pid: "current"}


def test_one_ticked_standard_lands_on_the_file_already_there():
    """The point of 1.33.3, in the situation Nigel is actually in on 9 Dec 2026: a card holding plain-named
    DRUMS-2 files, one standard ticked. The send replaces them in place instead of writing a second set
    beside them, and the old file goes to the card's trash rather than being lost."""
    from sm.patterns import send
    p = _drum()
    lib = _lib([p])
    plain = send.target_path(p, lib, "DRUMS-2")
    card = [_file(plain, m.translated_hash(p, "DRUMS-2"))]
    plan = send.make_plan([p], card, lib, ["MPC"])
    assert len(plan.lines) == 1, "one standard, one file - not one beside another"
    line = plan.lines[0]
    assert line.kind == "replace" and line.path == plain
    assert line.old == plain, "the DRUMS-2 file it replaces is named, so it can go to the trash"


def test_a_translated_file_left_at_the_plain_name_by_1_20_is_moved_to_its_own_name():
    """The 1.20 migration only has work to do when two standards are ticked: with one, the plain name IS
    where that file belongs now, so there is nothing to rename."""
    from sm.patterns import send
    p = _drum()
    lib = _lib([p])
    stray = [_file(send.target_path(p, lib, "DRUMS-2"), m.translated_hash(p, "GM1"))]
    line = send.make_plan([p], stray, lib, ["DRUMS-2", "GM1"]).lines[1]
    assert line.kind == "rename" and line.path.endswith(f"{p.label} GM1.XML")
    back = send.make_plan([p], stray, lib, ["DRUMS-2", "GM1"]).lines[0]
    assert back.kind == "replace" and "the same pattern in GM1" in back.note, \
        "it is not an older revision, and the plan says so"
    alone = send.make_plan([p], stray, lib, "GM1").lines[0]
    assert alone.kind == "uptodate", "one standard: that file is already at the name this send would use"


def test_the_plan_line_holds_the_written_files_hash_so_undo_still_matches():
    from sm.patterns import send
    p = _drum()
    lib = _lib([p])
    line = send.make_plan([p], [], lib, "GM1").lines[0]
    assert line.hash == m.translated_hash(p, "GM1") != p.hash
    record = {"lines": [{"kind": "new", "path": line.path, "label": line.label, "hash": line.hash,
                         "result": "done", "old": "", "trash": ""}]}
    step = send.undo_plan(record)[0]
    assert step["expect"] == line.hash
    done = send.apply_undo(send.undo_plan(record), _Nowhere(), [_file(line.path, line.hash)])
    assert done[0]["result"] == "done", "undo recognised the file it wrote"


class _Nowhere:
    """A send target that accepts a move and records nothing — enough for undo's bookkeeping."""

    def move(self, a, b):
        return None

    def exists(self, rel):
        return False


def test_an_older_revision_is_remembered_in_every_standard():
    from sm.patterns import library, send
    p = _drum()
    old = _drum(voices=("kick", "snare"))
    lib_obj = library.Library(root="")
    library._remember_old(lib_obj, old)
    assert m.translated_hash(old, "GM1") in lib_obj.old_hashes
    lib = _lib([p], old=lib_obj.old_hashes)
    stale = [_file(send.target_path(p, lib, "GM1"), m.translated_hash(old, "GM1"))]
    line = send.make_plan([p], stale, lib, "GM1").lines[0]
    assert line.kind == "replace" and "older revision" in line.note, \
        "an older GM1 file is a revision to replace, not a file of Nigel's own"


# ---------------------------------------------------------------- 1.22: several standards in one send
#
# Nigel, 3 December 2026: *make it multi-select and default to GM1*. One send keeps the Syntakt's file and the
# MPC's both current, instead of two passes with the setting flipped between them.
def test_one_send_writes_a_pattern_in_several_standards():
    from sm.patterns import send
    p = _drum()
    lib = _lib([p])
    plan = send.make_plan([p], [], lib, ["", "GM1"])
    assert plan.standards == ["", "GM1"]
    assert [ln.kind for ln in plan.lines] == ["new", "new"]
    assert sorted(os.path.basename(ln.path) for ln in plan.lines) == \
        [f"{p.label} GM1.XML", f"{p.label}.XML"]
    assert sorted(ln.standard for ln in plan.lines) == ["", "GM1"]
    assert len({ln.hash for ln in plan.lines}) == 2, "each file has its own identity"


def test_a_pattern_is_planned_once_when_two_ticks_mean_the_same_file():
    from sm.patterns import send
    p = _drum(layout="DRUMS-2")
    lib = _lib([p])
    plan = send.make_plan([p], [], lib, ["", "DRUMS-2", "GM1"])
    assert len(plan.lines) == 2, "its own standard and DRUMS-2 are one file for a DRUMS-2 pattern"
    assert sorted(os.path.basename(ln.path) for ln in plan.lines) == [f"{p.label} GM1.XML", f"{p.label}.XML"]


def test_a_single_standard_is_still_accepted_as_a_string():
    from sm.patterns import send
    p = _drum()
    lib = _lib([p])
    assert send.make_plan([p], [], lib, "GM1").standards == ["GM1"]
    assert len(send.make_plan([p], [], lib, "GM1").lines) == 1


def test_each_standards_files_are_judged_on_their_own():
    """The DRUMS-2 file already there, the GM1 one not: one line says so, the other writes."""
    from sm.patterns import send
    p = _drum()
    lib = _lib([p])
    card = [_file(send.target_path(p, lib, ""), m.translated_hash(p, ""))]
    kinds = {ln.standard: ln.kind for ln in send.make_plan([p], card, lib, ["", "GM1"]).lines}
    assert kinds == {"": "uptodate", "GM1": "new"}


def test_the_default_is_gm1_and_the_1_20_setting_is_honoured(monkeypatch):
    from sm.patterns.ui import mapping
    from sm.ui import style
    store: dict = {}
    monkeypatch.setattr(style, "ui_get", lambda k, d=None: store.get(k, d))
    monkeypatch.setattr(style, "ui_set", lambda k, v: store.__setitem__(k, v))
    assert mapping.chosen_standards() == ["MPC"], \
        "nothing set yet: 1.33 normalized every kit to the MPC standard, so that is what a send writes"
    store["send_standards"] = ["MPC DRUMS-2", "MPC Factory"]   # ticked before 1.33.2 renamed them
    assert mapping.chosen_standards() == ["MPC"], "both old names resolve, and the duplicate collapses"
    del store["send_standards"]
    store["send_standard"] = "DRUMS-1"                       # a 1.20 install
    assert mapping.chosen_standards() == ["DRUMS-1"]
    store["send_standards"] = ["", "GM1"]                    # 1.22 wins once it is set
    assert mapping.chosen_standards() == ["", "GM1"]
    mapping.set_chosen_standards(["GM1"])
    assert store["send_standards"] == ["GM1"]


def test_the_default_send_is_sendable_and_agrees_with_the_normalized_kits():
    """1.33.1. Two things the default has to be, and neither is obvious from the name.

    It has to be SENDABLE. `translated_rows` raises on a standard that is not a Deluge kit, so a default with
    no `base` would make every drum send fail - that is the whole reason a notes standard carries one
    (`row = note - base`, which is the path to an external drum machine: the Deluge sends MIDI from a kit's
    rows, so the ROW is what leaves the app and the kit decides the note).

    And it has to agree with the 441 kits the normalizer wrote, voice for voice. The one number the standards
    disagree on is perc: 56 on every normalized kit, 75 in GM1. A default whose perc were 75 would put every
    percussion hit on whatever pad 75 was parked on."""
    from sm.patterns.ui import mapping
    from sm.patterns import standards as S
    from sm.kits.library import mpcnorm
    a = S.load("")
    for name in mapping.DEFAULT_SENDS:
        if name == mapping.OWN:
            continue
        std = a[name]
        assert S.is_deluge_kit(std), f"{name} is the default send and nothing could write it"
        assert mapping.reach(std) == "deluge"
        assert S.row_for(std, "perc") is not None, f"{name} cannot place perc"
    assert mpcnorm.STANDARD in mapping.DEFAULT_SENDS, \
        "the normalizer and the default send have to name the same standard"
    norm = a[mpcnorm.STANDARD]
    assert S.place(norm, "perc") == 56, "every normalized kit answers 56 for perc"
    assert S.place(a["GM1"], "perc") == 75, "GM1's perc is the number that does NOT match the kits"


def test_the_card_ticks_what_is_set_and_saves_what_is_ticked(monkeypatch, tmp_path):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from sm.patterns.ui import mapping
    from sm.ui import style
    store = {"send_standards": ["GM1"]}
    monkeypatch.setattr(style, "ui_get", lambda k, d=None: store.get(k, d))
    monkeypatch.setattr(style, "ui_set", lambda k, v: store.__setitem__(k, v))
    card = mapping.MappingCard(None, str(tmp_path), None, [_drum()])
    assert set(card.sends) == {"", "DRUMS-2", "DRUMS-1", "GM1", "MPC", "TR-8S"}
    assert [n for n, b in card.sends.items() if b.isChecked()] == ["GM1"]
    # 1.33.3: with one ticked there is no suffix, so the footer must not promise one
    assert "writes 1 file" in card.naming.text() and "plain name" in card.naming.text()
    assert "GM1.XML" not in card.naming.text(), "one standard writes PCDR014 Drums.XML, not a GM1 file"
    card.sends["DRUMS-2"].setChecked(True)
    assert sorted(store["send_standards"]) == ["DRUMS-2", "GM1"]
    assert "writes 2 files" in card.naming.text()
    assert "GM1.XML" in card.naming.text(), "the example names a standard the library is not written in"
    assert "DRUMS-2.XML" not in card.naming.text(), "a DRUMS-2 pattern sent as DRUMS-2 keeps its plain name"
    for b in card.sends.values():
        b.setChecked(False)
    assert "Nothing ticked" in card.naming.text()


# ---------------------------------------------------------------- 1.22: seeing that a pattern is there twice
#
# Nigel, 3 December 2026: *where does it show that i have two or more files on the deluge for the same pattern?*
# It didn't. The list showed one dot for both, and the inspector matched on the pattern's own hash alone — so the
# GM1 file was invisible, and a pattern sent only in GM1 read as "Not on the Deluge".
def test_the_standards_a_pattern_is_on_the_deluge_in_are_listed():
    from sm.patterns import deluge as dl
    from sm.patterns import send
    p = _drum()
    lib = _lib([p])
    both = [_file(send.target_path(p, lib, s), m.translated_hash(p, s)) for s in ("", "GM1")]
    assert dl.standards_by_pattern(both, lib) == {p.pid: ["DRUMS-2", "GM1"]}, "its own standard first"
    assert dl.standards_by_pattern(both[:1], lib) == {p.pid: ["DRUMS-2"]}
    assert dl.standards_by_pattern(both[1:], lib) == {p.pid: ["GM1"]}
    assert dl.standards_by_pattern([], lib) == {}


def test_the_inspector_finds_every_file_of_a_pattern_not_just_its_own(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from sm.patterns import send
    from sm.patterns.ui.main_window import MainWindow
    p = _drum()
    lib = _lib([p])
    both = [_file(send.target_path(p, lib, s), m.translated_hash(p, s)) for s in ("", "GM1")]
    win = MainWindow.__new__(MainWindow)                 # the method under test needs only these two attributes
    win.dfiles = both
    found = MainWindow.deluge_files_for(win, p)
    assert [std for _f, std in found] == ["DRUMS-2", "GM1"]
    assert [os.path.basename(f["path"]) for f, _s in found] == [f"{p.label}.XML", f"{p.label} GM1.XML"]
    win.dfiles = both[1:]
    assert len(MainWindow.deluge_files_for(win, p)) == 1, "sent only in GM1 is still on the Deluge"


def test_the_list_cell_names_the_standards_only_when_there_is_more_than_one():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from sm.patterns.ui.main_window import MainWindow
    p = _drum()
    win = MainWindow.__new__(MainWindow)
    win.dstds = {p.pid: ["DRUMS-2"]}
    assert MainWindow._deluge_cell(win, p, "current") == "● up to date"
    win.dstds = {p.pid: ["DRUMS-2", "GM1"]}
    assert MainWindow._deluge_cell(win, p, "current") == "● up to date · DRUMS-2, GM1"
    assert MainWindow._deluge_cell(win, p, "old") == "● older · DRUMS-2, GM1"
    assert MainWindow._deluge_cell(win, p, None) == ""


# ---------------------------------------------------------------- 1.23: finding and showing the second file
#
# From the design review of 3 December 2026: search still answered "on the Deluge" with one state per pattern,
# so a pattern on the card in DRUMS-2 but missing its GM1 file read as fully there — and nothing showed which
# standards a pattern's voices actually place in.
def test_search_finds_a_pattern_missing_one_of_the_standards_you_send():
    from sm.patterns import deluge as dl
    from sm.patterns import search as srch
    from sm.patterns import send
    p = _drum()
    lib = _lib([p])

    class DB:
        @staticmethod
        def all_meta():
            return {}

    def run(card, sending, q):
        return srch.run(lib, DB(), dl.states_by_pattern(card, lib), q, None, None,
                        dl.standards_by_pattern(card, lib), sending)

    d2 = [_file(send.target_path(p, lib, ""), m.translated_hash(p, ""))]
    both = d2 + [_file(send.target_path(p, lib, "GM1"), m.translated_hash(p, "GM1"))]
    assert run(d2, ["", "GM1"], "missing") == [p], "the GM1 file is not there yet"
    assert run(both, ["", "GM1"], "missing") == [], "both files are there"
    assert run(d2, [""], "missing") == [], "only its own standard is ticked, so nothing is missing"
    assert run([], ["", "GM1"], "missing") == [], "not on the Deluge at all is 'not on the Deluge', not 'missing'"
    assert run(d2, [""], "notondeluge") == []
    assert run([], [""], "notondeluge") == [p]


def test_search_can_ask_which_standard_a_pattern_is_on_the_card_in():
    from sm.patterns import deluge as dl
    from sm.patterns import search as srch
    from sm.patterns import send
    p = _drum()
    lib = _lib([p])

    class DB:
        @staticmethod
        def all_meta():
            return {}

    card = [_file(send.target_path(p, lib, "GM1"), m.translated_hash(p, "GM1"))]
    got = srch.run(lib, DB(), dl.states_by_pattern(card, lib), "in:gm1", None, None,
                   dl.standards_by_pattern(card, lib), ["", "GM1"])
    assert got == [p]
    none = srch.run(lib, DB(), dl.states_by_pattern(card, lib), "in:drums-1", None, None,
                    dl.standards_by_pattern(card, lib), ["", "GM1"])
    assert none == []


def test_a_melodic_pattern_is_never_missing_a_standard():
    from sm.patterns import search as srch
    d = _pat(["kick"])
    d.update(kind="melodic", part="bass", id="PCBS001", notes=[[0, 6, 60, 100, 100, None, None]])
    d.pop("layout")
    p = m.pattern_from_dict(d)
    assert srch.wanted_standards(p, ["", "GM1", "DRUMS-1"]) == [p.kit_layout], "a standard maps drums, not notes"


def test_which_standards_a_pattern_suits_is_worked_out_from_the_registry():
    plain = _drum(voices=("kick", "snare", "chat"))
    good, lost = m.fits(plain)
    assert "GM1" in good and "DRUMS-1" in good and lost == {}
    rumble = _drum(voices=("kick", "kick2", "chat"))
    good, lost = m.fits(rumble)
    assert "DRUMS-1" not in good, "DRUMS-1 has no rumble row"
    assert "GM1" in lost and lost["GM1"] == ["kick2"], "and GM has nothing for it either"
    assert lost["GM1"] == ["kick2"] and lost["DRUMS-1"] == ["kick2"]
    assert "DRUMS-2" not in good, "its own standard is not listed among the others"


def test_what_a_pattern_suits_follows_an_edited_standard():
    """The stored `standards` field is Claude's claim, checked when the pattern was saved. This is derived, so
    correcting a standard on the card changes the answer at once rather than at the next save."""
    p = _drum(voices=("kick", "chat"))
    assert "GM1" in m.fits(p)[0]
    gm = m.STANDARDS["GM1"]
    keep = dict(gm["places"])
    try:
        gm["places"] = {k: v for k, v in keep.items() if k != "chat"}
        gm.setdefault("cant", {})["chat"] = "taken out by this test"
        assert "GM1" not in m.fits(p)[0]
        assert m.fits(p)[1]["GM1"] == ["chat"]
    finally:
        gm["places"] = keep
        gm.get("cant", {}).pop("chat", None)


def test_the_card_says_what_it_can_do_with_each_standard():
    from sm.patterns.ui import mapping
    assert mapping.reach(m.STANDARDS["DRUMS-2"]) == "deluge"
    assert mapping.reach(m.STANDARDS["GM1"]) == "deluge", "notes with a base note are a Deluge kit in GM order"
    assert mapping.reach(TRACKS) == "demo", "no built-in has this reach since 1.26"
    assert mapping.reach({"kind": "pads", "device": "Akai MPC", "positions": 128, "places": {}}) == "card"
    assert mapping.reach({"kind": "notes", "device": "something", "positions": 10, "places": {}}) == "card", \
        "a notes standard with no base note cannot be written as a kit"


# ---------------------------------------------------------------- 1.24: a stock MPC kit, nothing touched
#
# Nigel, 3 December 2026: *Apparently Akai is now defaulting to chromatic c1 mapping*, and then the condition
# that decides the whole shape of this: *As long as this works with the built-in MPC kits. My goal is to
# produce a pattern in Studio Manager, load it on the Deluge for sequencing, then just play it without having
# to touch the MPC.*
#
# Chromatic C1 makes a pad and a note the same thing, so the MPC is a NOTES standard and needs no new write
# path. 1.24's `MPC Factory` guessed at the six pads Akai's factory kits agree on and left twelve voices
# unplaced; 1.33 normalized all 441 kits so every voice has a note, and 1.33.2 removed the guess and renamed
# what was left to plain "MPC" (Nigel: *MPC Drums-2 can then just become MPC, because drums 2 is the
# standard*).
def test_the_mpc_standard_is_what_the_normalizer_wrote():
    from sm.kits.library import mpcnorm
    mpc = m.STANDARDS["MPC"]
    assert mpc["kind"] == "notes" and mpc["base"] == 35, "the rumble on 35 is the lowest note written"
    assert S.is_deluge_kit(mpc), "a notes standard with a base note is a Deluge kit in that order"
    assert mpcnorm.STANDARD == "MPC", "the normalizer and the registry have to name the same standard"
    assert mpc["places"] == mpcnorm.notes_of_standard(), \
        "the registry's notes ARE what mpcnorm writes into a kit - one of them being wrong is silent"
    assert "MPC Factory" not in m.STANDARDS, "the guess went when every kit answered the full map"


def test_a_name_a_standard_used_to_go_by_still_reads():
    """1.33.2. The name is written into a .pmpat's `standards` claim, into a saved tick, and into the file
    name a send gives a translation on the card. So an old name has to keep resolving, the way `marker.OLD`
    and `trash.OLD` do - and a send must write the CURRENT name, or a stale tick leaves a stale file."""
    from sm.patterns import send
    assert S.resolve("MPC DRUMS-2") == "MPC" and S.resolve("MPC Factory") == "MPC"
    assert S.resolve("DRUMS-2") == "DRUMS-2", "a name still in use is untouched"
    assert S.resolve("Nonsense") == "Nonsense", "an unknown name comes back unchanged, so a typo reads as one"
    p = _drum(voices=("kick", "snare", "chat"))
    rows_old, _ = m.translated_rows(p, "MPC DRUMS-2")
    rows_new, _ = m.translated_rows(p, "MPC")
    assert rows_old == rows_new and rows_old, "the old name translates as the new one"
    plan = send.make_plan([p], [], _lib([p]), ["DRUMS-2", "MPC Factory"])
    assert sorted(os.path.basename(ln.path) for ln in plan.lines) == [f"{p.label} MPC.XML", f"{p.label}.XML"], \
        "planned under the old name, written under the new one"
    assert send.make_plan([p], [], _lib([p]), ["MPC DRUMS-2", "MPC Factory"]).lines[0].path.endswith(
        f"{p.label}.XML"), "two old names for one standard are one standard, so one file and no suffix"


def test_every_voice_the_normalizer_places_reaches_the_mpc():
    """The promise 1.33 replaced the guess with: produce it here, sequence it on the Deluge, press play -
    and now the toms and the ride arrive too, which under `MPC Factory` they did not."""
    p = _drum(voices=("kick", "kick2", "snare", "chat", "tomm", "ride"))
    good, lost = m.fits(p)
    assert "MPC" in good and "MPC" not in lost
    rows, left = m.translated_rows(p, "MPC")
    assert left == {}, "nothing is dropped: these are exactly the voices the normalizer wrote"
    assert sorted(rows) == [0, 1, 3, 7, 12, 16], "notes 35,36,38,42,47,51 less the base note 35"


def test_a_voice_no_kit_was_normalized_for_is_still_named_on_the_line():
    """`MPC` claims only what the normalizer actually placed, so a voice it does not have is reported rather
    than landing on whatever pad happened to hold that note. Of DRUMS-2's sixteen rows the vocal is the one
    the MPC standard leaves out - no kit was normalized with a vocal pad, so promising a note for it would be
    a promise about a pad nothing was put on."""
    from sm.patterns import send
    p = _drum(voices=("kick", "snare", "vocal"))
    lost = m.fits(p)[1]["MPC"]
    assert set(lost) == {"vocal"}
    line = send.make_plan([p], [], _lib([p]), ["MPC"]).lines[0]
    assert line.kind == "new"
    assert "vocal" in line.note.lower(), line.note


def test_a_pattern_whose_kick_places_is_never_blocked_on_the_mpc():
    """The kick is the one voice whose absence blocks a send, and the MPC standard always has it."""
    p = _drum(voices=("kick", "tomm"))
    line = __import__("sm.patterns.send", fromlist=["send"]).make_plan([p], [], _lib([p]),
                                                                       ["MPC"]).lines[0]
    assert line.kind == "new"


def test_a_send_to_the_mpc_writes_its_own_file():
    from sm.patterns import send
    p = _drum(voices=("kick", "snare", "chat"))
    lib = _lib([p])
    plan = send.make_plan([p], [], lib, ["", "MPC"])
    assert [ln.kind for ln in plan.lines] == ["new", "new"]
    assert sorted(os.path.basename(ln.path) for ln in plan.lines) == \
        [f"{p.label} MPC.XML", f"{p.label}.XML"]


# ---------------------------------------------------------------- 1.44: the Roland TR-8S
#
# It arrived on 10 December 2026 and Nigel wanted it mapped from DRUMS-2 the same day. Eleven tracks against
# sixteen voices, so the interest is all in which five are given up and why.
TR = "TR-8S"


def test_every_note_is_rolands_own_factory_number():
    """Nigel, 10 Dec 2026: *i don't want to change anything on the tr-8s if i can avoid it*. So this standard
    describes a stock machine — nothing is set at UTILITY:MIDI:Inst Note — and every number below has to be
    one Roland's implementation chart (v1.10) already gives."""
    roland = {"BD": 36, "SD": 38, "RS": 37, "HC": 39, "CH": 42, "OH": 46,
              "LT": 43, "MT": 47, "HT": 50, "CC": 49, "RC": 51}
    assert set(S.BUILT_IN[TR]["places"].values()) == set(roland.values())


def test_the_numbers_are_general_midis_but_two_of_the_meanings_are_not():
    """Roland ship it speaking GM, so nine voices land on GM1's note for that very voice. The exception is
    the two tom tracks not used for the tom: they keep their factory notes and carry a shaker and an FX
    sample, so 43 and 50 mean those here rather than GM's low and high toms. That is the one place this
    standard departs from GM1, and it departs in meaning rather than in numbers."""
    tr, gm = S.BUILT_IN[TR]["places"], S.BUILT_IN["GM1"]["places"]
    for voice in ("kick", "snare", "rim", "clap", "chat", "ohat", "tomm", "crash", "ride"):
        assert tr[voice] == gm[voice], voice
    assert tr["shaker"] == 43 and gm["toml"] == 43
    assert tr["perc"] == 50 and gm["tomh"] == 50
    assert tr["shaker"] != gm["shaker"] and tr["perc"] != gm["perc"]


def test_leaving_the_machine_stock_costs_it_the_shared_kit_with_the_mpc():
    """Recorded because it is the one real consequence and nobody should have to re-derive it. The MPC
    answers shaker on 70 and perc on 56; a stock TR-8S cannot, so nine of eleven voices share a Deluge kit
    row with the MPC and two do not — which means the TR-8S wants a kit of its own. Re-pointing those two
    tracks would collapse them into one kit, and that was offered and declined."""
    tr, mpc = S.BUILT_IN[TR], S.BUILT_IN["MPC"]
    assert {v: n for v, n in tr["places"].items() if mpc["places"][v] != n} == {"shaker": 43, "perc": 50}
    same = [v for v in tr["places"] if S.row_for(tr, v) == S.row_for(mpc, v)]
    assert len(same) == 9 and "shaker" not in same and "perc" not in same
    assert tr["base"] == mpc["base"], "the base is still shared; it is the two notes that differ"


def test_a_send_can_write_it():
    """`notes` with a `base` is a Deluge kit in note order, which is what `reach` calls sendable. Without the
    base it would be describable and printable and nothing else."""
    from sm.patterns.ui import mapping as MP
    assert S.is_deluge_kit(S.BUILT_IN[TR])
    assert MP.reach(S.BUILT_IN[TR]) == "deluge"


def test_the_five_voices_it_cannot_play_each_say_why():
    """Eleven tracks, sixteen voices. A voice with no place must carry its reason or the send line is silent
    about what was dropped."""
    std = S.BUILT_IN[TR]
    for voice in ("kick2", "tomh", "toml", "perc2", "perc3", "vocal", "trig", "click"):
        assert S.place(std, voice) is None, voice
        assert S.why_not(std, voice), f"{voice} has no reason given"


def test_the_mid_tom_is_the_tom_that_survives():
    """Nigel, 10 Dec 2026: *i will use tom 1 for tom, tom 2 for shaker, and tom 3 for fx*, and he chose MT for
    the tom — DRUMS-1's precedent for a single tom row, and the note the MPC uses for one."""
    std = S.BUILT_IN[TR]
    assert std["places"]["tomm"] == 47
    assert S.place(std, "tomh") is None and S.place(std, "toml") is None
    assert std["places"]["shaker"] == 43 and std["places"]["perc"] == 50, "the other two toms, as they ship"


def test_a_kick_pattern_is_never_blocked_but_a_rumble_is_only_named():
    """`CRITICAL` is the kick alone: losing a third tom is a choice, losing the kick is a broken pattern."""
    std = S.BUILT_IN[TR]
    assert S.blocked(["kick", "snare", "kick2", "vocal"], std) == []
    missing = S.unplaced(["kick", "snare", "kick2", "vocal"], std)
    assert set(missing) == {"kick2", "vocal"} and all(missing.values())
    assert S.blocked(["kick"], S.BUILT_IN["DRUMS-2"]) == []


def test_rolands_alternate_notes_are_deliberately_not_accepted():
    """The chart gives every instrument a second number, and a stock machine sends none of them unless ALT is
    switched on — which is exactly what this standard assumes is not the case. None of them collides with the
    map as it stands, so this is about describing one machine honestly rather than dodging a clash."""
    acc = S.BUILT_IN[TR]["accepts"]
    for alt in (35, 40, 41, 45, 48, 44, 58, 61, 63, 54, 56):
        assert alt not in acc, f"{alt} is an ALT note and a stock TR-8S does not send it"
    assert acc[43] == "shaker" and acc[50] == "perc", "read in this standard's terms, not GM1's"
    assert acc[47] == "tomm"


def test_it_is_in_the_registry_but_not_sent_by_default():
    """A new standard joins the list unticked — `DEFAULT_SENDS` is what an untouched install writes, and
    changing it would start writing a second file per pattern for everyone."""
    from sm.patterns.ui.mapping import DEFAULT_SENDS
    assert TR in S.BUILT_IN and TR not in DEFAULT_SENDS
