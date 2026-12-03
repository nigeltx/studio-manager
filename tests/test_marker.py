"""The one marker-folder name, and the move onto it (1.19).

Nigel asked for all four of the old apps' library folders — _Pattern Manager, _Patch Manager,
_Sample Manager, _Kit Manager — to become _Studio Manager (2 Dec 2026). These are folders on his Drive with
his IDs and history in them, so the move must never lose a file and must be safe to run twice.
"""
from __future__ import annotations

import os

from sm import marker


def write(path: str, text: str = "x") -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def test_an_old_folder_is_renamed(tmp_path):
    root = str(tmp_path)
    write(os.path.join(root, "_Pattern Manager", "ids.json"), '{"a": 1}')
    marker.adopt(root)
    assert os.path.isdir(os.path.join(root, marker.NAME))
    assert not os.path.isdir(os.path.join(root, "_Pattern Manager"))
    with open(os.path.join(root, marker.NAME, "ids.json"), encoding="utf-8") as f:
        assert f.read() == '{"a": 1}', "the file must come across untouched"


def test_each_library_uses_its_own_old_name(tmp_path):
    for old in marker.OLD:
        root = str(tmp_path / old.strip("_"))
        write(os.path.join(root, old, "ids.json"))
        marker.adopt(root)
        assert os.path.isdir(os.path.join(root, marker.NAME)), f"{old} was not adopted"


def test_running_it_twice_changes_nothing(tmp_path):
    root = str(tmp_path)
    write(os.path.join(root, "_Kit Manager", "ids.json"), "first")
    marker.adopt(root)
    assert marker.adopt(root) == [], "the second run should have nothing to do"
    with open(os.path.join(root, marker.NAME, "ids.json"), encoding="utf-8") as f:
        assert f.read() == "first"


def test_nothing_is_overwritten_when_both_exist(tmp_path):
    """The one that matters: his IDs must not be replaced by an older copy."""
    root = str(tmp_path)
    write(os.path.join(root, marker.NAME, "ids.json"), "the one in use")
    write(os.path.join(root, "_Pattern Manager", "ids.json"), "the old one")
    write(os.path.join(root, "_Pattern Manager", "history.json"), "only in the old one")
    said = marker.adopt(root)
    with open(os.path.join(root, marker.NAME, "ids.json"), encoding="utf-8") as f:
        assert f.read() == "the one in use", "the file already in use must win"
    with open(os.path.join(root, marker.NAME, "history.json"), encoding="utf-8") as f:
        assert f.read() == "only in the old one", "and what was missing must be brought across"
    with open(os.path.join(root, "_Pattern Manager", "ids.json"), encoding="utf-8") as f:
        assert f.read() == "the old one", "the one not moved must be left where it is, not deleted"
    assert said and "1 file(s) moved" in said[0]


def test_an_empty_old_folder_is_tidied_away(tmp_path):
    root = str(tmp_path)
    os.makedirs(os.path.join(root, marker.NAME))
    os.makedirs(os.path.join(root, "_Sample Manager"))
    marker.adopt(root)
    assert not os.path.isdir(os.path.join(root, "_Sample Manager"))


def test_a_library_that_is_not_there_is_not_a_problem(tmp_path):
    assert marker.adopt(str(tmp_path / "nope")) == []
    assert marker.adopt("") == []


def test_every_old_name_is_still_skipped():
    """A leftover old folder on another PC must never be read as a source — in Patches it would be taken for
    patches."""
    for old in marker.OLD:
        assert old.lower() in marker.SKIP
    assert marker.NAME.lower() in marker.SKIP
