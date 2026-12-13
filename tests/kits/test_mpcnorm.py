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
import shutil
import os
import time

import pytest

from sm.kits.library import mpcnorm as N, mpcrecord as R
from sm.samples.library import typereg
from tests.conftest import pump_until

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
    notes, want = N.current_notes(p), N.mpc_notes()            # 1.57: the note-map Plan writes the old MPC notes
    for voice, pad in plan.map_of().items():
        assert notes[pad - 1] == want[voice], f"{voice} should answer {want[voice]}"


@BOTH
def test_a_missing_voice_is_parked_on_an_empty_pad(tmp_path, writer, ext):
    p = writer(str(tmp_path / ("Kit" + ext)), FULL)
    pads = dict(N.pads_of(p))
    plan = N.Plan(p)
    plan.write()
    notes, want = N.current_notes(p), N.mpc_notes()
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
    # 1.38: keep_original returns the path RELATIVE to the Kits root, so it survives a drive letter. Tests
    # that open the file want it absolute; the one that cares about the stored form asserts it below.
    return rec, p, os.path.join(root, kept), root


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
    assert R.ORIGINALS in kept, "an unplaced pack still goes to the app's own folder, never a guessed kind"


def test_the_stored_original_is_relative_so_revert_survives_a_drive_letter(tmp_path):
    """1.38. Every `original` was absolute (`G:\\My Drive\\...`) and the name fallback has been broken since
    the 1.37 rename, so Revert rested entirely on that one absolute path: open the library where Drive
    mounts as H: and it was dead for all 454 with nothing to fall back on."""
    rec, p, kept, root = _normalized(tmp_path)
    stored = rec.get("folder:Techno", "Kit.xtd")["original"]
    assert not os.path.isabs(stored), stored
    assert os.path.exists(os.path.join(root, stored))

    moved = str(tmp_path / "Moved Kits")
    os.rename(root, moved)
    again = R.Record(moved)
    again.load()
    assert again.original_for("folder:Techno", "Kit.xtd") == os.path.join(
        moved, stored), "the same library read from another path still finds its originals"


def test_keeping_an_original_twice_does_not_replace_akais_copy(tmp_path):
    rec, p, kept, pack_root = _normalized(tmp_path)
    first = open(kept, "rb").read()
    rec.keep_original(p, "Techno")          # p is normalized by now
    assert open(kept, "rb").read() == first


def test_revert_puts_the_file_back_and_forgets_the_entry(tmp_path):
    rec, p, kept, _root = _normalized(tmp_path)
    rec.revert(p, "folder:Techno")           # 1.33.6: the pack identifier, not its title
    assert open(p, "rb").read() == open(kept, "rb").read()
    assert rec.state_of(p)[0] == R.UNKNOWN


def test_revert_without_a_kept_original_raises_rather_than_half_doing_it(tmp_path):
    rec, p, kept, _root = _normalized(tmp_path)
    os.remove(kept)
    with pytest.raises(FileNotFoundError):
        rec.revert(p, "folder:Techno")


def test_the_record_survives_a_round_trip_and_merges(tmp_path):
    rec, p, _kept, root = _normalized(tmp_path)
    other = R.Record(root)
    other.entries["Other/Thing.xtd"] = {"pack": "Other", "name": "Thing.xtd"}
    other.save()
    again = R.Record(root)
    assert "Other/Thing.xtd" in again.entries
    assert again.get("folder:Techno", "Kit.xtd"), "and the first entry is still there"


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
    # originals are FILED by title ("Techno/Kit.xtd"); the KEY is the identifier worked out
    # from the live program's path - a loose folder here, so "folder:Techno"
    entry = rec.get("folder:Techno", "Kit.xtd")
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


# ----------------------------------------------------------------- 1.33.6, the re-key
def _entry(pack, name, sha, when, original="", by="app"):
    return {"pack": pack, "name": name, "written_sha1": sha, "normalized": when, "by": by,
            "original": original, "map": {"kick": 1}, "silent": [], "standard": "MPC", "where": "MPC card"}


def test_a_pack_is_read_from_its_manifest_not_its_parent_folder(tmp_path):
    """1.33.6, from Nigel's card. `Infinite Escape - MPC Expansion/Drums/X.xtd` called its pack "Drums", and
    so did Lone Forest's, so two packs collided on one record key. 74 of his records were filed under
    "Drums"."""
    root = tmp_path / "card"
    for pack, pid in (("Infinite Escape - MPC Expansion", "com.akaipro.mpc.expansion.infinite"),
                      ("Lone Forest - MPC Expansion", "com.akaipro.mpc.expansion.loneforest")):
        d = root / "Expansions" / pack
        (d / "Drums").mkdir(parents=True)
        (d / "Expansion.xml").write_text(
            '<?xml version="1.0"?><expansion version="1.0"><identifier>%s</identifier>'
            '<title>%s</title><manufacturer>Native Instruments</manufacturer>'
            '<separator>-</separator></expansion>' % (pid, pack), encoding="utf-8")
        write_xpm(d / "Drums" / "Techno-Kit-Same Name.xpm", {i + 1: 36 + i for i in range(128)})
    plans = N.plan_folder(str(root))
    assert len(plans) == 2
    assert sorted(p.pack for p in plans) == ["Infinite Escape - MPC Expansion", "Lone Forest - MPC Expansion"]
    assert len({p.pack_id for p in plans}) == 2, "two packs, two keys - they must not collide"
    assert all(p.genre == "Techno" for p in plans), "the genre comes off Akai's own name convention"


def test_the_title_is_never_the_key_because_two_packs_can_share_one(tmp_path):
    """Nigel has `MPC Demos and Templates` and `MPC Demos and Templates 2026`, in different folders,
    declaring the SAME title and different identifiers."""
    root = tmp_path / "card"
    for folder, pid in (("MPC Demos and Templates", "com.akaipro.mpc.expansion.demos"),
                        ("MPC Demos and Templates 2026", "com.akaipro.mpc.expansion.demos-2026")):
        d = root / "Expansions" / folder
        d.mkdir(parents=True)
        (d / "Expansion.xml").write_text(
            '<expansion><identifier>%s</identifier><title>MPC Demos and Templates</title>'
            '<separator>-</separator></expansion>' % pid, encoding="utf-8")
        write_xpm(d / "Kit-One.xpm", {i + 1: 36 + i for i in range(128)})
    plans = N.plan_folder(str(root))
    assert len({p.pack for p in plans}) == 1, "the titles really are identical"
    assert len({p.pack_id for p in plans}) == 2, "but the keys are not"
    assert all(p.genre == "" for p in plans), "a name that starts with the type word has no genre"


