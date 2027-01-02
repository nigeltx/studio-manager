"""1.20: drum mapping standards.

Nigel, 3 December 2026: *I was thinking of the software mapping of patterns to device drum kits* … *like a
standard like drum2 and GM, so each pattern would have a specific mapping* … *a pattern may have multiple
devices, so each pattern has one or more translation standards* … *the library original needs to remain the
original name* (that last one is 1.19.2; here the equivalent rule is that a pattern is written once, in its own
standard, and the translation happens on the way out).
"""
import json
import os
import tempfile

import pytest

from sm.patterns import model as m
from sm.patterns import standards as S


def _pat(notes, layout="DRUMS-3", suits=()):
    d = {"format": "pattern-manager-pattern", "schema": 1, "id": "PCDR001", "name": "T", "part": "drums",
         "kind": "kit", "bars": 1, "genre": "psychill", "layout": layout,
         "notes": [[0, 6, n, 100, 100, None, None] for n in notes]}
    if suits:
        d["standards"] = list(suits)
    return d


# ---------------------------------------------------------------- the registry
def test_the_built_in_standards_are_the_ones_we_said():
    a = S.load()
    assert set(a) == {"DRUMS-3", "MPC", "Syntakt", "Tonverk"}, \
        "Syntakt Kits went in 1.26; MPC DRUMS-2 arrived in 1.33; TR-8S went in 1.46 with the machine; " \
        "DRUMS-1 and GM1 went in 1.50; DRUMS-3 arrived in 1.57; the Syntakt came back in 1.64 as a card " \
        "standard played through a Deluge kit"
    assert a["DRUMS-3"]["written_in"] is True
    assert S.names(a)[0] == "DRUMS-3"                     # what the library is written in comes first


def test_drums_3_is_written_in_and_has_rows_as_well_as_notes():
    """1.58: the library is written in DRUMS-3. It is a NOTES standard - the kits read its places as MPC
    notes 36 up - and its rows are those notes less the base, kick on row 0 up to Perc/FX 4 on row 15 and the
    rumble on row 16 (pad B01). No vocal row and no TRIG, each with its reason."""
    d3 = S.load()["DRUMS-3"]
    assert d3["written_in"] is True and d3["kind"] == "notes" and d3["base"] == 36
    assert S.row_names(d3) == ["kick", "snare", "chat", "ohat", "rim", "clap", "ride", "crash", "shaker",
                               "toml", "tomm", "tomh", "perc", "perc2", "perc3", "perc4", "kick2"]
    for voice in ("vocal", "trig", "click"):
        assert S.place(d3, voice) is None and S.why_not(d3, voice)
    assert S.WRITTEN_IN == "DRUMS-3" and S.UNSAID == "DRUMS-2"


def test_drums_2_is_retired_and_its_rows_are_frozen():
    """1.58, Nigel 12 Dec 2026: *make sure that they are now DRUMS-3*. DRUMS-2 leaves the registry the way
    DRUMS-1 did in 1.50: nothing is written or sent in it, and its fifteen rows are frozen so an old file is
    still read right. Its row names are the vocabulary's own voices."""
    a = S.load()
    assert "DRUMS-2" not in a and "1.58" in S.retired("DRUMS-2")
    assert S.D2_ROWS == ["kick", "kick2", "snare", "rim", "clap", "chat", "ohat", "shaker", "perc", "tomh",
                         "tomm", "toml", "crash", "ride", "vocal"]
    assert S.OLD_ROWS["DRUMS-2"]["vocal"] == "vocal" and S.OLD_ROWS["DRUMS-1"] is S.D1_VOICES


def test_an_edited_drums_2_of_his_own_does_not_come_back(tmp_path):
    """A DRUMS-2 he once edited on the mapping card is in his standards.json. Loading it would put a retired
    standard back in the registry as one of his own."""
    root = str(tmp_path)
    os.makedirs(os.path.join(root, "Patterns", "_Studio Manager"))
    S.save(root, {"DRUMS-2": {"kind": "rows", "device": "Deluge kit", "positions": 15,
                              "places": {"kick": 0}, "cant": {}}})
    assert "DRUMS-2" not in S.load(root)


def test_drums_1_and_gm1_are_retired_and_still_recognised():
    """They left the registry in 1.50, so neither is on the mapping card and neither can be sent. The NAMES
    stay for ever, the same rule as `marker.OLD` and `trash.OLD`: a name is written into a `.pmpat`'s
    `standards` claim, into a saved `send_standards` and into the file name a send gave a translation on the
    card. A retired name is recognised and REPORTED, never half-read as something else."""
    a = S.load()
    assert "DRUMS-1" not in a and "GM1" not in a
    for name in ("DRUMS-1", "GM1"):
        assert S.retired(name) and "1.50" in S.retired(name)
    assert not S.retired("DRUMS-3") and not S.retired("MPC")
    assert S.retired("DRUMS-2"), "1.58"
    assert not S.retired("nonsense"), "a name never heard of is not a retired one"


def test_drums_1s_rows_are_frozen_with_trig_still_on_row_8():
    """Why DRUMS-1 was RETIRED rather than having TRIG taken out of it (Nigel: *why are we keeping drums-1?*).
    TRIG sat at row 8 of 13, so removing the row would shift Perc / FX 1-3 and the kick click down one and
    misread every file that declares DRUMS-1 - a DRUMS-1 that cannot read a DRUMS-1 file is worse than none.
    The row order is frozen instead, TRIG included, and read only to bring a stray old file across."""
    assert len(S.D1_ROWS) == 13 and S.D1_ROWS[8] == "trig"
    assert S.D1_ROWS[:3] == ["kick", "snare", "clap"]
    # DRUMS-1's own names for the mid tom and the three perc rows stay readable for ever
    assert S.D1_VOICES["tom"] == "tomm" and S.D1_VOICES["fx2"] == "perc2"
    assert S.D1_VOICES["kick"] == "kick" and S.D1_VOICES["trig"] == "trig"


