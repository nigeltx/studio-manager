"""Delete what you made (1.30): the locks, the trash, Undo, the history, and emptying it."""
from __future__ import annotations

import json
import os
import time

import pytest

from sm import deletion as D
from sm import marker


# --------------------------------------------------------------------------------- a Studio folder to work in
def _mk(path: str, data: bytes = b"x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return path


@pytest.fixture
def studio(tmp_path):
    r = str(tmp_path / "Studio")
    _mk(os.path.join(r, "Songs", "PG04 Ember Gate", "PG04.song"), b"{}")
    _mk(os.path.join(r, "Patterns", "Songs", "PG04 Ember Gate", "PG04 DR.pmpat"))
    _mk(os.path.join(r, "Patterns", "AI", "Claude", "Psy", "Chill", "BS", "PCBS014 Velvet.pmpat"))
    _mk(os.path.join(r, "Patterns", "User", "US0001 Mine.pmpat"))
    _mk(os.path.join(r, "Patches", "Sub 37", "Sources", "User", "Mine.syx"))
    _mk(os.path.join(r, "Patches", "Sub 37", "Sources", "Free", "Moog CV Editor", "Nay.syx"))
    _mk(os.path.join(r, "Patches", "Sub 37", "Songs", "PG04 Ember Gate", "PG04A.syx"))
    _mk(os.path.join(r, "Patches", "Sub 37", "Backups", "2026-12-07 Bank", "all.syx"))
    _mk(os.path.join(r, "Samples", "User", "My Hat.wav"))
    _mk(os.path.join(r, "Samples", "Factory", "Deluge", "KICK.WAV"))
    _mk(os.path.join(r, "Samples", "Songs", "PG04 Ember Gate", "PG04 KK.wav"))
    _mk(os.path.join(r, "Kits", "Deluge", "Songs", "PG04 Ember Gate", "Night", "kit.json"), b"{}")
    _mk(os.path.join(r, "Songs", marker.NAME, "ids.json"), b'{"ids":{},"last":{"PG":4}}')
    return r


# --------------------------------------------------------------------------------- the locks
@pytest.mark.parametrize("library, rel", [
    ("Patterns", os.path.join("AI", "Claude", "Psy", "Chill", "BS", "PCBS014 Velvet.pmpat")),
    ("Patterns", os.path.join("User", "US0001 Mine.pmpat")),
    ("Patterns", os.path.join("Imported", "IM0001 Theirs.pmpat")),
    ("Patterns", os.path.join("Songs", "PG04 Ember Gate")),
    ("Patches", os.path.join("Sub 37", "Sources", "User", "Mine.syx")),
    ("Patches", os.path.join("Take 5", "Sources", "AI", "Claude", "PGLD001.syx")),
    ("Patches", os.path.join("Sub 37", "Songs", "PG04 Ember Gate")),
    ("Samples", os.path.join("User", "My Hat.wav")),
    ("Samples", os.path.join("AI", "Claude", "Thing.wav")),
    ("Kits", os.path.join("Deluge", "Songs", "PG04 Ember Gate", "Night")),
])
def test_your_own_work_may_go(library, rel):
    assert D.why_not(library, rel) == ""


@pytest.mark.parametrize("library, rel, says", [
    ("Patches", os.path.join("Sub 37", "Sources", "Free", "Moog CV Editor", "Nay.syx"), "Free"),
    ("Patches", os.path.join("Sub 37", "Sources", "Paid", "Pack", "A.syx"), "Paid"),
    ("Patches", os.path.join("Take 5", "Sources", "Factory", "A.syx"), "Factory"),
    ("Samples", os.path.join("Factory", "Deluge", "KICK.WAV"), "Factory"),
    ("Samples", os.path.join("Paid", "Vendor", "Pack", "A.wav"), "Paid"),
    ("Patches", os.path.join("Sub 37", "Backups", "2026-12-07 Bank", "all.syx"), "Backups"),
    ("Samples", os.path.join("Backups", "Deluge", "dump.wav"), "Backups"),
    ("Kits", os.path.join("Deluge", "Read", "raw.XML"), "Read"),
])
def test_the_locked_places_say_why(library, rel, says):
    assert says in D.why_not(library, rel)


def test_the_apps_own_folder_and_its_trash_are_locked():
    assert "app's own folder" in D.why_not("Samples", os.path.join(marker.NAME, "tags.json"))
    assert "app's own folder" in D.why_not("Samples", os.path.join(marker.NAME, D.TRASH, "x", "a.wav"))
    for old in marker.OLD:
        assert D.why_not("Patches", os.path.join(old, "index.json")) != ""


def test_an_area_folder_itself_is_never_deleted():
    """You delete what is in Sources\\User, not Sources\\User. Nor a synth, nor the library root."""
    assert D.why_not("Patterns", "User") != ""
    assert D.why_not("Patches", os.path.join("Sub 37", "Sources", "User")) != ""
    assert D.why_not("Patches", "Sub 37") != ""
    assert D.why_not("Samples", "") == "That is the library itself."


def test_nothing_outside_the_library():
    assert "outside" in D.why_not("Samples", os.path.join("..", "Patches", "a.syx"))


def test_an_unknown_library_is_refused():
    assert "isn't a library" in D.why_not("Recordings", "a.wav")


# --------------------------------------------------------------------------------- planning
def test_a_plan_keeps_what_may_not_go_with_its_reason(studio):
    paths = [os.path.join(studio, "Patches", "Sub 37", "Sources", "User", "Mine.syx"),
             os.path.join(studio, "Patches", "Sub 37", "Sources", "Free", "Moog CV Editor", "Nay.syx")]
    p = D.plan_files(studio, "Patches", paths)
    assert [i.label for i in p.going] == ["Mine.syx"]
    assert len(p.blocked) == 1 and "Free" in p.blocked[0].problem


def test_a_song_plan_finds_its_copies_and_makes_them_optional(studio):
    p = D.plan_song(studio, "PG04", "PG04 Ember Gate",
                    os.path.join(studio, "Songs", "PG04 Ember Gate"))
    assert p.title == "PG04 Ember Gate"
    assert [i.what for i in p.items] == ["Songs", "Patterns", "Samples", "Kits (Deluge)", "Patches (Sub 37)"]
    assert [i.optional for i in p.items] == [False, True, True, True, True]
    assert all(i.kind == "dir" for i in p.items)


def test_a_missing_file_is_said_so_not_moved(studio):
    p = D.plan_files(studio, "Samples", [os.path.join(studio, "Samples", "User", "Gone.wav")])
    assert "isn't there" in p.blocked[0].problem


# --------------------------------------------------------------------------------- doing it
def test_a_delete_moves_into_the_librarys_own_trash(studio):
    src = os.path.join(studio, "Samples", "User", "My Hat.wav")
    rec = D.run(D.plan_files(studio, "Samples", [src]))
    assert not os.path.exists(src) and not rec.problems
    gone = os.path.join(D.trash_dir(studio, "Samples", rec.stamp), "User", "My Hat.wav")
    assert os.path.isfile(gone)
    assert marker.NAME in gone and D.TRASH in gone        # inside what every scanner already skips


def test_undo_puts_it_back(studio):
    src = os.path.join(studio, "Patterns", "User", "US0001 Mine.pmpat")
    rec = D.run(D.plan_files(studio, "Patterns", [src]))
    assert not os.path.exists(src)
    assert D.undo(studio, rec) == []
    assert os.path.isfile(src)


def test_undo_never_writes_over_something_that_is_there_again(studio):
    src = os.path.join(studio, "Samples", "User", "My Hat.wav")
    rec = D.run(D.plan_files(studio, "Samples", [src]))
    _mk(src, b"a newer one")                              # re-read, or saved again
    problems = D.undo(studio, rec)
    assert len(problems) == 1 and "there again" in problems[0]
    assert open(src, "rb").read() == b"a newer one"       # the newer file wins
    assert os.path.isfile(os.path.join(D.trash_dir(studio, "Samples", rec.stamp), "User", "My Hat.wav"))


def test_a_whole_song_goes_with_the_copies_that_are_ticked(studio):
    p = D.plan_song(studio, "PG04", "PG04 Ember Gate", os.path.join(studio, "Songs", "PG04 Ember Gate"))
    for i in p.items:
        if i.what == "Patterns":
            i.chosen = False                              # keep the pattern, it is worth reusing
    rec = D.run(p)
    assert len(rec.moves) == 4
    assert not os.path.isdir(os.path.join(studio, "Songs", "PG04 Ember Gate"))
    assert os.path.isfile(os.path.join(studio, "Patterns", "Songs", "PG04 Ember Gate", "PG04 DR.pmpat"))
    assert not os.path.isdir(os.path.join(studio, "Samples", "Songs", "PG04 Ember Gate"))


def test_a_deleted_song_keeps_its_number(studio):
    """The one thing a delete must not do: free an ID, so that a number could come to mean two songs."""
    reg = os.path.join(studio, "Songs", marker.NAME, "ids.json")
    before = open(reg, encoding="utf-8").read()
    D.run(D.plan_song(studio, "PG04", "PG04 Ember Gate", os.path.join(studio, "Songs", "PG04 Ember Gate")))
    assert open(reg, encoding="utf-8").read() == before
    assert json.loads(before)["last"]["PG"] == 4


def test_two_deletes_of_the_same_name_both_survive(studio):
    for _ in range(2):
        src = _mk(os.path.join(studio, "Samples", "User", "My Hat.wav"))
        D.run(D.plan_files(studio, "Samples", [src]), stamp="2026-12-07 140000")
    base = os.path.join(D.trash_dir(studio, "Samples", "2026-12-07 140000"), "User")
    assert sorted(os.listdir(base)) == ["My Hat (2).wav", "My Hat.wav"]


# --------------------------------------------------------------------------------- the history
def test_the_history_is_newest_first_and_says_what_went(studio):
    D.run(D.plan_files(studio, "Samples", [os.path.join(studio, "Samples", "User", "My Hat.wav")]))
    time.sleep(0.01)
    D.run(D.plan_files(studio, "Patterns", [os.path.join(studio, "Patterns", "User", "US0001 Mine.pmpat")]))
    h = D.history(studio)
    assert [r.title for r in h] == ["US0001 Mine.pmpat", "My Hat.wav"]
    assert h[0].moves[0]["library"] == "Patterns" and not h[0].undone


def test_the_history_remembers_an_undo(studio):
    rec = D.run(D.plan_files(studio, "Samples", [os.path.join(studio, "Samples", "User", "My Hat.wav")]))
    D.undo(studio, rec)
    assert D.history(studio)[0].undone


def test_the_history_lives_in_the_studio_folders_own_folder(studio):
    D.run(D.plan_files(studio, "Samples", [os.path.join(studio, "Samples", "User", "My Hat.wav")]))
    assert os.path.isfile(os.path.join(studio, marker.NAME, D.HISTORY))


def test_no_history_file_is_not_an_error(tmp_path):
    assert D.history(str(tmp_path)) == []


# --------------------------------------------------------------------------------- emptying it
def test_emptying_really_deletes_and_says_how_much(studio):
    _mk(os.path.join(studio, "Samples", "User", "Big.wav"), b"y" * 5000)
    D.run(D.plan_files(studio, "Samples", [os.path.join(studio, "Samples", "User", "Big.wav")]))
    assert D.in_trash(studio) and D.in_trash(studio)[0][1] == 5000
    gone, freed = D.empty(studio)
    assert (gone, freed) == (1, 5000)
    assert D.in_trash(studio) == [] and D.history(studio) == []


def test_emptying_can_leave_the_recent_ones(studio):
    rec = D.run(D.plan_files(studio, "Samples", [os.path.join(studio, "Samples", "User", "My Hat.wav")]))
    gone, _freed = D.empty(studio, before=rec.at - 60)
    assert gone == 0 and len(D.history(studio)) == 1