def test_project_data_is_not_the_kit_library(tmp_path):
    """A program inside `_[ProjectData]` belongs to a project, so rewriting it changes a song."""
    root = tmp_path / "card"
    (root / "Expansions" / "Techno Demo Project_[ProjectData]").mkdir(parents=True)
    (root / "Expansions" / "Techno").mkdir(parents=True)
    write_xpm(root / "Expansions" / "Techno Demo Project_[ProjectData]" / "Techno-Kit-Demo.xpm",
              {i + 1: 36 + i for i in range(128)})
    write_xpm(root / "Expansions" / "Techno" / "Techno-Kit-Real.xpm", {i + 1: 36 + i for i in range(128)})
    found = [os.path.basename(p.path) for p in N.plan_folder(str(root))]
    assert found == ["Techno-Kit-Real.xpm"]


def test_rekey_matches_by_content_and_recovers_the_untouched_original(tmp_path):
    """The whole point, reproduced from Nigel's record: a kit normalized by hand under one pack key, then
    re-normalized by the app under another after the files moved. The second run's "original" is the
    already-normalized file; the first run's is Akai's. rekey must keep the first."""
    rec = R.Record(str(tmp_path))
    akai = tmp_path / "akai.xtd"
    akai.write_bytes(b"what akai shipped")
    rec.entries = {
        "MPC Factory Kits (internal)/X.xtd": _entry("MPC Factory Kits (internal)", "X.xtd", "sha-OLD",
                                                    "2026-12-08 21:00", str(akai), by="hand"),
        "MPC Factory Kits/X.xtd": _entry("MPC Factory Kits", "X.xtd", "sha-NEW", "2026-12-09 08:29",
                                         str(tmp_path / "already-normalized.xtd")),
    }
    plan = R.rekey(rec, [("com.akaipro.mpc.expansion.factorykits", "MPC Factory Kits", "X.xtd", "sha-NEW")])
    assert len(plan["moves"]) == 1 and not plan["vague"] and not plan["fresh"]
    old, new, entry = plan["moves"][0]
    assert old == "MPC Factory Kits/X.xtd", "matched by content, not by name"
    assert new == "com.akaipro.mpc.expansion.factorykits/X.xtd"
    assert entry["original"] == str(akai), "the EARLIEST entry's original is the one Akai shipped"
    assert plan["orphans"] == ["MPC Factory Kits (internal)/X.xtd"]

    out = R.apply_rekey(rec, plan)
    assert out["kept"] == 1 and out["dropped"] == 1
    assert list(rec.entries) == [new]
    kept = rec.entries[new]["original"]
    assert os.path.exists(kept) and open(kept, "rb").read() == b"what akai shipped"
    assert akai.exists(), "copied, never moved - the original stays findable if the copy is interrupted"


def test_rekey_refuses_to_guess_when_two_old_entries_could_be_the_same_file(tmp_path):
    """Two packs that collided on one key leave two candidates for one name. Reported, never guessed."""
    rec = R.Record(str(tmp_path))
    rec.entries = {
        "Drums/X.xtd": _entry("Drums", "X.xtd", "sha-a", "2026-12-08 10:00"),
        "Infinite Escape/X.xtd": _entry("Infinite Escape", "X.xtd", "sha-b", "2026-12-08 11:00"),
    }
    plan = R.rekey(rec, [("com.akaipro.mpc.expansion.infinite", "Infinite Escape", "X.xtd", "sha-unknown")])
    assert not plan["moves"]
    assert len(plan["vague"]) == 1 and plan["vague"][0][1] == "X.xtd"
    R.apply_rekey(rec, plan)
    assert sorted(rec.entries) == ["Drums/X.xtd", "Infinite Escape/X.xtd"], "nothing thrown away in silence"


def test_a_retired_entry_does_not_come_back_off_the_disk(tmp_path):
    """1.33.7, from Nigel's record at 10:15 on 9 December. The rebuild dropped 655 superseded entries and
    `save()` merged every one of them straight back, because the merge reads the file and re-adds whatever
    is in it. The record stayed double and the rebuild offered itself again on every open.

    The merge still has to protect a second PC's work, so forgetting is explicit rather than a change of
    mind about merging."""
    rec = R.Record(str(tmp_path))
    rec.entries = {"old/K.xtd": _entry("old", "K.xtd", "sha", "2026-12-08 10:00")}
    rec.save()

    other = R.Record(str(tmp_path))                     # a second PC normalizes something of its own
    other.entries = {"com.pack/Other.xtd": _entry("Pack", "Other.xtd", "sha2", "2026-12-09 09:00")}
    other.save()

    rec = R.Record(str(tmp_path))
    plan = R.rekey(rec, [("com.pack", "Pack", "K.xtd", "sha")])
    out = R.apply_rekey(rec, plan)
    rec.save(drop=out["retire"])

    assert plan["absent"] == ["com.pack/Other.xtd"], "not on this card, so not this run's to retire"
    back = R.Record(str(tmp_path)).entries
    assert "old/K.xtd" not in back, "retired, and it must not merge back in"
    assert "com.pack/K.xtd" in back, "re-keyed"
    assert "com.pack/Other.xtd" in back, "the other PC's work is untouched - the merge still does its job"


def _pack_xml(folder, pid, title, sep="-"):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "Expansion.xml").write_text(
        '<?xml version="1.0"?><expansion version="1.0">'
        f"<identifier>{pid}</identifier><title>{title}</title>"
        f"<manufacturer>Akai</manufacturer><separator>{sep}</separator></expansion>", encoding="utf-8")