def test_the_general_midi_note_map_outlives_the_gm1_standard():
    """GM1 left the registry, but GM note numbers are what the drum notes in ANY MIDI file MEAN - not a
    device that was chosen - so the map is still needed. `midifile.py` read it off the GM1 standard with a
    `.get("GM1", {})` default until 1.50: retiring GM1 would have left that table EMPTY and every imported
    drum file landing nowhere, in silence."""
    from sm.patterns import midifile
    assert S.GM_ACCEPTS[36] == "kick" and S.GM_ACCEPTS[38] == "snare" and S.GM_ACCEPTS[42] == "chat"
    assert S.GM_ACCEPTS[82] == "shaker", "82 is the GS shaker: tolerated on the way in, never sent"
    assert all(35 <= n <= 82 for n in S.GM_ACCEPTS)
    assert midifile.GM_ROWS == S.GM_ACCEPTS and len(midifile.GM_ROWS) > 25


def test_a_voice_can_be_shared_and_that_is_not_a_gap():
    mpc = S.load()["MPC"]
    assert S.place(GM_LIKE, "kick") == 36
    shared = dict(GM_LIKE, places={**GM_LIKE["places"], "perc2": 75, "perc3": 75})
    assert set(S.shared(shared, "perc")) == {"perc2", "perc3"}
    assert S.unplaced(["perc2"], shared) == {}
    assert S.unplaced(["perc2"], mpc), "MPC writes one perc note and says so, which is a gap, not a share"


# 1.46: a TRACKS fixture lived here, for the "tracks" kind. The kind itself is gone — the Syntakt was its
# only device and Send demo its only writer, both gone since 1.26 — so a standard of that kind can no longer
# be built at all. PADS stands in wherever a not-a-Deluge-kit standard is what a test needs.
# 1.50: GM1 left the registry, but "a standard that cannot place some voice, with a reason" is a mechanism
# worth testing and GM was the fixture for it. So the fixture is local now. A rumble is a sustained sub and
# General MIDI has no such thing — its two bass drums are alternates — which is exactly the case the
# `cant` machinery exists for.
GM_LIKE = {"kind": "notes", "device": "a General MIDI kit", "positions": 47, "base": 35,
           "about": "General MIDI Level 1's drum map, as a standard of the tests' own.",
           "places": {"kick": 36, "snare": 38, "rim": 37, "clap": 39, "chat": 42, "ohat": 46, "shaker": 70,
                      "perc": 75, "perc2": 54, "perc3": 56, "tomh": 50, "tomm": 47, "toml": 43, "crash": 49,
                      "ride": 51},
           "cant": {"kick2": "GM has no sustained sub — its two bass drums are alternates, not a kick and a "
                             "rumble", "click": "GM has no kick click",
                    "vocal": "GM's 47 sounds are all percussion; none of them is a voice"}}

# 1.58: DRUMS-2 was the last ROWS standard in the registry, and "a standard that counts Deluge rows" is a
# mechanism worth keeping under test, so the fixture is local now - the same move GM_LIKE made in 1.50.
ROWS = {"kind": "rows", "device": "Deluge kit", "positions": 4, "about": "A rows standard of the tests' own.",
        "places": {"kick": 0, "kick2": 1, "snare": 2, "chat": 3}, "cant": {}}

PADS = {"kind": "pads", "device": "Akai MPC", "positions": 128,
        "about": "A pads standard of the tests' own.",
        "places": {"kick": 1, "snare": 2, "tomm": 8},
        "cant": {"trig": "a pad takes no notes of its own"}}


def test_each_standard_says_where_a_voice_lands_in_its_own_terms():
    a = S.load()
    assert S.text(ROWS, "kick") == "row 1"          # the card counts rows from 1, as the Deluge does
    assert S.text(a["DRUMS-3"], "kick") == "note 36"
    assert S.text(a["MPC"], "chat") == "note 42"
    assert S.text(PADS, "tomm") == "pad 8"
    assert S.text(GM_LIKE, "kick2") == "", "a voice the standard cannot place leaves the cell blank"
    assert S.text(a["MPC"], "kick2") == "note 35", "the MPC does place the rumble, on the note GM1 left free"


def test_the_vocabulary_is_wider_than_any_one_layout():
    """An MPC drum program holds 128 pads, so the vocabulary is the union, not DRUMS-3's seventeen."""
    a = S.load()
    assert len(S.VOICES) > len(S.row_names(a["DRUMS-3"]))
    assert "perc2" in S.VOICE_LABELS and "click" in S.VOICE_LABELS


def test_a_notes_standard_can_be_a_deluge_kit_and_a_pads_one_cannot():
    a = S.load()
    assert S.is_deluge_kit(a["DRUMS-3"]) and S.is_deluge_kit(a["MPC"])
    assert not S.is_deluge_kit(PADS)
    assert S.row_for(a["MPC"], "kick") == 1                 # base 35, so note 36 is the second row
    assert S.row_for(a["DRUMS-3"], "ride") == 6 and S.row_for(a["DRUMS-3"], "kick2") == 16
    assert S.row_for(ROWS, "snare") == 2


def test_mine_is_kept_on_drive_and_wins(tmp_path):
    root = str(tmp_path)
    os.makedirs(os.path.join(root, "Patterns", "_Studio Manager"))
    mine = {"MPC Kit": {"kind": "pads", "device": "Akai MPC", "positions": 128,
                        "places": {"kick": 1, "snare": 2}, "cant": {}}}
    S.save(root, mine)
    a = S.load(root)
    assert "MPC Kit" in a and a["MPC Kit"]["mine"] is True
    assert set(a) == {"DRUMS-3", "MPC", "Syntakt", "Tonverk"} | {"MPC Kit"}
    # a built-in corrected here is the one that counts, so a fix survives the next release
    S.save(root, {"MPC": {"kind": "notes", "device": "a General MIDI kit", "base": 36,
                          "places": {"kick": 36}, "cant": {}}})
    assert S.load(root)["MPC"]["base"] == 36


