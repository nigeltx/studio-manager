"""Renaming the MPC's drum programs to their IDs (1.36, step 4).

The one operation on the MPC side that touches the card's own layout, so most of this file is about what it
refuses to do and what it puts back.
"""
from __future__ import annotations

import json
import os

import pytest

from sm.kits.library import mpcnorm as N, mpcrecord as R, mpcrename as RN
from tests.kits.conftest import mpc_program

DATA = "_[TrackData]"


def _kit(folder, name, with_data=True, inside=None):
    """A real program file on a card, with its `_[TrackData]` folder when it is a .xtd.

    `inside` is the name the program carries for itself — Akai's own name by default, which is the state
    every kit was in before 1.42. It has to be a real container: `plan` opens it to read that name.
    """
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name)
    mpc_program(path, inside if inside is not None else os.path.splitext(name)[0])
    if with_data and name.lower().endswith(".xtd"):
        d = os.path.join(folder, os.path.splitext(name)[0] + DATA)
        os.makedirs(d, exist_ok=True)
        open(os.path.join(d, "kick.wav"), "wb").write(b"audio")
    return path


def _record(root, *kits):
    """kits: (pack identifier, file name, id)."""
    rec = R.Record(root)
    rec.entries = {f"{pid}/{name}": {"name": name, "pack": pid, "id": kid} for pid, name, kid in kits}
    rec.save()
    return R.Record(root)


# ---------------------------------------------------------------- the plan
def test_the_plan_names_the_file_and_its_track_data_folder(tmp_path):
    card = tmp_path / "card"
    path = _kit(str(card), "Kit-SFM 808 Classy 124.xtd")
    rec = _record(str(tmp_path / "Kits"), ("com.a", "Kit-SFM 808 Classy 124.xtd", "KEMP001"))
    rows = RN.plan(rec.entries, {"com.a/Kit-SFM 808 Classy 124.xtd": path})
    assert len(rows) == 1 and rows[0].ok
    assert rows[0].new_name == "KEMP001 SFM 808 Classy 124.xtd"
    assert os.path.basename(rows[0].dir_from) == "Kit-SFM 808 Classy 124" + DATA
    assert os.path.basename(rows[0].dir_to) == "KEMP001 SFM 808 Classy 124" + DATA


def test_an_xpm_has_no_folder_to_move(tmp_path):
    card = tmp_path / "card"
    path = _kit(str(card), "Techno-Kit-Astral Fm 135.Drum.xpm")
    rec = _record(str(tmp_path / "Kits"), ("com.a", "Techno-Kit-Astral Fm 135.Drum.xpm", "TMMP001"))
    rows = RN.plan(rec.entries, {"com.a/Techno-Kit-Astral Fm 135.Drum.xpm": path})
    assert rows[0].ok and rows[0].dir_from == ""
    assert rows[0].new_name == "TMMP001 Astral Fm 135.Drum.xpm", "Akai's own .Drum suffix stays"


def test_a_kit_with_no_id_is_left_out(tmp_path):
    """`Multi-F9 Neptune Kick` and anything with no genre: not in the plan at all, so never touched."""
    rec = R.Record(str(tmp_path / "Kits"))
    rec.entries = {"com.a/Multi-F9 Neptune Kick.xpm": {"name": "Multi-F9 Neptune Kick.xpm"}}
    assert RN.plan(rec.entries, {}) == []


def test_a_kit_already_carrying_its_id_is_left_out(tmp_path):
    rec = _record(str(tmp_path / "Kits"), ("com.a", "KEMP001 SFM 808 Classy 124.xtd", "KEMP001"))
    assert RN.plan(rec.entries, {}) == []


def test_a_missing_track_data_folder_blocks_the_rename(tmp_path):
    """The audio is bound to the folder's name, so renaming the file alone is a kit that loads silent —
    bench check 39, learned when two clones played nothing."""
    card = tmp_path / "card"
    path = _kit(str(card), "Kit-SFM 808 Classy 124.xtd", with_data=False)
    rec = _record(str(tmp_path / "Kits"), ("com.a", "Kit-SFM 808 Classy 124.xtd", "KEMP001"))
    rows = RN.plan(rec.entries, {"com.a/Kit-SFM 808 Classy 124.xtd": path})
    assert not rows[0].ok and "_[TrackData]" in rows[0].problem
    RN.run(rows, rec, str(tmp_path / "Kits"))
    assert os.path.exists(path), "and the file is still there under its old name"


