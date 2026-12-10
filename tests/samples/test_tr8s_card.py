"""The TR-8S's SD card (1.45), the fourth Samples target.

Nigel, 10 December 2026, the day it arrived: *i also want to manage patches, kits, and samples*, and then
*i don't want to change anything on the tr-8s if i can avoid it* and *It has a storage mode by holding shift
before i plug the usb cable into the computer*.

What is worth testing here is all in the differences from the MPC's card, because the shape is the same:
Roland's layout is proof rather than a hint, there is only one level of folders, the app's own folder has to
sit outside the one the instrument reads, and 256 files is a real ceiling.
"""
from __future__ import annotations

import os
import struct

import pytest

from sm.samples.importer import naming
from sm.samples.tr8s import card as T


def wav(path: str, tone: int = 1, frames: int = 64) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    d = struct.pack("<h", tone) * frames
    h = (b"RIFF" + struct.pack("<I", 36 + len(d)) + b"WAVEfmt "
         + struct.pack("<IHHIIHH", 16, 1, 1, 44100, 88200, 2, 16) + b"data" + struct.pack("<I", len(d)))
    with open(path, "wb") as f:
        f.write(h + d)
    return path


@pytest.fixture
def card(tmp_path):
    """A card the TR-8S has formatted, claimed by the app."""
    root = str(tmp_path / "card")
    os.makedirs(os.path.join(root, *T.SAMPLES.split("/")), exist_ok=True)
    os.makedirs(os.path.join(root, "ROLAND", "TR-8S", "BACKUP"), exist_ok=True)
    T.claim(root)
    return T.Tr8sCard.open(root)


# ---------------------------------------------------------------- the layout the instrument imposes
def test_the_app_folder_sits_outside_the_one_the_instrument_reads():
    """The TR-8S reads one level down from SAMPLE and no further, so anything placed in there is offered on
    the machine as a folder of samples to import. A Trash or a marker folder in there would show up as sounds,
    which is why everything of ours is beside SAMPLE rather than inside it."""
    assert not T.APPDIR.startswith(T.SAMPLES)
    assert not T.TRASH.startswith(T.SAMPLES)
    assert not T.MARKER.startswith(T.SAMPLES)
    assert T.APPDIR.startswith(T.ROOT) and T.SAMPLES.startswith(T.ROOT)


def test_every_type_folder_flattens_to_a_distinct_name():
    """**The one that would bite silently.** The library files a sample under `DRUMS/KICK`; this card can only
    hold one level, so the last segment is what is used. That is lossless only while every leaf is distinct —
    a type added later whose leaf collided with another's would merge two types into one folder here, with
    nothing to say so. If this fails, give the new type a leaf of its own rather than relaxing the test."""
    leaves = [v.split("/")[-1] for v in naming.TYPE_DIRS.values()]
    assert len(set(leaves)) == len(leaves), "two sample types would share a folder on the TR-8S"
    assert len(leaves) >= 41


def test_a_type_folder_is_one_segment():
    for name in ("Kick", "Closed hat", "Bass", "Vocal", "Double bass", "Unknown", "nothing like a type"):
        assert "/" not in T.type_folder(name), name
    assert T.type_folder("Kick") == "KICK"
    assert T.type_folder(None) == "UNKNOWN"


def test_a_sample_lands_one_level_under_sample(card):
    rel = card.dest_for("Kick", "KK0046 Fun Kick")
    assert rel == T.SAMPLES + "/KICK/KK0046 Fun Kick.wav"
    assert rel[len(T.SAMPLES) + 1:].count("/") == 1, "one folder, then the file"


# ---------------------------------------------------------------- what counts as a TR-8S card
def test_rolands_own_layout_is_the_proof(tmp_path):
    """`looks_like_mpc` is a hint because Akai impose no layout. This is evidence: Roland require the card to
    be formatted by the TR-8S, and that is what creates this path."""
    root = str(tmp_path / "x")
    os.makedirs(root)
    assert not T.looks_like_tr8s(root)
    os.makedirs(os.path.join(root, *T.SAMPLES.split("/")))
    assert T.looks_like_tr8s(root)


def test_claiming_is_still_asked_for(tmp_path):
    """What the drive is and whether we may write to it are different questions, so a card the TR-8S formatted
    is still not one the app will write to until it has been set up."""
    root = str(tmp_path / "x")
    os.makedirs(os.path.join(root, *T.SAMPLES.split("/")))
    assert T.looks_like_tr8s(root) and not T.is_ours(root)
    with pytest.raises(ValueError):
        T.Tr8sCard.open(root)
    T.claim(root)
    assert T.is_ours(root) and T.Tr8sCard.open(root).root == root


def test_a_drive_that_is_not_a_tr8s_card_is_never_claimed(tmp_path):
    root = str(tmp_path / "phone")
    os.makedirs(os.path.join(root, "DCIM"))
    with pytest.raises(ValueError):
        T.claim(root)