def _run_mpc_kits(tmp_path, monkeypatch, entries=None, legacy=True):
    """Drive the real MPC kits… action against a real card, and report what happened.

    Only *which card* is stubbed, plus the two prompts and the final dialog — everything else is the app:
    the look walks the card, the gates run, the survey opens each program.
    """
    from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
    from sm.kits.ui import mpcnorm_ui as U
    from sm.kits.ui.main_window import MainWindow as KitsWindow
    app = QApplication.instance() or QApplication([])

    card = tmp_path / "card"
    pack = card / "Expansions" / "Techno"
    _pack_xml(pack, "com.akaipro.mpc.expansion.techno", "Techno")
    write_xtd(str(pack / "Techno-Kit-One.xtd"), FULL)
    write_xtd(str(pack / "Techno-Kit-Two.xtd"), FULL)
    if legacy:                       # the 8 Dec by-hand originals, still on Nigel's card
        old = card / "Samples" / "_Studio Manager" / R.ORIGINALS / "Techno"
        old.mkdir(parents=True)
        write_xtd(str(old / "Techno-Kit-One.xtd"), FULL)

    root = str(tmp_path / "Kits")
    rec = R.Record(root)
    rec.entries = dict(entries or {})
    rec.save()

    monkeypatch.setattr(U, "places", lambda: [("MPC card", str(card))])
    seen = {"order": [], "opened": False}
    for name in ("_rekey_record", "_adopt_by_hand"):
        real = getattr(U.MpcNormMixin, name)
        tag = "rekey" if name == "_rekey_record" else "adopt"

        def wrap(self, *a, _real=real, _tag=tag, **kw):
            seen["order"].append(_tag)
            return _real(self, *a, **kw)
        monkeypatch.setattr(U.MpcNormMixin, name, wrap)

    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(QMessageBox, "warning",
                        staticmethod(lambda *a, **k: seen.setdefault("warn", a)))

    def fake_exec(self):
        seen["opened"] = True
        seen["rows"] = getattr(self, "rows", None)
        return QDialog.Rejected
    monkeypatch.setattr(U.MpcKitsDialog, "exec", fake_exec)

    w = KitsWindow(root)
    w.mpc_kits()
    pump_until(app, lambda: seen["opened"] or "warn" in seen, seconds=20.0)
    assert "warn" not in seen, seen.get("warn")
    seen["record"] = R.Record(root)
    seen["record"].load()
    return seen


def test_the_rebuild_runs_before_adopting(tmp_path, monkeypatch):
    """Adopting first adds an entry per kept original under the new keys, which is what doubled Nigel's
    record to 1,108 entries before the rebuild had looked at it.

    1.40: this read the source of `mpc_kits` for the order of two names. That is not a test of behaviour -
    the repo's own 1.34.3 rule - and it broke the moment the method was split into a look and a read even
    though the order it checks was never disturbed. Now it drives the real action against a real card and
    watches which one is actually called first.
    """
    order = _run_mpc_kits(tmp_path, monkeypatch)["order"]
    assert order[:2] == ["rekey", "adopt"], f"rebuild first, then adopt whatever is still missing: {order}"


def test_adopt_knows_its_own_work_after_a_rekey(tmp_path):
    """1.33.8, from Nigel's record at 10:47. Adopt asked 'is this KEY in the record?', so the moment the
    rebuild re-keyed everything it stopped recognising kits it had adopted itself and added 411 of them a
    second time. The file's contents are the only thing a re-key cannot change."""
    root = str(tmp_path / "Kits")
    dev = tmp_path / "dev" / "Techno"
    dev.mkdir(parents=True)
    hand = tmp_path / "hand" / "Techno"
    hand.mkdir(parents=True)
    p = write_xtd(str(dev / "Kit.xtd"), FULL)
    write_xtd(str(hand / "Kit.xtd"), FULL)
    N.Plan(p).write()

    assert R.adopt(root, str(tmp_path / "hand"), {"Techno/Kit.xtd": p}, where="card") == (1, 0)
    rec = R.Record(root)
    # the rebuild re-keys it under a real pack identifier, as it would on the card
    entry = rec.entries.pop("folder:Techno/Kit.xtd")
    rec.entries["com.akaipro.mpc.expansion.techno/Kit.xtd"] = entry
    rec.save(drop=["folder:Techno/Kit.xtd"])

    taken, skipped = R.adopt(root, str(tmp_path / "hand"), {"Techno/Kit.xtd": p}, where="card")
    assert (taken, skipped) == (0, 1), "already adopted - its contents are in the record under another key"
    assert len(R.Record(root).entries) == 1, "and it must not appear twice"


def test_adopt_never_mistakes_a_kept_original_for_the_live_program(tmp_path):
    """The backups live under the app's own folder ON the card. A raw walk finds them, and adopting one
    records a backup as though it were the kit."""
    import inspect
    from sm.kits.ui import mpcnorm_ui as U
    src = inspect.getsource(U.MpcNormMixin._adopt_by_hand)
    assert "os.walk(" not in src, "use plan_folder, which skips marker.SKIP and the data folders"
    assert "plan_folder" in src


def test_adopt_records_the_pack_identifier_not_only_the_title(tmp_path):
    """1.33.9. `_rekey_record` asks "has this entry a pack_id?" to decide whether the record predates the
    re-key. An adopted entry had only the title, so three of Nigel's kits kept the rebuild offer alive for
    ever after the rebuild had finished."""
    root = str(tmp_path / "Kits")
    dev = tmp_path / "dev" / "Techno"
    dev.mkdir(parents=True)
    hand = tmp_path / "hand" / "Techno"
    hand.mkdir(parents=True)
    p = write_xtd(str(dev / "Kit.xtd"), FULL)
    write_xtd(str(hand / "Kit.xtd"), FULL)
    N.Plan(p).write()

    assert R.adopt(root, str(tmp_path / "hand"), {"Techno/Kit.xtd": p}, where="card") == (1, 0)
    entry = next(iter(R.Record(root).entries.values()))
    assert entry["pack_id"], "an adopted entry carries the identifier its key is made of"
    assert entry["pack"] == "Techno", "and still the title, which names the originals folder"


def test_revert_is_given_the_pack_identifier(tmp_path):
    """The call site passed `pack` — the TITLE — where `revert` wants the identifier, so the button enabled
    itself from a lookup that worked and then every revert raised FileNotFoundError. Revert is the only
    thing that makes normalizing reversible, so it is tested at the call site as well as here."""
    import inspect
    from sm.kits.ui import mpcnorm_ui as U
    src = inspect.getsource(U.MpcKitsDialog._revert)
    assert 'r["pack_id"]' in src and 'self.record.revert(r["path"], r["pack"],' not in src

    # and the round trip itself
    root = str(tmp_path / "Kits")
    dev = tmp_path / "Techno Pack"
    dev.mkdir(parents=True)
    p = write_xtd(str(dev / "Kit.xtd"), FULL)
    before = open(p, "rb").read()
    rec = R.Record(root)
    plan = N.Plan(p, "Techno Pack", "com.akaipro.mpc.expansion.techno")
    kept = rec.keep_original(p, plan.pack)
    plan.write()
    rec.put(plan, p, where="card", original=kept)
    rec.save()
    assert open(p, "rb").read() != before, "normalizing changed the file"

    R.Record(root).revert(p, "com.akaipro.mpc.expansion.techno", "Kit.xtd")
    assert open(p, "rb").read() == before, "Akai's original is back, byte for byte"


