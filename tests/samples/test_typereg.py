"""The sample type list as an editable file (1.28), and the misreads it fixed.

Nigel, 4 Dec 2026: *It would be ideal if I could manage this list instead of constantly changing the app.*
So the things worth guarding here are: an edit survives a release, a code an ID has used can't move, the
list's order is what decides a type, and the two abbreviation misreads found in his real library stay fixed.
"""
from __future__ import annotations

import pytest

from sm.samples.importer import naming
from sm.samples.library import ids as lids
from sm.samples.library import layout, typereg
from sm.samples.library import types as T


@pytest.fixture(autouse=True)
def built_in_list():
    """Every test starts and ends on the list the app ships with."""
    was = [typereg.copy_of(t) for t in typereg.TYPES]
    typereg.apply([typereg.copy_of(t) for t in typereg.DEFAULT_TYPES])
    yield
    typereg.apply(was)


def kind(name: str, folders: str = "Paid/Vendor/Pack") -> str:
    return (T.guess(f"{folders}/{name}")[0] or ["Unknown"])[0]


# ------------------------------------------------------------------------------------- the misreads it fixed
def test_a_spelled_out_word_beats_a_pack_prefix():
    """310 samples in Nigel's library were filed as closed hats because HHC is the pack's own prefix while
    the name says Synth Stab in plain words beside it. The short form has to lose to the spelled-out word."""
    assert kind("HHC_Synth_Stab_Oneshot_012_D.wav") == "Stab"
    assert kind("HTH_Vocal_Oneshot_Ohh_F#.wav") == "Vocal", "and an Ohh is a vocal, not an open hat"


def test_but_a_short_form_on_its_own_still_works():
    """The fix must not cost us the abbreviations that are all a name has."""
    for name, want in [("CHH_01.wav", "Closed hat"), ("OHH 3.wav", "Open hat"), ("BD_01.wav", "Kick"),
                       ("SD 12.wav", "Snare"), ("CP_04.wav", "Clap"), ("HH_loop.wav", "Hat"),
                       ("Cassette808_BD02.wav", "Kick")]:
        assert kind(name) == want, name


def test_perc_hat_is_still_a_hat():
    """Two spelled-out words tie, so the list's order decides — and Hat is above Percussion."""
    assert kind("HMA_Perc_Hat_01.wav") == "Hat"
    assert kind("HMA_RIDE_Perc_Oneshot_02.wav") == "Ride"
    assert kind("HT2_Crash_Oneshot_Shaker.wav") == "Crash"


def test_plurals_include_es():
    """'bass' has to match a folder called Basses, or an imported pack lands in SAMPLES/UNKNOWN."""
    assert kind("Thing.wav", "Pack/V/P/Basses") == "Bass"
    assert kind("Thing.wav", "Pack/V/P/Saxes") == "Sax"
    assert kind("HiHatClosed 3.wav") == "Closed hat"


# --------------------------------------------------------------------------------------------- the new types
def test_the_types_nigel_asked_for():
    """4 Dec 2026: stabs, plucks, chords, and the instruments each in their own category."""
    for name, want in [("HTR_A#_Synth_Oneshot_Stab_Detuned.wav", "Stab"),
                       ("Chord Clearmoon.wav", "Chord"),
                       ("Guitar_Pluck1.wav", "Pluck"),
                       ("Smile_86_Am_FluteTail.wav", "Flute"),
                       ("HMM_G_Trumpet_Oneshot_01_SLOW.wav", "Trumpet"),
                       ("HMM_E_Sax_Oneshot_02_TIMES.wav", "Sax"),
                       ("HTHD_G_Tuba_Oneshot_Balkan.wav", "Tuba"),
                       ("HTHV_C_Accordion_Oneshot_Medusa.wav", "Accordion"),
                       ("HTHLG2_G#_Violin_Oneshot_PERREO_02.wav", "Violin"),
                       ("antihuman guitar.wav", "Guitar"),
                       ("Freeze Sitar 2018.wav", "Sitar")]:
        assert kind(name) == want, name


