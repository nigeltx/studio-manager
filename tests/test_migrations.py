"""Every one-time move in one place, run once (1.19.1).

By 1.19 there were five of these and every launch walked Drive five times to find nothing to do; three of
them also lived in the Patterns window's start-up, so on a PC that already had a Studio they waited until
that section was first opened — while Songs reads Patterns\\AI\\Claude at start-up.
"""
from __future__ import annotations

import os

from sm import migrations


class FakeSettings(dict):
    saved = 0

    def save(self):
        FakeSettings.saved += 1


def test_it_does_nothing_at_all_once_the_studio_is_up_to_date(tmp_path, monkeypatch):
    """The whole point: a normal launch must not touch Drive."""
    walked = []
    monkeypatch.setattr(migrations, "STEPS", (("a step", lambda root: walked.append(root) or []),))
    monkeypatch.setattr(migrations, "LEVEL", 1)
    s = FakeSettings({migrations.KEY: 1})
    assert migrations.run(s, str(tmp_path)) == []
    assert walked == [], "nothing should have been looked at"


def test_a_studio_that_needs_bringing_up_to_date_is_migrated_once(tmp_path, monkeypatch):
    runs = []
    monkeypatch.setattr(migrations, "STEPS", (("first", lambda r: runs.append("first") or ["did a thing"]),
                                              ("second", lambda r: runs.append("second") or [])))
    monkeypatch.setattr(migrations, "LEVEL", 2)
    s = FakeSettings()
    said = migrations.run(s, str(tmp_path))
    assert runs == ["first", "second"], "every step, in order"
    assert said == ["first: did a thing"]
    assert s[migrations.KEY] == 2
    runs.clear()
    assert migrations.run(s, str(tmp_path)) == [] and runs == [], "and never again"


def test_a_step_that_fails_is_tried_again_next_time(tmp_path, monkeypatch):
    """A Drive that was offline or mid-sync must not cost a migration for ever."""
    tries = []

    def flaky(root):
        tries.append(1)
        if len(tries) == 1:
            raise OSError("Drive is not there")
        return ["worked the second time"]

    monkeypatch.setattr(migrations, "STEPS", (("flaky", flaky),))
    monkeypatch.setattr(migrations, "LEVEL", 1)
    s = FakeSettings()
    migrations.run(s, str(tmp_path))
    assert migrations.KEY not in s, "a failure must not be recorded as done"
    said = migrations.run(s, str(tmp_path))
    assert said == ["flaky: worked the second time"] and s[migrations.KEY] == 1


def test_one_step_failing_does_not_stop_the_others(tmp_path, monkeypatch):
    ran = []
    monkeypatch.setattr(migrations, "STEPS", (
        ("bad", lambda r: (_ for _ in ()).throw(OSError("no"))),
        ("good", lambda r: ran.append("good") or ["fine"]),
    ))
    monkeypatch.setattr(migrations, "LEVEL", 2)
    assert "good: fine" in migrations.run(FakeSettings(), str(tmp_path))
    assert ran == ["good"]


def test_a_studio_folder_that_is_not_there_is_not_a_problem():
    assert migrations.run(FakeSettings(), "") == []
    assert migrations.run(FakeSettings(), "/definitely/not/here") == []


def test_the_real_steps_are_all_there_and_in_the_right_order():
    """The marker rename must come first — everything after it writes into that folder — and the kits move
    before any kit is read. The MPC originals come last because the record they repoint lives IN the marker
    folder, so that rename has to have happened."""
    names = [w for w, _ in migrations.STEPS]
    assert "the library folders' one name" == names[0]
    assert "the kits into the Kits library" == names[1]
    assert "the MPC originals into the right tier" == names[-1]
    assert migrations.LEVEL == len(migrations.STEPS) == 6


