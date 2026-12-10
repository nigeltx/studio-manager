"""1.19.2: a sample's ID changes when its type changes, and a song card has to follow it.

Nigel, 2 December 2026: *when i rename sample ids, the name is not refreshed on the list, nor is it changed in the
song card*. Two faults: the Samples window kept its own copy of the ID labels after Set type, and a song's sample
line had no identity on it, so nothing could follow a changed ID. Patches solved the same problem in 0.4 by keeping
the patch's sound hash on the sound line (Studio.follow_ids); this is the sample equivalent.
"""
import os

from sm.studio import Studio, open_studio
from tests.conftest import make_studio, seed_libraries


def _studio(tmp_path):
    root = make_studio(str(tmp_path / "Studio"))
    return open_studio(root, *seed_libraries())


def _song(st, sid="PC01", lines=()):
    s = st.new_song("PC", "Night Tide") if sid == "PC01" else st.song(sid)
    for line in lines:
        s.samples().append(dict(line))
    s.save()
    return s


def _retype(sdb, audio, code, num):
    """What Set type does in the end: the sample keeps its audio identity and is given a new ID."""
    sdb.con.execute("UPDATE sid SET code = ?, num = ? WHERE audio = ?", (code, num, audio))
    sdb.con.commit()


def test_stem_strips_the_id_the_card_copy_is_named_after():
    assert Studio._stem("SAMPLES/DRUMS/OPEN HAT/HO0046_FUN_HAT.WAV") == "FUN HAT"
    assert Studio._stem("Paid/V/Fun_Hat.wav") == "FUN HAT"
    assert Studio._stem("Paid/V/Fun Hat.wav") == "FUN HAT"
    assert Studio._stem("") == ""
    # not an ID: two letters and four digits is the shape, and nothing else is stripped
    assert Studio._stem("SAMPLES/MISC/odd one.wav") == "ODD ONE"
    assert Studio._stem("SAMPLES/MISC/808_KICK.WAV") == "808 KICK"


def test_a_line_gets_its_samples_identity(tmp_path):
    st = _studio(tmp_path)
    s = _song(st, lines=[{"id": "HO0046", "path": "SAMPLES/DRUMS/OPEN HAT/HO0046_FUN_HAT.WAV"}])
    assert "audio" not in s.samples()[0]
    st.read_libraries()
    assert s.samples()[0]["audio"] == "a"         # backfilled from the ID, which is still good
    assert s.samples()[0]["id"] == "HO0046"       # and nothing else changed


def test_the_card_follows_a_changed_id(tmp_path):
    st = _studio(tmp_path)
    s = _song(st, lines=[{"id": "HO0046", "path": "SAMPLES/DRUMS/OPEN HAT/HO0046_FUN_HAT.WAV"}])
    st.read_libraries()                            # the line now carries the identity
    _retype(st.sample_db, "a", "KK", 103)          # Set type: Open hat → Kick
    changed = st.read_libraries().follow_sample_ids()
    assert s.samples()[0]["id"] == "KK0103"
    assert s.samples()[0]["audio"] == "a"
    assert ("PC01", "HO0046", "KK0103") in changed or st.sample("KK0103") is not None
    # and it is on disk, not just in memory
    again = open_studio(st.root, st.patch_db, st.sample_db)
    assert again.song("PC01").samples()[0]["id"] == "KK0103"


def test_a_line_from_before_1_19_2_is_followed_by_its_file_name(tmp_path):
    """The hard case Nigel actually has: the type was changed before this release, so the line has no identity and
    its ID is gone from the library. The card's copy is named '<old ID> <the library stem>', so the stem places it."""
    st = _studio(tmp_path)
    s = _song(st, lines=[{"id": "HO0046", "path": "SAMPLES/DRUMS/OPEN HAT/HO0046_FUN_HAT.WAV"}])
    _retype(st.sample_db, "a", "KK", 103)
    st.read_libraries()
    assert s.samples()[0]["id"] == "KK0103"
    assert s.samples()[0]["audio"] == "a"