def test_narrow_before_broad():
    """The order that makes the list work at all. Each of these would be eaten by the type below it."""
    assert kind("sub kick 3.wav") == "Rumble", "every sub kick is also a kick"
    assert kind("Double Bass Pizz 04.wav") == "Double bass", "and every double bass is also a bass"
    assert kind("36 a.wav", "Paid/V/P/Double bass/Hi") == "Double bass"


def test_a_bass_drum_is_a_kick():
    """Carried over from the old rules, now as a word in Bass's 'words that mean it isn't one'."""
    assert kind("Bass Drum 01.wav") == "Kick"
    assert kind("Bass_Reese_Growl.wav") == "Bass"


def test_the_order_decides_and_the_check_says_so():
    """Rumble under Kick can never match. The warning is what caught exactly this while 1.28 was written."""
    table = [typereg.copy_of(t) for t in typereg.DEFAULT_TYPES]
    names = [t["name"] for t in table]
    rumble, kick = names.index("Rumble"), names.index("Kick")
    table[rumble], table[kick] = table[kick], table[rumble]
    assert typereg.shadowed(table) == [("Rumble", "Kick")]
    assert any("Move it above Kick" in w for w in typereg.warnings(table))
    assert typereg.check(table, {}, table) == [], "it is a warning, not a mistake — it must not block a save"
    typereg.apply(table)
    assert kind("sub kick 3.wav") == "Kick", "and this is what it costs"


# ---------------------------------------------------------------------------------------- the file and edits
def test_saved_and_read_back(tmp_path):
    p = str(tmp_path / "sample-types.json")
    typereg.save(p, typereg.TYPES)
    back = typereg.read(p)
    assert [t["name"] for t in back] == [t["name"] for t in typereg.TYPES]
    assert [t["words"] for t in back] == [t["words"] for t in typereg.TYPES]
    assert [t["short"] for t in back] == [t["short"] for t in typereg.TYPES]


def test_load_writes_the_built_in_list_the_first_time(tmp_path):
    from sm import marker
    root = tmp_path / "Samples"
    (root / marker.NAME).mkdir(parents=True)
    assert typereg.load(str(root)) is False, "no file yet"
    assert (root / marker.NAME / typereg.FILE).is_file()
    assert typereg.load(str(root)) is True, "and from then on the file is the truth"


def test_an_edit_survives_a_release(tmp_path):
    """add_missing_builtins is how a type added by a later release reaches an edited file. What Nigel has
    changed must come through untouched, and the new type must land at its own place, not on the end."""
    table = [typereg.copy_of(t) for t in typereg.DEFAULT_TYPES if t["name"] != "Chord"]
    for t in table:
        if t["name"] == "Flute":
            t["words"] = ["flute", "shakuhachi"]            # Nigel's own wording
            t["code"] = "FU"                                 # and his own code
    out = typereg.add_missing_builtins(table)
    flute = next(t for t in out if t["name"] == "Flute")
    assert flute["words"] == ["flute", "shakuhachi"] and flute["code"] == "FU", "his edit is kept"
    names = [t["name"] for t in out]
    assert names.index("Chord") == names.index("Stab") + 1, "and Chord comes back where it belongs"
    assert len([t for t in out if t["name"] == "Flute"]) == 1, "not added twice under a different code"


def test_a_type_deleted_on_purpose_stays_deleted():
    """A built-in whose code Nigel has given to something else of his own is not resurrected."""
    table = [typereg.copy_of(t) for t in typereg.DEFAULT_TYPES if t["name"] != "Sitar"]
    table.append(typereg._t("Mine", "SI", typereg.SOUNDS_GROUP, ["whatever"]))
    out = typereg.add_missing_builtins(table)
    assert [t["name"] for t in out if t["name"] == "Sitar"] == [], "its code is taken, so it stays out"


