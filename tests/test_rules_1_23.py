"""Rules from 1.21 to 1.23, locked by reading the source (1.23).

These are the two kinds of mistake this stretch of releases actually made, and both were invisible in a
passing test suite until Nigel hit them:

  * a card file compared against a pattern's own hash — right while a pattern had one file on the card, wrong
    the moment 1.21 gave it two. It made a GM1 send report "up to date" and write nothing;
  * a trash folder named in one section and not the other, so the same card grew two of them.

A comment would not have stopped either. These read the source instead, the way test_driver_lock.py and
test_no_blue.py do.
"""
from __future__ import annotations

import ast
import os

import pytest

from sm import trash

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _files(*parts):
    root = os.path.join(HERE, *parts)
    for d, _dirs, names in os.walk(root):
        if "__pycache__" in d:
            continue
        for n in sorted(names):
            if n.endswith(".py"):
                yield os.path.join(d, n)


# ---------------------------------------------------------------- one identity per file on the card
def test_no_card_file_is_compared_against_a_patterns_own_hash():
    """A file on the card holds the pattern translated into some standard, so its identity is
    model.translated_hash(p, std) — never p.hash. Comparing against p.hash is exactly the bug that made 1.20
    say a GM1 send was up to date and write nothing."""
    bad = []
    for path in _files("sm", "patterns"):
        src = open(path, encoding="utf-8").read()
        for node in ast.walk(ast.parse(src)):
            if not isinstance(node, ast.Compare):
                continue
            sides = [node.left] + list(node.comparators)
            names = {ast.unparse(x) for x in sides}
            # a card file's hash on one side, a pattern's own hash on the other
            card = {n for n in names if n.endswith('.get("hash")') or n.endswith('["hash"]')}
            own = {n for n in names if n.endswith(".hash") and not n.endswith("translated_hash")}
            if card and own:
                bad.append(f"{os.path.relpath(path, HERE)}:{node.lineno}  {ast.unparse(node)}")
    assert not bad, ("a card file is being matched against a pattern's own hash; use model.translated_hash "
                     "or all_translated_hashes:\n  " + "\n  ".join(bad))


def test_every_lookup_of_a_patterns_files_uses_the_whole_table():
    """The inspector found a pattern's files by one hash and so could not see the GM1 one (1.22.1). Any place
    that gathers a pattern's files off the card goes through all_translated_hashes."""
    import inspect as ins

    from sm.patterns.ui.main_window import MainWindow
    src = ins.getsource(MainWindow.deluge_files_for)
    assert "all_translated_hashes" in src


# ---------------------------------------------------------------- one trash name
def test_only_one_trash_name_is_ever_written():
    """Both sections remove files into a dated folder on the card. They are allowed to READ the old names for
    ever — a card may hold all three — but a new removal goes to exactly one of them."""
    allowed = {"sm/trash.py"}
    bad = []
    for part in (("sm", "patterns"), ("sm", "samples")):
        for path in _files(*part):
            rel = os.path.relpath(path, HERE).replace("\\", "/")
            if rel in allowed:
                continue
            src = open(path, encoding="utf-8").read()
            for old in trash.OLD:
                for i, line in enumerate(src.splitlines(), 1):
                    if old in line and "is_trash" not in line and "trash.OLD" not in line:
                        bad.append(f"{rel}:{i}  {line.strip()}")
    assert not bad, ("an old trash name is still written or matched by hand; use sm.trash.NAME to write and "
                     "sm.trash.is_trash() to match:\n  " + "\n  ".join(bad))


def test_the_old_trash_names_are_still_recognised():
    """A card written by any earlier release still holds them, and a trash folder read as a source would put
    deleted samples back in the library."""
    assert trash.is_trash("PM_TRASH/2026-12-03 1200/PATTERNS/x.XML")
    assert trash.is_trash("SAMPLES/DSM_TRASH/job/SAMPLES/DRUMS/KICK/x.wav")
    assert trash.is_trash(f"{trash.NAME}/job/SAMPLES/x.wav")
    assert not trash.is_trash("SAMPLES/DRUMS/KICK/x.wav")
    assert not trash.is_trash("PATTERNS/RHYTHMIC/KIT/Psy/Chill/PCDR014 Drums.XML")


def test_nothing_already_on_the_card_is_moved_by_the_rename():
    """1.23 renames nothing: there is no migration for this, deliberately, because moving a card's trash would
    be the one operation that could lose a file the user still wanted."""
    from sm import migrations
    src = open(os.path.join(HERE, "sm", "migrations.py"), encoding="utf-8").read()
    assert not any(old in src for old in trash.OLD), "the trash rename must not become a migration"
    assert hasattr(migrations, "STEPS") or hasattr(migrations, "run")
