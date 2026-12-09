"""Normalizing the MPC's drum programs (1.33).

The programs here are built in the test rather than shipped. Akai's own files are 200 KB to 1.4 MB of their
content, and what these tests need is the structure, which is small: a header, 128 instruments with sample
names, and a 128-entry pad-to-note map. Both containers are built from the same little description so a
difference in the results is a difference in the code and not in the fixtures.

The shapes were read off Nigel's own content on 8 December 2026 and are written up in sm/kits/library/mpcnorm.py.
"""
from __future__ import annotations

import gzip
import json
import os

import pytest

from sm.kits.library import mpcnorm as N, mpcrecord as R
from sm.samples.library import typereg

HEAD = "ACVS\n0.1.0.992\nSerialisableTrackData\njson\nWindows\n"


@pytest.fixture(autouse=True)
def _builtin_types():
    """The built-in sample types, so a test does not depend on Nigel's own edited list."""
    typereg.apply(None)


def _pads_to_notes(pads: dict) -> list[int]:
    """Akai's own default: chromatic from 36, wrapping past 127. What an un-normalized kit arrives with."""
    return [(36 + i) % 128 for i in range(128)]


def write_xtd(path: str, pads: dict) -> str:
    """A gzipped JSON program. Floats are written as text Akai's way, to prove nothing re-serialises them."""
    instruments = []
    for i in range(128):
        name = pads.get(i + 1, "")
        instruments.append({"layersv": [{"sampleName": name}] if name else [{"sampleName": ""}]})
    notes = _pads_to_notes(pads)
    body = {
        "data": {
            "program": {
                "drum": {"instruments": instruments},
                "padNoteMap": {"noteForPad": {f"value{i}": notes[i] for i in range(128)}},
                # the float Akai writes and Python would rewrite; carried through untouched
                "level": 0.49900054931640625,
            }
        }
    }
    text = HEAD + json.dumps(body)
    with gzip.GzipFile(path, "wb", mtime=0) as fh:
        fh.write(text.encode("utf-8"))
    return path


def write_xpm(path: str, pads: dict) -> str:
    """A plain-XML program, as the older expansions ship. <PadNote number> is one-based."""
    notes = _pads_to_notes(pads)
    instr = "".join(
        f'      <Instrument number="{i + 1}">\n'
        f'        <SampleName>{pads.get(i + 1, "")}</SampleName>\n'
        f'        <SampleName></SampleName>\n'
        f'      </Instrument>\n' for i in range(128))
    pn = "".join(
        f'      <PadNote number="{i + 1}">\n        <Note>{notes[i]}</Note>\n      </PadNote>\n'
        for i in range(128))
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write('<?xml version="1.0" encoding="UTF-8"?>\n<MPCVObject>\n'
                 '  <Program type="Drum">\n    <ProgramName>Test</ProgramName>\n'
                 f'    <Instruments>\n{instr}    </Instruments>\n'
                 f'    <PadNoteMap>\n{pn}    </PadNoteMap>\n'
                 '  </Program>\n</MPCVObject>\n')
    return path


# A kit named the way Akai names them: <Genre>-<Type>-<name>.
FULL = {
    1: "Techno-Kick-Test Kick1",
    2: "Techno-Snare-Test Snare",
    3: "Techno-Hat-Test Hat1",
    4: "Techno-Hat-Test Hat2",
    5: "Techno-Clap-Test Clap",
    6: "Techno-Perc-Test Perc1",
    7: "Techno-Ride-Test Ride",
}

BOTH = pytest.mark.parametrize("writer, ext", [(write_xtd, ".xtd"), (write_xpm, ".xpm")])


# ---------------------------------------------------------------- reading
@BOTH
def test_both_containers_read_their_pads_and_notes(tmp_path, writer, ext):
    p = writer(str(tmp_path / ("Kit" + ext)), FULL)
    pads = N.pads_of(p)
    assert pads == FULL, "every named pad is read, and the empty ones are left out"
    notes = N.current_notes(p)
    assert len(notes) == 128 and notes[0] == 36, "pad 1 is the first note, so value0 is pad 1"