# ----------------------------------------------------------------------------------------------- the locking
def test_a_code_an_id_has_used_cannot_move():
    """Numbers are never reused, so HO belongs to whatever type HO0046 was, for good."""
    table = [typereg.copy_of(t) for t in typereg.TYPES]
    in_use = {"HO": "465 samples"}
    assert typereg.check(table, in_use, typereg.TYPES) == []
    moved = [typereg.copy_of(t) for t in table]
    for t in moved:
        if t["name"] == "Open hat":
            t["code"] = "OP"
    bad = typereg.check(moved, in_use, typereg.TYPES)
    assert bad and "can't lose its abbreviation" in bad[0]
    gone = [t for t in table if t["name"] != "Open hat"]
    assert any("already use it" in x or "can't lose" in x for x in typereg.check(gone, in_use, typereg.TYPES))


def test_two_types_cannot_share_a_code():
    table = [typereg.copy_of(t) for t in typereg.TYPES]
    table.append(typereg._t("Mine", "KK", typereg.SOUNDS_GROUP, ["mine"]))
    assert any("both use KK" in x for x in typereg.check(table, {}, typereg.TYPES))


def test_a_drums_2_voice_cannot_be_removed():
    """The standard would have a drum the library can't name."""
    table = [typereg.copy_of(t) for t in typereg.TYPES if t["name"] != "Kick"]
    assert any("DRUMS-2" in x for x in typereg.check(table, {}, typereg.TYPES))
    ok = [typereg.copy_of(t) for t in typereg.TYPES if t["name"] != "Accordion"]
    assert typereg.check(ok, {}, typereg.TYPES) == [], "but a type tied to no voice can go"


def test_unknowns_code_is_reserved():
    table = [typereg.copy_of(t) for t in typereg.TYPES]
    table[0] = typereg.copy_of(table[0])
    table[0]["code"] = typereg.UNKNOWN_CODE
    assert any("kept for Unknown" in x for x in typereg.check(table, {}, typereg.TYPES))


# -------------------------------------------------------------------- everything built from the list follows
def test_the_rest_of_the_app_follows_the_list():
    """ids.CODES, the left pane's lists and the card folders are all made from the registry, so a type added
    in the dialog gets an ID code, a place in the left pane and somewhere on the card with no release."""
    table = [typereg.copy_of(t) for t in typereg.TYPES]
    table.insert(0, typereg._t("Woodblock", "WB", typereg.DRUMS_GROUP, ["woodblock", "wood block"]))
    typereg.apply(table)
    assert lids.CODES["Woodblock"] == "WB"
    assert lids.code_for(["Woodblock"]) == "WB"
    assert "Woodblock" in T.DRUMS and "Woodblock" in T.ALL_TYPES
    assert layout.DRUM_FOLDERS[0] == "Woodblock"
    assert "Woodblock" in layout.TYPE_FOLDERS
    assert naming.TYPE_DIRS["Woodblock"] == "DRUMS/WOODBLOCK"
    assert naming.type_dir("Woodblock") == "SAMPLES/DRUMS/WOODBLOCK"
    assert "DRUMS" in naming.TYPE_TOPS
    assert kind("Wood Block 2.wav") == "Woodblock"


def test_a_two_word_type_gets_a_sensible_card_folder():
    assert naming.TYPE_DIRS["Double bass"] == "DOUBLE BASS"
    assert naming.type_dir("Double bass") == "SAMPLES/DOUBLE BASS"
    assert naming.type_dir("Kick") == "SAMPLES/DRUMS/KICK"
    assert naming.type_dir(None) == "SAMPLES/UNKNOWN"


def test_every_built_in_code_is_unique_and_well_formed():
    seen = {}
    for t in typereg.DEFAULT_TYPES:
        assert typereg.CODE_RX.match(t["code"]), t
        assert typereg.NAME_RX.match(t["name"]), t
        assert t["code"] not in seen, f"{t['name']} and {seen.get(t['code'])} share {t['code']}"
        assert t["code"] not in typereg.RESERVED_CODES, t
        seen[t["code"]] = t["name"]
    assert typereg.check(typereg.DEFAULT_TYPES, {}, typereg.DEFAULT_TYPES) == []
    assert typereg.warnings(typereg.DEFAULT_TYPES) == [], "the built-in list must not warn about itself"


