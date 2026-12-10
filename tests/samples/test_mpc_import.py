"""Get from the MPC (1.32): surveying the drives, reading duplicates once, and the record that stops a round trip.

The fake card here mirrors Nigel's real one, seen over the bridge on 7 December: Akai's content under
Expansions\\MPC Factory Kits\\<name>_[TrackData]\\*.WAV, Splice beside it, and the app's own Samples folder.
"""
from __future__ import annotations

import os
import struct

import pytest

from sm.samples.library import sources as src
from sm.samples.mpc import getmpc as G


def wav(path: str, tone: int = 0, frames: int = 64) -> str:
    """A real WAV, so audio identity means something. `tone` changes the audio, so two files with the same tone
    are duplicates however they are named."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = struct.pack("<h", tone) * frames
    hdr = (b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt "
           + struct.pack("<IHHIIHH", 16, 1, 1, 48000, 96000, 2, 16) + b"data" + struct.pack("<I", len(data)))
    with open(path, "wb") as f:
        f.write(hdr + data)
    return path


class FakeDB:
    def __init__(self, audios=()):
        self._a = set(audios)

    def source_audios(self):
        return set(self._a)


@pytest.fixture
def card(tmp_path):
    """One place, laid out the way his really is."""
    root = str(tmp_path / "F_drive")
    kits = os.path.join(root, "Expansions", "MPC Factory Kits")
    wav(os.path.join(kits, "Kit-SFM 808 Deep 85_[TrackData]", "RnB-Kik-Deep1 SFM.WAV"), tone=1)
    wav(os.path.join(kits, "Kit-SFM 808 Deep 85_[TrackData]", "RnB-Snr-Deep1 SFM.WAV"), tone=2)
    # the same kick again in another kit — Akai shares WAVs between them
    wav(os.path.join(kits, "Kit-SFM 909 Crisp 123_[TrackData]", "RnB-Kik-Deep1 SFM.WAV"), tone=1)
    wav(os.path.join(root, "Splice", "packs", "loop.wav"), tone=3)
    wav(os.path.join(root, "$RECYCLE.BIN", "junk.wav"), tone=9)
    wav(os.path.join(root, "Samples", "DRUMS", "KICK", "KK0046 Fun Kick.wav"), tone=4)   # the app's own
    open(os.path.join(kits, "Kit-SFM 808 Deep 85.xtd"), "wb").write(b"not audio")
    return root


# --------------------------------------------------------------------------------- surveying
def test_survey_groups_by_pack_with_counts_and_sizes(card):
    """Expansions and Splice are containers, not packs, so the plan groups one level inside them — which is
    what lets Akai's own content be told apart from a pack that was bought."""
    got = {s.name: s for s in G.survey([card])}
    assert set(got) == {"Expansions/MPC Factory Kits", "Splice/packs", "Samples/DRUMS"}
    assert got["Expansions/MPC Factory Kits"].files == 3 and got["Expansions/MPC Factory Kits"].bytes > 0
    assert got["Splice/packs"].files == 1


def test_survey_skips_windows_and_akai_housekeeping(card):
    assert "$RECYCLE.BIN" not in {s.name for s in G.survey([card])}


def test_the_apps_own_folder_can_be_left_out(card):
    """Its contents came from the library in the first place, so re-importing them would be a round trip."""
    got = {s.name for s in G.survey([card], skip_under=["Samples"])}
    assert got == {"Expansions/MPC Factory Kits", "Splice/packs"}


def test_a_source_is_guessed_but_the_guess_is_only_a_default(card):
    got = {s.name: s.kind for s in G.survey([card])}
    assert got["Expansions/MPC Factory Kits"] == "Factory"      # grouping deeper is what makes this right
    assert got["Splice/packs"] == "Paid"
    assert G.guess_kind("MPC Factory Kits") == "Factory"
    assert G.guess_kind("Demos and Templates") == "Factory"
    assert G.guess_kind("Some Pack I Bought") == "Paid"


