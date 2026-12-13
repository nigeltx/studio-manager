"""1.48.1: matching a Deluge clip back to the library pattern it came from.

1.47 matched on the content hash and reported Nigel's whole drum library as "not in the library" (12 Dec
2026: *the pattern matching for drum patterns is poor*). Two separate reasons, both measured on his own
files rather than guessed, and both captured here:

    tests/data/real_pt01.XML     his PT01 song, as the Deluge saved it on 28 Nov 2026
    tests/data/real_pt01.pmset   the set that song was built from

**DRUMS-2 (1.58).** The set and the clips are DRUMS-2, the library's layout until 1.58; the library is
DRUMS-3 now and his songs on the card are not, so a clip is matched in DRUMS-2's rows too
(`model.song_hashes`, `standards.FROZEN`). The fixture reads the set the way the app does - brought across
to DRUMS-3 on the way in - so this is the real situation on his card, not a staged one.

**TRIG.** Every drum pattern in the set carries 16 notes on the `trig` row - DRUMS-2's row 15, which
triggered the Syntakt. The Syntakt went in 1.26 and 1.46, so his Deluge clips no longer carry that row at
all. 16 notes of difference, in a row that plays nothing, was enough to miss every pattern.

With TRIG set aside both clips match a set pattern **exactly, in every field** - zero differing tuples. So
TRIG is the whole of the bug on his files, and `without_triggers` is the whole of the fix.

**A correction worth keeping.** The first diagnosis also claimed the Deluge gave back different velocities
and probabilities. It does not: that measurement compared a clip against the wrong pattern (the third DRUM
pattern rather than the set's third pattern) and the differences were between two unrelated grooves. The
matcher still has a step for the same-hits-different-performance case, because editing velocity on the
instrument is a real thing to do - but it is a safety net, not something his files have ever needed, and it
is tried only after the exact hash.

`content_hash` is deliberately NOT changed: it answers a different question (*is this card file the one we
wrote?*), the send history is full of its values, and a standard changing shape under it has already cost a
release (1.33.4).

**The fixture goes through the app's own `model.to_tuple`.** Built by hand it kept the set's iteration code
as the string `'2,4/4'` where the Deluge stores `1034`, which read as a mismatch that was not there - the
same shape as 1.42's fake program files. A fixture that does not use the real converter is testing the
converter it replaced.
"""
import json
import os

import pytest

from sm import deluge as D
from sm.patterns import model as PM
from sm.patterns import standards as S

HERE = os.path.dirname(__file__)
SONG = os.path.join(HERE, "data", "real_pt01.XML")
SET = os.path.join(HERE, "data", "real_pt01.pmset")


def his_clips():
    return [c.pattern for c in PM.clips_in_song(open(SONG, "rb").read())]


def raw_drum_notes(pid):
    """The notes as the FILE holds them, TRIG included - a pre-1.50 reading.

    1.50 took TRIG off DRUMS-2, and `his_drum_patterns` below drops those notes the way the app does. This
    keeps them, so the measurement the 1.48.1 fix rests on is still made against the file rather than
    against a filtered copy of it."""
    s = json.load(open(SET, encoding="utf-8"))
    n = 0
    for d in s["patterns"]:
        if d.get("part") != "drums":
            continue
        if f"PTDR{n:03d}" == pid:
            return list(d["notes"])
        n += 1
    raise AssertionError(pid)


def his_drum_patterns():
    """The set's drum patterns as Patterns, read by `model.set_from_dict` - the app's own reader, which
    brings a DRUMS-2 set across to DRUMS-3 (1.58) and drops its TRIG notes (1.50) on the way in."""
    s = PM.set_from_dict(json.load(open(SET, encoding="utf-8")), SET)
    out = []
    for i, p in enumerate(s.patterns):
        if p.part != "drums":
            continue
        out.append(PM.Pattern(pid=f"PTDR{i:03d}", name=p.name, kind="kit", bars=p.bars, notes=list(p.notes),
                              layout=p.kit_layout))
    return out


def index(patterns):
    want, notes = {}, {}
    for p in patterns:
        for h in PM.song_hashes(p):
            want.setdefault(h, p.pid)
        notes[p.pid] = PM.note_positions(p)
    return want, notes


# ------------------------------------------------------------------ the two findings, on his own files
def test_his_real_drum_clips_match_his_real_patterns():
    """The whole bug, end to end. Before 1.48.1 both of these read "not in the library".

    They match on the HASH, not merely on the hits: once the trigger row is set aside they are the patterns
    exactly."""
    want, notes = index(his_drum_patterns())
    got = [D.match_clip(c, want, notes) for c in his_clips()]
    assert got == [("PTDR002", "hash", 1.0), ("PTDR000", "hash", 1.0)]


