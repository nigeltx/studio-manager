"""1.63: kits Nigel builds himself for the MPC (spec section 31). Every test writes through the real blank the
MPC saved (sm/data/mpc-blank-drum.xpm) and real WAVs, because a fake program is the 1.42 trap: it tests only
the error path once the code reads what it writes."""
from __future__ import annotations

import gzip
import json
import os

import numpy as np
import pytest
import soundfile as sf

from sm.kits.library import layout as L
from sm.kits.library import mpcbuild as B
from sm.kits.library import mpcmove


def wav(path: str, frames: int = 4410, rate: int = 44100, channels: int = 1) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    sf.write(path, np.zeros((frames, channels), dtype=np.float32) + 0.1, rate)
    return path


@pytest.fixture
def lib(tmp_path):
    root = str(tmp_path / "Kits")
    L.make_library(root)
    return root


@pytest.fixture
def samples(tmp_path):
    d = tmp_path / "lib"
    return {v: wav(str(d / f"{v}.wav"), frames=1000 + i) for i, (_i, _l, v, _n) in enumerate(B.PADS)}


def full(samples) -> dict:
    return {i: B.Pad(source=samples[v], label=f"KK{1000 + i} {v}") for i, _l, v, _n in B.PADS}


def card(tmp_path) -> str:
    c = os.path.join(str(tmp_path), "card")
    os.makedirs(os.path.join(c, "Samples", "_Studio Manager"))
    with open(os.path.join(c, "Samples", "_Studio Manager", "card.json"), "w") as fh:
        fh.write("{}")
    return c


# ------------------------------------------------------------------------------------------------ the blank
def test_the_blank_ships_and_is_the_mpcs_own_empty_drum_program():
    head, doc = B.load(B.blank_path())
    assert head.startswith("ACVS\n") and "\nSerialisableProgramData\njson\n" in head
    d = doc["data"]
    assert d["type"] == 0 and d["samples"] == [] and len(d["drum"]["instruments"]) == 128
    notes = d["padNoteMap"]["noteForPad"]
    assert [notes[f"value{i}"] for i in range(17)] == [n for _i, _l, _v, n in B.PADS], \
        "Akai's chromatic default IS DRUMS-3, which is why the builder never touches the map"


def test_the_pads_are_drums3s_seventeen():
    from sm.patterns import standards as S
    places = S.STANDARDS["DRUMS-3"]["places"] if hasattr(S, "STANDARDS") else None
    for i, _lab, voice, note in B.PADS:
        assert note == 36 + i
        if places:
            assert places[voice] == note


def test_re_serialising_the_blank_changes_no_value():
    """Bench check 37's measurement, held: the dump differs from Akai's text only in float spelling."""
    raw = gzip.open(B.blank_path(), "rb").read().decode()
    body = raw[raw.index("\n{") + 1:]
    assert json.loads(json.dumps(json.loads(body), indent=4)) == json.loads(body)


# ------------------------------------------------------------------------------------------------ building
def test_a_built_kit_reads_back_with_every_setting(lib, samples):
    pads = full(samples)
    pads[1].db, pads[2].tune, pads[2].fine, pads[16].pan = -12.0, 5, 30, 0.0
    pads[2].choke = pads[3].choke = 1
    prog = B.program_for(lib, "user", "Night Drive", genre_code="PG")
    assert os.path.basename(prog) == "PGMP001 Night Drive.xpm"
    B.save(prog, "PGMP001 Night Drive", pads)
    back = B.read_pads(prog)
    for i, _l, v, _n in B.PADS:
        assert back[i].file == f"KK{1000 + i} {v}.wav"
        assert os.path.isfile(os.path.join(B.data_dir(prog), back[i].file))
    assert back[1].db == -12.0 and back[0].db == B.AKAI_DEFAULT_DB
    assert (back[2].tune, back[2].fine, back[2].choke, back[3].choke) == (5, 30, 1, 1)
    assert back[16].pan == 0.0
    _h, doc = B.load(prog)
    assert doc["data"]["name"] == "PGMP001 Night Drive"
    lay = doc["data"]["drum"]["instruments"][0]["layersv"][0]
    assert lay["sliceIndex"] == 128 and lay["sliceInfo"]["End"] == 1000 - 1, "frames - 1, as Akai's saves"
    assert {s["path"] for s in doc["data"]["samples"]} == {p.file for p in back.values()}
    assert abs(doc["data"]["drum"]["instruments"][1]["mixable"]["volume"] - 10 ** (-12 / 20)) < 1e-9