def test_a_song_copy_is_left_alone(tmp_path):
    """A song copy's ID is the copy's own name (PG04 KK), not a library ID, and it is never in the library."""
    st = _studio(tmp_path)
    s = _song(st, lines=[{"id": "PC01 KK", "path": "SAMPLES/SONGS/PC01/PC01 KK.wav", "from": "HO0046"},
                         {"id": "HO0046", "path": "SAMPLES/DRUMS/OPEN HAT/HO0046_FUN_HAT.WAV"}])
    _retype(st.sample_db, "a", "KK", 103)
    st.read_libraries()
    assert [x["id"] for x in s.samples()] == ["PC01 KK", "KK0103"]
    assert "audio" not in s.samples()[0]
    assert s.samples()[0]["from"] == "HO0046"      # where it came from is history, and stays as it was


def test_an_unknown_sample_is_not_guessed_at(tmp_path):
    st = _studio(tmp_path)
    s = _song(st, lines=[{"id": "", "path": "SAMPLES/MISC/odd one.wav"}])
    st.read_libraries()
    assert s.samples()[0]["id"] == ""              # not in the library: no ID, and none invented
    assert "audio" not in s.samples()[0]


def test_read_deluge_puts_the_identity_on_a_new_line(tmp_path):
    from sm import deluge
    from tests.conftest import SONG_XML
    st = _studio(tmp_path)
    s = _song(st)
    ds = deluge.parse(SONG_XML, "SONGS/PC01.XML", mtime=1764370000)
    deluge.apply(s, ds, st)
    by_id = {x["id"]: x for x in s.samples()}
    assert by_id["HO0046"]["audio"] == "a"
    assert by_id["FX0040"]["audio"] == "b"
    assert "audio" not in by_id[""]                # the one that is in no library has nothing to carry


def test_offer_id_rename_only_covers_the_samples_that_changed(tmp_path, monkeypatch):
    """The card copies are renamed to the new ID through the pending tray; the library original is never touched."""
    from sm.samples.edit.idnames import rename_batch

    class FakeCard:
        def __init__(self, rels):
            self.files = {r.lower(): r for r in rels}

    rels = ["SAMPLES/DRUMS/OPEN HAT/HO0046_FUN_HAT.WAV", "SAMPLES/FX/FX0040_TRANSIENT.WAV"]
    card = FakeCard(rels)
    card_audio = {rels[0].lower(): "a", rels[1].lower(): "b"}
    labels = {"a": "KK0103 Fun Hat", "b": "FX0040 Transient"}
    batch, _note = rename_batch(card, rels, card_audio, labels)
    assert batch is not None
    assert [o for o, _n in batch.moves] == [rels[0]], "only the retyped sample is renamed"
    assert batch.moves[0][1] == "SAMPLES/DRUMS/OPEN HAT/KK0103_FUN_HAT.WAV"


def test_the_library_original_is_never_renamed(tmp_path):
    """Nigel, 2 December 2026: *the library original needs to remain the original name*."""
    st = _studio(tmp_path)
    src = os.path.join(st.root, "Samples", "Paid", "V")
    os.makedirs(src, exist_ok=True)
    open(os.path.join(src, "Fun_Hat.wav"), "wb").close()
    _retype(st.sample_db, "a", "KK", 103)
    st.read_libraries()
    assert os.path.isfile(os.path.join(src, "Fun_Hat.wav"))
    assert st.sample("KK0103")["file"].endswith("Fun_Hat.wav")


# ------------------------------------------------------ 1.43.1: a sample ID is not always four digits
#
# `ids.label` formats with `{num:04d}`, which is a MINIMUM width in Python, so minting the 10,000th sample of
# a type never failed — `PC10000` is written correctly and the file lands correctly. Three places that READ an
# ID back assumed exactly four, and Nigel's Percussion crossed on 10 December 2026: 10,125, with 126 samples
# on seven-character IDs, every one of them from the MPC import. Synth was 1,119 away with twelve packs still
# to come, so this was not going to stay one type's problem.
FIVE = "PC10125"