def test_trig_was_the_only_difference_and_1_50_removed_it():
    """The measurement the 1.48.1 fix rested on, kept as a test so it cannot quietly stop being true - and
    now also the measurement that 1.50 settled it at the source.

    His set file carries sixteen notes on the trigger row; the clip his Deluge saved carries none, because
    the Syntakt they triggered went in 1.26. That was the whole of the difference, which is why 1.47 reported
    his entire drum library as "not in the library". Since 1.50 TRIG has no row in DRUMS-2 at all, so the
    notes are dropped on the way in and the pattern matches the clip EXACTLY, with nothing set aside."""
    clip = his_clips()[0]
    pat = next(p for p in his_drum_patterns() if p.pid == "PTDR002")

    # 1. the file really does carry them, and all sixteen are on the row TRIG used to occupy
    raw = raw_drum_notes("PTDR002")
    trig = [n for n in raw if str(n[2]).lower() == "trig"]
    assert len(trig) == 16
    assert PM.trigger_rows("DRUMS-2") == {S.WAS_TRIGGER_ROW["DRUMS-2"]} == {15}

    # 2. as the app reads it today, the pattern IS the clip - every field, no allowance made - once it is
    #    put in the DRUMS-2 rows the clip was saved in (1.58: the library itself is DRUMS-3)
    assert pat.kit_layout == "DRUMS-3"
    in_d2, left = PM.translated_notes(pat, "DRUMS-2")
    assert left == {} and sorted(clip.notes) == sorted(in_d2)
    assert clip.hash == PM.translated_hash(pat, "DRUMS-2") and clip.hash in PM.song_hashes(pat)

    # 3. and a pre-1.50 reading - a file on the card, an Archive revision, a PC that has not migrated -
    #    still matches, because `without_triggers` knows where the row was in DRUMS-2
    was = PM.Pattern(pid="X", name="x", kind="kit", bars=clip.bars, layout="DRUMS-2",
                     notes=list(clip.notes) + [(0, 6, 15, 100, 100, 0, 0)])
    assert was.hash != clip.hash, "which is why 1.47 missed it"
    assert PM.without_triggers(was).hash == clip.hash


def test_trig_notes_are_dropped_but_the_row_is_not():
    """DRUMS-1 keeps `trig` at row 8 of 13, so removing the ROW would shift every voice above it and match
    nothing at all. Only the notes go."""
    assert PM.trigger_rows("DRUMS-2") == {15}
    assert PM.trigger_rows("DRUMS-1") == {8}
    notes = [(0, 24, 0, 100, 100, 0, 0), (0, 24, 8, 100, 100, 0, 0), (0, 24, 12, 100, 100, 0, 0)]
    p = PM.Pattern(pid="X", name="x", kind="kit", bars=1, notes=notes, layout="DRUMS-1")
    bare = PM.without_triggers(p)
    assert [n[2] for n in bare.notes] == [0, 12]          # row 12 keeps its index
    assert p.notes == notes                               # and the original is untouched


def test_a_pattern_with_no_triggers_is_returned_as_itself():
    notes = [(0, 24, 0, 100, 100, 0, 0)]
    p = PM.Pattern(pid="X", name="x", kind="kit", bars=1, notes=notes, layout="DRUMS-3")
    assert PM.without_triggers(p) is p
    # its own hashes, plus DRUMS-2's (1.58) - here the same, since a kick is row 0 in both
    assert set(PM.song_hashes(p)) == set(PM.all_translated_hashes(p)) | {PM.translated_hash(p, "DRUMS-2")}


def test_a_melodic_pattern_has_no_trigger_row():
    p = PM.Pattern(pid="X", name="x", kind="melodic", bars=1,
                   notes=[(0, 24, 15, 100, 100, 0, 0)], root=60)
    assert PM.without_triggers(p) is p


# ------------------------------------------------------------------ the three steps
def test_an_identical_pattern_matches_on_the_hash():
    p = his_drum_patterns()[0]
    want, notes = index([p])
    assert D.match_clip(p, want, notes) == (p.pid, "hash", 1.0)


def test_the_same_hits_with_other_velocities_match_on_the_notes():
    p = his_drum_patterns()[0]
    want, notes = index([p])
    played = PM.Pattern(pid="", name="", kind="kit", bars=p.bars, layout="DRUMS-3",
                        notes=[(n[0], n[1], n[2], max(1, n[3] - 4), n[4], n[5], n[6]) for n in p.notes])
    pid, how, score = D.match_clip(played, want, notes)
    assert (pid, how, score) == (p.pid, "notes", 1.0)
    assert played.hash != p.hash                          # which is why the hash step could not do it


def test_a_clip_that_is_close_says_what_it_is_close_to():
    p = his_drum_patterns()[0]
    want, notes = index([p])
    edited = PM.Pattern(pid="", name="", kind="kit", bars=p.bars, layout="DRUMS-3",
                        notes=[n for i, n in enumerate(p.notes) if i % 7])      # drop about a seventh
    pid, how, score = D.match_clip(edited, want, notes)
    assert (pid, how) == (p.pid, "near")
    assert D.NEAR <= score < 1.0


def test_something_written_from_scratch_is_not_guessed_at():
    """Below half the notes in common, the nearest pattern is not evidence of anything."""
    p = his_drum_patterns()[0]
    want, notes = index([p])
    other = PM.Pattern(pid="", name="", kind="kit", bars=4, layout="DRUMS-3",
                       notes=[(t, 24, 2, 100, 100, 0, 0) for t in range(0, 1536, 192)])
    assert D.match_clip(other, want, notes) == ("", "", 0.0)