def test_parse_reads_a_cell_in_the_standards_own_words():
    a = S.load()
    assert S.parse(ROWS, "row 3") == 2
    assert S.parse(a["MPC"], "note 42") == 42
    assert S.parse(a["DRUMS-3"], "note 40") == 40
    assert S.parse(PADS, "11") == 11
    assert S.parse(ROWS, "") is None


def test_set_place_takes_a_voice_out_with_its_reason():
    a = S.load()
    gm = a["MPC"]
    S.set_place(gm, "crash", None, "my kit has no crash")
    assert S.place(gm, "crash") is None and S.why_not(gm, "crash") == "my kit has no crash"
    assert gm["mine"] is True
    S.set_place(gm, "crash", 49)
    assert S.place(gm, "crash") == 49 and "crash" not in gm["cant"]


# ---------------------------------------------------------------- the model's tables
def test_the_models_tables_are_built_from_the_registry():
    """LAYOUTS is a view over every Deluge kit standard (1.58: DRUMS-3 is a notes standard with a base),
    and OLD_TO_NOW over the frozen DRUMS-1 and DRUMS-2 rows."""
    assert set(m.LAYOUTS) == {"DRUMS-3", "MPC"}, "DRUMS-1 and DRUMS-2 are retired; GM1 left the registry"
    assert m.LAYOUTS["DRUMS-3"][0] == S.row_names(S.load()["DRUMS-3"])
    assert m.LAYOUTS["DRUMS-3"][1][0] == "Kick"
    assert m.LAYOUTS["DRUMS-3"][0][:4] == ["kick", "snare", "chat", "ohat"]
    assert m.LAYOUTS["DRUMS-3"][1][16] == "Kick 2 (rumble)"
    assert m.DEFAULT_LAYOUT == "DRUMS-3"
    # 1.50: TRIG maps to "" and its notes are DROPPED. Until then anything the layout could not place fell
    # back to "kick", which is right for the kick click and for nothing else. DRUMS-3 has a row for each of
    # DRUMS-1's three Perc / FX rows, so they no longer fold.
    assert m.OLD_TO_NOW["DRUMS-1"] == {"kick": "kick", "snare": "snare", "clap": "clap", "chat": "chat",
                                       "ohat": "ohat", "tom": "tomm", "ride": "ride", "shaker": "shaker",
                                       "trig": "", "fx1": "perc", "fx2": "perc2", "fx3": "perc3",
                                       "click": "kick"}
    # 1.58: DRUMS-2's names are the voices themselves; only its Vocal and TRIG have nowhere to go
    d2 = m.OLD_TO_NOW["DRUMS-2"]
    assert d2["vocal"] == "" and d2["trig"] == ""
    assert all(d2[n] == n for n in S.D2_ROWS if n != "vocal")


def test_editing_a_standard_rebuilds_them():
    """1.26: this used to prove Send demo followed the standard rather than a table in the code. With that
    gone, what is left to prove is the same thing for the layouts: an edit reaches the built tables."""
    assert m.OLD_TO_NOW["DRUMS-1"]["tom"] == "tomm", "DRUMS-1's one tom row lands on DRUMS-3's mid tom"
    try:
        S.set_place(m.STANDARDS["DRUMS-3"], "tomm", None, "no mid tom on this kit")
        m.rebuild_from_standards()
        assert m.OLD_TO_NOW["DRUMS-1"]["tom"] == "", "the built table followed the edit, not a table in code"
    finally:
        S.set_place(m.STANDARDS["DRUMS-3"], "tomm", 46)
        m.STANDARDS["DRUMS-3"].pop("mine", None)
        m.rebuild_from_standards()
    assert m.OLD_TO_NOW["DRUMS-1"]["tom"] == "tomm"


# ---------------------------------------------------------------- what a pattern declares
def test_a_pattern_keeps_the_standards_it_suits():
    p = m.pattern_from_dict(_pat(["kick", "chat"], suits=["MPC", "MPC Factory"]))
    assert p.kit_layout == "DRUMS-3" and p.suits == ["MPC", "MPC Factory"]
    d = m.pattern_to_dict(m.Pattern(**{**p.__dict__, "data": {}, "_hash": ""}))
    assert d["standards"] == ["MPC", "MPC Factory"] and d["layout"] == "DRUMS-3"


def test_the_checker_warns_about_a_voice_a_declared_standard_would_lose():
    errs, warns = m.check_pattern(_pat(["kick", "perc2"], suits=["MPC"]))
    assert not errs
    assert warns == ["MPC leaves out perc / fx 2"]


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


def test_a_pattern_in_a_retired_layout_is_brought_across_on_the_way_in():
    """1.50: a `.pmpat` declaring DRUMS-1 is converted, not refused — which is what lets an old file under
    Imported or User, an Archive revision and a pattern restored from a library's trash all still load.
    DRUMS-1's own row names come across (`fx2`, `tom`), its TRIG notes go, and a retired name is pruned from
    the standards claim. DRUMS-3 has four Perc / FX rows, so DRUMS-1's second lands on the second (it folded
    onto DRUMS-2's one until 1.58)."""
    p = m.pattern_from_dict(_pat(["kick", "fx2", "tom", "trig"], layout="DRUMS-1", suits=["GM1", "MPC"]))
    assert p.kit_layout == "DRUMS-3" and p.suits == ["MPC"]
    assert m.voices_of(p) == ["kick", "perc2", "tomm"], "fx2 lands on DRUMS-3's second perc row"
    assert len(p.notes) == 3, "the TRIG note is dropped, not folded onto another row"
    assert {m.rows("DRUMS-3")[n[2]] for n in p.notes} == {"kick", "perc2", "tomm"}


# ---------------------------------------------------------------- the translation at the seam
def test_a_send_to_its_own_standard_is_unchanged():
    p = m.pattern_from_dict(_pat(["kick", "chat"]))
    assert m.deluge_xml(p) == m.deluge_xml(p, "DRUMS-3")


