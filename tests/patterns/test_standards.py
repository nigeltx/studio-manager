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
    assert set(a) == {"DRUMS-1", "DRUMS-2", "GM1", "Syntakt Kits"}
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
    # of DRUMS-2's fifteen voices, thirteen place: all but the rumble and TRIG
    d2 = [S.voice_of(S.load()["DRUMS-2"], n) for n in S.row_names(S.load()["DRUMS-2"])]
    assert [v for v in d2 if S.place(gm, v) is None] == ["kick2", "trig"]
    assert len([v for v in d2 if S.place(gm, v) is not None]) == 13


def test_a_voice_can_be_shared_and_that_is_not_a_gap():
    d2 = S.load()["DRUMS-2"]
    assert S.place(d2, "perc") == S.place(d2, "perc2") == S.place(d2, "perc3")
    assert set(S.shared(d2, "perc")) == {"perc2", "perc3"}
    assert S.unplaced(["perc2"], d2) == {}


def test_each_standard_says_where_a_voice_lands_in_its_own_terms():
    a = S.load()
    assert S.text(a["DRUMS-2"], "kick") == "row 1"          # the card counts rows from 1, as the Deluge does
    assert S.text(a["GM1"], "chat") == "note 42"
    assert S.text(a["Syntakt Kits"], "tomm") == "track 8 · note 55"
    assert S.text(a["Syntakt Kits"], "kick") == "track 9"   # note 60 is the default and goes unsaid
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
    assert not S.is_deluge_kit(a["Syntakt Kits"])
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
    assert set(a) == {"DRUMS-1", "DRUMS-2", "GM1", "Syntakt Kits", "MPC Kit"}
    # a built-in corrected here is the one that counts, so a fix survives the next release
    S.save(root, {"GM1": {"kind": "notes", "device": "a General MIDI kit", "base": 36,
                          "places": {"kick": 36}, "cant": {}}})
    assert S.load(root)["GM1"]["base"] == 36


def test_parse_reads_a_cell_in_the_standards_own_words():
    a = S.load()
    assert S.parse(a["DRUMS-2"], "row 3") == 2
    assert S.parse(a["GM1"], "note 42") == 42
    assert S.parse(a["Syntakt Kits"], "track 8 · note 55") == [8, 55]
    assert S.parse(a["Syntakt Kits"], "11") == [11, 60]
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
    assert m.SYNTAKT["kick"] == (9, 60) and m.SYNTAKT["tomm"] == (8, 55) and m.SYNTAKT["trig"] == (None, None)


def test_editing_a_standard_rebuilds_them():
    try:
        S.set_place(m.STANDARDS["Syntakt Kits"], "kick", [5, 60])
        m.rebuild_from_standards()
        assert m.SYNTAKT["kick"] == (5, 60)
        from sm.kits.library import demo
        assert demo.track_of("kick") == (5, 60), "the demo beat follows the standard, not a table in the code"
    finally:
        S.set_place(m.STANDARDS["Syntakt Kits"], "kick", [9, 60])
        m.rebuild_from_standards()


# ---------------------------------------------------------------- what a pattern declares
def test_a_pattern_keeps_the_standards_it_suits():
    p = m.pattern_from_dict(_pat(["kick", "chat"], suits=["GM1", "Syntakt Kits"]))
    assert p.kit_layout == "DRUMS-2" and p.suits == ["GM1", "Syntakt Kits"]
    d = m.pattern_to_dict(m.Pattern(**{**p.__dict__, "data": {}, "_hash": ""}))
    assert d["standards"] == ["GM1", "Syntakt Kits"] and d["layout"] == "DRUMS-2"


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
    p = m.pattern_from_dict(_pat(["kick"]))
    with pytest.raises(m.PatternFileError) as e:
        m.translated_rows(p, "Syntakt Kits")
    assert "not a Deluge kit" in str(e.value)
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
    assert plan.standard == "GM1"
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
    assert "row 1" in html and "note 36" in html and "track 9" in html
    assert "sustained sub" in html, "the reason a standard cannot express a voice is printed, not left blank"
    assert "left out" in html, "the selected pattern's losses are marked"


def test_the_printed_card_is_a_pdf(tmp_path):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from sm.patterns import mapsheet
    path = mapsheet.write(m.STANDARDS, str(tmp_path))
    assert os.path.isfile(path) and open(path, "rb").read(5) == b"%PDF-"
    assert path.endswith(os.path.join("Patterns", "Drum mapping standards.pdf"))