def test_an_empty_clip_matches_nothing():
    want, notes = index(his_drum_patterns())
    empty = PM.Pattern(pid="", name="", kind="kit", bars=4, notes=[], layout="DRUMS-3")
    assert D.match_clip(empty, want, notes) == ("", "", 0.0)


# ------------------------------------------------------------------ what must not change
def test_the_content_hash_is_untouched():
    """`content_hash` is what the send history records and what `deluge.match()` compares card files on.
    A standard changing shape under it cost a release in 1.33.4; song matching getting looser must not.

    The value below is this function's own output, frozen so a later change to it has to be deliberate.
    That 1.48.1 did not change it is a separate fact and is checked by reading the diff, not by a constant
    invented here - the first draft of this test froze a made-up hash, which would have "proved" nothing
    and failed on correct code."""
    notes = [(0, 24, 0, 127, 100, 0, 0), (96, 24, 15, 120, 100, 0, 0)]
    assert PM.content_hash("kit", 1536, notes) == "3f749610712af73591e9b0854e791cca4129732c"
    # velocity still counts for THAT question
    other = [(0, 24, 0, 126, 100, 0, 0), (96, 24, 15, 120, 100, 0, 0)]
    assert PM.content_hash("kit", 1536, other) != PM.content_hash("kit", 1536, notes)
    # and so does the trigger row
    no_trig = [(0, 24, 0, 127, 100, 0, 0)]
    assert PM.content_hash("kit", 1536, no_trig) != PM.content_hash("kit", 1536, notes)


def test_song_matching_never_crosses_kinds():
    """A melodic clip must not match a kit pattern just because the numbers line up."""
    kit = PM.Pattern(pid="K", name="k", kind="kit", bars=1, layout="DRUMS-3",
                     notes=[(0, 24, 0, 100, 100, 0, 0), (96, 24, 2, 100, 100, 0, 0)])
    want, notes = index([kit])
    mel = PM.Pattern(pid="", name="", kind="melodic", bars=1, root=0,
                     notes=[(0, 24, 0, 100, 100, 0, 0), (96, 24, 2, 100, 100, 0, 0)])
    pid, how, _s = D.match_clip(mel, want, notes)
    assert how != "hash"


# ------------------------------------------------------------------ on the card
def test_the_card_records_how_a_clip_matched(studio, monkeypatch):
    from sm import song as S
    pats = his_drum_patterns()
    want, notes = index(pats)
    monkeypatch.setattr(type(studio), "pattern_hashes", lambda self: want, raising=False)
    monkeypatch.setattr(type(studio), "pattern_notes", lambda self: notes, raising=False)
    card = S.Song({"id": "PT01"})
    ds = D.parse(open(SONG, "rb").read(), "SONGS/PT01.XML")
    D._apply_patterns(card, ds, studio)
    lines = card.patterns()
    assert [x["id"] for x in lines] == ["PTDR002", "PTDR000"]
    assert all("how" not in x["clip"] for x in lines)    # matched exactly, so nothing to qualify
    assert all("near" not in x for x in lines)


def test_a_clip_that_only_comes_close_is_listed_with_what_it_is_close_to(studio, monkeypatch):
    from sm import song as S
    p = his_drum_patterns()[0]
    want, notes = index([p])                              # only ONE pattern, so the other clip cannot match
    monkeypatch.setattr(type(studio), "pattern_hashes", lambda self: want, raising=False)
    monkeypatch.setattr(type(studio), "pattern_notes", lambda self: notes, raising=False)
    card = S.Song({"id": "PT01"})
    ds = D.parse(open(SONG, "rb").read(), "SONGS/PT01.XML")
    D._apply_patterns(card, ds, studio)
    unmatched = [x for x in card.patterns() if not x.get("id")]
    assert unmatched, "the second clip should not have matched"
    for x in unmatched:
        assert "near" not in x or x["near"]["score"] >= D.NEAR


def test_an_edited_old_clip_is_still_measured_in_the_rows_it_was_saved_in():
    """1.58: an old song's clip is in DRUMS-2's rows and the library is DRUMS-3. Edited on the Deluge it
    has no hash to match, so the near step has to measure it in DRUMS-2 as well - the way `Studio` indexes
    a drum pattern's positions - or every tweaked clip in his older songs would read as a stranger."""
    clip = his_clips()[0]
    pat = next(p for p in his_drum_patterns() if p.pid == "PTDR002")
    edited = PM.Pattern(pid="", name="", kind="kit", bars=clip.bars, layout="DRUMS-3",
                        notes=[n for i, n in enumerate(clip.notes) if i % 7])
    own_only = {pat.pid: PM.note_positions(pat)}
    assert D.match_clip(edited, {}, own_only)[1] != "near", "in DRUMS-3's rows alone it is not close"
    both = {pat.pid: (PM.note_positions(pat), PM.translated_positions(pat, "DRUMS-2"))}
    pid, how, score = D.match_clip(edited, {}, both)
    assert (pid, how) == ("PTDR002", "near") and score >= D.NEAR