def test_translating_to_another_standard_moves_the_rows():
    p = m.pattern_from_dict(_pat(["kick", "chat"]))
    rows, left = m.translated_rows(p, "MPC")
    assert left == {}
    assert sorted(rows) == [S.row_for(m.STANDARDS["MPC"], "kick"), S.row_for(m.STANDARDS["MPC"], "chat")]
    assert 'yDisplay="7"' in m.deluge_xml(p, "MPC")        # the closed hat: note 42, base 35


def test_a_voice_with_no_place_is_left_out_and_named():
    p = m.pattern_from_dict(_pat(["kick", "perc2", "chat"]))
    rows, left = m.translated_rows(p, "MPC")
    assert list(left) == ["perc2"] and "one perc note is written" in left["perc2"]
    assert len(rows) == 2, "the rumble's notes are not written somewhere else"


def test_a_standard_that_is_not_a_deluge_kit_is_refused():
    """No built-in addresses anything but Deluge kit rows and notes, so the test registers a pads standard
    of its own: the refusal is a rule about the kind, not about any particular device."""
    p = m.pattern_from_dict(_pat(["kick"]))
    m.STANDARDS["Test Pads"] = dict(PADS)
    try:
        with pytest.raises(m.PatternFileError) as e:
            m.translated_rows(p, "Test Pads")
        assert "not a Deluge kit" in str(e.value)
    finally:
        m.STANDARDS.pop("Test Pads", None)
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

    p = m.pattern_from_dict(_pat(["kick", "perc2", "chat"]))
    p.genre = "psychill"
    plan = send.make_plan([p], [], Lib(), "MPC")
    assert plan.standards == ["MPC"]
    assert len(plan.lines) == 1 and plan.lines[0].kind == "new"
    assert "no place in the target for: perc / fx 2" in plan.lines[0].note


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
    html = mapsheet.build_html(m.STANDARDS, m.pattern_from_dict(_pat(["kick", "perc2"])))
    assert "Drum mapping standards" in html
    for name in m.STANDARDS:
        assert name in html
    assert "note 36" in html and "note 52" in html
    assert "no kit was normalized" in html, \
        "the reason a standard cannot express a voice is printed, not left blank"
    assert "vocals go on their own MPC program" in html, "and DRUMS-3's own reason for having no vocal row"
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
# same pattern for both DRUMS-2 and MPC* — they were not. The standard was in neither the name nor the identity,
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


def _drum(layout="DRUMS-3", voices=("kick", "snare", "chat")):
    p = m.pattern_from_dict(_pat(list(voices), layout=layout))
    p.source = "claude"
    p.genre = "psychill"
    return p


def _file(path, h, data=b"<pattern/>"):
    return {"path": path, "hash": h, "size": len(data), "mtime": 0.0, "data": data, "kind": "kit", "problem": ""}


def test_translated_hash_is_what_the_written_file_really_hashes_to():
    """The identity of a translated file is worked out without writing it, so it must agree with the round trip
    exactly — otherwise the plan's matching quietly drifts from what is on the card."""
    for layout, voices in (("DRUMS-3", ("kick", "snare", "chat", "ohat", "clap", "rim", "ride", "perc")),
                           ("DRUMS-1", ("kick", "snare", "clap", "chat", "ohat", "tom", "ride", "shaker"))):
        p = _drum(layout, voices)
        for std in m.kit_standards():
            want = m.read_deluge(m.deluge_xml(p, std).encode(), p.pid, "kit").hash
            assert m.translated_hash(p, std) == want, f"{layout} -> {std}"


def test_only_a_deluge_kit_standard_can_be_sent():
    assert sorted(m.kit_standards()) == ["DRUMS-3", "MPC"]
    m.STANDARDS["Test Pads"] = dict(PADS)
    try:
        assert "Test Pads" not in m.kit_standards(), "a pads standard is not Deluge kit rows"
    finally:
        m.STANDARDS.pop("Test Pads", None)


def test_a_translation_carries_the_standard_in_its_name_and_the_original_does_not():
    from sm.patterns import send
    p = _drum()
    lib = _lib([p])
    plain = send.target_path(p, lib, "DRUMS-3")
    assert plain == send.target_path(p, lib), "a pattern in its own standard keeps the name it has always had"
    assert plain.endswith(f"{p.label}.XML")
    assert send.target_path(p, lib, "MPC").endswith(f"{p.label} MPC.XML")
    assert send.target_path(p, lib, "DRUMS-1").endswith(f"{p.label} DRUMS-1.XML")


def test_a_melodic_pattern_is_never_renamed_by_the_send_standard():
    from sm.patterns import send
    d = _pat(["kick"])
    d.update(kind="melodic", part="bass", id="PCBS001", notes=[[0, 6, 60, 100, 100, None, None]])
    d.pop("layout")
    p = m.pattern_from_dict(d)
    p.source = "claude"
    lib = _lib([p])
    assert send.target_path(p, lib, "MPC") == send.target_path(p, lib), "a standard maps drums, not notes"


def test_sending_as_gm1_writes_its_own_file_instead_of_calling_the_drums_2_one_up_to_date():
    """1.21's bug was that a MPC send over a DRUMS-2 file compared the library's hash against the file's,
    called it up to date and wrote NOTHING. What it writes changed in 1.33.3 - one ticked standard takes the
    plain name, so this is a replace rather than a second file - but it must still write."""
    from sm.patterns import send
    p = _drum()
    lib = _lib([p])
    plain = send.target_path(p, lib, "DRUMS-3")
    card = [_file(plain, m.translated_hash(p, "DRUMS-3"))]
    line = send.make_plan([p], card, lib, "MPC").lines[0]
    assert line.kind == "replace" and line.path == plain, "one standard: the MPC file takes the plain name"
    assert line.hash == m.translated_hash(p, "MPC"), "and it is the MPC file that gets written"
    assert send.make_plan([p], card, lib, "DRUMS-3").lines[0].kind == "uptodate"


