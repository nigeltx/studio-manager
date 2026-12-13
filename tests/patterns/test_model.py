import copy
import glob
import re
import json
import os

import pytest

from sm.patterns import model as m
from sm.patterns import standards as S
from tests.patterns.conftest import DATA


def test_iterance_codes():
    assert m.iter_code("1/4") == 0x0401
    assert m.iter_code("2,4/4") == 0x040A
    assert m.iter_code("first") == 1 and m.iter_code(None) == 0
    assert m.iter_text(0x040A) == "2,4/4" and m.iter_text(0x0401) == "1/4"
    assert [m.plays(0x0401, r) for r in range(1, 9)] == [True, False, False, False, True, False, False, False]
    assert [m.plays(0x040A, r) for r in range(1, 5)] == [False, True, False, True]


def test_note_names_follow_the_deluge():
    assert m.note_name(60) == "C3" and m.note_name(38) == "D1"
    assert m.parse_note_name("D1") == 38 and m.parse_note_name("A#1") == 46


def test_pc01_loads_with_ids(pc01):
    assert pc01.label == "PC01 Velvet Dusk" and len(pc01.patterns) == 23
    ids = {p.pid for p in pc01.patterns}
    assert {"PC01 DR2", "PC01 BA2", "PC01 CH3", "PC01 LD6"} <= ids
    assert pc01.pattern("drums", "grvA").label == "PC01 DR2 Groove A"
    assert pc01.pattern("bass", "intro") is None


def test_writer_reader_round_trip(pc01):
    for p in pc01.patterns:
        q = m.read_deluge(m.deluge_xml(p).encode(), p.name, "")
        assert q.hash == p.hash, p.label
        assert q.width == p.bars * m.BAR


def test_the_bench_files_read():
    """The four files Nigel's Deluge saved on 23 Nov 2026 (Appendix A test 1)."""
    kit = m.read_deluge(open(os.path.join(DATA, "bench", "Test Kit.XML"), "rb").read(), "Test Kit")
    assert kit.kind == "kit" and len(kit.notes) == 17
    assert any(n[5] == 0x0401 for n in kit.notes)           # iterance 1 of 4
    assert any(n[6] == 2 for n in kit.notes)                # fill
    assert any(n[0] == 106 for n in kit.notes)              # the nudged hat
    syn = m.read_deluge(open(os.path.join(DATA, "bench", "Test Synth.XML"), "rb").read(), "Test Synth")
    assert syn.kind == "melodic" and len(syn.notes) == 3


def test_checker_refuses_bad_sets(pc01):
    d = copy.deepcopy(pc01.data)
    d["patterns"][0]["notes"].append([9999, 24, "kick", 100, 100, None, None])
    with pytest.raises(m.SetError):
        m.set_from_dict(d)
    d = copy.deepcopy(pc01.data)
    bass = next(p for p in d["patterns"] if p["part"] == "bass")
    bass["notes"].append([bass["notes"][0][0], 24, 40, 100, 100, None, None])     # E: out of key, and a 2nd voice
    with pytest.raises(m.SetError) as e:
        m.set_from_dict(d)
    assert "out of key" in str(e.value) or "voice" in str(e.value)
    d = copy.deepcopy(pc01.data)
    for p in d["patterns"]:
        for n in p["notes"]:
            n[6] = None
    with pytest.raises(m.SetError) as e:
        m.set_from_dict(d)
    assert "no fill" in str(e.value)


def test_alternating_endings_are_not_two_voices(pc01):
    """Bar 4 of the bass plays a different ending on repeats 1,3 and 2,4: never two notes at once."""
    errs, _ = m.check(pc01.data)
    assert errs == []


def test_writer_matches_m0_files(pc01):
    """M0 wrote PC01 onto the card with the same writer; the app's writer must produce the same bytes.

    1.50: PC01 is a DRUMS-1 set and DRUMS-1 was retired, so `set_from_dict` brings it across (to DRUMS-3 since
    1.58) on
    the way in. The sixteen MELODIC files are untouched by that and must still match byte for byte — that is
    what proves the writer itself has not changed. The seven DRUM files were written in DRUMS-1 row
    positions, so they cannot match any more, and the next test says exactly how they moved."""
    m0 = glob.glob(os.path.join(DATA, "m0", "**", "*.XML"), recursive=True)
    if not m0:
        pytest.skip("no M0 copies in tests/data/m0")
    melodic = {open(f, encoding="utf-8").read() for f in m0 if not os.path.basename(f)[0].isdigit()}
    # sixteen melodic files, fifteen distinct texts: PC01's Groove B and Drop bass patterns are the same
    # notes, so M0 wrote the same bytes twice and the set of texts dedupes them.
    assert len(melodic) == 15
    made = {m.deluge_xml(p) for p in pc01.patterns if p.kind == "melodic"}
    assert melodic <= made


