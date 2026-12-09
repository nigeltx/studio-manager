"""Renaming the MPC's drum programs to their IDs (1.36, step 4).

The one operation on the MPC side that touches the card's own layout, so most of this file is about what it
refuses to do and what it puts back.
"""
from __future__ import annotations

import json
import os

import pytest

from sm.kits.library import mpcrename as RN, mpcrecord as R

DATA = "_[TrackData]"


def _kit(folder, name, with_data=True):
    """A program file on a card, with its `_[TrackData]` folder when it is a .xtd."""
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name)
    open(path, "wb").write(b"program")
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