def test_surveying_two_places_keeps_them_apart(card, tmp_path):
    other = str(tmp_path / "E_drive")
    wav(os.path.join(other, "Synths", "a.wav"), tone=7)
    got = G.survey([card, other])
    assert {(os.path.basename(s.place), s.name) for s in got} >= {("E_drive", "Synths"),
                                                                   ("F_drive", "Splice/packs")}


# --------------------------------------------------------------------------------- reading
def test_the_same_audio_in_several_kits_is_kept_once(card):
    """Akai's kits share WAVs. Nine copies of a kick must become one library file, not nine."""
    sources = [s for s in G.survey([card], skip_under=["Samples"])]
    found, dupes = G.find_new(sources, FakeDB(), G.Record())
    assert dupes == 1                                   # the second RnB-Kik-Deep1
    assert sorted(os.path.basename(f.rel) for f in found) == ["RnB-Kik-Deep1 SFM.WAV", "RnB-Snr-Deep1 SFM.WAV",
                                                              "loop.wav"]


def test_anything_already_in_the_library_is_not_read_in_again(card):
    sources = G.survey([card], skip_under=["Samples"])
    mine = src.identity(open(os.path.join(card, "Expansions", "MPC Factory Kits",
                                          "Kit-SFM 808 Deep 85_[TrackData]", "RnB-Snr-Deep1 SFM.WAV"),
                             "rb").read())
    found, dupes = G.find_new(sources, FakeDB({mine}), G.Record())
    assert "RnB-Snr-Deep1 SFM.WAV" not in [os.path.basename(f.rel) for f in found]
    assert dupes == 2


def test_an_unticked_source_is_not_read(card):
    sources = G.survey([card], skip_under=["Samples"])
    for s in sources:
        s.take = s.name.startswith("Splice")
    found, _d = G.find_new(sources, FakeDB(), G.Record())
    assert [os.path.basename(f.rel) for f in found] == ["loop.wav"]


def test_a_non_audio_file_is_never_read(card):
    sources = G.survey([card], skip_under=["Samples"])
    found, _d = G.find_new(sources, FakeDB(), G.Record())
    assert not any(f.rel.endswith(".xtd") for f in found)


# --------------------------------------------------------------------------------- where it lands
def test_factory_keeps_the_devices_own_folder_and_the_rest_go_under_akai():
    f = G.Found(place="F:", rel="Expansions/Kit/a.wav", source="Expansions", kind="Factory", size=1, audio="h")
    assert G.library_rel(f) == os.path.join("Factory", "MPC", "Expansions", "Kit", "a.wav")
    f.kind = "Paid"
    assert G.library_rel(f) == os.path.join("Paid", "Akai", "Expansions", "Kit", "a.wav")


def test_splice_content_lands_under_splice_not_akai():
    """Nigel, 8 December 2026, before re-pointing the MPC's Splice folder at the card. Akai did not sell a
    Splice pack, so filing it under an Akai vendor folder would be a false claim about where it came from."""
    f = G.Found(place="E:\\", rel="Splice/packs/loop.wav", source="Splice/packs", kind="Paid", size=1, audio="h")
    assert G.library_rel(f) == os.path.join("Paid", "Splice", "packs", "loop.wav")
    f.kind = "Free"                                      # Splice gives packs away too
    assert G.library_rel(f) == os.path.join("Free", "Splice", "packs", "loop.wav")


def test_the_vendor_folder_is_never_repeated_inside_itself():
    """The rel already begins with `Splice/`, so a vendor that did not consume it would give
    `Paid\\Splice\\Splice\\packs` — which is what a naive join does."""
    f = G.Found(place="E:\\", rel="Splice/packs/loop.wav", source="Splice/packs", kind="Paid", size=1, audio="h")
    assert G.library_rel(f).count("Splice") == 1