def test_the_m0_drum_files_moved_to_drums_3_rows_and_lost_their_trig(pc01):
    """The conversion, measured against the files his Deluge actually received in November 2026.

    Every voice survives on its DRUMS-3 row — DRUMS-1's "tom" is the mid tom and its three Perc / FX rows
    land on DRUMS-3's first three — and TRIG is DROPPED, on all seven. PC01 carried 65 TRIG notes; none of
    them becomes a kick, which is what the "" in `OLD_TO_NOW` is for."""
    m0 = [f for f in glob.glob(os.path.join(DATA, "m0", "**", "*.XML"), recursive=True)
          if os.path.basename(f)[0].isdigit()]
    if not m0:
        pytest.skip("no M0 copies in tests/data/m0")
    assert len(m0) == 7
    kits = {p.section_no: p for p in pc01.patterns if p.kind == "kit"}
    d3 = m.rows("DRUMS-3")
    table = m.OLD_TO_NOW["DRUMS-1"]
    seen_trig = False
    for f in sorted(m0):
        no = int(os.path.basename(f)[0])
        old = open(f, encoding="utf-8").read()
        was = [S.D1_ROWS[i] for i in sorted({int(x) for x in re.findall(r'yDisplay="(\d+)"', old)})]
        now = [d3[i] for i in sorted({int(x) for x in re.findall(r'yDisplay="(\d+)"', m.deluge_xml(kits[no]))})]
        seen_trig |= "trig" in was
        want = sorted({table[v] for v in was if table[v]}, key=d3.index)
        assert now == want, f"{os.path.basename(f)}: {was} should become {want}, got {now}"
        assert "trig" not in now and m.trigger_rows("DRUMS-2") == {15}, "a pre-1.50 file is still read right"
    assert seen_trig, "the M0 drum files are the record that TRIG was there to begin with"


# ------------------------------------------------------------------ kit layouts (DRUMS-3, 1.58)
def _pc01():
    import json
    return json.load(open(os.path.join(DATA, "PC01.pmset"), encoding="utf-8"))


def test_drums3_rows():
    r = m.rows("DRUMS-3")
    assert m.rows() == r, "the library's own layout is the default"
    assert r[:8] == ["kick", "snare", "chat", "ohat", "rim", "clap", "ride", "crash"]   # the first screen
    # pads A01-A16, then the rumble on B01; no vocal row and no TRIG
    assert r[15] == "perc4" and r[16] == "kick2" and len(r) == 17
    assert "vocal" not in r and "trig" not in r


def test_old_sets_are_brought_across_from_drums1():
    """1.50: DRUMS-1 was retired, so a set that declares it — every set written before 1.1, and any set with
    no `layout` field at all — is CONVERTED on the way in rather than refused. Refusing would have made the
    whole of Claude\\Archive\\Sets unreadable, and the PC01.pmset that ships for the self-test with it."""
    s = m.set_from_dict(_pc01())
    kit = s.pattern("drums", s.sections[1][0])
    assert s.layout == "DRUMS-3" and kit.layout == "DRUMS-3"
    assert not any(n[2] >= len(m.rows("DRUMS-3")) for n in kit.notes), "no note addresses a row that went"
    # PC01 carries 65 TRIG notes. They are DROPPED — not folded onto the kick, which is what the old
    # "anything unplaceable falls back to kick" rule would have done once TRIG had no row of its own.
    # The raw pattern is picked by SECTION, not by being the first drums pattern in the file. Taking the
    # first one compares Groove A against Intro and reports a difference that is not there — the same
    # mistake that produced a false reading of the Deluge's velocities on 12 Dec 2026.
    d = _pc01()
    sect = d["sections"][1]["id"]
    raw = next(x for x in d["patterns"] if x["part"] == "drums" and x["section"] == sect)
    kicks = sum(1 for n in kit.notes if n[2] == 0)
    assert kicks == sum(1 for n in raw["notes"] if n[2] == "kick")
    assert any(n[2] == "trig" for n in raw["notes"]), "the file it came from did have TRIG notes"