@BOTH
def test_a_pad_with_no_sample_is_not_a_pad(tmp_path, writer, ext):
    p = writer(str(tmp_path / ("Kit" + ext)), {1: "Techno-Kick-K", 9: ""})
    assert set(N.pads_of(p)) == {1}


# ---------------------------------------------------------------- the classifier
def test_voices_come_from_the_sample_type_registry(tmp_path):
    """The word lists are Nigel's, not this module's: a type he edits must reach the classifier."""
    p = write_xtd(str(tmp_path / "Kit.xtd"), FULL)
    by_voice, why = N.classify(N.pads_of(p))
    assert by_voice["kick"] == 1
    assert by_voice["snare"] == 2
    assert by_voice["clap"] == 5
    assert by_voice["perc"] == 6
    assert by_voice["ride"] == 7


def test_unnamed_hats_go_by_pad_order_lower_one_closed(tmp_path):
    p = write_xtd(str(tmp_path / "Kit.xtd"), FULL)
    by_voice, why = N.classify(N.pads_of(p))
    assert by_voice["chat"] == 3 and by_voice["ohat"] == 4
    assert any("pad order" in w for w in why)


def test_named_hats_beat_pad_order(tmp_path):
    """Pad 3 says open and pad 4 says closed, so the rule must not just take the lower pad."""
    pads = {**FULL, 3: "Techno-Hat-Test Open Hat", 4: "Techno-Hat-Test Closed Hat"}
    p = write_xtd(str(tmp_path / "Kit.xtd"), pads)
    by_voice, why = N.classify(N.pads_of(p))
    assert by_voice["ohat"] == 3 and by_voice["chat"] == 4
    assert any("names" in w for w in why)


def test_a_kits_only_kick_is_the_kick_even_when_called_kick2(tmp_path):
    """F9's Townhouse ships one kick named "Kick2". The registry rightly calls that phrase a rumble, so
    without a kit-level rule the kit is refused for having no kick at all."""
    p = write_xtd(str(tmp_path / "Kit.xtd"), {1: "80s-Kick-F9 Townhouse Kick2",
                                              2: "80s-Snare-F9 Townhouse Snare"})
    by_voice, _why = N.classify(N.pads_of(p))
    assert by_voice.get("kick") == 1, "the lowest kick-family pad is the kick"
    assert "kick2" not in by_voice, "and a kit with one kick has no rumble"


def test_two_kicks_are_the_kick_and_the_rumble(tmp_path):
    p = write_xtd(str(tmp_path / "Kit.xtd"), {1: "Techno-Kick-Test Kick1",
                                              5: "Techno-Kick-Test Kick2",
                                              2: "Techno-Snare-Test Snare"})
    by_voice, _why = N.classify(N.pads_of(p))
    assert by_voice["kick"] == 1 and by_voice["kick2"] == 5


def test_an_unnamed_cymbal_becomes_the_ride(tmp_path):
    """Nigel, 8 December 2026: *unlabelled cymbals make ride*. A crash is the louder mistake."""
    p = write_xtd(str(tmp_path / "Kit.xtd"), {1: "Techno-Kick-K", 2: "Techno-Cymbal-Test Cym1"})
    by_voice, why = N.classify(N.pads_of(p))
    assert by_voice.get("ride") == 2
    assert any("cymbal" in w for w in why)


def test_toms_take_their_pitch_from_the_name_then_pad_order(tmp_path):
    pads = {1: "Techno-Kick-K", 2: "Rock-Tom-Test Tom Hi", 3: "Rock-Tom-Test Tom 2",
            4: "Rock-Tom-Test Tom 3"}
    p = write_xtd(str(tmp_path / "Kit.xtd"), pads)
    by_voice, _why = N.classify(N.pads_of(p))
    assert by_voice["tomh"] == 2, "the one that says high takes the high tom"
    assert by_voice["toml"] == 3 and by_voice["tomm"] == 4, "the rest fill low then mid in pad order"


