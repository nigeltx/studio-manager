"""V2-only metadata transactions, replayable against a newly copied V1 index.

No V1 DB object, instrument calls, file writes in the source library, or ID
reassignment. The edit journal is committed atomically with the edits.
"""
import json
import sqlite3

import preset_library as lib

MAX_KEYS = 100
MAX_EDITS = 20000


def text(value, limit=120):
    result = lib.bounded_text(value, limit).strip()
    if not result or any(ord(c) < 32 for c in result):
        raise lib.LibraryError("Enter a nonempty name without control characters.")
    return result


def keys(value):
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_KEYS:
        raise lib.LibraryError("Select between 1 and 100 presets.")
    return list(dict.fromkeys(text(k, 128) for k in value))


def journal(con):
    con.execute("CREATE TABLE IF NOT EXISTS v2_edit_log(seq INTEGER PRIMARY KEY, body TEXT NOT NULL)")


def history(con):
    if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='v2_edit_log'").fetchone():
        return []
    return [json.loads(r[0]) for r in con.execute("SELECT body FROM v2_edit_log ORDER BY seq")]


def find_crate(con, name):
    row = con.execute("SELECT id,query FROM crate WHERE name=? COLLATE NOCASE", (name,)).fetchone()
    if not row:
        raise lib.LibraryError("Crate no longer exists: " + name)
    return row


def apply(con, body, replay=False):
    if not isinstance(body, dict):
        raise lib.LibraryError("Invalid edit.")
    op = body.get("op")
    expected = {
        "metadata": {"op", "keys", "changes"},
        "crate_create": {"op", "name", "query"},
        "crate_rename": {"op", "name", "newName"},
        "crate_delete": {"op", "name"},
        "crate_rule": {"op", "name", "query"},
        "crate_members": {"op", "name", "keys", "add"},
    }
    if op not in expected or set(body) != expected[op]:
        raise lib.LibraryError("Unsupported edit.")
    if "keys" in body:
        hashes = keys(body["keys"])
        if not replay:
            for h in hashes:
                if not con.execute("SELECT 1 FROM patch WHERE hash=?", (h,)).fetchone():
                    raise lib.LibraryError("A selected preset no longer exists.")
    if op == "metadata":
        changes = body["changes"]
        if not isinstance(changes, dict) or not changes or set(changes) - {"rating", "notes", "types", "addTags", "removeTags"}:
            raise lib.LibraryError("Choose at least one supported metadata change.")
        if "rating" in changes:
            rating = changes["rating"]
            if type(rating) is not int or not 0 <= rating <= 5:
                raise lib.LibraryError("Rating must be between 0 and 5.")
            con.executemany("INSERT INTO meta(hash,rating) VALUES(?,?) ON CONFLICT(hash) DO UPDATE SET rating=excluded.rating",
                            [(h, rating or None) for h in hashes])
        if "notes" in changes:
            notes = lib.bounded_text(changes["notes"], 4000)
            con.executemany("INSERT INTO meta(hash,notes) VALUES(?,?) ON CONFLICT(hash) DO UPDATE SET notes=excluded.notes",
                            [(h, notes) for h in hashes])
        if "types" in changes:
            types = changes["types"]
            if not isinstance(types, list) or any(t not in (*lib.ptypes.ALL_TYPES, lib.ptypes.UNKNOWN) for t in types) or len(types) > len(lib.ptypes.ALL_TYPES)+1 or ("Unknown" in types and len(types)>1):
                raise lib.LibraryError("Choose valid types, or clear to use the guess.")
            for h in hashes:
                row = con.execute("SELECT kind FROM patch WHERE hash=?", (h,)).fetchone()
                if row and row[0] != "sound":
                    raise lib.LibraryError("Type changes are only available for sounds.")
                if types:
                    con.execute("INSERT INTO type_user VALUES(?,?) ON CONFLICT(hash) DO UPDATE SET types=excluded.types",
                                (h, lib.ptypes.pack(list(dict.fromkeys(types)))))
                else:
                    con.execute("DELETE FROM type_user WHERE hash=?", (h,))
        for field, add in (("addTags", True), ("removeTags", False)):
            if field not in changes:
                continue
            values = changes[field]
            if not isinstance(values, list) or len(values)>30:
                raise lib.LibraryError("Choose up to 30 tags per edit.")
            for tag in dict.fromkeys(text(v, 80).lower() for v in values):
                if add:
                    con.execute("INSERT OR IGNORE INTO tag(name) VALUES(?)", (tag,))
                    tid = con.execute("SELECT id FROM tag WHERE name=?", (tag,)).fetchone()[0]
                    con.executemany("INSERT INTO patch_tag VALUES(?,?,'you',1) ON CONFLICT(hash,tag_id) DO UPDATE SET confirmed=1", [(h,tid) for h in hashes])
                else:
                    con.executemany("DELETE FROM patch_tag WHERE hash=? AND tag_id IN (SELECT id FROM tag WHERE name=?)", [(h,tag) for h in hashes])
        return
    name = text(body["name"])
    if op == "crate_create":
        q = lib.bounded_text(body["query"], 512).strip()
        if q:
            lib.search.build(q, {})  # validates smart-crate search syntax
        if con.execute("SELECT 1 FROM crate WHERE name=? COLLATE NOCASE", (name,)).fetchone():
            raise lib.LibraryError("A crate already has that name: " + name)
        con.execute("INSERT INTO crate(name,query) VALUES(?,?)", (name, q or None))
        return
    cid, smart = find_crate(con, name)
    if op == "crate_rename":
        new = text(body["newName"])
        if con.execute("SELECT 1 FROM crate WHERE name=? COLLATE NOCASE AND id<>?", (new,cid)).fetchone():
            raise lib.LibraryError("A crate already has that name: " + new)
        con.execute("UPDATE crate SET name=? WHERE id=?", (new,cid))
    elif op == "crate_rule":
        query = lib.bounded_text(body["query"],512).strip()
        if smart is None or not query:
            raise lib.LibraryError("Enter a search rule for a smart crate.")
        lib.search.build(query,{})
        con.execute("UPDATE crate SET query=? WHERE id=?", (query,cid))
    elif op == "crate_delete":
        con.execute("DELETE FROM crate_patch WHERE crate_id=?", (cid,))
        con.execute("DELETE FROM crate WHERE id=?", (cid,))
    else:
        if smart is not None or type(body["add"]) is not bool:
            raise lib.LibraryError("Only manual crates accept members.")
        if body["add"]:
            pos = con.execute("SELECT COALESCE(MAX(pos),0) FROM crate_patch WHERE crate_id=?", (cid,)).fetchone()[0]
            con.executemany("INSERT OR IGNORE INTO crate_patch VALUES(?,?,?)", [(cid,h,pos+i+1) for i,h in enumerate(hashes)])
        else:
            con.executemany("DELETE FROM crate_patch WHERE crate_id=? AND hash=?", [(cid,h) for h in hashes])