def test_a_full_kit_is_what_the_kits_own_drums3_check_calls_drums3(lib, samples):
    from sm.kits.library import mpcnorm
    pads = {}
    names = {"kick": "Kick", "snare": "Snare", "chat": "Closed hat", "ohat": "Open hat", "rim": "Rim",
             "clap": "Clap", "ride": "Ride", "crash": "Crash", "shaker": "Shaker", "toml": "Low tom",
             "tomm": "Mid tom", "tomh": "High tom", "perc": "Conga", "perc2": "Cowbell", "perc3": "Claves",
             "perc4": "Tambourine", "kick2": "Sub kick"}
    for i, _l, v, _n in B.PADS:
        pads[i] = B.Pad(source=samples[v], label=names[v])
    prog = B.program_for(lib, "user", "Check", genre_code="PG")
    B.save(prog, os.path.splitext(os.path.basename(prog))[0], pads)
    assert mpcnorm.program_name(prog) == os.path.splitext(os.path.basename(prog))[0]
    assert mpcmove.is_drums3_layout(prog)


def test_editing_keeps_what_the_mpc_set_and_archives_a_replaced_sample(lib, samples, tmp_path):
    prog = B.program_for(lib, "user", "Edit Me", genre_code="PG")
    B.save(prog, "PGMP001 Edit Me", full(samples))
    head, doc = B.load(prog)                           # something done on the MPC the builder never sets
    doc["data"]["drum"]["instruments"][0]["synthSection"]["filterType"] = 7
    doc["data"]["drum"]["instruments"][0]["layersv"][1]["sampleName"] = "layer two"
    doc["data"]["drum"]["instruments"][0]["layersv"][1]["sampleFile"] = "KK1000 kick.wav"
    B.dump(prog, head, doc)
    pads = B.read_pads(prog)
    pads[5] = B.Pad(source=wav(str(tmp_path / "x" / "new clap.wav")), label="CP0099 New Clap")
    pads[1].db = -6.0
    gone = B.save(prog, "PGMP001 Edit Me", pads)
    _h, doc = B.load(prog)
    ins = doc["data"]["drum"]["instruments"]
    assert ins[0]["synthSection"]["filterType"] == 7, "an edit only touches what it sets"
    assert ins[0]["layersv"][1]["sampleFile"] == "KK1000 kick.wav"
    assert ins[5]["layersv"][0]["sampleFile"] == "CP0099 New Clap.wav"
    assert gone == ["KK1005 clap.wav"]
    arch = os.path.join(os.path.dirname(prog), B.ARCHIVE)
    assert any("KK1005 clap.wav" in fs for _r, _d, fs in os.walk(arch)), "moved, never deleted"


def test_an_empty_pad_plays_nothing(lib, samples):
    prog = B.program_for(lib, "user", "Sparse", genre_code="PG")
    B.save(prog, "PGMP001 Sparse", {0: B.Pad(source=samples["kick"], label="KK1 Kick")})
    back = B.read_pads(prog)
    assert back[0].file and not back[5].file
    _h, doc = B.load(prog)
    assert doc["data"]["drum"]["instruments"][5]["layersv"][0]["sliceIndex"] == 129


def test_a_non_wav_sample_is_converted(lib, tmp_path):
    src = str(tmp_path / "a.flac")
    sf.write(src, np.zeros((500, 2), dtype=np.float32), 48000)
    prog = B.program_for(lib, "user", "Flac", genre_code="PG")
    B.save(prog, "PGMP001 Flac", {0: B.Pad(source=src, label="KK7 Flac Kick")})
    f = os.path.join(B.data_dir(prog), "KK7 Flac Kick.wav")
    assert sf.info(f).format == "WAV" and sf.info(f).frames == 500