def test_a_junk_file_falls_back_to_the_built_in_list(tmp_path):
    p = tmp_path / "sample-types.json"
    p.write_text("{ not json", encoding="utf-8")
    assert typereg.read(str(p)) is None
    p.write_text('{"format": "something-else", "types": []}', encoding="utf-8")
    assert typereg.read(str(p)) is None


# A code is in the sample IDs already written into card file names, song cards and ids.json, and numbers are
# never reused — so a built-in's code can never be repointed by a later release. This is the record of what
# each one is. Adding a line is fine; changing one is not.
FROZEN_CODES = {
    "Rumble": "RU", "Kick": "KK", "Rim": "RM", "Snare": "SN", "Clap": "CP", "Closed hat": "HC",
    "Open hat": "HO", "Hat": "HH", "Crash": "CR", "Ride": "RD", "Cymbal": "CY", "Tom": "TM",
    "Shaker": "SH", "Percussion": "PC", "Other drums": "DR",
    "Double bass": "DB", "Bass": "BS", "Stab": "ST", "Chord": "CH", "Pluck": "PL", "Synth": "SY",
    "Keys": "KY", "Drone": "DN", "Pad": "PD", "Vocal": "VX", "FX": "FX",
    "Guitar": "GT", "Flute": "FL", "Sax": "SX", "Trumpet": "TP", "Trombone": "TB", "Tuba": "TU",
    "Brass": "BR", "Clarinet": "CL", "Violin": "VN", "Cello": "CO", "Strings": "SR",
    "Accordion": "AC", "Sitar": "SI", "Instrument": "IN",
}


def test_no_built_in_code_ever_changes_hands():
    """HO0046 is written in card file names and song cards. If HO ever meant something else, that sample's
    ID would point at a different sound, and the number could be handed out twice."""
    now = {t["name"]: t["code"] for t in typereg.DEFAULT_TYPES}
    moved = {n: (c, now[n]) for n, c in FROZEN_CODES.items() if n in now and now[n] != c}
    assert not moved, f"these codes changed hands: {moved}"
    assert typereg.UNKNOWN_CODE == "UN"
    new = {n: c for n, c in now.items() if n not in FROZEN_CODES}
    clash = {n: c for n, c in new.items() if c in FROZEN_CODES.values()}
    assert not clash, f"a new type took a code that is already in use: {clash}"


def test_the_types_that_existed_before_1_28_kept_their_codes():
    """1.27's library is full of these. The 1.28 split must not have moved any of them."""
    before_1_28 = ["Kick", "Rumble", "Snare", "Rim", "Clap", "Closed hat", "Open hat", "Hat", "Shaker",
                   "Percussion", "Tom", "Crash", "Ride", "Cymbal", "Other drums", "Bass", "Synth",
                   "Keys", "Pad", "Drone", "Vocal", "FX", "Instrument"]
    now = {t["name"]: t["code"] for t in typereg.DEFAULT_TYPES}
    for n in before_1_28:
        assert n in now, f"{n} went missing from the built-in list"
        assert now[n] == FROZEN_CODES[n], n