def test_the_rebuild_is_not_offered_for_entries_no_rebuild_can_reach(tmp_path):
    """1.33.9. The rebuild is worth offering only for an entry whose program the app can still find AND
    whose key names the wrong pack. Testing "has no pack_id" alone offered it on every open, for ever, on
    thirteen of Nigel's: ten programs inside Akai demo projects, which `plan_folder` skips by design from
    1.33.6 and no rebuild can reach, and three from `adopt`, whose keys were right all along."""
    card = tmp_path / "card"
    (card / "Demo Project_[ProjectData]").mkdir(parents=True)
    write_xtd(str(card / "Demo Project_[ProjectData]" / "Kit.xtd"), FULL)
    assert N.program_paths(str(card)) == {}, "a program inside a project is not a kit the app lists"

    (card / "Techno Pack").mkdir()
    live = write_xtd(str(card / "Techno Pack" / "Live.xtd"), FULL)
    assert set(N.program_paths(str(card))) == {"Live.xtd"}
    assert N.program_paths(str(card))["Live.xtd"] == live, "the path, so the caller can ask the disk"


def test_program_paths_skips_the_apps_own_folder(tmp_path):
    """Same rule as plan_folder: the kept originals are not kits."""
    from sm import marker
    card = tmp_path / "card"
    keep = card / "Samples" / marker.NAME / R.ORIGINALS / "Techno Pack"
    keep.mkdir(parents=True)
    write_xtd(str(keep / "Backup.xtd"), FULL)
    (card / "Techno Pack").mkdir(parents=True)
    write_xtd(str(card / "Techno Pack" / "Live.xtd"), FULL)
    assert set(N.program_paths(str(card))) == {"Live.xtd"}


def test_an_entry_already_keyed_right_is_not_a_reason_to_rebuild(tmp_path):
    """The three kits `adopt` took in had the identifier in their KEY and only lacked the field, so the
    record was already correct and a rebuild had nothing to do. The gate asks the disk, so it says so."""
    card = tmp_path / "card" / "Techno Pack"
    card.mkdir(parents=True)
    (card / "Expansion.xml").write_text(
        '<?xml version="1.0"?><expansion version="1.0">'
        '<identifier>com.akaipro.mpc.expansion.techno</identifier><title>Techno</title>'
        '<manufacturer>Akai</manufacturer><separator>-</separator></expansion>', encoding="utf-8")
    live = write_xtd(str(card / "Kit.xtd"), FULL)
    assert R.pack_id_for(live) == "com.akaipro.mpc.expansion.techno"
    key = R.key_of("com.akaipro.mpc.expansion.techno", "Kit.xtd")
    assert key.rpartition("/")[0] == R.pack_id_for(live), "nothing for a rebuild to re-file"


# ---------------------------------------------------------------- 1.40: the look / read split
def test_the_look_walks_the_card_without_opening_a_single_program(tmp_path, monkeypatch):
    """What makes a progress bar possible: knowing how many kits there are costs a directory walk, while
    reading them costs 454 file opens. Before the split there was nothing to count towards."""
    from sm.kits.ui import mpcnorm_ui as U
    card = tmp_path / "card"
    pack = card / "Expansions" / "Techno"
    _pack_xml(pack, "com.akaipro.mpc.expansion.techno", "Techno")
    for n in ("A.xtd", "B.xtd", "C.xtd"):
        write_xtd(str(pack / n), FULL)

    opened = []
    real = N.pads_of
    monkeypatch.setattr(N, "pads_of", lambda p: (opened.append(p), real(p))[1])

    looked = U.look([("MPC card", str(card))])
    assert len(looked) == 3
    assert opened == [], "the look opens no program"
    assert {os.path.basename(p) for _l, p, _k in looked} == {"A.xtd", "B.xtd", "C.xtd"}
    assert all(k.pid == "com.akaipro.mpc.expansion.techno" for _l, _p, k in looked), \
        "each pack is resolved once here, so nothing re-reads Expansion.xml later"


def test_the_read_half_counts_as_it_goes(tmp_path):
    from sm.kits.ui import mpcnorm_ui as U
    card = tmp_path / "card"
    pack = card / "Expansions" / "Techno"
    _pack_xml(pack, "com.akaipro.mpc.expansion.techno", "Techno")
    for n in ("A.xtd", "B.xtd"):
        write_xtd(str(pack / n), FULL)

    steps = []
    rows = U.survey(U.look([("MPC card", str(card))]), R.Record(str(tmp_path / "Kits")),
                    progress=lambda i, n, s="": steps.append((i, n, s)))
    assert len(rows) == 2
    assert [i for i, _n, _s in steps] == [0, 1]
    assert all(n == 2 for _i, n, _s in steps), "a real total, not a spinner"


def test_every_finder_shares_one_walk_so_they_cannot_disagree_on_what_a_kit_is(tmp_path):
    """plan_folder, program_paths and program_keys each had their own copy of the skips. One of them
    drifting is exactly how 1.33.5 and 1.33.8 found backups and offered them as kits."""
    card = tmp_path / "card"
    pack = card / "Expansions" / "Techno"
    _pack_xml(pack, "com.akaipro.mpc.expansion.techno", "Techno")
    write_xtd(str(pack / "Live.xtd"), FULL)
    hidden = card / "Samples" / "_Studio Manager" / R.ORIGINALS / "Techno"
    hidden.mkdir(parents=True)
    write_xtd(str(hidden / "Kept.xtd"), FULL)
    track = pack / "Live_[TrackData]"
    track.mkdir()
    write_xtd(str(track / "Inner.xtd"), FULL)

    found = {os.path.basename(p) for p, _k in N.find_programs(str(card))}
    assert found == {"Live.xtd"}
    assert set(N.program_paths(str(card))) == found
    assert {k.rpartition("/")[2] for k in N.program_keys(str(card))} == found
    assert {p.name for p in N.plan_folder(str(card))} == found