def test_a_missing_card_says_how_to_mount_it(tmp_path):
    """Storage mode is a deliberate reboot, so the card being absent is the ordinary case, not a fault."""
    with pytest.raises(FileNotFoundError) as e:
        T.Tr8sCard.open(str(tmp_path / "nope"))
    assert "SHIFT" in str(e.value) and "storage mode" in str(e.value)


# ---------------------------------------------------------------- writing, and what it refuses
def test_nothing_is_written_outside_the_sample_folder(card, tmp_path):
    """The card also holds the TR-8S's own BACKUP data and system files. One prefix check bounds every write,
    the same way everything the app writes on the MPC's card lives under one folder."""
    src = wav(str(tmp_path / "s.wav"))
    for bad in ("ROLAND/TR-8S/BACKUP/x.wav", "x.wav", "ROLAND/TR-8S/SAMPLEX/x.wav"):
        with pytest.raises(ValueError):
            card.send(src, bad)
        with pytest.raises(ValueError):
            card.remove(bad)


def test_a_removal_goes_to_a_trash_the_instrument_cannot_see(card, tmp_path):
    src = wav(str(tmp_path / "s.wav"))
    rel = card.send(src, card.dest_for("Kick", "KK0046 Fun Kick"))
    gone = card.remove(rel)
    assert gone.startswith(T.TRASH) and not gone.startswith(T.SAMPLES)
    assert not os.path.exists(card.abs(rel)) and os.path.isfile(card.abs(gone))
    assert card.put_back(gone) == rel and os.path.isfile(card.abs(rel))


def test_undo_never_writes_over_something_that_is_there_again(card, tmp_path):
    """The newer file wins, as in `sm/deletion.py` and on the Deluge's card."""
    src = wav(str(tmp_path / "s.wav"))
    rel = card.send(src, card.dest_for("Kick", "KK0046 Fun Kick"))
    gone = card.remove(rel)
    wav(card.abs(rel), tone=99)
    assert card.put_back(gone) == "", "a file is back under that name, so the trashed one stays put"


def test_a_half_copy_is_never_left_where_the_instrument_would_import_it(card, tmp_path):
    """`send` writes beside the destination and renames into place, so a cable pulled mid-copy leaves nothing
    the TR-8S would try to read — the card is only ever mounted while it is plugged in."""
    import inspect
    src = inspect.getsource(T.Tr8sCard.send)
    assert ".smtmp" in src and "os.replace" in src
    s = wav(str(tmp_path / "s.wav"))
    rel = card.send(s, card.dest_for("Snare", "SN0001 Snap"))
    assert os.path.isfile(card.abs(rel))
    assert not any(n.endswith(".smtmp") for n in os.listdir(os.path.dirname(card.abs(rel))))


# ---------------------------------------------------------------- reading the card back
def test_the_id_is_read_back_off_the_file_name(card, tmp_path):
    """Matched by the ID in the name, never by hashing the card — the same choice as the MPC's, and the reason
    `safe_name` keeps the label readable."""
    src = wav(str(tmp_path / "s.wav"))
    card.send(src, card.dest_for("Kick", "KK0046 Fun Kick"))
    card.scan()
    assert [f.sid for f in card.mine] == ["KK0046"]
    assert card.by_sid()["KK0046"].type_rel == "KICK"


def test_a_sample_put_there_by_hand_is_listed_but_never_touched(card, tmp_path):
    """A card full of sounds imported by hand must not read as empty — that was 1.31.2 on the MPC. They are
    listed as factory, which here means the same as in the library: shown, never written to, never removed."""
    wav(card.abs(T.SAMPLES + "/MY STUFF/hand.wav"), tone=5)
    card.scan()
    assert [f.name for f in card.theirs] == ["hand.wav"]
    assert card.mine == []


def test_the_app_own_folder_is_not_listed_as_samples(card, tmp_path):
    """Our Trash holds WAVs, and it is on the card. It must never appear as content."""
    src = wav(str(tmp_path / "s.wav"))
    rel = card.send(src, card.dest_for("Kick", "KK0046 Fun Kick"))
    card.remove(rel)
    card.scan()
    assert card.found == [], "the trashed file is in our own folder and is not card content"


# ---------------------------------------------------------------- Roland's ceiling
def test_a_folder_holds_256_files_and_the_app_checks_before_sending(card, tmp_path):
    """Roland's limit, and the instrument simply does not see the rest — so a send that would cross it has to
    be caught here rather than discovered on the machine."""
    assert T.MAX_PER_FOLDER == 256
    d = card.abs(T.SAMPLES + "/KICK")
    os.makedirs(d, exist_ok=True)
    for i in range(255):
        wav(os.path.join(d, f"KK{i:04d} x.wav"))
    assert card.count_in("KICK") == 255
    assert card.room_in("KICK") and not card.room_in("KICK", adding=2)


def test_only_what_the_tr8s_reads_counts_as_audio():
    """Roland: WAV and AIFF. The library also holds FLAC, which this card has no use for."""
    assert ".wav" in T.AUDIO and ".aiff" in T.AUDIO and ".flac" not in T.AUDIO