def test_a_name_already_taken_blocks_the_rename(tmp_path):
    card = tmp_path / "card"
    path = _kit(str(card), "Kit-SFM 808 Classy 124.xtd")
    _kit(str(card), "KEMP001 SFM 808 Classy 124.xtd", with_data=False)
    rec = _record(str(tmp_path / "Kits"), ("com.a", "Kit-SFM 808 Classy 124.xtd", "KEMP001"))
    rows = RN.plan(rec.entries, {"com.a/Kit-SFM 808 Classy 124.xtd": path})
    assert not rows[0].ok and "already there" in rows[0].problem


def test_a_kit_on_another_card_says_so_rather_than_failing(tmp_path):
    rec = _record(str(tmp_path / "Kits"), ("com.a", "Techno-Kit-One.xtd", "TMMP001"))
    rows = RN.plan(rec.entries, {})
    assert not rows[0].ok and rows[0].problem == "not on this card"


def test_the_same_name_in_two_packs_is_two_rows(tmp_path):
    """32 of Nigel's. The record key tells them apart; a name-keyed lookup would lose one."""
    a, b = tmp_path / "card" / "A", tmp_path / "card" / "B"
    pa = _kit(str(a), "Kit-SFM 808 Classy 124.xtd")
    pb = _kit(str(b), "Kit-SFM 808 Classy 124.xtd")
    rec = _record(str(tmp_path / "Kits"),
                  ("com.a", "Kit-SFM 808 Classy 124.xtd", "KEMP001"),
                  ("com.b", "Kit-SFM 808 Classy 124.xtd", "KEMP002"))
    rows = RN.plan(rec.entries, {"com.a/Kit-SFM 808 Classy 124.xtd": pa,
                                 "com.b/Kit-SFM 808 Classy 124.xtd": pb})
    assert len(rows) == 2 and all(r.ok for r in rows)
    assert {r.new_name for r in rows} == {"KEMP001 SFM 808 Classy 124.xtd", "KEMP002 SFM 808 Classy 124.xtd"}


# ---------------------------------------------------------------- doing it
def test_the_file_and_the_folder_move_together(tmp_path):
    card, kroot = tmp_path / "card", str(tmp_path / "Kits")
    path = _kit(str(card), "Kit-SFM 808 Classy 124.xtd")
    rec = _record(kroot, ("com.a", "Kit-SFM 808 Classy 124.xtd", "KEMP001"))
    rows = RN.plan(rec.entries, {"com.a/Kit-SFM 808 Classy 124.xtd": path})
    out = RN.run(rows, rec, kroot)
    assert out == {"done": 1, "failed": []}
    assert os.path.exists(card / "KEMP001 SFM 808 Classy 124.xtd")
    assert os.path.isdir(card / ("KEMP001 SFM 808 Classy 124" + DATA))
    assert os.path.exists(card / ("KEMP001 SFM 808 Classy 124" + DATA) / "kick.wav"), "the audio came with it"
    assert not os.path.exists(path) and not os.path.isdir(card / ("Kit-SFM 808 Classy 124" + DATA))


def test_the_record_is_rekeyed_and_the_old_key_retired(tmp_path):
    card, kroot = tmp_path / "card", str(tmp_path / "Kits")
    path = _kit(str(card), "Kit-SFM 808 Classy 124.xtd")
    rec = _record(kroot, ("com.a", "Kit-SFM 808 Classy 124.xtd", "KEMP001"))
    RN.run(RN.plan(rec.entries, {"com.a/Kit-SFM 808 Classy 124.xtd": path}), rec, kroot)
    back = R.Record(kroot)
    assert list(back.entries) == ["com.a/KEMP001 SFM 808 Classy 124.xtd"], \
        "the old key is dropped, not merged back — Record.save() merges unless told"
    e = back.entries["com.a/KEMP001 SFM 808 Classy 124.xtd"]
    assert e["name"] == "KEMP001 SFM 808 Classy 124.xtd" and e["id"] == "KEMP001"


