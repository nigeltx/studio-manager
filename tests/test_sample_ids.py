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
