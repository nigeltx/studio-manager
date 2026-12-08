"""The MPC's SD card (1.31): claiming it, what the app will and will not write, and removals that go to trash.

A fake card here is a folder, which is exactly what a real one is once the MPC is in controller mode — there is
no protocol to stand in for, unlike tests/fake_deluge.py and tests/fake_syntakt.py.
"""
from __future__ import annotations

import os

import pytest

from sm import marker
from sm.samples.mpc import card as M


def wav(path: str, data: bytes = b"RIFF\x00\x00\x00\x00WAVEfmt ") -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return path


@pytest.fixture
def blank(tmp_path):
    """A drive with nothing of ours on it."""
    return str(tmp_path / "card")


@pytest.fixture
def card(blank):
    os.makedirs(blank, exist_ok=True)
    M.claim(blank)
    return M.MpcCard.open(blank)


# --------------------------------------------------------------------------------- a drive letter is not proof
def test_an_unclaimed_drive_is_refused(blank):
    """The whole point: controller mode means the letter comes and goes, and Windows reuses letters. A drive is
    ours only once it carries our marker."""
    os.makedirs(blank, exist_ok=True)
    with pytest.raises(ValueError, match="marker"):
        M.MpcCard.open(blank)


def test_a_drive_that_is_not_there_says_so(tmp_path):
    with pytest.raises(FileNotFoundError, match="controller mode"):
        M.MpcCard.open(str(tmp_path / "nope"))


def test_claiming_makes_it_ours(blank):
    os.makedirs(blank, exist_ok=True)
    assert not M.is_ours(blank)
    cid = M.claim(blank)
    assert M.is_ours(blank) and cid
    assert M.MpcCard.open(blank).cid == cid


def test_an_mpcs_own_card_is_recognised_but_still_not_claimed(blank):
    """Akai imposes no layout, so its own folders are a hint for the picker — never permission to write."""
    os.makedirs(os.path.join(blank, "Expansions"))
    assert M.looks_like_mpc(blank) and not M.is_ours(blank)
    with pytest.raises(ValueError):
        M.MpcCard.open(blank)


# --------------------------------------------------------------------------------- where a sample goes
def test_the_layout_is_by_type_and_named_after_the_id(card):
    assert card.dest_for("Kick", "KK0046 Fun Kick") == "MPC/SAMPLES/DRUMS/KICK/KK0046 Fun Kick.wav"
    assert card.dest_for("Bass", "BS0003 Sub").startswith("MPC/SAMPLES/BASS/")


def test_the_name_keeps_its_spaces_unlike_the_deluges(card):
    """The Deluge's card_name truncates and forces uppercase .WAV for the Deluge's sake. The MPC has no such
    limit, and keeping the label readable is what lets the ID be read back off the card."""
    from sm.samples.importer import naming
    assert naming.card_name("KK0046 Fun Kick.wav") != "KK0046 Fun Kick.wav"
    assert card.dest_for("Kick", "KK0046 Fun Kick").endswith("/KK0046 Fun Kick.wav")


def test_a_name_the_filesystem_would_refuse_is_cleaned(card):
    assert M.safe_name('KK01 a/b:c?') == "KK01 a-b-c-"
    assert M.safe_name("") == "SAMPLE" and M.safe_name("   ") == "SAMPLE"


# --------------------------------------------------------------------------------- sending
def test_sending_puts_the_file_where_it_says(card, tmp_path):
    src = wav(str(tmp_path / "src" / "kick.wav"))
    rel = card.send(src, card.dest_for("Kick", "KK0046 Fun Kick"))
    assert rel == "MPC/SAMPLES/DRUMS/KICK/KK0046 Fun Kick.wav"
    assert os.path.isfile(card.abs(rel))


def test_sending_leaves_no_half_file_behind(card, tmp_path):
    """It copies beside the destination and renames into place, so a cable pulled mid-copy cannot leave a
    truncated file where the MPC would find and load it."""
    src = wav(str(tmp_path / "src" / "kick.wav"))
    card.send(src, card.dest_for("Kick", "KK0046 Fun Kick"))
    here = os.listdir(os.path.dirname(card.abs("MPC/SAMPLES/DRUMS/KICK/x")))
    assert here == ["KK0046 Fun Kick.wav"]


def test_sending_twice_keeps_both_unless_told_to_replace(card, tmp_path):
    src = wav(str(tmp_path / "src" / "kick.wav"))
    dest = card.dest_for("Kick", "KK0046 Fun Kick")
    assert card.send(src, dest).endswith("KK0046 Fun Kick.wav")
    assert card.send(src, dest).endswith("KK0046 Fun Kick (2).wav")
    assert card.send(src, dest, replace=True).endswith("KK0046 Fun Kick.wav")