def test_the_real_steps_run_on_a_real_studio(tmp_path):
    """End to end, with the actual functions: an old marker folder and an old Claude folder both move."""
    import json
    root = str(tmp_path / "Studio")
    for lib in ("Patterns", "Patches", "Samples", "Kits", "Songs"):
        os.makedirs(os.path.join(root, lib), exist_ok=True)
    os.makedirs(os.path.join(root, "Patterns", "_Pattern Manager"), exist_ok=True)
    with open(os.path.join(root, "Patterns", "_Pattern Manager", "ids.json"), "w", encoding="utf-8") as f:
        json.dump({"k": "PCDR001"}, f)

    s = FakeSettings()
    migrations.run(s, root)
    from sm import marker
    assert os.path.isdir(os.path.join(root, "Patterns", marker.NAME))
    assert os.path.isfile(os.path.join(root, "Patterns", marker.NAME, "ids.json"))
    assert s[migrations.KEY] == migrations.LEVEL


def test_the_patterns_window_no_longer_does_them_itself():
    """They were there, and ran only when that section was first opened. The source is the honest check."""
    import inspect

    from sm.patterns.ui.main_window import MainWindow
    src = inspect.getsource(MainWindow._startup)
    for gone in ("move_to_ai", "split_genre_folders", "retire_sets"):
        assert gone not in src, f"{gone} is still in the Patterns window's start-up"
    assert "make_folders" in src, "but making a missing library is not a migration and should stay"


# ---------------------------------------------------------------- 1.43: the MPC originals into the right tier
def _kits_with(tmp_path, packs):
    """A Kits library whose record holds one entry per kit, each with its kept original on disk where the
    record says. `packs` is {identifier: (title, tier, [kit names])} — the tier is where they sit NOW."""
    import json

    from sm import marker
    kits = str(tmp_path / "Kits")
    os.makedirs(os.path.join(kits, marker.NAME), exist_ok=True)
    progs = {}
    for pid, (title, tier, names) in packs.items():
        for n in names:
            rel = "/".join(("MPC", "Sources", tier, title, n))
            progs[f"{pid}/{n}"] = {"pack": title, "pack_id": pid, "original": rel, "written_sha1": "x"}
            p = os.path.join(kits, rel.replace("/", os.sep))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(f"{pid}/{n}")          # the content names the kit, so a move can be proven to carry it
    with open(os.path.join(kits, marker.NAME, "mpc-normalized.json"), "w", encoding="utf-8") as f:
        json.dump({"format": "studio-manager-mpc-normalized", "programs": progs}, f)
    return kits, progs


def _record(kits):
    from sm.kits.library import mpcrecord
    return mpcrecord.Record(kits).entries


def _orig(kits, key):
    return _record(kits)[key]["original"].replace("\\", "/")


FREE_THEN = {"com.akaipro.mpc.expansion.percussiontools": ("Percussion Tools", "Free", ["a.xtd", "b.xtd"])}
PAID_STILL = {"com.akaipro.mpc.expansion.techno": ("Techno", "Paid", ["t.xtd"])}


def test_a_packs_originals_move_to_its_tier_and_the_record_follows(tmp_path):
    """The two have to travel together. An entry's `original` is the only thing that finds Akai's untouched
    file for a renamed kit — `original_for`'s fallback builds the path from the kit's CURRENT name — so a
    moved folder with a stale record is Revert dead for the whole pack."""
    root = str(tmp_path)
    kits, progs = _kits_with(tmp_path, dict(FREE_THEN, **PAID_STILL))
    said = migrations._mpc_packs(root)

    assert any("Percussion Tools" in s and "Factory" in s for s in said), said
    for key in progs:
        rel = _orig(kits, key)
        here = os.path.join(kits, rel.replace("/", os.sep))
        assert os.path.isfile(here), f"{key} lost its original"
        with open(here, encoding="utf-8") as f:
            assert f.read() == key, "the move carried the wrong file"
    assert "Sources/Factory/" in _orig(kits, "com.akaipro.mpc.expansion.percussiontools/a.xtd")
    assert "Sources/Paid/" in _orig(kits, "com.akaipro.mpc.expansion.techno/t.xtd"), "paid is left alone"
    assert not os.path.exists(os.path.join(kits, "MPC", "Sources", "Free", "Percussion Tools"))