def test_a_vendor_name_as_the_whole_path_is_left_alone():
    """A file called Splice.wav loose at the root is not a vendor folder."""
    f = G.Found(place="E:\\", rel="Splice.wav", source="", kind="Paid", size=1, audio="h")
    assert G.library_rel(f) == os.path.join("Paid", "Akai", "Splice.wav")


# --------------------------------------------------------------------------------- keeping, and the record
def test_keeping_copies_once_and_records_every_card_path(card, tmp_path):
    lib = str(tmp_path / "Samples")
    os.makedirs(lib)
    sources = G.survey([card], skip_under=["Samples"])
    rec = G.Record()
    found, _d = G.find_new(sources, FakeDB(), rec)
    out = G.keep(found, lib, rec, card_root=card)
    assert out["kept"] == 3 and not out["problems"]
    assert os.path.isfile(os.path.join(lib, "Paid", "Splice", "packs", "loop.wav"))
    assert len(rec.lines) == 3
    assert os.path.isfile(G.record_path(lib))
    assert os.path.isfile(os.path.join(card, *G.CARD_RECORD.split("/")))


def test_the_record_is_what_stops_a_round_trip(card, tmp_path):
    """The point of the whole thing: after an import the app knows the MPC already has that audio, so a send
    cannot write a second copy of it onto the same card under an ID name."""
    lib = str(tmp_path / "Samples")
    os.makedirs(lib)
    rec = G.Record()
    found, _d = G.find_new(G.survey([card], skip_under=["Samples"]), FakeDB(), rec)
    G.keep(found, lib, rec, card_root=card)
    again = G.load_record(lib)
    assert again.audios() == {f.audio for f in found}
    # and a second import finds nothing new
    found2, dupes2 = G.find_new(G.survey([card], skip_under=["Samples"]), FakeDB(), again)
    assert found2 == [] and dupes2 == 4


def test_a_file_already_in_the_library_is_left_alone_but_still_recorded(card, tmp_path):
    lib = str(tmp_path / "Samples")
    there = os.path.join(lib, "Paid", "Splice", "packs", "loop.wav")
    wav(there, tone=99)                                  # different bytes, same place
    sources = [s for s in G.survey([card], skip_under=["Samples"]) if s.name.startswith("Splice")]
    for s in sources:
        s.take = True
    rec = G.Record()
    found, _d = G.find_new(sources, FakeDB(), rec)
    out = G.keep(found, lib, rec)
    assert out["kept"] == 0 and len(rec.lines) == 1      # not overwritten, still mapped
    assert open(there, "rb").read()[44:46] == struct.pack("<h", 99)


def test_an_empty_record_file_is_not_an_error(tmp_path):
    assert G.load_record(str(tmp_path)).lines == []


# ------------------------------------------------- 1.43: the pack's identifier decides the tier, not its name
def expansion_xml(folder: str, pid: str, title: str = "", sep: str = "-") -> str:
    """Akai's own manifest, the shape every one of Nigel's twenty-one has."""
    os.makedirs(folder, exist_ok=True)
    p = os.path.join(folder, "Expansion.xml")
    with open(p, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<expansion version="1.0">\n'
                f'    <identifier>{pid}</identifier>\n    <title>{title or pid}</title>\n'
                '    <manufacturer>Akai Professional</manufacturer>\n'
                f'    <separator>{sep}</separator>\n</expansion>\n')
    return p


def _card_with_two_packs(tmp_path):
    """One bundled pack and one bought one, side by side in Expansions — which is Nigel's card exactly, and
    the case the word list cannot get right: fourteen of his came with the instrument, seven were bought, and
    all twenty-one sit in the same folder."""
    place = str(tmp_path / "card")
    bundled = os.path.join(place, "Expansions", "Percussion Tools")
    bought = os.path.join(place, "Expansions", "Techno")
    expansion_xml(bundled, "com.akaipro.mpc.expansion.percussiontools", "Percussion Tools")
    expansion_xml(bought, "com.akaipro.mpc.expansion.techno", "Techno")
    wav(os.path.join(bundled, "Kit_[TrackData]", "a.WAV"), tone=11)
    wav(os.path.join(bought, "Kit_[TrackData]", "b.WAV"), tone=22)
    return place