def test_a_failed_file_rename_puts_the_folder_back(tmp_path, monkeypatch):
    """A kit is either fully renamed or untouched, never half: the folder goes first precisely so it can be
    returned if the file will not move."""
    card, kroot = tmp_path / "card", str(tmp_path / "Kits")
    path = _kit(str(card), "Kit-SFM 808 Classy 124.xtd")
    rec = _record(kroot, ("com.a", "Kit-SFM 808 Classy 124.xtd", "KEMP001"))
    rows = RN.plan(rec.entries, {"com.a/Kit-SFM 808 Classy 124.xtd": path})

    real = os.rename
    def flaky(a, b):
        if a.endswith(".xtd"):
            raise OSError("in use")
        return real(a, b)
    monkeypatch.setattr(os, "rename", flaky)

    out = RN.run(rows, rec, kroot)
    assert out["done"] == 0 and out["failed"] and "in use" in out["failed"][0][1]
    monkeypatch.undo()
    assert os.path.exists(path), "the file never moved"
    assert os.path.isdir(card / ("Kit-SFM 808 Classy 124" + DATA)), "and the folder was put back"
    assert not os.path.isdir(card / ("KEMP001 SFM 808 Classy 124" + DATA))
    assert list(R.Record(kroot).entries) == ["com.a/Kit-SFM 808 Classy 124.xtd"], "record untouched"


def test_nothing_is_written_when_the_plan_is_all_problems(tmp_path):
    kroot = str(tmp_path / "Kits")
    rec = _record(kroot, ("com.a", "Techno-Kit-One.xtd", "TMMP001"))
    out = RN.run(RN.plan(rec.entries, {}), rec, kroot)
    assert out == {"done": 0, "failed": []}
    assert RN.runs(kroot) == [], "no journal entry for a run that did nothing"


# ---------------------------------------------------------------- undo
def test_undo_puts_the_newest_run_back(tmp_path):
    card, kroot = tmp_path / "card", str(tmp_path / "Kits")
    path = _kit(str(card), "Kit-SFM 808 Classy 124.xtd")
    rec = _record(kroot, ("com.a", "Kit-SFM 808 Classy 124.xtd", "KEMP001"))
    RN.run(RN.plan(rec.entries, {"com.a/Kit-SFM 808 Classy 124.xtd": path}), rec, kroot)
    assert len(RN.runs(kroot)) == 1

    out = RN.undo(kroot, rec)
    assert out["done"] == 1 and not out["failed"]
    assert os.path.exists(path) and os.path.isdir(card / ("Kit-SFM 808 Classy 124" + DATA))
    assert os.path.exists(card / ("Kit-SFM 808 Classy 124" + DATA) / "kick.wav")
    assert list(R.Record(kroot).entries) == ["com.a/Kit-SFM 808 Classy 124.xtd"]
    assert RN.runs(kroot) == [], "and the run is off the journal"


def test_undo_never_writes_over_something_that_is_there_again(tmp_path):
    """The newer file wins — the rule `sm/deletion.py`'s Undo keeps."""
    card, kroot = tmp_path / "card", str(tmp_path / "Kits")
    path = _kit(str(card), "Kit-SFM 808 Classy 124.xtd")
    rec = _record(kroot, ("com.a", "Kit-SFM 808 Classy 124.xtd", "KEMP001"))
    RN.run(RN.plan(rec.entries, {"com.a/Kit-SFM 808 Classy 124.xtd": path}), rec, kroot)
    open(path, "wb").write(b"something new under the old name")

    out = RN.undo(kroot, rec)
    assert out["done"] == 0 and out["failed"]
    assert open(path, "rb").read() == b"something new under the old name"
    assert os.path.exists(card / "KEMP001 SFM 808 Classy 124.xtd"), "the renamed one is still there too"


def test_the_journal_keeps_every_run_newest_first(tmp_path):
    card, kroot = tmp_path / "card", str(tmp_path / "Kits")
    for n, kid in (("Kit-SFM A 100.xtd", "KEMP001"), ("Kit-SFM B 110.xtd", "KEMP002")):
        path = _kit(str(card), n)
        rec = R.Record(kroot)
        rec.entries[f"com.a/{n}"] = {"name": n, "pack": "com.a", "id": kid}
        rec.save()
        RN.run(RN.plan(rec.entries, {f"com.a/{n}": path}), rec, kroot)
    got = RN.runs(kroot)
    assert len(got) == 2
    assert got[0]["steps"][0]["file_to"].endswith("KEMP002 SFM B 110.xtd"), "newest first"
    body = json.load(open(RN.journal_path(kroot), encoding="utf-8"))
    assert body["format"] == "studio-manager-mpc-renames"