# ------------------------------------------------------------------------------------------------ names and IDs
def test_ids_never_reuse_a_number_an_akai_kit_has(lib, samples):
    from sm.kits.library import mpcrecord
    rec = mpcrecord.Record(lib)
    rec.entries["p/x"] = {"name": "PGMP004 Akai Kit.xtd", "id": "PGMP004"}
    rec.save()
    assert B.next_id(lib, "PG") == "PGMP005"
    assert B.next_id(lib, "PG") == "PGMP006", "a number handed out is remembered even before a kit is saved"


def test_a_song_kit_is_named_for_its_song_and_filed_under_it(lib, samples):
    prog = B.program_for(lib, "songs", "Ember Kit", song="PG04", song_label="PG04 Ember Gate")
    assert prog.endswith(os.path.join("MPC", "Songs", "PG04 Ember Gate", "PG04 Ember Kit.xpm"))
    B.save(prog, "PG04 Ember Kit", full(samples))
    b = B.scan(lib)[0]
    assert (b.kind, b.song, b.kid, b.code) == ("songs", "PG04", "", "PG")
    with pytest.raises(B.BuildError):
        B.program_for(lib, "songs", "Ember Kit", song="PG04", song_label="PG04 Ember Gate")


def test_a_kit_renamed_with_its_song_keeps_its_record(lib, samples):
    """regenre moves the whole song folder and renames what is in it; the record follows by fingerprint."""
    prog = B.program_for(lib, "songs", "Kit", song="PG04", song_label="PG04 Ember Gate")
    B.save(prog, "PG04 Kit", full(samples))
    B.remember(lib, prog, B.read_pads(prog))
    B.send(lib, B.scan(lib)[0], card(os.path.dirname(lib)))
    songs = L.songs_dir(lib, "mpc")
    os.rename(os.path.join(songs, "PG04 Ember Gate"), os.path.join(songs, "PT05 Ember Gate"))
    d = os.path.join(songs, "PT05 Ember Gate")
    os.rename(os.path.join(d, "PG04 Kit.xpm"), os.path.join(d, "PT05 Kit.xpm"))
    os.rename(os.path.join(d, "PG04 Kit" + B.DATA), os.path.join(d, "PT05 Kit" + B.DATA))
    b = B.scan(lib)[0]
    assert b.name == "PT05 Kit" and b.entry.get("sync"), "found by what it is, not by its old name"
    assert "PT05 Kit" in B.load_record(lib) and "PG04 Kit" not in B.load_record(lib)


# ------------------------------------------------------------------------------------------------ sync
def test_send_writes_both_halves_and_trashes_what_was_there(lib, samples, tmp_path):
    c = card(tmp_path)
    prog = B.program_for(lib, "user", "Send", genre_code="PG")
    B.save(prog, "PGMP001 Send", full(samples))
    B.send(lib, B.scan(lib)[0], c)
    there = os.path.join(c, "Kits", "PGMP001 Send.xpm")
    assert os.path.isfile(there) and os.path.isdir(os.path.join(c, "Kits", "PGMP001 Send" + B.DATA))
    assert not [f for f in os.listdir(os.path.join(c, "Kits")) if f.endswith(".~sm")]
    B.send(lib, B.scan(lib)[0], c)
    trashed = [r for r, _d, fs in os.walk(os.path.join(c, "SM_TRASH")) if "PGMP001 Send.xpm" in fs]
    assert trashed, "the card's old copy went to the trash, never written over"


def test_send_refuses_a_drive_without_the_marker(lib, samples, tmp_path):
    prog = B.program_for(lib, "user", "No Card", genre_code="PG")
    B.save(prog, "PGMP001 No Card", full(samples))
    with pytest.raises(B.BuildError):
        B.send(lib, B.scan(lib)[0], str(tmp_path))