def test_adopting_the_by_hand_run_no_longer_reads_every_program_first(tmp_path, monkeypatch):
    """1.40, and the reason step 6 was not cosmetics. `_adopt_by_hand` called `plan_folder` on the UI
    thread, so because Nigel's card still carries the 8 December originals folder, EVERY open of this
    dialog opened all 454 programs before the window could paint. The gate only ever needed names."""
    opened = []
    real = N.pads_of
    monkeypatch.setattr(N, "pads_of", lambda p: (opened.append(p), real(p))[1])
    seen = _run_mpc_kits(tmp_path, monkeypatch)
    assert seen["order"][:2] == ["rekey", "adopt"]
    # two programs on the card, each opened for its plan — and not a second time for the gates
    names = [os.path.basename(p) for p in opened]
    assert sorted(names) == ["Techno-Kit-One.xtd", "Techno-Kit-Two.xtd"], names


def test_a_stale_entry_whose_key_is_already_right_is_filled_in_not_rebuilt(tmp_path, monkeypatch):
    """1.33.9, as behaviour rather than as a grep. An entry the disk confirms only lacks the field, so it
    gets it — and the rebuild is not offered again on the next open, for ever."""
    from PySide6.QtWidgets import QMessageBox
    asked = []
    monkeypatch.setattr(QMessageBox, "question",
                        staticmethod(lambda *a, **k: (asked.append(a), QMessageBox.Yes)[1]))
    pid = "com.akaipro.mpc.expansion.techno"
    seen = _run_mpc_kits(tmp_path, monkeypatch, legacy=False, entries={
        f"{pid}/Techno-Kit-One.xtd": {"name": "Techno-Kit-One.xtd", "pack": "Techno",
                                      "written_sha1": "0" * 40},
    })
    entry = seen["record"].entries[f"{pid}/Techno-Kit-One.xtd"]
    assert entry["pack_id"] == pid, "the disk confirmed the key, so the missing field is written"
    assert not asked, "and no rebuild is offered for it"


def test_the_voices_column_sorts_by_number_not_by_text(tmp_path, monkeypatch):
    """"10 of 14" sorts before "9 of 14" as text, which would bury the richest kits in the middle."""
    from PySide6.QtWidgets import QApplication
    from sm.kits.ui import mpcnorm_ui as U
    QApplication.instance() or QApplication([])

    def row(name, filled):
        plan = type("P", (), {"ok": True, "problem": "", "filled": filled, "missing": [], "name": name})()
        return {"plan": plan, "where": "MPC card", "state": R.OK, "why": "", "entry": {},
                "path": name, "pack": "Techno", "pack_id": "p", "genre": "", "name": name}

    rows = [row("Nine.xtd", 9), row("Ten.xtd", 10), row("Two.xtd", 2)]
    dlg = U.MpcKitsDialog(None, rows, R.Record(str(tmp_path / "Kits")))
    dlg.table.sortItems(4)                                   # the Voices column
    got = [dlg.table.item(r, 4).text() for r in range(dlg.table.rowCount())]
    assert got == ["2 of 16", "9 of 16", "10 of 16"], got      # 1.57: DRUMS-3 has sixteen voices


def test_sorting_does_not_detach_a_row_from_its_kit(tmp_path):
    """`picked` reads the row's own index out of the cell, so it survives any sort — which is the whole
    reason the columns could be made sortable at all."""
    from PySide6.QtWidgets import QApplication
    from sm.kits.ui import mpcnorm_ui as U
    QApplication.instance() or QApplication([])

    def row(name, filled):
        plan = type("P", (), {"ok": True, "problem": "", "filled": filled, "missing": [], "name": name})()
        return {"plan": plan, "where": "MPC card", "state": R.OK, "why": "", "entry": {},
                "path": name, "pack": "Techno", "pack_id": "p", "genre": "", "name": name}

    rows = [row("Nine.xtd", 9), row("Ten.xtd", 10), row("Two.xtd", 2)]
    dlg = U.MpcKitsDialog(None, rows, R.Record(str(tmp_path / "Kits")))
    dlg.table.sortItems(4)
    dlg.table.selectRow(0)                                   # now the two-voice kit
    assert [r["name"] for r in dlg.picked()] == ["Two.xtd"]


def test_select_all_picks_every_row(tmp_path):
    from PySide6.QtWidgets import QApplication
    from sm.kits.ui import mpcnorm_ui as U
    QApplication.instance() or QApplication([])

    def row(name):
        plan = type("P", (), {"ok": True, "problem": "", "filled": 9, "missing": [], "name": name})()
        return {"plan": plan, "where": "MPC card", "state": R.OK, "why": "", "entry": {},
                "path": name, "pack": "Techno", "pack_id": "p", "genre": "", "name": name}

    dlg = U.MpcKitsDialog(None, [row("A.xtd"), row("B.xtd")], R.Record(str(tmp_path / "Kits")))
    dlg.table.selectAll()
    assert len(dlg.picked()) == 2
    dlg.table.clearSelection()
    assert dlg.picked() == []


# ---------------------------------------------------------------- 1.41: the envelope's fifth line
def _xtd_with_head(path, head, pads=None):
    import gzip as _gz
    body = {"data": {"program": {
        "drum": {"instruments": [{"layersv": [{"sampleName": (pads or {}).get(i + 1, "")}]}
                                 for i in range(128)]},
        "padNoteMap": {"noteForPad": {f"value{i}": i + 36 if i + 36 < 128 else 0 for i in range(128)}},
        "level": 0.49900054931640625}}}
    with _gz.GzipFile(path, "wb", mtime=0) as fh:
        fh.write((head + json.dumps(body)).encode())
    return path


def test_a_program_the_mpc_itself_saved_is_readable(tmp_path):
    """The fifth header line names the platform that WROTE the file. Akai builds the expansions on Windows;
    the MPC One runs Linux, so everything the instrument saves says `Linux` — and splitting on the literal
    word "Windows" made every one of those unreadable. That is the file a song kit will be."""
    p = _xtd_with_head(str(tmp_path / "Mine.xtd"),
                       "ACVS\n3.10.1.12\nSerialisableTrackData\njson\nLinux\n",
                       {1: "Kick.wav", 2: "Snare.wav"})
    head, body, is_xml = N._read_text(p)
    assert head.endswith("Linux\n") and not is_xml
    assert body.startswith("{")
    assert N.pads_of(p) == {1: "Kick.wav", 2: "Snare.wav"}


