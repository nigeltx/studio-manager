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
    assert card.dest_for("Kick", "KK0046 Fun Kick") == M.HOME + "/DRUMS/KICK/KK0046 Fun Kick.wav"
    assert card.dest_for("Bass", "BS0003 Sub").startswith(M.HOME + "/BASS/")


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
    assert rel == M.HOME + "/DRUMS/KICK/KK0046 Fun Kick.wav"
    assert os.path.isfile(card.abs(rel))


def test_sending_leaves_no_half_file_behind(card, tmp_path):
    """It copies beside the destination and renames into place, so a cable pulled mid-copy cannot leave a
    truncated file where the MPC would find and load it."""
    src = wav(str(tmp_path / "src" / "kick.wav"))
    card.send(src, card.dest_for("Kick", "KK0046 Fun Kick"))
    here = os.listdir(os.path.dirname(card.abs(M.HOME + "/DRUMS/KICK/x")))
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
    for bad in ("Expansions/mine.wav", "MPC Documents/Samples/loose.wav", "../outside.wav"):
        with pytest.raises(ValueError, match="outside|never changes"):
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


def test_the_mpcs_own_samples_are_listed_as_factory(card, tmp_path):
    """Nigel, 7 Dec: *the MPC says there are zero on the card*. His card is full of Akai's factory content and
    the first version counted only its own folder, so it read as empty. The layout here is his real one."""
    wav(os.path.join(card.root, "Expansions", "MPC Factory Kits",
                     "Kit-SFM 808 Deep 85_[TrackData]", "RnB-Kik-Deep1 SFM.WAV"))
    wav(os.path.join(card.root, "Expansions", "MPC Factory Kits",
                     "Kit-SFM 808 Deep 85_[TrackData]", "RnB-Snr-Deep2 SFM.WAV"))
    src = wav(str(tmp_path / "src" / "kick.wav"))
    card.send(src, card.dest_for("Kick", "KK0046 Fun Kick"))
    found = card.scan()
    assert len(found) == 3
    assert [f.name for f in card.mine] == ["KK0046 Fun Kick.wav"]
    assert sorted(f.name for f in card.theirs) == ["RnB-Kik-Deep1 SFM.WAV", "RnB-Snr-Deep2 SFM.WAV"]
    assert card.by_sid() == {"KK0046": card.mine[0]}          # a factory file is nobody's copy


def test_the_mpcs_own_samples_can_never_be_removed(card):
    theirs = wav(os.path.join(card.root, "Expansions", "Kit_[TrackData]", "RnB-Kik.WAV"))
    rel = card.scan()[0].rel
    with pytest.raises(ValueError, match="never changes"):
        card.remove(rel)
    assert os.path.isfile(theirs)


def test_windows_and_akai_housekeeping_folders_are_skipped(card):
    for d in ("$RECYCLE.BIN", "System Volume Information", "[Previews]", "Temporary Files"):
        wav(os.path.join(card.root, d, "junk.wav"))
    wav(os.path.join(card.root, "Expansions", "real.wav"))
    assert [f.name for f in card.scan()] == ["real.wav"]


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
    assert to == M.TRASH + "/2026-12-08 100000/DRUMS/KICK/KK0046 Fun Kick.wav"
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


# --------------------------------------------------------------------------------- where it writes
def test_the_app_writes_a_folder_of_its_own_at_the_cards_root(card):
    """Nigel, 7 Dec: *the e: drive is the internal drive, and will fill up if samples are put there. Where is
    the right place to put samples on the sd card?* The internal drive has Akai's fixed layout and about 2 GB
    free; a card has no required layout, so the app uses a folder named to read plainly on the instrument."""
    assert M.HOME == "Samples"                                 # generic, as asked for
    assert card.dest_for("Kick", "KK0046 Fun Kick") == "Samples/DRUMS/KICK/KK0046 Fun Kick.wav"


def test_a_card_set_up_by_an_earlier_version_is_adopted(blank):
    """1.31.0 and 1.31.1 put the marker under MPC\\. Nigel's card already had one."""
    os.makedirs(os.path.join(blank, "MPC", marker.NAME))
    with open(os.path.join(blank, "MPC", marker.NAME, "card.json"), "w", encoding="utf-8") as f:
        f.write('{"card": "abc123"}')
    assert M.is_ours(blank)
    c = M.MpcCard.open(blank)
    assert c.cid == "abc123"
    assert os.path.isfile(c.abs(M.MARKER))                    # moved to where it lives now
    assert not os.path.isfile(os.path.join(blank, "MPC", marker.NAME, "card.json"))


def test_a_claimed_card_with_no_KITS_folder_is_still_found(blank, monkeypatch):
    """1.33.5, from Nigel's E: drive on 9 December 2026.

    `candidates()` used to filter every drive through `deluge_card.find_cards()`, which returns only drives
    carrying BOTH a SAMPLES and a KITS folder - the Deluge card's signature. An MPC card has no KITS folder
    at all. So a claimed, mounted, in-daily-use MPC card was never a candidate and `is_ours` was never asked,
    and Kits' MPC kits… reported "No MPC found". Samples hid it by trying its remembered `mpc_card` first.
    """
    os.makedirs(os.path.join(blank, "Samples"))      # what an MPC card really looks like: no KITS
    os.makedirs(os.path.join(blank, "Expansions"))
    M.claim(blank)
    monkeypatch.setattr(M, "drives", lambda: [blank])
    assert M.candidates() == [blank], "ours, found by our marker rather than by the Deluge's layout"


def test_an_unclaimed_drive_is_offered_only_if_it_looks_like_an_mpc(blank, tmp_path, monkeypatch):
    """The wider scan must not start offering every drive on the PC: claiming is still asked for, and the
    picker should not list the system disk."""
    os.makedirs(os.path.join(blank, "Expansions"))   # looks like an MPC's, never claimed
    plain = str(tmp_path / "plain")
    os.makedirs(plain)
    monkeypatch.setattr(M, "drives", lambda: [plain, blank])
    assert M.candidates() == [blank]
    assert not M.is_ours(blank), "offered to the picker, not treated as ours"
