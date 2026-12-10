"""1.46: the Syntakt's rows are taken out of the patch database.

Nigel, 10 Dec 2026: *remove everything from the app that applies to the syntakt and the roland. I have finally
landed on the only drum machine I'm going to use - the MPC*. He also chose to leave his Syntakt FILES on Drive
exactly as they are, so this database is the only place anything is removed — and it is derived from those
files, which is what makes removing from it safe.

The migration replaces 0.7.1's `_migrate_identity`, which re-hashed Syntakt sounds so their identity left out
the pool slot. There is nothing left to re-hash.
"""
import sqlite3

from sm.patches.library.db import DB


def _rows(db, table, col="hash"):
    return [r[0] for r in db.con.execute(f"SELECT {col} FROM {table}").fetchall()]


def _seed(path):
    """A database as it is before the migration: one Syntakt sound and one Take 5 patch, each with the side
    rows a real library would have — a rating, a tag, a crate, a patch ID, a read slot and a set-aside copy."""
    db = DB(path)
    db.con.execute("DELETE FROM setting WHERE key='syntakt_gone'")
    for i, (synth, h, name) in enumerate([("syntakt", "hST", "BASS SLAP"), ("take5", "hT5", "Matterhorn")], 1):
        db.con.execute("INSERT INTO patch(id, synth, name, hash, data, fmt) VALUES(?,?,?,?,?,?)",
                       (i, synth, name, h, b"\x01", "stsnd" if synth == "syntakt" else "program"))
        db.con.execute("INSERT INTO source(id, root, synth, type) VALUES(?,?,?,?)", (i, "/r", synth, "paid"))
        db.con.execute("INSERT INTO source_file(id, source_id, rel, path, status) VALUES(?,?,?,?,'ok')",
                       (i, i, f"{name}.x", f"/r/{name}.x"))
        db.con.execute("INSERT INTO patch_origin(patch_id, file_id, idx) VALUES(?,?,0)", (i, i))
        db.con.execute("INSERT INTO meta(hash, rating) VALUES(?, 5)", (h,))
        db.con.execute("INSERT INTO tag(name, grp) VALUES(?, 'role')", (f"t{i}",))
        db.con.execute("INSERT INTO patch_tag(hash, tag_id, origin) "
                       "VALUES(?, (SELECT id FROM tag WHERE name=?), 'user')", (h, f"t{i}"))
        db.con.execute("INSERT INTO crate(id, name) VALUES(?,?)", (i, f"c{i}"))
        db.con.execute("INSERT INTO crate_patch(crate_id, hash) VALUES(?,?)", (i, h))
        db.con.execute("INSERT INTO pid(hash, code, num) VALUES(?,?,?)", (h, "KK", i))
        db.con.execute("INSERT INTO pid_last(code, last) VALUES('KK', 2) ON CONFLICT(code) DO NOTHING")
        db.con.execute("INSERT INTO slot_state(synth, bank, slot, hash) VALUES(?,1,1,?)", (synth, h))
        db.con.execute("INSERT INTO patch_file(path, synth, hash) VALUES(?,?,?)", (f"/p/{name}", synth, h))
        db.con.execute("INSERT INTO synth_init(synth, slots_read) VALUES(?, 1)", (synth,))
        db.con.execute("INSERT INTO dup_aside(hash, rel, idx) VALUES(?,?,0)", (h, f"{name}.x"))
        db.con.execute("INSERT INTO preview(hash, path, kind) VALUES(?,?, 'wav')", (h, f"/p/{name}.wav"))
        db.con.execute("INSERT INTO journal(op_id, time, synth, before_hash) VALUES(?,0,?,?)", (i, synth, h))
    db.con.commit()
    return db


def test_the_syntakt_rows_go_and_the_others_stay(tmp_path):
    db = _seed(str(tmp_path / "p.db"))
    db._drop_syntakt()
    assert _rows(db, "patch") == ["hT5"]
    assert _rows(db, "patch_origin", "patch_id") == [2], "patch_origin follows by ON DELETE CASCADE"
    assert _rows(db, "source", "synth") == ["take5"]
    assert _rows(db, "source_file", "rel") == ["Matterhorn.x"], "source_file follows its source"


def test_every_side_table_keyed_on_the_hash_is_cleared_too(tmp_path):
    """Otherwise a rating sits in patch_tag for ever with no patch to belong to, and `pid` keeps a patch ID
    reserved against a sound that is no longer listed."""
    db = _seed(str(tmp_path / "p.db"))
    db._drop_syntakt()
    for table in ("meta", "patch_tag", "crate_patch", "preview", "pid", "patch_file", "dup_aside",
                  "slot_state"):
        assert _rows(db, table) == ["hT5"], f"{table} still holds a Syntakt row"


def test_the_tables_with_a_synth_column_of_their_own_are_cleared(tmp_path):
    """Nothing reaches these through a patch row, so a cascade cannot do it."""
    db = _seed(str(tmp_path / "p.db"))
    db._drop_syntakt()
    assert _rows(db, "synth_init", "synth") == ["take5"]
    assert _rows(db, "patch_file", "synth") == ["take5"]


def test_the_journal_is_not_touched(tmp_path):
    """It is the record of what the app did to his synths, and a record is not edited because an instrument
    left. `pid_last` is not touched either — the app never frees an ID number (sm/deletion.py keeps the same
    rule), so a Syntakt patch ID can never come to mean a Take 5 sound."""
    db = _seed(str(tmp_path / "p.db"))
    db._drop_syntakt()
    assert sorted(_rows(db, "journal", "before_hash")) == ["hST", "hT5"]
    assert db.con.execute("SELECT last FROM pid_last WHERE code='KK'").fetchone()[0] == 2


def test_it_runs_once_and_a_library_with_no_syntakt_is_untouched(tmp_path):
    db = _seed(str(tmp_path / "p.db"))
    db._drop_syntakt()
    assert db.setting("syntakt_gone", "") == "1"
    db.con.execute("INSERT INTO patch(id, synth, name, hash, data) VALUES(9,'syntakt','Late','hLate',x'01')")
    db.con.commit()
    db._drop_syntakt()                                   # the guard holds, so a second run does nothing
    assert "hLate" in _rows(db, "patch")
    fresh = DB(str(tmp_path / "clean.db"))
    assert fresh.setting("syntakt_gone", "") == "1", "a new library is marked done without looking"


def test_the_old_identity_setting_is_cleared_with_it(tmp_path):
    """0.7.1's `identity_syntakt` and the per-synth factory banks setting have nothing left to describe."""
    db = _seed(str(tmp_path / "p.db"))
    db.con.execute("INSERT OR REPLACE INTO setting(key, value) VALUES('identity_syntakt','2')")
    db.con.execute("INSERT OR REPLACE INTO setting(key, value) VALUES('factory_banks_syntakt','A-G')")
    db.con.commit()
    db._drop_syntakt()
    keys = {r[0] for r in db.con.execute("SELECT key FROM setting").fetchall()}
    assert "identity_syntakt" not in keys and "factory_banks_syntakt" not in keys


def test_foreign_keys_are_on_so_the_cascade_is_real(tmp_path):
    """The cascade this leans on is only enforced with the pragma set, so the test asserts it rather than
    assuming it."""
    db = _seed(str(tmp_path / "p.db"))
    assert db.con.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert isinstance(db.con, sqlite3.Connection)