def test_the_head_is_carried_through_a_write_untouched(tmp_path):
    """A Linux-written file stays Linux-written: the app never re-stamps someone else's envelope."""
    head_in = "ACVS\n3.10.1.12\nSerialisableTrackData\njson\nLinux\n"
    p = _xtd_with_head(str(tmp_path / "Mine.xtd"), head_in, {1: "Kick.wav"})
    head, body, is_xml = N._read_text(p)
    N._write_text(p, head, body, is_xml)
    assert N._read_text(p)[0] == head_in


def test_a_platform_name_nobody_has_shipped_yet_still_reads(tmp_path):
    """Split on the envelope's shape, never on a list of platform names — otherwise Akai shipping on one
    more platform is a release here."""
    p = _xtd_with_head(str(tmp_path / "Mine.xtd"),
                       "ACVS\n9.9.9.9\nSerialisableTrackData\njson\nPlan9\n", {1: "Kick.wav"})
    assert N.pads_of(p) == {1: "Kick.wav"}


def test_something_that_is_not_an_acvs_file_is_still_refused(tmp_path):
    import gzip as _gz
    p = str(tmp_path / "No.xtd")
    with _gz.GzipFile(p, "wb", mtime=0) as fh:
        fh.write(b'{"data": {}}')
    with pytest.raises(N.Unreadable):
        N._read_text(p)
    p2 = str(tmp_path / "No2.xtd")
    with _gz.GzipFile(p2, "wb", mtime=0) as fh:                      # ACVS, but not json
        fh.write(b"ACVS\n1\nSerialisableTrackData\nbinary\nLinux\n{}")
    with pytest.raises(N.Unreadable):
        N._read_text(p2)


# ---------------------------------------------------------------- 1.41.2: adopting Akai's own files
def _chromatic_notes():
    """Akai's untouched map: pad 1 answers 36 and the pads run chromatically up."""
    return [(i + 36) % 128 for i in range(128)]


def test_akais_own_map_is_recognised_for_what_it_is():
    assert N.is_akai_default(_chromatic_notes()) is True
    off_by_one = _chromatic_notes()
    off_by_one[5] = 99
    assert N.is_akai_default(off_by_one) is False


def test_a_file_still_carrying_akais_map_is_not_normalized(tmp_path):
    """The standard has gaps at 40, 41, 44, 45 and 48, so a chromatic run cannot be a normalization."""
    import gzip as _gz
    notes = _chromatic_notes()
    body = {"data": {"program": {
        "drum": {"instruments": [{"layersv": [{"sampleName": FULL.get(i + 1, "")}]} for i in range(128)]},
        "padNoteMap": {"noteForPad": {f"value{i}": notes[i] for i in range(128)}},
        "level": 0.49900054931640625}}}
    p = str(tmp_path / "Akai.xtd")
    with _gz.GzipFile(p, "wb", mtime=0) as fh:
        fh.write((HEAD + json.dumps(body)).encode())
    assert N.looks_normalized(p) is False


def test_the_kick_alone_would_not_have_caught_it(tmp_path):
    """Akai's default starts at 36, which IS the kick's note, so on a chromatic map the kick is right by
    coincidence and everything above it is wrong. That coincidence is why this went unnoticed for a day."""
    import gzip as _gz
    notes = _chromatic_notes()
    body = {"data": {"program": {
        "drum": {"instruments": [{"layersv": [{"sampleName": FULL.get(i + 1, "")}]} for i in range(128)]},
        "padNoteMap": {"noteForPad": {f"value{i}": notes[i] for i in range(128)}},
        "level": 0.49900054931640625}}}
    p = str(tmp_path / "Akai.xtd")
    with _gz.GzipFile(p, "wb", mtime=0) as fh:
        fh.write((HEAD + json.dumps(body)).encode())
    by_voice, _ = N.classify(N.pads_of(p))
    want = N.mpc_notes()
    assert notes[by_voice["kick"] - 1] == want["kick"], "the kick is right, by luck"
    wrong = [v for v, pad in by_voice.items() if v in want and notes[pad - 1] != want[v]]
    assert wrong, "and the rest are not"


def test_adopt_refuses_a_file_identical_to_its_own_original(tmp_path):
    """9 December 2026, and the bug this guard exists for. Akai's installer put the Techno pack's 33
    original programs back on Nigel's card. Their names matched the by-hand backup folder, which is all the
    gate upstream looks at, so all 33 were adopted — recorded as normalized work, given IDs and renamed,
    while still carrying Akai's chromatic map.

    A by-hand normalization differs from the original it was made from. A file byte-identical to its own
    backup has had nothing done to it, whatever its name says."""
    root = str(tmp_path / "Kits")
    dev = tmp_path / "dev" / "Techno"
    dev.mkdir(parents=True)
    hand = tmp_path / "hand" / "Techno"
    hand.mkdir(parents=True)
    p = write_xtd(str(dev / "Kit.xtd"), FULL)
    shutil.copy(p, str(hand / "Kit.xtd"))               # the live file IS Akai's, restored by the installer

    assert R.adopt(root, str(tmp_path / "hand"), {"Techno/Kit.xtd": p}, where="card") == (0, 1)
    assert R.Record(root).entries == {}, "nothing is recorded for a file nobody normalized"


def test_adopt_refuses_a_file_still_carrying_akais_map(tmp_path):
    """The second guard, independent of the first: even where the backup differs — a stale one, a partial
    copy — a file whose map is Akai's own has not been normalized."""
    import gzip as _gz
    root = str(tmp_path / "Kits")
    dev = tmp_path / "dev" / "Techno"
    dev.mkdir(parents=True)
    hand = tmp_path / "hand" / "Techno"
    hand.mkdir(parents=True)
    notes = _chromatic_notes()
    body = {"data": {"program": {
        "drum": {"instruments": [{"layersv": [{"sampleName": FULL.get(i + 1, "")}]} for i in range(128)]},
        "padNoteMap": {"noteForPad": {f"value{i}": notes[i] for i in range(128)}},
        "level": 0.49900054931640625}}}
    p = str(dev / "Kit.xtd")
    with _gz.GzipFile(p, "wb", mtime=0) as fh:
        fh.write((HEAD + json.dumps(body)).encode())
    # A backup whose bytes differ from the live file, so guard one lets it through and guard two is the
    # only thing standing between Akai's map and the record.
    other = dict(FULL); other[20] = "Techno-Perc-Extra.wav"
    write_xtd(str(hand / "Kit.xtd"), other)

    assert N.sha1(p) != N.sha1(str(hand / "Kit.xtd")), "the two guards must be tested apart"
    assert R.adopt(root, str(tmp_path / "hand"), {"Techno/Kit.xtd": p}, where="card") == (0, 1)
    assert R.Record(root).entries == {}


