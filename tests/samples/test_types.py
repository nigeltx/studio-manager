"""Sample types: the best guess from names, and the user's own choice winning over it."""
from sm.samples.library import types as st
from sm.samples.library.db import LibraryDB


def g(rel, secs=None):
    return st.guess(rel, secs)[:2]


def test_guess_from_file_name_and_folders():
    assert g("Paid/V/P/HESOS_Kick_Oneshot_222.wav") == (["Kick"], False)
    assert g("Paid/V/P/Kicks/Bright 01.wav") == (["Kick"], False)              # from the folder
    assert g("Paid/V/P/Snares/BD 01.wav") == (["Kick"], False)                 # the file name wins
    assert g("Paid/V/P/Drums/Smile_OHat.wav") == (["Open hat"], False)
    assert g("Paid/V/P/HiHatClosed 3.wav") == (["Closed hat"], False)
    assert g("Paid/V/P/CH_02.wav") == (["Closed hat"], False)
    assert g("Paid/V/P/808 Kick.wav") == (["Kick"], False)
    assert g("Paid/V/P/808 Bass C.wav") == (["Bass"], False)
    assert g("Paid/V/P/Kick & Snare Loop.wav") == (["Kick", "Snare"], True)
    assert g("Paid/V/Loops/Groove 120 BPM.wav") == (["Other drums"], True)
    assert g("Free/drum-and-bass-pack/Synare_79.wav") == (["Percussion"], False)   # a genre is not a type
    assert g("Factory/Artists/K/3.wav") == ([st.UNKNOWN], False)


def test_hats_by_length():
    assert g("Paid/V/P/Hat_02.wav", 0.12) == (["Closed hat"], False)
    assert g("Paid/V/P/Hat_02.wav", 1.4) == (["Open hat"], False)
    assert g("Paid/V/P/Hat_02.wav", 0.45) == (["Hat"], False)
    assert g("Paid/V/P/Hat_02.wav") == (["Hat"], False)


def _row(rel, frames=44100, audio=None):
    return {"rel": rel, "area": "Sources", "source": "Paid", "level1": "V", "level2": "P", "name": rel.rsplit("/", 1)[1],
            "file": rel, "audio": audio or rel, "size": 1, "mtime": 0, "frames": frames, "rate": 44100, "plays": 1,
            "native": 1}


def test_db_types_and_user_override(tmp_path):
    db = LibraryDB(str(tmp_path / "l.db"))
    db.upsert([_row("Sources/Paid/V/P/Kick 1.wav"), _row("Sources/Paid/V/P/Hat 1.wav", 4000),
               _row("Sources/Paid/V/P/Perc Loop.wav")])
    assert db.refresh_types() == 3
    assert db.refresh_types() == 0                          # nothing new to work out
    assert [r["name"] for r in db.query(stype="Kick")] == ["Kick 1.wav"]
    assert len(db.query(stype=st.DRUMS, loop=True)) == 1
    k = "Sources/Paid/V/P/Kick 1.wav"
    assert db.types_for(k, k) == (["Kick"], False)
    db.set_user_type([k], ["Snare"], False)                 # by audio identity
    assert db.types_for(k, k) == (["Snare"], False)
    r = db.query(stype="Snare")[0]
    assert r["type_by_user"] == 1
    db.upsert([_row(k, 9999)])                              # the file changed: the guess is redone …
    db.refresh_types()
    assert db.query(stype="Snare")[0]["name"] == "Kick 1.wav"   # … but the user's choice stays
    db.clear_user_type([k])
    assert db.types_for(k, k) == (["Kick"], False)


def test_drone_type():
    from sm.samples.importer.naming import classify
    assert g("Paid/ModeAudio - Eclipse [WAV]/Atomspheric Drones/Following_Drone.wav") == (["Drone"], False)
    assert g("Paid/ModeAudio - Eclipse [WAV]/Dark Drones/Untitled 3.wav") == (["Drone"], False)    # from the folder
    assert g("Paid/V/P/Dark Pad 01.wav") == (["Pad"], False)
    assert "Drone" in st.MUSIC
    assert classify(["Following_Drone.wav"]) == ("DRONES", "")


# ---------------------------------------------------------------- a type per drum voice (1.27, DRUMS-3 since 1.58)
# Nigel, 3 Dec 2026: "I want sample categories for every voice in drum-2 standard." DRUMS-3 replaced it.

def test_every_drums_3_voice_a_sample_can_be_has_a_type():
    """Every voice that names a kind of sample has a type of its own. The three toms share one type on
    purpose — see test below — and so do the four Perc / FX rows, which fill from a kit's own percussion."""
    from sm.patterns import standards as S
    from sm.samples.library import types as T
    want = {"kick": "Kick", "kick2": "Rumble", "snare": "Snare", "rim": "Rim", "clap": "Clap",
            "chat": "Closed hat", "ohat": "Open hat", "shaker": "Shaker", "perc": "Percussion",
            "perc2": "Percussion", "perc3": "Percussion", "perc4": "Percussion",
            "tomh": "Tom", "tomm": "Tom", "toml": "Tom", "crash": "Crash", "ride": "Ride"}
    d3 = S.load()["DRUMS-3"]
    for voice in S.row_names(d3):
        assert voice in want, f"{voice} has no sample type"
        assert want[voice] in T.ALL_TYPES, f"{want[voice]} is not a type"