# ---------------------------------------------------------------- planning
def test_a_kit_with_no_kick_is_refused_not_guessed(tmp_path):
    p = write_xtd(str(tmp_path / "Kit.xtd"), {1: "Techno-Snare-Only A Snare"})
    plan = N.Plan(p)
    assert not plan.ok and "kick" in plan.problem


@BOTH
def test_every_voice_lands_on_the_standards_note(tmp_path, writer, ext):
    p = writer(str(tmp_path / ("Kit" + ext)), FULL)
    plan = N.Plan(p)
    assert plan.ok
    plan.write()
    notes, want = N.current_notes(p), N.notes_of_standard()
    for voice, pad in plan.map_of().items():
        assert notes[pad - 1] == want[voice], f"{voice} should answer {want[voice]}"


@BOTH
def test_a_missing_voice_is_parked_on_an_empty_pad(tmp_path, writer, ext):
    p = writer(str(tmp_path / ("Kit" + ext)), FULL)
    pads = dict(N.pads_of(p))
    plan = N.Plan(p)
    plan.write()
    notes, want = N.current_notes(p), N.notes_of_standard()
    assert plan.missing, "this kit has no toms, rim, shaker, crash or rumble"
    for voice in plan.missing:
        pad = notes.index(want[voice]) + 1
        assert pad not in pads, f"{voice}'s note must land on a pad with no sample on it"


@BOTH
def test_the_new_map_is_always_a_bijection(tmp_path, writer, ext):
    p = writer(str(tmp_path / ("Kit" + ext)), FULL)
    N.Plan(p).write()
    assert sorted(N.current_notes(p)) == list(range(128))


# ---------------------------------------------------------------- writing
@BOTH
def test_nothing_outside_the_note_map_changes(tmp_path, writer, ext):
    p = writer(str(tmp_path / ("Kit" + ext)), FULL)
    before = open(p, "rb").read()
    head_a, body_a, xml = N._read_text(p)
    N.Plan(p).write()
    head_b, body_b, _ = N._read_text(p)
    assert head_a == head_b, "the Akai header is carried over byte for byte"
    assert N._blank_map(body_a, xml) == N._blank_map(body_b, xml)
    assert N.pads_of(p) == FULL, "no sample moved"
    assert open(p, "rb").read() != before, "but something did change"


def test_akais_float_spelling_survives(tmp_path):
    """The reason the JSON is patched as text: json.dumps writes 0.49900054931640627 for Akai's
    0.49900054931640625, so a re-serialised program differs in thousands of irrelevant places."""
    p = write_xtd(str(tmp_path / "Kit.xtd"), FULL)
    N.Plan(p).write()
    _head, body, _xml = N._read_text(p)
    assert "0.49900054931640625" in body


@BOTH
def test_writing_elsewhere_leaves_the_original_alone(tmp_path, writer, ext):
    p = writer(str(tmp_path / ("Kit" + ext)), FULL)
    before = open(p, "rb").read()
    out = N.Plan(p).write(str(tmp_path / ("Out" + ext)))
    assert open(p, "rb").read() == before
    assert sorted(N.current_notes(out)) == list(range(128))


def test_a_file_that_is_not_a_program_is_refused_clearly(tmp_path):
    bad = tmp_path / "Kit.xtd"
    bad.write_bytes(b"not gzip, not xml")
    plan = N.Plan(str(bad))
    assert not plan.ok and plan.problem


# ---------------------------------------------------------------- reading a normalization back
@BOTH
def test_the_map_can_be_read_back_out_of_a_normalized_file(tmp_path, writer, ext):
    """What `adopt` relies on: the map as written, not as this version's classifier would plan it."""
    p = writer(str(tmp_path / ("Kit" + ext)), FULL)
    plan = N.Plan(p)
    plan.write()
    by_voice, silent = N.map_from_file(p)
    assert by_voice == plan.map_of()
    assert sorted(silent) == sorted(plan.missing)