def test_a_genuine_by_hand_normalization_is_still_adopted(tmp_path):
    """The guards must not shut the door on what this function is for: 441 kits normalized before the app
    could do it, whose maps are real and whose files differ from Akai's."""
    root = str(tmp_path / "Kits")
    dev = tmp_path / "dev" / "Techno"
    dev.mkdir(parents=True)
    hand = tmp_path / "hand" / "Techno"
    hand.mkdir(parents=True)
    p = write_xtd(str(dev / "Kit.xtd"), FULL)
    write_xtd(str(hand / "Kit.xtd"), FULL)
    N.Plan(p).write()                                   # the file as the by-hand run left it

    assert N.looks_normalized(p)
    assert R.adopt(root, str(tmp_path / "hand"), {"Techno/Kit.xtd": p}, where="card") == (1, 0)


# ---------------------------------------------------------------- 1.41.3: the trash is not a source
def test_the_walks_skip_the_cards_trash(tmp_path):
    """10 Dec 2026. The cleanup job moved 33 un-normalized programs into `E:\\SM_TRASH`, and four minutes
    later MPC kits… found them there and normalized them where they lay — the one place on the card whose
    whole meaning is "taken out of service". `trash.ALL` covers the old names as well, which is what
    `trash.OLD` is for: a card can hold all three."""
    from sm import trash
    card = tmp_path / "card"
    pack = card / "Expansions" / "Techno"
    _pack_xml(pack, "com.akaipro.mpc.expansion.techno", "Techno")
    live = write_xtd(str(pack / "Live.xtd"), FULL)
    for name in trash.ALL:                                   # SM_TRASH, and the two retired names
        binned = card / name / "2026-12-10 0020"
        binned.mkdir(parents=True)
        write_xtd(str(binned / f"Binned {name}.xtd"), FULL)

    assert [p for p, _k in N.find_programs(str(card))] == [live]
    assert set(N.program_paths(str(card))) == {"Live.xtd"}
    assert [p.name for p in N.plan_folder(str(card))] == ["Live.xtd"]


def test_a_pack_manifest_inside_the_trash_is_not_a_pack(tmp_path):
    """The whole folder goes, manifest and all — otherwise a binned pack still names itself to the record."""
    from sm import trash
    card = tmp_path / "card"
    _pack_xml(card / "Expansions" / "Techno", "com.akaipro.mpc.expansion.techno", "Techno")
    _pack_xml(card / trash.NAME / "Old Pack", "com.akaipro.mpc.expansion.binned", "Binned")
    assert [p.pid for p in N.find_packs(str(card))] == ["com.akaipro.mpc.expansion.techno"]


# ---------------------------------------------------------------- 1.42: the program's own name
def _xtd_track(path, name, pads=None):
    """A `SerialisableTrackData` file: two names, the track's and the program's, as all of Akai's have."""
    import gzip as _gz
    prog = {"version": 2, "name": name, "type": 0,
            "drum": {"instruments": [{"layersv": [{"sampleName": (pads or FULL).get(i + 1, "")}]}
                                     for i in range(128)]},
            "padNoteMap": {"noteForPad": {f"value{i}": i + 36 if i + 36 < 128 else 0 for i in range(128)}},
            "level": 0.49900054931640625}
    body = {"data": {"version": 1, "name": name, "samples": [], "program": prog,
                     "arrangementClipMap": [{"key": 0, "value": {"name": name, "launch": 0}}]}}
    with _gz.GzipFile(path, "wb", mtime=0) as fh:
        fh.write((HEAD + json.dumps(body)).encode())
    return path


def _xml_prog(path, name):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write('<?xml version="1.0" encoding="UTF-8"?>\n<MPCVObject><Program>'
                 f"<ProgramName>{name}</ProgramName>"
                 "<PadNoteMap>" + "".join(
                     f'<PadNote number="{i+1}"><Note>{i+36}</Note></PadNote>' for i in range(128))
                 + "</PadNoteMap><Instruments>" + "".join(
                     f'<Instrument number="{i+1}"><SampleName>{FULL.get(i+1, "")}</SampleName></Instrument>'
                     for i in range(128))
                 + "</Instruments></Program></MPCVObject>")
    return path


def test_the_name_inside_is_not_the_file_name(tmp_path):
    """Nigel, 10 Dec 2026: *the track name for the kit shows the old name, not the new one*. The 1.37 rename
    renamed FILES; the MPC names a track from the field inside."""
    p = _xtd_track(str(tmp_path / "TMMP002 Astral F#m 135.xtd"), "Techno-Kit-Astral F#m 135")
    assert N.program_name(p) == "Techno-Kit-Astral F#m 135"
    assert N.program_name(p) != os.path.splitext(os.path.basename(p))[0]


def test_a_track_file_carries_two_names_and_both_are_set(tmp_path):
    """`data.name` is the track's and `data.program.name` the program's, and on every one of Akai's they hold
    the same string. Setting only one is what the first draft did, and the verification caught it."""
    p = _xtd_track(str(tmp_path / "k.xtd"), "Techno-Kit-Astral F#m 135")
    was = N.set_program_name(p, "TMMP002 Astral F#m 135")
    assert was == "Techno-Kit-Astral F#m 135"
    d = json.loads(N._read_text(p)[1])["data"]
    assert d["name"] == "TMMP002 Astral F#m 135", "the track's name"
    assert d["program"]["name"] == "TMMP002 Astral F#m 135", "the program's name"


def test_a_program_file_carries_one_name(tmp_path):
    """What the INSTRUMENT saves is `SerialisableProgramData` — the program itself, so the fields sit on
    `data` and there is no separate track name. Proven on his `ZZ99 Bench Kit` save."""
    import gzip as _gz
    body = {"data": {"version": 2, "name": "ZZ99 Bench Kit", "type": 0,
                     "drum": {"instruments": [{"layersv": [{"sampleName": FULL.get(i + 1, "")}]}
                                              for i in range(128)]},
                     "padNoteMap": {"noteForPad": {f"value{i}": i + 36 if i + 36 < 128 else 0
                                                   for i in range(128)}}}}
    p = str(tmp_path / "ZZ99 Bench Kit.xpm")
    with _gz.GzipFile(p, "wb", mtime=0) as fh:
        fh.write(("ACVS\n3.10.1.12\nSerialisableProgramData\njson\nLinux\n" + json.dumps(body)).encode())
    assert N.program_name(p) == "ZZ99 Bench Kit"
    N.set_program_name(p, "QQ01 Renamed")
    assert N.program_name(p) == "QQ01 Renamed"