def test_the_id_itself_was_never_the_problem():
    from sm.samples.library import ids
    assert ids.short("PC", 10125) == FIVE
    assert ids.label("PC", 10125, "Fun Perc") == "PC10125 Fun Perc"
    assert ids.short("PC", 46) == "PC0046", "four is still the minimum, so nothing already minted moves"


def test_a_card_file_named_after_a_five_digit_id_still_gives_it_up():
    """`SAMPLE_ID` with a fixed `\\d{4}` and a separator lookahead matched NOTHING for these — it took the
    first four digits and then found a fifth where it wanted a space — so `deluge.sample_id_for` returned ""
    and the song card's sample line lost its ID."""
    from sm.studio import SAMPLE_ID
    for name, want in ((f"{FIVE} FUN PERC.WAV", FIVE), ("PC9999 FUN PERC.WAV", "PC9999"),
                       ("PC0046_FUN_PERC.WAV", "PC0046"), ("PC123456 FUN PERC.WAV", "PC123456")):
        m = SAMPLE_ID.match(name)
        assert m and m.group(1) == want, name


def test_it_still_refuses_what_is_not_a_sample_id():
    """Widening the digits must not let a song ID, a pattern ID or a song copy in: they all begin with two
    capitals too, and `sample_by_path` would then place a line against the wrong thing entirely."""
    from sm.studio import SAMPLE_ID
    for name in ("PG04 EMBER GATE.WAV",            # a song ID — two digits
                 "PCDR014 DRUMS.XML",              # a pattern ID — letters where the digits go
                 "PC101 FOO.WAV",                  # too few digits to be one
                 "P10125 FOO.WAV",                 # one letter
                 "PC0046X FOO.WAV"):               # digits then a letter, so not an ID either
        assert not SAMPLE_ID.match(name), name


def test_the_stem_of_a_five_digit_card_copy_is_the_library_name(tmp_path):
    """The one that answered WRONGLY rather than failing. `^[A-Z]{2}\\d{4}` stripped `PC1012` off
    `PC10125_FUN_PERC.WAV` and left `5 FUN PERC`, which matches no library file and gives no hint why."""
    st = _studio(tmp_path)
    stem = st._stem(f"{FIVE}_FUN_PERC.WAV")
    assert stem == "FUN PERC", "a five-digit ID must leave the library file's own name behind"
    assert st._stem("PC0046_FUN_PERC.WAV") == "FUN PERC"
    assert st._stem("Fun Perc.wav") == "FUN PERC", "and the library file itself still reduces to the same"


def test_the_samples_window_reads_a_seven_character_id_back():
    """`_sid_of` tested `len(first) == 6`. A five-digit number makes the ID seven characters, so every one of
    them came back "" — Used in said "no song", and a song copy was made with no ID in its name."""
    from sm.samples.ui.main_window import MainWindow

    class Window:                                   # the real method, no Qt: it reads only these two things
        id_labels = {"a": "PC10125 Fun Perc", "b": "KK0046 Fun Kick", "c": "PC9 Short", "d": "Fun Perc"}

    sid_of = MainWindow.__dict__["_sid_of"]
    w = Window()
    assert sid_of(w, {"audio": "a"}) == FIVE
    assert sid_of(w, {"audio": "b"}) == "KK0046"
    assert sid_of(w, {"audio": "c"}) == "", "too short to be an ID"
    assert sid_of(w, {"audio": "d"}) == "", "no ID on the label at all"
    assert sid_of(w, {"sid": FIVE, "audio": "d"}) == FIVE, "a row that carries its own sid still wins"


def test_the_mpc_card_has_no_width_to_outgrow():
    """It was `\\d{3,5}`, which happened to be enough; `{3,}` means there is no second time."""
    from sm.samples.mpc import card as mpccard
    assert mpccard.sid_of("KK10125 Fun Kick.wav") == "KK10125"
    assert mpccard.sid_of("KK999999 Fun Kick.wav") == "KK999999"
    assert mpccard.sid_of("Akai Kick.wav") == ""