# ------------------------------------------------- 1.42: the name inside the program
def test_a_kit_already_carrying_its_id_still_needs_the_name_inside(tmp_path):
    """The whole library after 1.36: the file name is right, and the MPC's track list still shows Akai's
    name. This is the state Nigel reported (*the track name for the kit shows the old name*)."""
    card, kroot = tmp_path / "card", str(tmp_path / "Kits")
    path = _kit(str(card), "KEMP001 SFM 808 Classy 124.xtd", inside="Kit-SFM 808 Classy 124")
    rec = _record(kroot, ("com.a", "KEMP001 SFM 808 Classy 124.xtd", "KEMP001"))
    rows = RN.plan(rec.entries, {"com.a/KEMP001 SFM 808 Classy 124.xtd": path})
    assert len(rows) == 1 and rows[0].ok
    row = rows[0]
    assert not row.renaming, "the file is already called the right thing"
    assert row.name_from == "Kit-SFM 808 Classy 124"
    assert row.name_to == "KEMP001 SFM 808 Classy 124", "matches the file name, which is what Nigel chose"
    assert row.does == "the name inside"
    assert not row.dir_from, "nothing moves, so there is no folder to move"


def test_a_kit_that_is_right_inside_and_out_is_not_in_the_plan(tmp_path):
    card, kroot = tmp_path / "card", str(tmp_path / "Kits")
    path = _kit(str(card), "KEMP001 SFM 808 Classy 124.xtd", inside="KEMP001 SFM 808 Classy 124")
    rec = _record(kroot, ("com.a", "KEMP001 SFM 808 Classy 124.xtd", "KEMP001"))
    assert RN.plan(rec.entries, {"com.a/KEMP001 SFM 808 Classy 124.xtd": path}) == []


def test_setting_the_name_inside_leaves_the_file_where_it_is(tmp_path):
    """And the record keeps its key, so nothing is retired — the 1.36 run already moved it."""
    card, kroot = tmp_path / "card", str(tmp_path / "Kits")
    key = "com.a/KEMP001 SFM 808 Classy 124.xtd"
    path = _kit(str(card), "KEMP001 SFM 808 Classy 124.xtd", inside="Kit-SFM 808 Classy 124")
    rec = _record(kroot, ("com.a", "KEMP001 SFM 808 Classy 124.xtd", "KEMP001"))
    rows = RN.plan(rec.entries, {key: path})
    out = RN.run(rows, rec, kroot)
    assert out == {"done": 1, "failed": []}
    assert os.path.exists(path), "the file did not move"
    assert N.program_name(path) == "KEMP001 SFM 808 Classy 124"
    assert list(R.Record(kroot).entries) == [key], "the key is unchanged and was not retired"


def test_the_fingerprint_moves_with_the_write(tmp_path):
    """Writing the name changes the file, so `written_sha1` has to follow it — otherwise `state_of` reports
    every renamed kit as `rewritten` (something else saved it) for ever."""
    card, kroot = tmp_path / "card", str(tmp_path / "Kits")
    key = "com.a/KEMP001 A.xtd"
    path = _kit(str(card), "KEMP001 A.xtd", inside="Kit-A")
    rec = R.Record(kroot)
    rec.entries = {key: {"name": "KEMP001 A.xtd", "pack": "com.a", "id": "KEMP001",
                         "written_sha1": N.sha1(path), "map": {"kick": 1}}}
    rec.save()
    rec = R.Record(kroot)
    RN.run(RN.plan(rec.entries, {key: path}), rec, kroot)
    after = R.Record(kroot).entries[key]
    assert after["written_sha1"] == N.sha1(path), "the record says how we left the file"
    assert after["map"] == {"kick": 1}, "and the map is untouched: the pads did not change"


def test_the_file_and_the_name_inside_are_done_together(tmp_path):
    card, kroot = tmp_path / "card", str(tmp_path / "Kits")
    key = "com.a/Kit-SFM 808 Classy 124.xtd"
    path = _kit(str(card), "Kit-SFM 808 Classy 124.xtd")
    rec = _record(kroot, ("com.a", "Kit-SFM 808 Classy 124.xtd", "KEMP001"))
    rows = RN.plan(rec.entries, {key: path})
    assert rows[0].renaming and rows[0].name_to == "KEMP001 SFM 808 Classy 124"
    assert rows[0].does == "the file + its folder and the name inside"
    assert RN.run(rows, rec, kroot)["done"] == 1
    moved = card / "KEMP001 SFM 808 Classy 124.xtd"
    assert moved.exists() and not os.path.exists(path)
    assert (card / ("KEMP001 SFM 808 Classy 124" + DATA)).is_dir()
    assert N.program_name(str(moved)) == "KEMP001 SFM 808 Classy 124", "file name and name inside agree"