# ---------------------------------------------------------- the card follows a type change (Nigel: "really important")
def test_a_retyped_sample_is_pulled_to_its_new_card_folder_and_id():
    """Nigel, 4 Dec 2026, about Sort the card by type and Rename samples to their IDs: *Number 4 is really
    important.*

    1.28 moved 1,553 of his samples to a different type, which gives each of them a new ID and a new folder
    on the card. Nothing re-sorts the card by itself, so until he runs it the card is out of step — and the
    one thing that must never happen is the card staying put while the library moves on. This is the whole
    journey in one test: the library says a sample's type has changed, and the card's copy goes to the new
    folder under the new ID.

    A stub card, because sort_batch only needs the set of paths — the card edits themselves are covered in
    tests/samples/test_edit.py."""
    from sm.samples.edit.idnames import rename_batch
    from sm.samples.edit.sortcard import sort_batch
    from sm.samples.importer import naming
    from sm.samples.library import ids as lids
    from sm.samples.library import layout as LY

    # as 1.27.1 left the card: each sample in the folder its OLD type gave it, under its OLD ID
    on_card = {
        "SAMPLES/DRUMS/CLOSED HAT/HC0101_HHC_SYNTH_STAB_ONESHOT_012_D.WAV": "HHC_Synth_Stab_Oneshot_012_D.wav",
        "SAMPLES/INSTRUMENT/IN0007_HMM_G_TRUMPET_ONESHOT_01_SLOW.WAV": "HMM_G_Trumpet_Oneshot_01_SLOW.wav",
        "SAMPLES/INSTRUMENT/IN0012_SMILE_86_AM_FLUTETAIL.WAV": "Smile_86_Am_FluteTail.wav",
        "SAMPLES/SYNTH/SY0440_GUITAR_PLUCK1.WAV": "Guitar_Pluck1.wav",
        "SAMPLES/BASS/BS0033_36_A.WAV": "Double bass/Hi/36 a.wav",
        "SAMPLES/UNKNOWN/UN0004_HTHD_G_TUBA_ONESHOT_BALKAN.WAV": "HTHD_G_Tuba_Oneshot_Balkan.wav",
        "SAMPLES/DRUMS/KICK/KK0012_BD_01.WAV": "BD_01.wav",
    }

    class StubCard:
        files = {k.lower(): None for k in on_card}

    card_types, card_audio, labels = {}, {}, {}
    nums = {}
    for rel, libname in on_card.items():
        types = T.guess("Paid/Vendor/Pack/" + libname)[0]
        card_types[rel] = LY.type_folder(types)
        audio = "audio-" + libname
        card_audio[rel.lower()] = audio
        code = lids.code_for(types)
        nums[code] = nums.get(code, 0) + 1
        labels[audio] = lids.label(code, nums[code], lids.tidy_name(libname))

    batch, _note = sort_batch(StubCard(), card_types, card_audio, labels)
    assert batch is not None, "the card is out of step, so there is work to do"
    moves = dict(batch.moves)

    want = {
        "SAMPLES/DRUMS/CLOSED HAT/HC0101_HHC_SYNTH_STAB_ONESHOT_012_D.WAV": ("STAB", "ST"),
        "SAMPLES/INSTRUMENT/IN0007_HMM_G_TRUMPET_ONESHOT_01_SLOW.WAV": ("TRUMPET", "TP"),
        "SAMPLES/INSTRUMENT/IN0012_SMILE_86_AM_FLUTETAIL.WAV": ("FLUTE", "FL"),
        "SAMPLES/SYNTH/SY0440_GUITAR_PLUCK1.WAV": ("PLUCK", "PL"),
        "SAMPLES/BASS/BS0033_36_A.WAV": ("DOUBLE BASS", "DB"),
        "SAMPLES/UNKNOWN/UN0004_HTHD_G_TUBA_ONESHOT_BALKAN.WAV": ("TUBA", "TU"),
    }
    for old, (folder, code) in want.items():
        new = moves.get(old)
        assert new, f"{old} should have moved: its type changed in 1.28"
        assert new.startswith(f"SAMPLES/{folder}/"), f"{old} → {new}, wanted SAMPLES/{folder}/"
        assert new.rsplit("/", 1)[-1].startswith(code), f"{new} should be named after its new {code} ID"

    kick = "SAMPLES/DRUMS/KICK/KK0012_BD_01.WAV"
    assert kick not in moves or moves[kick].startswith("SAMPLES/DRUMS/KICK/"), \
        "a sample whose type did not change must not leave its folder"

    # Sort does both jobs, so Rename finds the same new names rather than a second round of work
    renamed, _ = rename_batch(StubCard(), list(card_types), card_audio, labels)
    for old, new in (renamed.moves if renamed else []):
        assert new.rsplit("/", 1)[0] == old.rsplit("/", 1)[0], "Rename only ever renames in place"

    # and every new type really does have somewhere on the card to go
    for rel, folder in card_types.items():
        assert naming.type_dir(folder).startswith("SAMPLES/"), f"{folder} has no card folder"
        assert "UNKNOWN" not in naming.type_dir(folder) or folder == T.UNKNOWN