def test_two_ticked_standards_still_put_two_files_on_the_card():
    """1.33.3: the suffix is for telling two files apart, so it appears exactly when there are two. This is
    the arrangement 1.21 was written for, and it has to keep working the moment a second standard is ticked."""
    from sm.patterns import deluge as dl
    from sm.patterns import send
    p = _drum()
    lib = _lib([p])
    both = ["DRUMS-3", "MPC"]
    paths = [ln.path for ln in send.make_plan([p], [], lib, both).lines]
    assert sorted(os.path.basename(x) for x in paths) == [f"{p.label} MPC.XML", f"{p.label}.XML"]
    card = [_file(send.target_path(p, lib, s, many=True), m.translated_hash(p, s)) for s in both]
    assert [ln.kind for ln in send.make_plan([p], card, lib, both).lines] == ["uptodate", "uptodate"]
    states = dl.match(card, lib)
    assert [v[0] for v in states.values()] == ["current", "current"]
    assert all(v[1].pid == p.pid for v in states.values()), "both files are named as that pattern, not as yours"
    assert dl.states_by_pattern(card, lib) == {p.pid: "current"}


def test_one_ticked_standard_lands_on_the_file_already_there():
    """The point of 1.33.3, in the situation Nigel was in on 9 Dec 2026: a card holding plain-named
    files in the library's own standard (DRUMS-2 then, DRUMS-3 since 1.58), one standard ticked. The send replaces them in place instead of writing a second set
    beside them, and the old file goes to the card's trash rather than being lost."""
    from sm.patterns import send
    p = _drum()
    lib = _lib([p])
    plain = send.target_path(p, lib, "DRUMS-3")
    card = [_file(plain, m.translated_hash(p, "DRUMS-3"))]
    plan = send.make_plan([p], card, lib, ["MPC"])
    assert len(plan.lines) == 1, "one standard, one file - not one beside another"
    line = plan.lines[0]
    assert line.kind == "replace" and line.path == plain
    assert line.old == plain, "the DRUMS-3 file it replaces is named, so it can go to the trash"


def test_a_translated_file_left_at_the_plain_name_by_1_20_is_moved_to_its_own_name():
    """The 1.20 migration only has work to do when two standards are ticked: with one, the plain name IS
    where that file belongs now, so there is nothing to rename."""
    from sm.patterns import send
    p = _drum()
    lib = _lib([p])
    stray = [_file(send.target_path(p, lib, "DRUMS-3"), m.translated_hash(p, "MPC"))]
    line = send.make_plan([p], stray, lib, ["DRUMS-3", "MPC"]).lines[1]
    assert line.kind == "rename" and line.path.endswith(f"{p.label} MPC.XML")
    back = send.make_plan([p], stray, lib, ["DRUMS-3", "MPC"]).lines[0]
    assert back.kind == "replace" and "the same pattern in MPC" in back.note, \
        "it is not an older revision, and the plan says so"
    alone = send.make_plan([p], stray, lib, "MPC").lines[0]
    assert alone.kind == "uptodate", "one standard: that file is already at the name this send would use"


def test_the_plan_line_holds_the_written_files_hash_so_undo_still_matches():
    from sm.patterns import send
    p = _drum()
    lib = _lib([p])
    line = send.make_plan([p], [], lib, "MPC").lines[0]
    assert line.hash == m.translated_hash(p, "MPC") != p.hash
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
    assert m.translated_hash(old, "MPC") in lib_obj.old_hashes
    lib = _lib([p], old=lib_obj.old_hashes)
    stale = [_file(send.target_path(p, lib, "MPC"), m.translated_hash(old, "MPC"))]
    line = send.make_plan([p], stale, lib, "MPC").lines[0]
    assert line.kind == "replace" and "older revision" in line.note, \
        "an older MPC file is a revision to replace, not a file of Nigel's own"


# ---------------------------------------------------------------- 1.22: several standards in one send
#
# Nigel, 3 December 2026: *make it multi-select and default to MPC*. One send keeps two machines' files both
# current, instead of two passes with the setting flipped between them.
def test_one_send_writes_a_pattern_in_several_standards():
    from sm.patterns import send
    p = _drum()
    lib = _lib([p])
    plan = send.make_plan([p], [], lib, ["", "MPC"])
    assert plan.standards == ["", "MPC"]
    assert [ln.kind for ln in plan.lines] == ["new", "new"]
    assert sorted(os.path.basename(ln.path) for ln in plan.lines) == \
        [f"{p.label} MPC.XML", f"{p.label}.XML"]
    assert sorted(ln.standard for ln in plan.lines) == ["", "MPC"]
    assert len({ln.hash for ln in plan.lines}) == 2, "each file has its own identity"


def test_a_pattern_is_planned_once_when_two_ticks_mean_the_same_file():
    from sm.patterns import send
    p = _drum(layout="DRUMS-3")
    lib = _lib([p])
    plan = send.make_plan([p], [], lib, ["", "DRUMS-3", "MPC"])
    assert len(plan.lines) == 2, "its own standard and DRUMS-3 are one file for a DRUMS-3 pattern"
    assert sorted(os.path.basename(ln.path) for ln in plan.lines) == [f"{p.label} MPC.XML", f"{p.label}.XML"]


def test_a_single_standard_is_still_accepted_as_a_string():
    from sm.patterns import send
    p = _drum()
    lib = _lib([p])
    assert send.make_plan([p], [], lib, "MPC").standards == ["MPC"]
    assert len(send.make_plan([p], [], lib, "MPC").lines) == 1


def test_each_standards_files_are_judged_on_their_own():
    """The DRUMS-3 file already there, the MPC one not: one line says so, the other writes."""
    from sm.patterns import send
    p = _drum()
    lib = _lib([p])
    card = [_file(send.target_path(p, lib, ""), m.translated_hash(p, ""))]
    kinds = {ln.standard: ln.kind for ln in send.make_plan([p], card, lib, ["", "MPC"]).lines}
    assert kinds == {"": "uptodate", "MPC": "new"}