def test_convert_and_load_drums3():
    d1 = _pc01()
    d3 = m.convert_old_set(d1)
    assert d1.get("layout") == "DRUMS-1" and d3["layout"] == "DRUMS-3"
    s = m.set_from_dict(d3)
    kit = s.pattern("drums", s.sections[1][0])
    assert kit.layout == "DRUMS-3"
    assert not any(n[2] >= len(m.rows("DRUMS-3")) for n in kit.notes), "no note addresses a row that went"
    assert all(p.layout == "" for p in s.patterns if p.kind == "melodic")
    # 1.50: there is no row 15 for TRIG to be written on, in this pattern or any other
    import re as _re
    xml = m.deluge_xml(kit)
    assert max(int(x) for x in _re.findall(r'yDisplay="(\d+)"', xml)) < len(m.rows("DRUMS-3"))
    # and DRUMS-1's Perc / FX rows land on DRUMS-3's Perc / FX rows, 12 up, in the patterns that have them
    percs = [m.deluge_xml(k) for k in s.patterns if k.kind == "kit"]
    assert any('yDisplay="12"' in x for x in percs)


def test_checker_knows_the_layout():
    d = m.convert_old_set(_pc01())
    kit = next(p for p in d["patterns"] if p["part"] == "drums")
    kit["notes"].append([0, 24, "fx1", 100, 100, None, None])     # a DRUMS-1 row name in a DRUMS-3 set
    errs, _ = m.check(d)
    assert any("no row 'fx1' in DRUMS-3" in e for e in errs)
    d["layout"] = "DRUMS-9"
    assert m.check(d)[0] == ["unknown kit layout 'DRUMS-9'"]


def test_drum_kit_is_carried_but_no_longer_checked():
    """1.26: drum_kit named the Syntakt pattern a set's drums played on. The Syntakt side is gone, so the
    field is read and carried and means nothing — and is not checked against a list of kits that no longer
    exists, which would reject every archived set that still carries one."""
    d = _pc01()
    d["drum_kit"] = "A06"
    assert m.set_from_dict(d).drum_kit == "A06", "carried through"
    # `check` is given the set as `set_from_dict` has brought it across, because PC01 is DRUMS-1 and 1.50
    # retired that — otherwise what this would measure is the retirement, not the drum_kit field.
    assert m.check(m.convert_old_set(d))[0] == [], "and never a reason to refuse the file"
    d["drum_kit"] = "H16"
    assert m.check(m.convert_old_set(d))[0] == [], "any value reads, because nothing validates it now"
    d.pop("drum_kit"); d["genre"] = "techno"
    assert m.set_from_dict(d).drum_kit == "", "and no genre lookup fills it in"


def test_pattern_files_and_ids():
    """1.1 (spec 11.2, 11.3): a .pmpat read and checked; IDs and their genre and part."""
    import os
    here = os.path.join(os.path.dirname(__file__), "..", "..", "sm", "data", "patterns")
    p = m.load_pattern(os.path.join(here, "Bass", "PCBS001 Velvet Roll.pmpat"))
    assert (p.pid, p.part, p.genre, p.code, p.kind) == ("PCBS001", "bass", "psy chill", "BS", "melodic")
    assert m.split_pattern_id("PCBS014") == ("psy chill", "bass", 14) and m.split_pattern_id("PC01") is None
    assert m.pattern_code("Psy Trance", "drums") == "PTDR" and m.pattern_code("polka", "drums") == ""
    d = m.pattern_to_dict(p)
    d["notes"][0][2] = 20                                     # below the bass range
    assert m.check_pattern(d)[0]
    kit = m.load_pattern(os.path.join(here, "Drums", "PCDR001 Velvet Groove.pmpat"))
    back = m.pattern_from_dict(m.pattern_to_dict(kit), "", "claude")
    assert back.hash == kit.hash
    imp = m.read_deluge(m.deluge_xml(kit).encode(), "Imported Kit")
    imp.pid, imp.part, imp.genre = "PCDR009", "drums", "psy chill"
    assert m.pattern_from_dict(m.pattern_to_dict(imp)).hash == imp.hash
    assert m.COPY_ID.match("PG01 DR2") and not m.COPY_ID.match("PGDR001")