def test_survey_reads_the_manifest_and_places_each_pack_on_its_own(tmp_path):
    """Driving the real `survey` against real manifests, not handing it a table: the 1.34.2 lesson was that a
    harness which supplies the answer never executes the function that reads the disk."""
    place = _card_with_two_packs(tmp_path)
    kits = str(tmp_path / "Kits")                 # no mpc-packs.json, so mpcsources.DEFAULTS decides
    by_name = {s.name: s.kind for s in G.survey([place], kits_root=kits)}
    assert by_name == {"Expansions/Percussion Tools": "Factory", "Expansions/Techno": "Paid"}


def test_without_a_kits_library_it_falls_back_to_the_word_list(tmp_path):
    """Which is what 1.32 did for every pack — and would have put ten of Nigel's twenty-one in the wrong
    tier, because `expansions` means Paid and fourteen of his came with the instrument."""
    place = _card_with_two_packs(tmp_path)
    by_name = {s.name: s.kind for s in G.survey([place])}
    assert by_name == {"Expansions/Percussion Tools": "Paid", "Expansions/Techno": "Paid"}


def test_a_folder_with_no_manifest_still_gets_the_word_list(tmp_path):
    """A Splice pack, loose files, `MPC Documents` — nothing declares an identifier, so the words are all
    there is, and they still earn their place."""
    place = str(tmp_path / "card")
    wav(os.path.join(place, "Splice", "pack", "x.WAV"), tone=1)
    wav(os.path.join(place, "MPC Factory Kits", "y.WAV"), tone=2)
    kinds = {s.name: s.kind for s in G.survey([place], kits_root=str(tmp_path / "Kits"))}
    assert kinds["Splice/pack"] == "Paid"
    assert kinds["MPC Factory Kits"] == "Factory"


def test_a_declared_pack_nobody_has_placed_is_not_guessed_from_the_table(tmp_path):
    """`mpcsources` never invents an acquisition for an unplaced pack, and this must not either: the miss
    goes to the word list, exactly as a pack with no manifest does."""
    place = str(tmp_path / "card")
    folder = os.path.join(place, "Expansions", "Bought Later")
    expansion_xml(folder, "com.akaipro.mpc.expansion.boughtlater", "Bought Later")
    wav(os.path.join(folder, "z.WAV"), tone=3)
    kits = str(tmp_path / "Kits")
    assert G.placed_kind(place, "Expansions/Bought Later", G.pack_table(kits)) == ""
    assert [s.kind for s in G.survey([place], kits_root=kits)] == ["Paid"]


def test_the_file_a_user_edited_reaches_the_samples_import_too(tmp_path):
    """One decision, two sections. `mpc-packs.json` is what makes overriding the research cheap, so it has to
    be the Samples import's answer as much as the Kits one."""
    from sm.kits.library import mpcsources
    place = _card_with_two_packs(tmp_path)
    kits = str(tmp_path / "Kits")
    mpcsources.save(kits, {"com.akaipro.mpc.expansion.percussiontools": "paid"})
    by_name = {s.name: s.kind for s in G.survey([place], kits_root=kits)}
    assert by_name["Expansions/Percussion Tools"] == "Paid"


def test_a_factory_pack_lands_under_factory_mpc_and_a_bought_one_under_its_vendor(tmp_path):
    """The tier is not cosmetic: it decides the library path, so getting it wrong files Akai's own content as
    something Nigel bought."""
    place = _card_with_two_packs(tmp_path)
    kits = str(tmp_path / "Kits")
    sources = G.survey([place], kits_root=kits)
    found, _ = G.find_new(sources, FakeDB(), G.Record())
    where = {os.path.basename(f.rel): G.library_rel(f) for f in found}
    assert where["a.WAV"].startswith(os.path.join("Factory", "MPC"))
    assert where["b.WAV"].startswith(os.path.join("Paid", "Akai"))