def test_the_default_is_drums3_and_older_settings_are_honoured(monkeypatch):
    from sm.patterns.ui import mapping
    from sm.ui import style
    store: dict = {}
    monkeypatch.setattr(style, "ui_get", lambda k, d=None: store.get(k, d))
    monkeypatch.setattr(style, "ui_set", lambda k, v: store.__setitem__(k, v))
    assert mapping.chosen_standards() == ["DRUMS-3"], \
        "nothing set yet: 1.57 moved every kit's pads into DRUMS-3, so that is what a send writes"
    store["send_standards"] = ["MPC DRUMS-2", "MPC Factory"]   # ticked before 1.33.2 renamed them
    assert mapping.chosen_standards() == ["MPC"], "both old names resolve, and the duplicate collapses"
    del store["send_standards"]
    store["send_standard"] = "DRUMS-1"                       # a 1.20 install, in a standard retired since
    assert mapping.chosen_standards() == ["DRUMS-3"], "a retired standard cannot be sent: the default is"
    del store["send_standard"]
    store["send_standards"] = ["DRUMS-2", "MPC"]              # 1.58: a DRUMS-2 tick before the migration ran
    assert mapping.chosen_standards() == ["MPC"], "the retired tick is skipped, the rest is his"
    store["send_standards"] = ["DRUMS-2"]
    assert mapping.chosen_standards() == ["DRUMS-3"], "and with nothing left, the default rather than nothing"
    store["send_standards"] = ["", "MPC"]                    # 1.22 wins once it is set
    assert mapping.chosen_standards() == ["", "MPC"]
    mapping.set_chosen_standards(["MPC"])
    assert store["send_standards"] == ["MPC"]


def test_the_default_send_is_sendable_and_agrees_with_the_normalized_kits():
    """1.33.1, and DRUMS-3 since 1.57. Two things the default has to be, and neither is obvious from the name.

    It has to be SENDABLE. `translated_rows` raises on a standard that is not a Deluge kit, so a default with
    no `base` would make every drum send fail - that is the whole reason a notes standard carries one
    (`row = note - base`, which is the path to an external drum machine: the Deluge sends MIDI from a kit's
    rows, so the ROW is what leaves the app and the kit decides the note).

    And it has to agree with the kits the converter wrote, voice for voice: a DRUMS-3 kit has its sounds MOVED
    onto bank A in this order (pad n answers note 35 + n), so one voice out of step here is a wrong drum on
    every send, and nothing on either instrument would say so."""
    from sm.patterns.ui import mapping
    from sm.patterns import standards as S
    from sm.kits.library import mpcmove, mpcnorm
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
    d3 = a[mpcnorm.STANDARD]
    assert d3["places"] == mpcmove.SEND_NOTES, "the registry's DRUMS-3 IS the order the converter moves pads into"
    assert d3["base"] == 36 and S.row_for(d3, "kick") == 0, "kick is pad A01, note 36, the Deluge kit's row 0"
    assert sorted(d3["places"].values()) == list(range(36, 53)), "bank A's sixteen, then the rumble on B01"
    assert d3["places"]["kick2"] == mpcmove.FIRST_EXTRA == 52, "*rumble on second kick* - pad B01"
    for gone in ("vocal", "trig"):
        assert gone not in d3["places"] and gone in d3.get("cant", {}), f"{gone} is dropped by DRUMS-3, and says why"


def test_the_card_ticks_what_is_set_and_saves_what_is_ticked(monkeypatch, tmp_path):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from sm.patterns.ui import mapping
    from sm.ui import style
    store = {"send_standards": ["MPC"]}
    monkeypatch.setattr(style, "ui_get", lambda k, d=None: store.get(k, d))
    monkeypatch.setattr(style, "ui_set", lambda k, v: store.__setitem__(k, v))
    card = mapping.MappingCard(None, str(tmp_path), None, [_drum()])
    assert set(card.sends) == {"", "DRUMS-3", "DRUMS-3", "MPC"}
    assert [n for n, b in card.sends.items() if b.isChecked()] == ["MPC"]
    # 1.33.3: with one ticked there is no suffix, so the footer must not promise one
    assert "writes 1 file" in card.naming.text() and "plain name" in card.naming.text()
    assert "MPC.XML" not in card.naming.text(), "one standard writes PCDR014 Drums.XML, not a MPC file"
    card.sends["DRUMS-3"].setChecked(True)
    assert sorted(store["send_standards"]) == ["DRUMS-3", "MPC"]
    assert "writes 2 files" in card.naming.text()
    assert "MPC.XML" in card.naming.text(), "the example names a standard the library is not written in"
    assert "DRUMS-3.XML" not in card.naming.text(), "a DRUMS-3 pattern sent as DRUMS-3 keeps its plain name"
    for b in card.sends.values():
        b.setChecked(False)
    assert "Nothing ticked" in card.naming.text()


# ---------------------------------------------------------------- 1.22: seeing that a pattern is there twice
#
# Nigel, 3 December 2026: *where does it show that i have two or more files on the deluge for the same pattern?*
# It didn't. The list showed one dot for both, and the inspector matched on the pattern's own hash alone — so the
# MPC file was invisible, and a pattern sent only in MPC read as "Not on the Deluge".
def test_the_standards_a_pattern_is_on_the_deluge_in_are_listed():
    from sm.patterns import deluge as dl
    from sm.patterns import send
    p = _drum()
    lib = _lib([p])
    both = [_file(send.target_path(p, lib, s), m.translated_hash(p, s)) for s in ("", "MPC")]
    assert dl.standards_by_pattern(both, lib) == {p.pid: ["DRUMS-3", "MPC"]}, "its own standard first"
    assert dl.standards_by_pattern(both[:1], lib) == {p.pid: ["DRUMS-3"]}
    assert dl.standards_by_pattern(both[1:], lib) == {p.pid: ["MPC"]}
    assert dl.standards_by_pattern([], lib) == {}


