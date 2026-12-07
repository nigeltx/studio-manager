"""Delete… where the sections meet it (1.30): the trash really is invisible, every section offers it, and the
two databases forget what went."""
from __future__ import annotations

import ast
import inspect
import os
import textwrap

from sm import deletion as D
from sm import freshness, marker


# --------------------------------------------------------------------------------- the trash must stay unread
def test_the_trash_sits_where_every_scanner_already_skips():
    """The one thing that would make this feature dangerous is a scanner reading the trash — deleted samples
    would come back into the library and deleted patterns back into the grid. The trash is inside each library's
    own folder, which every scanner's skip list already holds, so this is true by construction. If a skip list
    ever loses `marker.SKIP`, this fails rather than the library quietly refilling."""
    from sm.kits.library.layout import NEVER_SCANNED
    from sm.samples.library.layout import SKIP_DIRS
    for skip in (SKIP_DIRS, NEVER_SCANNED):
        assert marker.NAME.lower() in skip
    from sm.patterns import library as patternlib
    assert marker.NAME not in patternlib.SOURCES          # Patterns reads four named folders and nothing else


def test_freshness_does_not_see_the_trash_either(tmp_path):
    """A delete must not make a section look stale: the files are still on disk, just somewhere nothing reads."""
    root = str(tmp_path / "Samples")
    os.makedirs(os.path.join(root, "User"))
    open(os.path.join(root, "User", "a.wav"), "wb").write(b"x")
    before = freshness.signature(root)
    gone = os.path.join(root, marker.NAME, D.TRASH, "2026-12-07 1400", "User")
    os.makedirs(gone)
    open(os.path.join(gone, "b.wav"), "wb").write(b"y" * 1000)
    assert freshness.signature(root) == before


def test_the_trash_name_is_not_one_of_the_cards():
    """The card's trash (sm/trash.py) and the library's are different places with different rules — the card's
    is never emptied by the app, this one is. Keeping the names apart keeps the skip lists apart too."""
    from sm import trash as cardtrash
    assert D.TRASH.upper() not in cardtrash.ALL


def body(fn) -> str:
    """A method's source with its docstring taken out, so a rule that reads the code is not fooled by a comment
    about the code — this file's own prose names the very things it then asserts are gone."""
    src = textwrap.dedent(inspect.getsource(fn))
    tree = ast.parse(src).body[0]
    if (tree.body and isinstance(tree.body[0], ast.Expr)
            and isinstance(tree.body[0].value, ast.Constant) and isinstance(tree.body[0].value.value, str)):
        tree.body = tree.body[1:]
    return ast.unparse(tree)


# --------------------------------------------------------------------------------- every section offers it
def test_every_section_can_delete():
    from sm.kits.ui.main_window import MainWindow as KitsWindow
    from sm.patches.ui.main_window import MainWindow as Patches
    from sm.patterns.ui.main_window import MainWindow as Patterns
    from sm.samples.ui.main_window import MainWindow as Samples
    from sm.ui.main_window import MainWindow as Songs
    for win, menu in ((Songs, "_tree_menu"), (Patches, "_table_menu"), (Patterns, "_table_menu"),
                      (Samples, "_table_menu"), (KitsWindow, "_table_menu")):
        src = inspect.getsource(getattr(win, menu))
        assert "Delete" in src, f"{win.__name__}.{menu} offers no Delete"


def test_patches_no_longer_deletes_with_rmtree():
    """Delete user source… used to rmtree the folder and lean on Google Drive's trash. Since 1.30 everything
    goes through the one confirmation, so Undo is in the app."""
    from sm.patches.ui.main_window import MainWindow as Patches
    src = body(Patches._delete_user_source) + body(Patches._delete_paths)
    assert "rmtree" not in src and "do_delete" in src


def test_the_songs_delete_never_touches_the_id_registry():
    from sm.ui.main_window import MainWindow as Songs
    src = body(Songs.delete_song)
    assert "ids.json" not in src and "take_id" not in src      # the number stays used, for ever
    assert "plan_song" in src and "rescan" in src


# --------------------------------------------------------------------------------- the databases forget
def test_the_samples_database_forgets_a_deleted_folder(tmp_path):
    from sm.samples.library.db import LibraryDB as DB
    db = DB(str(tmp_path / "library.db"))
    db.upsert([{"rel": "User/Pack/a.wav", "area": "Sources", "source": "User", "name": "a.wav",
                "file": "User/Pack/a.wav", "audio": "h1", "size": 1, "mtime": 1.0},
               {"rel": "User/Pack/b.wav", "area": "Sources", "source": "User", "name": "b.wav",
                "file": "User/Pack/b.wav", "audio": "h2", "size": 1, "mtime": 1.0},
               {"rel": "User/Other/c.wav", "area": "Sources", "source": "User", "name": "c.wav",
                "file": "User/Other/c.wav", "audio": "h3", "size": 1, "mtime": 1.0}])
    assert db.forget_under("User/Pack") == 2
    left = [r["rel"] for r in db.q("SELECT rel FROM sample ORDER BY rel")]
    assert left == ["User/Other/c.wav"]


def test_the_samples_database_forgets_one_file(tmp_path):
    from sm.samples.library.db import LibraryDB as DB
    db = DB(str(tmp_path / "library.db"))
    db.upsert([{"rel": "User/a.wav", "area": "Sources", "source": "User", "name": "a.wav", "file": "User/a.wav",
                "audio": "h1", "size": 1, "mtime": 1.0}])
    assert db.forget_under("User/a.wav") == 1
    assert db.q("SELECT rel FROM sample") == []


def test_a_backslash_path_still_matches(tmp_path):
    """Windows gives the rel with backslashes; the scanner writes it with slashes."""
    from sm.samples.library.db import LibraryDB as DB
    db = DB(str(tmp_path / "library.db"))
    db.upsert([{"rel": "User/Pack/a.wav", "area": "Sources", "source": "User", "name": "a.wav",
                "file": "User/Pack/a.wav", "audio": "h1", "size": 1, "mtime": 1.0}])
    assert db.forget_under("User\\Pack") == 1


def test_forgetting_nothing_is_safe(tmp_path):
    from sm.samples.library.db import LibraryDB as DB
    db = DB(str(tmp_path / "library.db"))
    assert db.forget_under("") == 0 and db.forget_under("Nope") == 0