def edit(path, body):
    if not path.is_file():
        raise lib.LibraryError("Load V1 presets first.")
    with lib.closing(sqlite3.connect(path.resolve().as_uri()+"?mode=rw", uri=True, timeout=4)) as con:
        con.execute("PRAGMA trusted_schema=OFF")
        con.execute("PRAGMA foreign_keys=ON")
        with con:
            con.execute("BEGIN IMMEDIATE")
            con.execute("CREATE TABLE IF NOT EXISTS v2_capture(captured REAL NOT NULL)")
            if not con.execute("SELECT 1 FROM v2_capture").fetchone():
                con.execute("INSERT INTO v2_capture VALUES(?)", (path.stat().st_mtime,))
            journal(con)
            if con.execute("SELECT COUNT(*) FROM v2_edit_log").fetchone()[0] >= MAX_EDITS:
                raise lib.LibraryError("The V2 edit journal is full; preserve your snapshot and contact support.")
            apply(con, body)
            con.execute("INSERT INTO v2_edit_log(body) VALUES(?)", (json.dumps(body, ensure_ascii=True),))
    return lib.status(path)


def replay(con, edits):
    journal(con)
    for body in edits:
        apply(con, body, replay=True)
        con.execute("INSERT INTO v2_edit_log(body) VALUES(?)", (json.dumps(body, ensure_ascii=True),))