# ---------------------------------------------------------------- the record and the check
def _normalized(tmp_path, pack="Techno"):
    root = str(tmp_path / "Kits")
    dev = tmp_path / "dev" / pack
    dev.mkdir(parents=True)
    p = write_xtd(str(dev / "Kit.xtd"), FULL)
    rec = R.Record(root)
    kept = rec.keep_original(p, pack)
    plan = N.Plan(p, pack=pack)
    plan.write()
    rec.put(plan, p, where="card", original=kept)
    rec.save()
    return rec, p, kept, root


def test_a_file_as_the_app_left_it_reads_ok(tmp_path):
    rec, p, _kept, _root = _normalized(tmp_path)
    assert rec.state_of(p)[0] == R.OK


def test_a_rewritten_file_whose_map_still_holds_is_not_reported_as_lost(tmp_path):
    """Bench check 38 is open — the MPC may rewrite a file it loads. Calling that "your normalization is
    gone" would teach Nigel to ignore the warning."""
    rec, p, _kept, _root = _normalized(tmp_path)
    head, body, _xml = N._read_text(p)
    N._write_text(p, head, body.replace("0.49900054931640625", "0.5", 1), False)
    state, why = rec.state_of(p)
    assert state == R.REWRITTEN and "still answers" in why


def test_an_update_that_puts_akais_map_back_reads_lost(tmp_path):
    rec, p, kept, _root = _normalized(tmp_path)
    import shutil
    shutil.copy2(kept, p)
    state, why = rec.state_of(p)
    assert state == R.LOST
    assert "voices moved" in why and "chat" in why, "it says how many moved and names some of them"


def test_a_program_the_app_never_touched_reads_unknown(tmp_path):
    dev = tmp_path / "dev" / "Techno"
    dev.mkdir(parents=True)
    p = write_xtd(str(dev / "Kit.xtd"), FULL)
    assert R.Record(str(tmp_path / "Kits")).state_of(p)[0] == R.UNKNOWN


def test_a_program_that_has_gone_reads_missing(tmp_path):
    rec, p, _kept, _root = _normalized(tmp_path)
    os.remove(p)
    assert rec.state_of(p)[0] == R.MISSING


# ---------------------------------------------------------------- keeping and putting back
def test_the_original_is_kept_in_the_library_not_on_the_device(tmp_path):
    rec, p, kept, root = _normalized(tmp_path)
    assert kept.startswith(root), "a backup on the card dies with the card"
    assert R.ORIGINALS in kept


def test_keeping_an_original_twice_does_not_replace_akais_copy(tmp_path):
    rec, p, kept, pack_root = _normalized(tmp_path)
    first = open(kept, "rb").read()
    rec.keep_original(p, "Techno")          # p is normalized by now
    assert open(kept, "rb").read() == first


def test_revert_puts_the_file_back_and_forgets_the_entry(tmp_path):
    rec, p, kept, _root = _normalized(tmp_path)
    rec.revert(p, "Techno")
    assert open(p, "rb").read() == open(kept, "rb").read()
    assert rec.state_of(p)[0] == R.UNKNOWN


def test_revert_without_a_kept_original_raises_rather_than_half_doing_it(tmp_path):
    rec, p, kept, _root = _normalized(tmp_path)
    os.remove(kept)
    with pytest.raises(FileNotFoundError):
        rec.revert(p, "Techno")


def test_the_record_survives_a_round_trip_and_merges(tmp_path):
    rec, p, _kept, root = _normalized(tmp_path)
    other = R.Record(root)
    other.entries["Other/Thing.xtd"] = {"pack": "Other", "name": "Thing.xtd"}
    other.save()
    again = R.Record(root)
    assert "Other/Thing.xtd" in again.entries
    assert again.get("Techno", "Kit.xtd"), "and the first entry is still there"