def test_the_xml_flavour_too(tmp_path):
    p = _xml_prog(str(tmp_path / "k.xpm"), "Techno-Kit-Astral F#m 135")
    assert N.program_name(p) == "Techno-Kit-Astral F#m 135"
    assert N.set_program_name(p, "TMMP002 Astral F#m 135") == "Techno-Kit-Astral F#m 135"
    assert N.program_name(p) == "TMMP002 Astral F#m 135"


def test_setting_the_name_changes_nothing_else(tmp_path):
    """The note map rule, applied to a second field: patched as text, never re-serialised. Proven by putting
    the old name back and getting the original bytes — which is stronger than checking a float by hand."""
    p = _xtd_track(str(tmp_path / "k.xtd"), "Techno-Kit-Astral F#m 135")
    before = N._read_text(p)[1]
    notes, pads = N.current_notes(p), N.pads_of(p)
    N.set_program_name(p, "TMMP002 Astral F#m 135")
    assert N.current_notes(p) == notes and N.pads_of(p) == pads
    N.set_program_name(p, "Techno-Kit-Astral F#m 135")
    assert N._read_text(p)[1] == before, "putting the name back must give the original bytes"


def test_setting_the_same_name_writes_nothing(tmp_path):
    p = _xtd_track(str(tmp_path / "k.xtd"), "TMMP002 Astral F#m 135")
    before = os.path.getmtime(p), open(p, "rb").read()
    assert N.set_program_name(p, "TMMP002 Astral F#m 135") == "TMMP002 Astral F#m 135"
    assert (os.path.getmtime(p), open(p, "rb").read()) == before


def test_a_name_that_needs_escaping(tmp_path):
    p = _xtd_track(str(tmp_path / "k.xtd"), 'Odd "quoted" \\ kit')
    assert N.program_name(p) == 'Odd "quoted" \\ kit'
    N.set_program_name(p, 'New & <odd> "one"')
    assert N.program_name(p) == 'New & <odd> "one"'
    q = _xml_prog(str(tmp_path / "k.xpm"), "Plain")
    N.set_program_name(q, 'New & <odd> "one"')
    assert N.program_name(q) == 'New & <odd> "one"', "the reader undoes what the writer escapes"
    assert "&amp;" in N._read_text(q)[1], "and it really is escaped on disk"


def test_the_name_is_found_by_parsing_not_by_position(tmp_path):
    """Position is never the test: the program's name IS the first `"name"` in every file of his, and
    trusting that is how 1.41.2 adopted 33 of Akai's own files. A file whose first name is something else
    is refused rather than mangled."""
    import gzip as _gz
    prog = {"name": "The Program", "type": 0,
            "drum": {"instruments": [{"layersv": [{"sampleName": FULL.get(i + 1, "")}]} for i in range(128)]},
            "padNoteMap": {"noteForPad": {f"value{i}": i + 36 for i in range(128)}}}
    body = {"data": {"samples": [{"name": "A Sample"}], "program": prog}}   # a sample's name comes first
    p = str(tmp_path / "k.xtd")
    with _gz.GzipFile(p, "wb", mtime=0) as fh:
        fh.write((HEAD + json.dumps(body)).encode())
    assert N.program_name(p) == "The Program", "read from the structure, not the first match"
    N.set_program_name(p, "Renamed")
    d = json.loads(N._read_text(p)[1])["data"]
    assert d["program"]["name"] == "Renamed"
    assert d["samples"][0]["name"] == "A Sample", "the sample's name is untouched"


def test_a_third_name_holding_the_same_string_is_left_alone(tmp_path):
    """1.42.1, and it stopped the rename on at least 118 of Nigel's kits.

    Akai names a track's arrangement clip after the kit, so `data.arrangementClipMap[0].value.name` holds
    the same string as the two names that should change. 1.42.0 replaced every `"name"` carrying the old
    string, which changed that clip too — the proof below caught it and refused the write, so nothing was
    damaged, but nothing was renamed either. Each field is now patched where it lives.
    """
    p = str(tmp_path / "Kit-A.xtd")
    _xtd_track(p, "Kit-A")
    before = json.loads(N._read_text(p)[1])
    assert before["data"]["arrangementClipMap"][0]["value"]["name"] == "Kit-A", "the shape under test"

    N.set_program_name(p, "KEMP001 A")

    after = json.loads(N._read_text(p)[1])
    assert after["data"]["name"] == "KEMP001 A"
    assert after["data"]["program"]["name"] == "KEMP001 A"
    assert after["data"]["arrangementClipMap"][0]["value"]["name"] == "Kit-A", "the clip keeps its name"
    before["data"]["name"] = before["data"]["program"]["name"] = "KEMP001 A"
    assert after == before, "and nothing else moved at all"


def test_the_fallback_still_covers_a_shape_the_anchors_miss(tmp_path, monkeypatch):
    """`_patch_names` returning None must not fail the write: the whole-body replace is tried next, under
    the same proof. Only if THAT changes something else is the write refused."""
    p = str(tmp_path / "Kit-B.xtd")
    _xtd_track(p, "Kit-B")
    body = N._read_text(p)[1]
    doc = json.loads(body)
    del doc["data"]["arrangementClipMap"]                 # no third name, so a blunt replace is correct
    import gzip as _gz
    with _gz.GzipFile(p, "wb", mtime=0) as fh:
        fh.write((HEAD + json.dumps(doc)).encode())

    monkeypatch.setattr(N, "_patch_names", lambda *a, **k: None)
    N.set_program_name(p, "KEMP002 B")
    after = json.loads(N._read_text(p)[1])
    assert after["data"]["name"] == after["data"]["program"]["name"] == "KEMP002 B"


def test_the_write_is_refused_rather_than_wrong(tmp_path, monkeypatch):
    """With the anchors defeated AND a third name present, neither route proves out, so nothing is
    written. Over-strict rather than silently wrong is the whole design."""
    p = str(tmp_path / "Kit-C.xtd")
    _xtd_track(p, "Kit-C")
    was = open(p, "rb").read()
    monkeypatch.setattr(N, "_patch_names", lambda *a, **k: None)
    with pytest.raises(N.Unreadable, match="changed something else"):
        N.set_program_name(p, "KEMP003 C")
    assert open(p, "rb").read() == was, "the file was not touched"
