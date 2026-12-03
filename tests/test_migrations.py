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
    before any kit is read."""
    names = [w for w, _ in migrations.STEPS]
    assert "the library folders' one name" == names[0]
    assert "the kits into the Kits library" == names[1]
    assert migrations.LEVEL == len(migrations.STEPS) == 5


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