def test_the_inspector_finds_every_file_of_a_pattern_not_just_its_own(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from sm.patterns import send
    from sm.patterns.ui.main_window import MainWindow
    p = _drum()
    lib = _lib([p])
    both = [_file(send.target_path(p, lib, s), m.translated_hash(p, s)) for s in ("", "MPC")]
    win = MainWindow.__new__(MainWindow)                 # the method under test needs only these two attributes
    win.dfiles = both
    found = MainWindow.deluge_files_for(win, p)
    assert [std for _f, std in found] == ["DRUMS-3", "MPC"]
    assert [os.path.basename(f["path"]) for f, _s in found] == [f"{p.label}.XML", f"{p.label} MPC.XML"]
    win.dfiles = both[1:]
    assert len(MainWindow.deluge_files_for(win, p)) == 1, "sent only in MPC is still on the Deluge"


def test_the_list_cell_names_the_standards_only_when_there_is_more_than_one():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from sm.patterns.ui.main_window import MainWindow
    p = _drum()
    win = MainWindow.__new__(MainWindow)
    win.dstds = {p.pid: ["DRUMS-3"]}
    assert MainWindow._deluge_cell(win, p, "current") == "● up to date"
    win.dstds = {p.pid: ["DRUMS-3", "MPC"]}
    assert MainWindow._deluge_cell(win, p, "current") == "● up to date · DRUMS-3, MPC"
    assert MainWindow._deluge_cell(win, p, "old") == "● older · DRUMS-3, MPC"
    assert MainWindow._deluge_cell(win, p, None) == ""


# ---------------------------------------------------------------- 1.23: finding and showing the second file
#
# From the design review of 3 December 2026: search still answered "on the Deluge" with one state per pattern,
# so a pattern on the card in DRUMS-3 but missing its MPC file read as fully there — and nothing showed which
# standards a pattern's voices actually place in.
def _real_db():
    """The app's own DB, not a stub of it. Two of these tests used a two-method fake, and 1.53's `all_verdicts`
    broke both — the fake had drifted from the class it stood in for. The subject here is standards, so the
    database is a detail, and a real one in a temp folder costs nothing and cannot drift."""
    from sm.patterns.db import DB as RealDB
    return RealDB(os.path.join(tempfile.mkdtemp(), "library.db"))


def test_search_finds_a_pattern_missing_one_of_the_standards_you_send():
    from sm.patterns import deluge as dl
    from sm.patterns import search as srch
    from sm.patterns import send
    p = _drum()
    lib = _lib([p])

    def run(card, sending, q):
        return srch.run(lib, _real_db(), dl.states_by_pattern(card, lib), q, None, None,
                        dl.standards_by_pattern(card, lib), sending)

    d2 = [_file(send.target_path(p, lib, ""), m.translated_hash(p, ""))]
    both = d2 + [_file(send.target_path(p, lib, "MPC"), m.translated_hash(p, "MPC"))]
    assert run(d2, ["", "MPC"], "missing") == [p], "the MPC file is not there yet"
    assert run(both, ["", "MPC"], "missing") == [], "both files are there"
    assert run(d2, [""], "missing") == [], "only its own standard is ticked, so nothing is missing"
    assert run([], ["", "MPC"], "missing") == [], "not on the Deluge at all is 'not on the Deluge', not 'missing'"
    assert run(d2, [""], "notondeluge") == []
    assert run([], [""], "notondeluge") == [p]


def test_search_can_ask_which_standard_a_pattern_is_on_the_card_in():
    from sm.patterns import deluge as dl
    from sm.patterns import search as srch
    from sm.patterns import send
    p = _drum()
    lib = _lib([p])

    card = [_file(send.target_path(p, lib, "MPC"), m.translated_hash(p, "MPC"))]
    got = srch.run(lib, _real_db(), dl.states_by_pattern(card, lib), "in:mpc", None, None,
                   dl.standards_by_pattern(card, lib), ["", "MPC"])
    assert got == [p]
    # a retired standard's name still PARSES as a search term - the names stay recognised - and finds
    # nothing, rather than being read as a word to match against a pattern's name
    none = srch.run(lib, _real_db(), dl.states_by_pattern(card, lib), "in:drums-1", None, None,
                    dl.standards_by_pattern(card, lib), ["", "MPC"])
    assert none == []


def test_a_melodic_pattern_is_never_missing_a_standard():
    from sm.patterns import search as srch
    d = _pat(["kick"])
    d.update(kind="melodic", part="bass", id="PCBS001", notes=[[0, 6, 60, 100, 100, None, None]])
    d.pop("layout")
    p = m.pattern_from_dict(d)
    assert srch.wanted_standards(p, ["", "MPC", "DRUMS-1"]) == [p.kit_layout], "a standard maps drums, not notes"


def test_which_standards_a_pattern_suits_is_worked_out_from_the_registry():
    plain = _drum(voices=("kick", "snare", "chat"))
    good, lost = m.fits(plain)
    # 1.64, 1.74: the Syntakt and the Tonverk place every DRUMS-3 voice, so they are on the Plays on line too
    assert good == ["MPC", "Syntakt", "Tonverk"] and lost == {}, "its own standard, DRUMS-3, is not listed among the others"
    # the MPC places the rumble on note 35; DRUMS-3 plays it on the second kick, pad B01 (1.57.1, Nigel:
    # *rumble on second kick*), so a rumble costs neither anything
    rumble = _drum(voices=("kick", "kick2", "chat"))
    good, lost = m.fits(rumble)
    assert good == ["MPC", "Syntakt", "Tonverk"] and lost == {}, "its own standard, DRUMS-3, is not listed among the others"
    # a second Perc / FX is what the MPC standard cannot place: the normalizer wrote one perc note
    perc = _drum(voices=("kick", "perc2", "chat"))
    good, lost = m.fits(perc)
    assert lost.get("MPC") == ["perc2"] and "DRUMS-3" not in lost and "MPC" not in good
    assert "DRUMS-3" not in good, "its own standard is not listed among the others"


def test_what_a_pattern_suits_follows_an_edited_standard():
    """The stored `standards` field is Claude's claim, checked when the pattern was saved. This is derived, so
    correcting a standard on the card changes the answer at once rather than at the next save."""
    p = _drum(voices=("kick", "chat"))
    assert "MPC" in m.fits(p)[0]
    gm = m.STANDARDS["MPC"]
    keep = dict(gm["places"])
    try:
        gm["places"] = {k: v for k, v in keep.items() if k != "chat"}
        gm.setdefault("cant", {})["chat"] = "taken out by this test"
        assert "MPC" not in m.fits(p)[0]
        assert m.fits(p)[1]["MPC"] == ["chat"]
    finally:
        gm["places"] = keep
        gm.get("cant", {}).pop("chat", None)


def test_the_card_says_what_it_can_do_with_each_standard():
    from sm.patterns.ui import mapping
    assert mapping.reach(m.STANDARDS["DRUMS-3"]) == "deluge"
    assert mapping.reach(m.STANDARDS["MPC"]) == "deluge", "notes with a base note are a Deluge kit in GM order"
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
    assert mpcnorm.OLD_STANDARD == "MPC", "the note-map normalizer of 1.33-1.56 and the registry name one standard"
    assert mpc["places"] == mpcnorm.mpc_notes(), \
        "the registry's notes ARE what mpcnorm writes into a kit - one of them being wrong is silent"
    assert "MPC Factory" not in m.STANDARDS, "the guess went when every kit answered the full map"


def test_a_name_a_standard_used_to_go_by_still_reads():
    """1.33.2. The name is written into a .pmpat's `standards` claim, into a saved tick, and into the file
    name a send gives a translation on the card. So an old name has to keep resolving, the way `marker.OLD`
    and `trash.OLD` do - and a send must write the CURRENT name, or a stale tick leaves a stale file."""
    from sm.patterns import send
    assert S.resolve("MPC DRUMS-2") == "MPC" and S.resolve("MPC Factory") == "MPC"
    assert S.resolve("DRUMS-3") == "DRUMS-3", "a name still in use is untouched"
    assert S.resolve("Nonsense") == "Nonsense", "an unknown name comes back unchanged, so a typo reads as one"
    p = _drum(voices=("kick", "snare", "chat"))
    rows_old, _ = m.translated_rows(p, "MPC DRUMS-2")
    rows_new, _ = m.translated_rows(p, "MPC")
    assert rows_old == rows_new and rows_old, "the old name translates as the new one"
    plan = send.make_plan([p], [], _lib([p]), ["DRUMS-3", "MPC Factory"])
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
    than landing on whatever pad happened to hold that note. Of DRUMS-3's rows, Perc/FX 2-4 are what the MPC
    standard leaves out - the normalizer wrote one perc note, so promising more would be a promise about a pad
    nothing was put on."""
    from sm.patterns import send
    p = _drum(voices=("kick", "snare", "perc3"))
    lost = m.fits(p)[1]["MPC"]
    assert set(lost) == {"perc3"}
    line = send.make_plan([p], [], _lib([p]), ["MPC"]).lines[0]
    assert line.kind == "new"
    assert "perc / fx 3" in line.note.lower(), line.note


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


# ---------------------------------------------------------------- 1.57: the send moves to DRUMS-3 once
def test_a_saved_mpc_send_moves_to_drums3_once_and_a_hand_choice_is_left_alone(monkeypatch, tmp_path):
    """A saved tick wins over DEFAULT_SENDS, and every PC that ever opened the card saved ["MPC"]. Without the
    migration his sends would go on writing MPC rows at kits whose pads had moved - every drum but the kick
    on the wrong pad. Once only, so ticking MPC again later is his and stays."""
    from sm import migrations
    from sm.ui import style
    store: dict = {"send_standards": ["MPC"]}
    monkeypatch.setattr(style, "ui_get", lambda k, d=None: store.get(k, d))
    monkeypatch.setattr(style, "ui_set", lambda k, v: store.__setitem__(k, v))
    assert migrations._drums3_send(str(tmp_path)) and store["send_standards"] == ["DRUMS-3"]
    store["send_standards"] = ["MPC"]                          # he picks MPC again on purpose
    assert migrations._drums3_send(str(tmp_path)) == [] and store["send_standards"] == ["MPC"]

    for mine in (["DRUMS-3"], ["", "MPC"]):                   # anything but the old default is his
        store.clear()
        store["send_standards"] = list(mine)
        migrations._drums3_send(str(tmp_path))
        assert store["send_standards"] == mine
    store.clear()
    store["send_standard"] = "MPC DRUMS-2"                     # a 1.20 setting under a pre-1.33.2 name
    migrations._drums3_send(str(tmp_path))
    assert store["send_standards"] == ["DRUMS-3"]
    assert migrations._drums3_send in [fn for _w, fn in migrations.STEPS]
    assert migrations.LEVEL == len(migrations.STEPS)


# ---------------------------------------------------------------- 1.58: a DRUMS-2 tick moves to DRUMS-3
def test_a_saved_drums2_tick_moves_to_drums3_and_the_rest_is_kept(monkeypatch, tmp_path):
    """DRUMS-2 is retired, so it cannot be sent. A tick on it meant "the library's own standard", which is
    DRUMS-3 now; his other ticks are his and stay, in their order."""
    from sm import migrations
    from sm.ui import style
    store: dict = {"send_standards": ["DRUMS-2", "MPC"]}
    monkeypatch.setattr(style, "ui_get", lambda k, d=None: store.get(k, d))
    monkeypatch.setattr(style, "ui_set", lambda k, v: store.__setitem__(k, v))
    assert migrations._drums2_send(str(tmp_path))
    assert store["send_standards"] == ["DRUMS-3", "MPC"]
    assert migrations._drums2_send(str(tmp_path)) == [], "nothing left to move"
    store["send_standards"] = ["DRUMS-3", "DRUMS-2"]
    migrations._drums2_send(str(tmp_path))
    assert store["send_standards"] == ["DRUMS-3"], "the two ticks are one standard now"