def test_nothing_is_written_outside_the_apps_own_folder(card, tmp_path):
    """The card is also the MPC's own, with Akai's projects and expansions on it. One folder means a stray path
    is caught by a prefix check rather than by care."""
    src = wav(str(tmp_path / "src" / "kick.wav"))
    for bad in ("Expansions/mine.wav", "SAMPLES/loose.wav", "../outside.wav"):
        with pytest.raises(ValueError, match="MPC"):
            card.send(src, bad)


# --------------------------------------------------------------------------------- reading it back
def test_scan_finds_what_was_sent_and_reads_the_id_off_the_name(card, tmp_path):
    src = wav(str(tmp_path / "src" / "kick.wav"))
    card.send(src, card.dest_for("Kick", "KK0046 Fun Kick"))
    card.send(src, card.dest_for("Snare", "SN0012 Tight"))
    found = card.scan()
    assert [f.sid for f in found] == ["KK0046", "SN0012"]
    assert [f.type_rel for f in found] == ["DRUMS/KICK", "DRUMS/SNARE"]   # naming.TYPE_DIRS, from the type registry
    assert set(card.by_sid()) == {"KK0046", "SN0012"}


def test_akais_own_folders_are_never_walked(card, tmp_path):
    wav(os.path.join(card.root, "Expansions", "Akai", "theirs.wav"))
    wav(os.path.join(card.root, "Projects", "mine.wav"))
    src = wav(str(tmp_path / "src" / "kick.wav"))
    card.send(src, card.dest_for("Kick", "KK0046 Fun Kick"))
    assert [f.name for f in card.scan()] == ["KK0046 Fun Kick.wav"]


def test_a_file_with_no_id_is_still_listed(card, tmp_path):
    """Something you put there by hand is on the card and should be visible, just unmatched."""
    wav(card.abs(M.SAMPLES + "/DRUMS/KICK/something.wav"))
    found = card.scan()
    assert len(found) == 1 and found[0].sid == ""
    assert card.by_sid() == {}


def test_the_apps_own_folder_is_not_listed_as_samples(card):
    wav(card.abs(M.SAMPLES + "/" + marker.NAME + "/notes.wav"))
    assert card.scan() == []


# --------------------------------------------------------------------------------- removing
def test_a_removal_goes_to_the_cards_trash(card, tmp_path):
    src = wav(str(tmp_path / "src" / "kick.wav"))
    rel = card.send(src, card.dest_for("Kick", "KK0046 Fun Kick"))
    to = card.remove(rel, stamp="2026-12-08 100000")
    assert to == "MPC/_Studio Manager/Trash/2026-12-08 100000/SAMPLES/DRUMS/KICK/KK0046 Fun Kick.wav"
    assert not os.path.exists(card.abs(rel)) and os.path.isfile(card.abs(to))
    assert card.scan() == []                       # and the trash is not scanned back in


def test_a_removal_can_be_put_back(card, tmp_path):
    src = wav(str(tmp_path / "src" / "kick.wav"))
    rel = card.send(src, card.dest_for("Kick", "KK0046 Fun Kick"))
    to = card.remove(rel)
    assert card.put_back(to) == rel
    assert os.path.isfile(card.abs(rel))


def test_putting_back_never_writes_over_something_there_again(card, tmp_path):
    src = wav(str(tmp_path / "src" / "kick.wav"))
    rel = card.send(src, card.dest_for("Kick", "KK0046 Fun Kick"))
    to = card.remove(rel)
    wav(card.abs(rel), b"a newer one")
    with pytest.raises(FileExistsError, match="there again"):
        card.put_back(to)
    assert open(card.abs(rel), "rb").read() == b"a newer one"


# --------------------------------------------------------------------------------- the folders map back
def test_every_type_folder_on_the_card_maps_back_to_its_type(card):
    """The tree is built from the real type list, so a card folder that doesn't map back to one makes its files
    vanish from the tree — which is exactly what a closed hat did the first time this was drawn."""
    from sm.samples.importer import naming
    back = {v: k for k, v in naming.TYPE_DIRS.items()}
    for t in naming.TYPE_DIRS:
        rel = card.dest_for(t, "KK0001 x")
        f = M.Found(rel=rel, name=os.path.basename(rel))
        assert back.get(f.type_rel) == t, f"{t} -> {f.type_rel} maps back to {back.get(f.type_rel)!r}"