def test_the_general_buckets_are_kept():
    """Hat, Cymbal and Tom stay as the home for a sample whose name doesn't say which — the role Hat has
    always had. Without them a coarse name would be forced into a specific type it may not belong to."""
    from sm.samples.library import types as T
    for general in ("Hat", "Cymbal", "Tom"):
        assert general in T.ALL_TYPES
        assert general in T.LABELS, "and each says so in the list"


def test_every_type_has_an_id_code_and_a_card_folder():
    from sm.samples.importer import naming
    from sm.samples.library import ids, types as T
    for t in T.ALL_TYPES:
        assert t in ids.CODES, f"{t} has no ID code"
        assert t in naming.TYPE_DIRS, f"{t} has nowhere to go on the card"
    codes = [ids.CODES[t] for t in T.ALL_TYPES]
    assert len(codes) == len(set(codes)), "two types sharing a code would share a numbering run"
    dirs = [naming.TYPE_DIRS[t] for t in T.ALL_TYPES]
    assert len(dirs) == len(set(dirs)), "two types sharing a folder would mix on the card"


def test_the_new_types_are_guessed_from_a_name():
    from sm.samples.library import types as T

    def kind(rel):
        return (T.guess(rel)[0] or ["Unknown"])[0]

    assert kind("Cymbals/CY0756_HBTH_RIDE_ONESHOT_01.wav") == "Ride"
    assert kind("Cymbals/CY0011_909_CRASH.wav") == "Crash"
    assert kind("Perc/PC9121_SHAKER_ONESHOT_01.wav") == "Shaker"
    assert kind("Snares/SN3415_RIM_ONESHOT_01.wav") == "Rim"
    assert kind("Kicks/Sub Kick 02.wav") == "Rumble"
    assert kind("Cymbals/Splash 3.wav") == "Cymbal", "neither crash nor ride stays in the general one"
    assert kind("Toms/TM0047_TOM_ONESHOT_03.wav") == "Tom", "a tom is a tom whatever its pitch"


def test_a_bare_rumble_does_not_hijack_another_drum():
    """Found against the real library: a clap called HBHFT_Clap_Oneshot_Rumble was being typed Rumble, and a
    drone called BriefRumble_Dark_Drone likewise. "Rumble" is a texture word, so only a kick-shaped phrase
    claims the type."""
    from sm.samples.library import types as T

    def kind(rel):
        return (T.guess(rel)[0] or ["Unknown"])[0]

    assert kind("Claps/HBHFT_Clap_Oneshot_Rumble.wav") == "Clap"
    assert kind("Dark Drones/BriefRumble_Dark_Drone.wav") == "Drone"
    assert kind("Kicks/Kick Rumble 1.wav") == "Rumble", "but a rumbling kick is one"


def test_the_rules_version_was_bumped():
    """Every guess is worked out again when this changes, which is what re-types the library. Leaving it
    behind would mean the new types existed and nothing ever moved into them.

    1.28: the version is no longer a number to remember to bump — it is the built-in version plus a print
    of the list in use, so editing the list in Settings › Sample types… re-types the library by itself."""
    from sm.samples.library import types as T, typereg

    assert typereg.RULES_VERSION >= 5
    before = T.version()
    assert before.startswith(f"{typereg.RULES_VERSION}:")

    was = [typereg.copy_of(t) for t in typereg.TYPES]
    try:
        edited = [typereg.copy_of(t) for t in was]
        edited.append(typereg._t("Whistle", "WT", typereg.SOUNDS_GROUP, ["whistle"]))
        typereg.apply(edited)
        assert T.version() != before, "adding a type must re-type the library"
        assert "Whistle" in T.MUSIC and "Whistle" in T.ALL_TYPES
        edited[-1]["words"] = ["whistle", "tin whistle"]
        typereg.apply(edited)
        assert T.version() != before, "changing a type's words must re-type the library too"
    finally:
        typereg.apply(was)
    assert T.version() == before, "and putting the list back must put the version back"


def test_the_left_pane_and_card_lists_follow_the_type_registry():
    """1.27.1: DRUM_FOLDERS and TYPE_FOLDERS were written out by hand and were not updated when 1.27 added
    five types, so those types existed with no list in the left pane and no folder for Sort the card by type
    to put them in. Deriving them from the registry is what stops that happening again."""
    from sm.samples.library import layout, types as T
    assert layout.DRUM_FOLDERS == list(T.DRUMS)
    assert [t for t in T.ALL_TYPES if t not in layout.TYPE_FOLDERS] == []
    assert T.UNKNOWN in layout.TYPE_FOLDERS, "a sample that is none of them still has somewhere to go"
    for t in T.ALL_TYPES:
        assert layout.type_folder([t]) == t, f"{t} would be filed as Unknown"


def test_a_new_type_reaches_the_card_and_the_pane_together():
    """The whole chain for one of the new types, end to end: it is a type, it has a list, a card folder, an
    ID code, and a name routes to it."""
    from sm.samples.importer import naming
    from sm.samples.library import ids, layout, types as T
    for t, folder, code in (("Crash", "SAMPLES/DRUMS/CRASH", "CR"), ("Ride", "SAMPLES/DRUMS/RIDE", "RD"),
                            ("Shaker", "SAMPLES/DRUMS/SHAKER", "SH"), ("Rim", "SAMPLES/DRUMS/RIM", "RM"),
                            ("Rumble", "SAMPLES/DRUMS/RUMBLE", "RU")):
        assert t in T.ALL_TYPES and t in layout.DRUM_FOLDERS
        assert naming.type_dir(t) == folder
        assert ids.CODES[t] == code
        assert layout.type_folder([t]) == t
