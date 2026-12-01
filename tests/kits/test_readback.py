"""Grab a pattern off the Syntakt as a kit (1.17, Nigel 1 Dec 2026: "I need the ability to make a pattern on
the Syntakt and grab it as a kit").

The test that matters is the same one the writing side has, run backwards: read the two kit dumps from Nigel's
own Syntakt and check the machines and values that come out are the ones he built.
"""
from __future__ import annotations

import os

import pytest

from sm.kits.library import kits as K
from sm.kits.library import recipe as R

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A01 = open(os.path.join(HERE, "data", "syntakt_a01_kit.syx"), "rb").read()
A05 = open(os.path.join(HERE, "data", "syntakt_a05_kit.syx"), "rb").read()
PATTERN = open(os.path.join(HERE, "data", "syntakt_pattern_68.syx"), "rb").read()


def kit_of(tmp_path, slot):
    root = str(tmp_path / "Kits")
    K.seed(root)
    return next(k for k in K.scan(root) if k.slot == slot)


@pytest.mark.parametrize("slot, dump", [("A01", A01), ("A05", A05)])
def test_reading_back_gives_the_kit_nigel_built(tmp_path, slot, dump):
    """Every machine, and every value the app knows for it, comes back as the kit says it should be."""
    kit = kit_of(tmp_path, slot)
    payload = K.unpack7(dump[10:-5])[:K.KIT_LEN]
    tracks, notes = R.read_tracks(payload)
    assert len(tracks) == 12
    got = {t["track"]: t for t in tracks}
    wrong = []
    for t in kit.tracks:
        n = t["track"]
        assert got[n]["machine"].upper() == t["machine"].upper(), f"{slot} track {n} machine"
        for name, v in (t["values"] or {}).items():
            if R.place(t["machine"], name) and isinstance(v, (int, float)) and name in got[n]["values"]:
                if got[n]["values"][name] != v:
                    wrong.append(f"{slot} t{n} {t['machine']} {name}: read {got[n]['values'][name]}, kit says {v}")
    assert not wrong, "\n".join(wrong)


def test_what_is_read_can_be_written_straight_back(tmp_path):
    """A kit grabbed off the Syntakt must be a kit the app can send again — the whole point of grabbing one."""
    payload = K.unpack7(A01[10:-5])[:K.KIT_LEN]
    tracks, _ = R.read_tracks(payload)
    grabbed = K.Kit("H01", "Grabbed", "", tracks=tracks)
    out, notes = R.build(K.unpack7(PATTERN[10:-5]), grabbed)
    built = K.kit_payload(K.rebuild(PATTERN, out, K.SEND_ID))
    for t in tracks:
        at = K.KIT_BEFORE_MARK + K.SOUND_LEN * (t["track"] - 1)
        assert built[at + R.MACHINE_BYTE] == payload[at + R.MACHINE_BYTE], f"track {t['track']} machine"
        for name in t["values"]:
            p = R.place(t["machine"], name)
            if p:
                assert built[at + p[0]] == payload[at + p[0]], f"track {t['track']} {name}"


def test_a_machine_the_table_does_not_cover_is_flagged_not_guessed():
    """CP Classic, HH Lab and SY Chip: the machine is recorded, the values are not invented, and it says so."""
    payload = bytearray(K.unpack7(A01[10:-5])[:K.KIT_LEN])
    at = K.KIT_BEFORE_MARK                                   # track 1
    payload[at + R.MACHINE_BYTE] = R.CODE["CP CLASSIC"]
    tracks, notes = R.read_tracks(bytes(payload))
    assert tracks[0]["machine"] == "CP Classic" and tracks[0]["values"] == {}
    assert "values not read" in tracks[0]["you"]
    assert any("track 1" in n and "CP Classic" in n for n in notes)
    assert tracks[1]["values"]                                # the other tracks are read as usual


def test_a_machine_number_the_app_has_never_seen():
    payload = bytearray(K.unpack7(A01[10:-5])[:K.KIT_LEN])
    payload[K.KIT_BEFORE_MARK + R.MACHINE_BYTE] = 200
    tracks, notes = R.read_tracks(bytes(payload))
    assert tracks[0]["machine"] == "" and any("isn't one this app knows" in n for n in notes)


def test_what_changed_is_said_in_words(tmp_path):
    kit = kit_of(tmp_path, "A01")
    tracks, _ = R.read_tracks(K.unpack7(A05[10:-5])[:K.KIT_LEN])
    words = R.differences(kit.tracks, tracks)
    assert words and any("→" in w for w in words)
    same = R.differences(tracks, tracks)
    assert same == []                                        # nothing changed says nothing


def test_reading_a_whole_pattern_finds_its_kit():
    """A pattern dump holds its kit inside it, so grabbing works from either."""
    tracks, _ = R.read_tracks(K.unpack7(PATTERN[10:-5]))
    assert len(tracks) == 12 and all(t["machine"] for t in tracks)