def test_adopt_reads_the_map_off_the_file_so_nothing_reads_as_lost(tmp_path):
    """The 441 kits normalized by hand on 8 December 2026 were planned by an earlier classifier that placed
    fewer voices. Re-planning them at adopt time would record voices the files never had on their notes."""
    root = str(tmp_path / "Kits")
    dev = tmp_path / "dev" / "Techno"
    dev.mkdir(parents=True)
    hand = tmp_path / "hand" / "Techno"
    hand.mkdir(parents=True)
    p = write_xtd(str(dev / "Kit.xtd"), FULL)
    write_xtd(str(hand / "Kit.xtd"), FULL)              # the kept original from that run
    N.Plan(p).write()                                   # the file as the by-hand run left it

    taken, skipped = R.adopt(root, str(tmp_path / "hand"), {"Techno/Kit.xtd": p}, where="card")
    assert (taken, skipped) == (1, 0)
    rec = R.Record(root)
    entry = rec.get("Techno", "Kit.xtd")
    assert entry["by"] == "hand"
    assert rec.state_of(p)[0] == R.OK, "adopted, not immediately reported as overwritten"
    assert entry["map"], "and the map it recorded came out of the file"


def test_the_internal_drive_is_not_a_place_and_no_setting_can_make_it_one(tmp_path, monkeypatch):
    """1.33.5, Nigel: *remove the exception for writing to the internal drive. I just moved all the
    expansions from there to the SD Card.*

    1.33 could write to one named folder on the internal drive, pointed at by `mpc_expansions`. The
    exception is withdrawn, so `places()` takes no settings at all - there is nothing to pass it that could
    put the drive back, which is the point. Reading is untouched; this is only about what may be WRITTEN.
    """
    import inspect
    from sm.kits.ui import mpcnorm_ui as U
    assert list(inspect.signature(U.places).parameters) == [], \
        "places() takes no settings: a setting that could re-enable the drive is the thing being removed"
    src = inspect.getsource(U)
    assert "mpc_expansions" not in src, "the setting is gone, not merely unread"
    assert "INTERNAL_OK" not in src and "INTERNAL_NEVER" not in src

    from sm.samples.mpc import card as mpccard
    internal = tmp_path / "internal"                        # what the internal drive looks like
    (internal / "Expansions" / "A Pack").mkdir(parents=True)
    (internal / "MPC Documents").mkdir()
    monkeypatch.setattr(mpccard, "drives", lambda: [str(internal)])
    assert U.places() == [], "it looks like an MPC, but it is not ours and is never written to"


def test_a_claimed_card_is_the_one_place(tmp_path, monkeypatch):
    """The regression Nigel hit: the card is mounted and claimed, and Kits could not see it."""
    from sm.kits.ui import mpcnorm_ui as U
    from sm.samples.mpc import card as mpccard
    card = tmp_path / "card"
    (card / "Samples").mkdir(parents=True)                  # no KITS folder: an MPC card never has one
    (card / "Expansions").mkdir()
    mpccard.claim(str(card))
    monkeypatch.setattr(mpccard, "drives", lambda: [str(card)])
    assert U.places() == [("MPC card", str(card))]


def test_the_originals_backup_is_never_offered_as_a_kit(tmp_path):
    """1.33.5. `MPC originals` holds the un-normalized copy of every program the app rewrote, and on Nigel's
    card it sits under `Samples/_Studio Manager/`. Before this, walking the card listed each BACKUP as a kit
    to normalize - and normalizing a backup overwrites the one thing Revert depends on."""
    from sm import marker
    root = tmp_path / "card"
    (root / "Expansions" / "A Pack").mkdir(parents=True)
    backup = root / "Samples" / marker.NAME / R.ORIGINALS / "A Pack"
    backup.mkdir(parents=True)
    stale = root / "Samples" / marker.OLD[0] / R.ORIGINALS       # a PC that never updated
    stale.mkdir(parents=True)
    for d in (root / "Expansions" / "A Pack", backup, stale):
        write_xpm(d / "Kit.xpm", {i + 1: 36 + i for i in range(128)})
    found = [p.path for p in N.plan_folder(str(root))]
    assert len(found) == 1 and "Expansions" in found[0], found
    assert not any(R.ORIGINALS in f for f in found), "a backup is not a kit"