def test_sync_tells_which_side_moved(lib, samples, tmp_path):
    c = card(tmp_path)
    places = lambda: [("card", os.path.join(c, "Kits"))]    # noqa: E731
    prog = B.program_for(lib, "user", "Both", genre_code="PG")
    B.save(prog, "PGMP001 Both", full(samples))
    assert B.plan_sync(lib, places())[0].state == "not-sent"
    B.send(lib, B.scan(lib)[0], c)
    assert B.plan_sync(lib, places())[0].state == "in-step"
    pads = B.read_pads(prog); pads[0].db = -1.0
    B.save(prog, "PGMP001 Both", pads)
    assert B.plan_sync(lib, places())[0].state == "send"
    on_card = os.path.join(c, "Kits", "PGMP001 Both.xpm")
    h, doc = B.load(on_card)
    doc["data"]["drum"]["instruments"][3]["mixable"]["pan"] = 0.2
    B.dump(on_card, h, doc)
    line = B.plan_sync(lib, places())[0]
    assert line.state == "choose" and line.pick.path == on_card, "both changed: nothing chosen for him"


def test_get_from_mpc_archives_the_library_copy_and_reads_from_the_internal_drive(lib, samples, tmp_path):
    c = card(tmp_path)
    prog = B.program_for(lib, "user", "Round Trip", genre_code="PG")
    B.save(prog, "PGMP001 Round Trip", full(samples))
    B.send(lib, B.scan(lib)[0], c)
    internal = str(tmp_path / "F" / "MPC Documents" / "Programs")
    os.makedirs(internal)
    saved = B._copy_pair(os.path.join(c, "Kits", "PGMP001 Round Trip.xpm"), internal, "PGMP001 Round Trip-2")
    h, doc = B.load(saved)
    doc["data"]["drum"]["instruments"][0]["mixable"]["pan"] = 0.9
    B.dump(saved, h, doc)
    places = [("card", os.path.join(c, "Kits")), ("internal", internal)]
    line = B.plan_sync(lib, places)[0]
    assert line.state == "get" and line.pick.where == "internal", "the -2 suffix is the MPC's, not a new kit"
    before = os.listdir(internal)
    B.take_in(lib, line.built, line.pick.path)
    assert os.listdir(internal) == before, "the internal drive is read, never written"
    assert B.read_pads(prog)[0].pan == 0.9
    _h, doc = B.load(prog)
    assert doc["data"]["name"] == "PGMP001 Round Trip"
    assert os.path.isdir(os.path.join(os.path.dirname(prog), B.ARCHIVE))
    assert B.plan_sync(lib, places)[0].state == "send", "the card still holds the old copy"


def test_a_kit_built_on_the_mpc_for_a_song_is_offered_in(lib, samples, tmp_path):
    c = card(tmp_path)
    mine = B.program_for(lib, "user", "Seed", genre_code="PG")
    B.save(mine, "PGMP001 Seed", full(samples))
    B._copy_pair(mine, os.path.join(c, "Kits"), "PG04 Made On MPC")
    B._copy_pair(mine, os.path.join(c, "Kits"), "Not a song kit")
    lines = B.plan_sync(lib, [("card", os.path.join(c, "Kits"))], songs=[("PG04", "PG04 Ember Gate")])
    taken = [x for x in lines if x.state == "take-in"]
    assert [x.name for x in taken] == ["PG04 Made On MPC"]


def test_the_card_walks_leave_the_built_kits_alone(lib, samples, tmp_path):
    from sm.kits.library import mpcnorm
    from sm.samples.mpc import card as mpccard
    c = card(tmp_path)
    prog = B.program_for(lib, "user", "Hidden", genre_code="PG")
    B.save(prog, "PGMP001 Hidden", full(samples))
    B.send(lib, B.scan(lib)[0], c)
    assert mpcnorm.find_programs(c) == [], "not Akai's kits to normalize"
    found = mpccard.MpcCard(c).scan()
    assert not [f for f in found if f.rel.startswith("Kits/")], "not the MPC's factory samples"


def test_render_applies_level_pan_and_tune():
    data = np.ones((1000, 1), dtype=np.float32) * 0.5
    out = B.render(data, 44100, B.Pad(tune=12, pan=0.0, db=B.AKAI_DEFAULT_DB))
    assert out.shape[1] == 2 and abs(len(out) - 500) <= 1, "an octave up is half as long"
    assert out[:, 1].max() < 1e-6 and out[:, 0].max() > 0.5, "hard left"