def test_running_it_again_does_nothing(tmp_path):
    root = str(tmp_path)
    _kits_with(tmp_path, FREE_THEN)
    assert migrations._mpc_packs(root)
    assert migrations._mpc_packs(root) == []


def test_an_interrupted_run_heals_itself(tmp_path):
    """The rename and the save are two steps, so a crash between them leaves files moved and paths stale.
    Every run therefore repoints an entry whose original is gone from where the record says and present where
    the table says — which is also exactly what makes the step idempotent."""
    root = str(tmp_path)
    kits, _ = _kits_with(tmp_path, FREE_THEN)
    src = os.path.join(kits, "MPC", "Sources", "Free", "Percussion Tools")
    dst = os.path.join(kits, "MPC", "Sources", "Factory", "Percussion Tools")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    os.replace(src, dst)                       # moved, record untouched: the crash
    key = "com.akaipro.mpc.expansion.percussiontools/a.xtd"
    assert "Sources/Free/" in _orig(kits, key)
    migrations._mpc_packs(root)
    assert "Sources/Factory/" in _orig(kits, key)
    assert os.path.isfile(os.path.join(kits, _orig(kits, key).replace("/", os.sep)))


def test_a_part_moved_pack_is_finished_rather_than_skipped(tmp_path):
    """Both folders exist, so the whole-folder rename cannot be used and it falls to moving file by file."""
    root = str(tmp_path)
    kits, progs = _kits_with(tmp_path, FREE_THEN)
    src = os.path.join(kits, "MPC", "Sources", "Free", "Percussion Tools")
    dst = os.path.join(kits, "MPC", "Sources", "Factory", "Percussion Tools")
    os.makedirs(dst, exist_ok=True)
    os.replace(os.path.join(src, "a.xtd"), os.path.join(dst, "a.xtd"))
    migrations._mpc_packs(root)
    for key in progs:
        assert "Sources/Factory/" in _orig(kits, key)
        assert os.path.isfile(os.path.join(kits, _orig(kits, key).replace("/", os.sep)))
    assert not os.path.exists(src), "the folder it emptied should not be left behind"


def test_a_pack_nobody_has_placed_is_left_exactly_where_it_is(tmp_path):
    """`originals_dir` answers "" for an unplaced pack rather than guessing a tier, and this step must not
    undo that by inventing one — filing a paid pack under Free is the thing that rule exists to prevent."""
    root = str(tmp_path)
    kits, _ = _kits_with(tmp_path, {"com.akaipro.mpc.expansion.boughtlater":
                                    ("Bought Later", "Paid", ["z.xtd"])})
    assert migrations._mpc_packs(root) == []
    assert "Sources/Paid/" in _orig(kits, "com.akaipro.mpc.expansion.boughtlater/z.xtd")


def test_the_file_a_user_edited_decides_the_tier_not_the_built_in_table(tmp_path):
    """`mpc-packs.json` wins, so Nigel putting F9 Apollo back to paid moves its originals back without a
    release — which is the only reason overriding the research is cheap."""
    from sm.kits.library import mpcsources
    root = str(tmp_path)
    pid = "com.akaipro.mpc.expansion.f9apolloretrodrumkits"
    kits, _ = _kits_with(tmp_path, {pid: ("F9 Apollo Retro Drum Kits", "Paid", ["k.xtd"])})
    mpcsources.save(kits, {pid: "paid"})
    assert migrations._mpc_packs(root) == []
    assert "Sources/Paid/" in _orig(kits, f"{pid}/k.xtd")


def test_no_kits_library_is_not_an_error(tmp_path):
    assert migrations._mpc_packs(str(tmp_path)) == []