def test_a_failed_file_rename_puts_the_name_inside_back(tmp_path, monkeypatch):
    """The name goes first because it is the step that can be taken back exactly. Done the other way round
    a failed rename would leave the name inside saying the NEW file name while the file kept its old one —
    a mismatch in the direction this step exists to remove."""
    card, kroot = tmp_path / "card", str(tmp_path / "Kits")
    key = "com.a/Kit-SFM 808 Classy 124.xtd"
    path = _kit(str(card), "Kit-SFM 808 Classy 124.xtd")
    rec = _record(kroot, ("com.a", "Kit-SFM 808 Classy 124.xtd", "KEMP001"))
    rows = RN.plan(rec.entries, {key: path})

    real = os.rename
    monkeypatch.setattr(os, "rename",
                        lambda a, b: (_ for _ in ()).throw(OSError("in use")) if a.endswith(".xtd")
                        else real(a, b))
    out = RN.run(rows, rec, kroot)
    monkeypatch.undo()
    assert out["done"] == 0 and "in use" in out["failed"][0][1]
    assert N.program_name(path) == "Kit-SFM 808 Classy 124", "the name inside was put back"
    assert os.path.isdir(card / ("Kit-SFM 808 Classy 124" + DATA))


def test_undo_puts_the_name_inside_back_too(tmp_path):
    card, kroot = tmp_path / "card", str(tmp_path / "Kits")
    key = "com.a/Kit-A.xpm"
    path = _kit(str(card), "Kit-A.xpm")
    rec = _record(kroot, ("com.a", "Kit-A.xpm", "KEMP001"))
    RN.run(RN.plan(rec.entries, {key: path}), rec, kroot)
    moved = str(card / "KEMP001 A.xpm")
    assert N.program_name(moved) == "KEMP001 A"
    assert RN.undo(kroot, rec)["done"] == 1
    assert os.path.exists(path) and not os.path.exists(moved)
    assert N.program_name(path) == "Kit-A", "Akai's own name is back"


def test_undo_of_a_name_only_run_does_not_try_to_move_the_file(tmp_path):
    """`file_from` and `file_to` are the same path for a name-only step, so the old guard — refuse if
    something is there under the old name — would have refused every one of them."""
    card, kroot = tmp_path / "card", str(tmp_path / "Kits")
    key = "com.a/KEMP001 A.xtd"
    path = _kit(str(card), "KEMP001 A.xtd", inside="Kit-A")
    rec = _record(kroot, ("com.a", "KEMP001 A.xtd", "KEMP001"))
    RN.run(RN.plan(rec.entries, {key: path}), rec, kroot)
    assert N.program_name(path) == "KEMP001 A"
    assert RN.undo(kroot, rec) == {"done": 1, "failed": []}
    assert os.path.exists(path), "the file never moved, either way"
    assert N.program_name(path) == "Kit-A"
    assert list(R.Record(kroot).entries) == [key]


def test_a_program_that_cannot_be_read_is_listed_with_its_reason(tmp_path):
    """Never dropped in silence — the rule the whole plan is built on. `find_programs` opens nothing, so a
    file that is not a program can reach here."""
    card, kroot = tmp_path / "card", str(tmp_path / "Kits")
    os.makedirs(card)
    path = str(card / "KEMP001 A.xtd")
    open(path, "wb").write(b"not a program")
    rec = _record(kroot, ("com.a", "KEMP001 A.xtd", "KEMP001"))
    rows = RN.plan(rec.entries, {"com.a/KEMP001 A.xtd": path})
    assert len(rows) == 1 and not rows[0].ok
    assert "name inside could not be read" in rows[0].problem
    assert RN.run(rows, rec, kroot) == {"done": 0, "failed": []}, "a problem row is never run"


def test_the_plan_reports_as_it_reads(tmp_path):
    """It opens every program on the card, so it is the read phase and says where it is — 1.40's split, and
    the freeze that made it matter."""
    card, kroot = tmp_path / "card", str(tmp_path / "Kits")
    names = ("Kit-A.xpm", "Kit-B.xpm", "Kit-C.xpm")
    on_card = {f"com.a/{n}": _kit(str(card), n) for n in names}
    rec = _record(kroot, *(("com.a", n, f"KEMP00{i}") for i, n in enumerate(names, 1)))
    seen = []
    RN.plan(rec.entries, on_card, progress=lambda i, total: seen.append((i, total)))
    assert seen == [(1, 3), (2, 3), (3, 3)]
