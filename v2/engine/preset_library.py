"""V2's isolated bridge to the V1 Presets index.

Use the actual V1 search, type and instrument registry modules. Never instantiate
the V1 DB class (it migrates and seeds the live database). Never call a scan,
device driver, settings writer or file-format parser. Only V2's local snapshot is
opened by SQLite. No source paths can be supplied by the webview.
"""
from __future__ import annotations

from contextlib import ExitStack, closing, contextmanager
import base64
import ctypes
import hashlib
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import time

from sm import instruments
from sm.patches.library import ptypes, search
from sm.patches.library.db import SCHEMA, MIGRATIONS, LIVE_ORIGIN

PAGE_SIZE = 100
SOURCE_LABELS = {"ai": "AI", "free": "Free", "factory": "Factory", "paid": "Paid", "user": "User",
                 "songs": "Songs", "unsorted": "Unsorted", "backup": "Backup", "card": "SD Card"}
SORTS = {
    "name": "p.name COLLATE NOCASE, p.synth, p.hash",
    "instrument": "p.synth, p.name COLLATE NOCASE, p.hash",
    "rating": "COALESCE(m.rating, 0) DESC, p.name COLLATE NOCASE, p.hash",
    "id": "pi.code IS NULL, pi.code, pi.num, p.name COLLATE NOCASE, p.hash",
    "recent": "m.last_heard IS NULL, m.last_heard DESC, p.name COLLATE NOCASE, p.hash",
}
ORDER_SUFFIX = " ORDER BY p.synth, pack, p.name COLLATE NOCASE"


class LibraryError(ValueError):
    """Safe, user-facing, recoverable errors."""


def paths() -> tuple[Path, Path]:
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        raise LibraryError("The Windows local application data folder was not found.")
    root = Path(base)
    return (root / "StudioManager" / "patches.db",
            root / "com.nigeltx.studiomanagerv2preview" / "presets" / "snapshot.db")


@contextmanager
def operation_lock(path: Path):
    """Serialize all V2 CLI requests, including across separate desktop instances."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_name("operations.lock").open("a+b") as lock:
        lock.seek(0, os.SEEK_END)
        if lock.tell() == 0:
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise LibraryError("Another V2 window is using the library. Wait for it to finish and retry.") from error
        try:
            # Recover a possible hot journal from an interrupted V2 edit,
            # never from V1. An ordinary query continues to use mode=ro.
            if path.is_file() and Path(str(path)+"-journal").is_file():
                with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=rw", uri=True, timeout=3)) as con:
                    con.execute("PRAGMA trusted_schema=OFF")
                    con.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()
            yield
        finally:
            lock.seek(0)
            if os.name == "nt":
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(lock, fcntl.LOCK_UN)


@contextmanager
def source_reader(path: Path):
    """Read only; on Windows deny concurrent writers/deletion while copying.

    A live V1 connection uses write-capable SQLite handles. Rather than opening
    its SQLite database, create a read-only Win32 handle with FILE_SHARE_READ.
    If V1 (or any writer) holds it, fail and ask the user to close the app.
    """
    if os.name != "nt":
        with path.open("rb") as file:
            yield file
        return
    from ctypes import wintypes
    import msvcrt

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                       wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    create.restype = wintypes.HANDLE
    close = kernel.CloseHandle
    close.argtypes = [wintypes.HANDLE]
    close.restype = wintypes.BOOL
    handle = create(str(path), 0x80000000, 1, None, 3, 0x80, None)  # READ, share READ, OPEN_EXISTING
    if handle == ctypes.c_void_p(-1).value:
        err = ctypes.get_last_error()
        if err in (2, 3):
            raise FileNotFoundError(str(path))
        if err in (5, 32, 33):
            raise LibraryError("The V1 library is in use or inaccessible. Close Studio Manager 1.x, then try again.")
        raise LibraryError(f"Could not open the V1 index for a safe read (Windows error {err}).")
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except Exception:
        close(handle)
        raise
    with os.fdopen(fd, "rb") as file:
        yield file


def _sig(st):
    return st.st_size, st.st_mtime_ns, st.st_ino


def copy_quiescent_index(source: Path, target: Path):
    """Copy main and any committed WAL/rollback journal while source is protected.

    SQLite is *never* connected to the source; even its shared-memory sidecars
    are untouched. The WAL is copied, not -shm (the copy reconstructs its own).
    On non-Windows this also checks size/mtime/identity; the native app is Windows-only.
    """
    if not source.is_file():
        raise LibraryError("No V1 preset index found. Open Presets in Studio Manager 1.x, let it finish, close V1, then retry.")
    with ExitStack() as stack:
        main = stack.enter_context(source_reader(source))
        pairs = [(source, target, main)]
        for suffix in ("-wal", "-journal"):
            path = Path(str(source) + suffix)
            try:
                reader = stack.enter_context(source_reader(path))
            except FileNotFoundError:
                continue
            pairs.append((path, Path(str(target) + suffix), reader))
        before = [(path, _sig(os.fstat(reader.fileno()))) for path, _, reader in pairs]
        for _, dest, reader in pairs:
            with dest.open("wb") as out:
                shutil.copyfileobj(reader, out, length=1024 * 1024)
        for (path, signature), (_, _, reader) in zip(before, pairs):
            if _sig(os.fstat(reader.fileno())) != signature or _sig(path.stat()) != signature:
                raise LibraryError("The V1 index changed during the copy. Close V1, then try again.")
        names = {path for path, _, _ in pairs}
        if any(Path(str(source) + s).exists() and Path(str(source) + s) not in names
               for s in ("-wal", "-journal")):
            raise LibraryError("V1 changed its journal during the copy. Close V1, then try again.")


@contextmanager
def read_snapshot(path: Path):
    if not path.is_file():
        raise LibraryError("No saved V1 snapshot. Choose Load V1 presets first.")
    con = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=3)
    try:
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA query_only=ON")
        con.execute("PRAGMA trusted_schema=OFF")
        yield con
    finally:
        con.close()


def _schema_check(con):
    # Verify V1's full list query without invoking DB.__init__ or migrations.
    sql, params = search.build("", {})
    con.execute(sql + " LIMIT 1", params).fetchall()
    for sql in ("SELECT hash, code, num FROM pid LIMIT 0",
                "SELECT hash, path, folder FROM patch_file LIMIT 0",
                "SELECT hash, read_at, how FROM slot_state LIMIT 0"):
        con.execute(sql).fetchall()


def import_index(source: Path, dest: Path) -> dict:
    if source.resolve() == dest.resolve():
        raise LibraryError("The source and snapshot must be different files.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    from preset_edits import history, replay
    edits = []
    if dest.is_file():
        with read_snapshot(dest) as previous:
            edits = history(previous)
    # Stage in the destination directory; atomic replacement only after checks.
    with tempfile.TemporaryDirectory(prefix="import-", dir=dest.parent) as tmp:
        staged = Path(tmp) / "snapshot.db"
        copy_quiescent_index(source, staged)
        with closing(sqlite3.connect(staged, timeout=4)) as con:
            # All writes at this point are to the V2 staging copy alone. Let
            # SQLite recover its copied journal, checkpoint, and leave DELETE mode.
            con.execute("PRAGMA trusted_schema=OFF")
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()
            mode = con.execute("PRAGMA journal_mode=DELETE").fetchone()[0]
            if mode.lower() != "delete":
                raise LibraryError("Could not consolidate the snapshot journal.")
            if con.execute("PRAGMA quick_check(1)").fetchone()[0] != "ok":
                raise LibraryError("The copied library failed its integrity check. No saved snapshot was replaced.")
            _schema_check(con)
            if edits:
                try:
                    replay(con, edits)
                except (LibraryError, sqlite3.Error) as error:
                    raise LibraryError("Refresh conflicts with V2 crate/metadata edits. Previous library retained: " + str(error)) from error
            con.execute("CREATE TABLE IF NOT EXISTS v2_capture(captured REAL NOT NULL)")
            con.execute("DELETE FROM v2_capture")
            con.execute("INSERT INTO v2_capture VALUES(?)", (time.time(),))
            if con.execute("PRAGMA quick_check(1)").fetchone()[0] != "ok":
                raise LibraryError("The edited staged library failed its integrity check.")
            con.commit()
        # A single rolling, consistent recovery copy of the previous V2 DB.
        if dest.is_file():
            backup = Path(tmp) / "previous.db"
            with read_snapshot(dest) as previous, closing(sqlite3.connect(backup)) as target:
                previous.backup(target)
            os.replace(backup, dest.with_name("previous-snapshot.db"))
        os.replace(staged, dest)
    os.utime(dest, None)  # Only V2's copy, timestamp marks the successful load.
    return status(dest)


def status(path: Path) -> dict:
    if not path.is_file():
        return {"available": False, "total": 0, "capturedAt": None, "instruments": [], "types": [], "sources": [], "packs": [], "crates": [], "edits": 0, "byInstrument": {}}
    with read_snapshot(path) as con:
        keys = [r[0] for r in con.execute("SELECT DISTINCT synth FROM patch ORDER BY synth")]
        src = [r[0] for r in con.execute("SELECT DISTINCT type FROM source ORDER BY type")]
        # V1 defines membership via live_origin; do not show stale/empty source packs.
        packs = [r[0] for r in con.execute(
            "SELECT DISTINCT s.pack FROM live_origin po JOIN source_file sf ON sf.id=po.file_id "
            "JOIN source s ON s.id=sf.source_id WHERE s.pack IS NOT NULL AND s.pack<>'' "
            "ORDER BY s.pack COLLATE NOCASE, s.pack")]
        by_instrument = {}
        for key in keys:
            scoped = list(con.execute(
                "SELECT DISTINCT s.type,s.pack FROM patch p JOIN live_origin po ON po.patch_id=p.id "
                "JOIN source_file sf ON sf.id=po.file_id JOIN source s ON s.id=sf.source_id WHERE p.synth=?", (key,)))
            by_instrument[key] = {
                "count": con.execute("SELECT COUNT(*) FROM patch WHERE synth=?", (key,)).fetchone()[0],
                "packs": sorted({r["pack"] for r in scoped if r["pack"]}, key=lambda v: (v.casefold(), v)),
                "sources": [{"key": k, "label": SOURCE_LABELS.get(k, k)} for k in sorted({r["type"] for r in scoped})],
            }
        n = con.execute("SELECT COUNT(*) FROM patch").fetchone()[0]
        crates = [dict(r) for r in con.execute("SELECT name,query FROM crate ORDER BY name COLLATE NOCASE")]
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        captured = con.execute("SELECT captured FROM v2_capture").fetchone()[0] if "v2_capture" in tables else path.stat().st_mtime
        edits = con.execute("SELECT COUNT(*) FROM v2_edit_log").fetchone()[0] if "v2_edit_log" in tables else 0
    return {"available": True, "total": n, "capturedAt": captured,
            "instruments": [{"key": key, "label": instruments.label(key)} for key in keys],
            "types": [*ptypes.ALL_TYPES, "Drums", ptypes.UNKNOWN],
            "sources": [{"key": kind, "label": SOURCE_LABELS.get(kind, kind)} for kind in src],
            "packs": packs, "crates": crates, "edits": edits, "byInstrument": by_instrument}


def bounded_text(value, max_len=512):
    if not isinstance(value, str) or len(value) > max_len:
        raise LibraryError("Invalid or too long search/filter value.")
    return value


def row_data(row, matched_pack=""):
    r = dict(row)
    sources = sorted(set((r["types"] or "").split(",")) - {""})
    return {
        "key": r["hash"], "id": r["pid"], "name": r["name"],
        "instrument": instruments.label(r["synth"]), "instrumentKey": r["synth"],
        "types": ptypes.unpack(r["ptypes"]) or [ptypes.UNKNOWN] if r["kind"] == "sound" else [],
        "kind": r["kind"], "format": r["fmt"] or "",
        "typeUser": bool(r["ptype_user"]), "typeWhy": ptypes.how(r) if r["kind"] == "sound" else "",
        "pack": r["pack"] or "", "matchedPack": matched_pack, "source": [SOURCE_LABELS.get(t, t) for t in sources],
        "rating": r["rating"] if r["rating"] is not None else 0,
        "hasRating": r["rating"] is not None, "factory": bool(r["is_factory"]), "blank": bool(r["blank"]),
        "copies": r["n_origins"], "slots": r["slots"] or "", "hasPreview": bool(r["has_preview"]),
        "onRecord": bool(r["on_synth"]), "confirmedTags": [t for t in (r["tags"] or "").split() if not t.endswith("?")],
    }


def query(path: Path, request: dict) -> dict:
    if not isinstance(request, dict) or set(request) - {"text", "synth", "ptype", "source", "pack", "rating", "sort", "page", "crate", "state", "key"}:
        raise LibraryError("Unsupported query fields.")
    text = bounded_text(request.get("text", ""))
    synth, kind, source = (bounded_text(request.get(k, ""), 100) for k in ("synth", "ptype", "source"))
    pack = bounded_text(request.get("pack", ""), 1024)
    if kind and kind not in (*ptypes.ALL_TYPES, "Drums", ptypes.UNKNOWN):
        raise LibraryError("Unknown preset type.")
    sort = request.get("sort", "name")
    page = request.get("page", 0)
    rating = request.get("rating", 0)
    if sort not in SORTS or type(page) is not int or not 0 <= page <= 100000 or type(rating) is not int or not 0 <= rating <= 5:
        raise LibraryError("Invalid preset search options.")
    scope = {"synth": synth, "ptype": kind, "type": source, "pack": pack}
    if rating:
        text = (text + f" rating:>={rating}").strip()
    crate = bounded_text(request.get("crate", ""), 120)
    state = bounded_text(request.get("state", ""), 30)
    if state and state not in search.STATES - {"problem"}:
        raise LibraryError("Unknown preset status.")
    with read_snapshot(path) as con:
        if crate:
            match = con.execute("SELECT id,query FROM crate WHERE name=? COLLATE NOCASE", (crate,)).fetchone()
            if not match:
                raise LibraryError("That crate no longer exists. Clear the crate filter.")
            if match["query"] is not None:
                text = (match["query"] + " " + text).strip()
            else:
                scope["crate_id"] = match["id"]
        if state:
            text = (text + " " + state).strip()
        sql, args = search.build(text, scope)
        if not sql.endswith(ORDER_SUFFIX):
            raise LibraryError("The V1 search query changed. Please update the V2 adapter.")
        base = sql[:-len(ORDER_SUFFIX)]
        key = bounded_text(request.get("key", ""), 128)
        if key:
            if not synth:
                raise LibraryError("Choose an instrument for a specific preset.")
            base += " AND p.hash=?"
            args = [*args, key]
        count = con.execute("SELECT COUNT(*) FROM (" + base + ")", args).fetchone()[0]
        page = min(page, max(0, (count - 1) // PAGE_SIZE))
        rows = con.execute(base + " ORDER BY " + SORTS[sort] + " LIMIT ? OFFSET ?",
                           [*args, PAGE_SIZE, page * PAGE_SIZE]).fetchall()
    return {"total": count, "page": page, "pageSize": PAGE_SIZE, "rows": [row_data(r, pack) for r in rows]}


def details(path: Path, key: str) -> dict:
    key = bounded_text(key, 128)
    with read_snapshot(path) as con:
        row = con.execute(*search.one(key)).fetchone()
        if row is None:
            raise LibraryError("That preset was not in the saved snapshot. Refresh the list.")
        tags = [dict(x) for x in con.execute(
            "SELECT t.name, t.grp, pt.origin, pt.confirmed FROM patch_tag pt JOIN tag t ON t.id=pt.tag_id "
            "WHERE pt.hash=? ORDER BY pt.confirmed DESC, t.name", (key,))]
        origins = [dict(x) for x in con.execute(
            "SELECT sf.rel, s.type, s.pack, po.idx, po.bank, po.slot, po.name "
            "FROM patch_origin po JOIN source_file sf ON sf.id=po.file_id JOIN source s ON s.id=sf.source_id "
            "WHERE po.patch_id=? ORDER BY s.type, sf.rel, po.idx", (row["id"],))]
        files = [dict(x) for x in con.execute("SELECT path, folder FROM patch_file WHERE hash=? ORDER BY path", (key,))]
        crates = [r[0] for r in con.execute("SELECT c.name FROM crate_patch cp JOIN crate c ON c.id=cp.crate_id "
                                             "WHERE cp.hash=? ORDER BY c.name", (key,))]
        slots = [dict(x) for x in con.execute("SELECT synth, bank, slot, place, name, read_at, how FROM slot_state "
                                               "WHERE hash=? ORDER BY synth, bank, slot", (key,))]
        for s in slots:
            s["instrument"] = instruments.label(s.pop("synth"))
        previews = [dict(x) for x in con.execute("SELECT path, kind FROM preview WHERE hash=? ORDER BY kind,path", (key,))]
        m = con.execute("SELECT last_heard, times_heard FROM meta WHERE hash=?", (key,)).fetchone()
    return {"row": row_data(row), "notes": row["notes"] or "", "tags": tags, "origins": origins,
            "files": files, "crates": crates, "slots": slots, "previews": previews,
            "lastHeard": m["last_heard"] if m else None, "timesHeard": (m["times_heard"] or 0) if m else 0}


def synthetic_index(path: Path, n=1):
    """Synthetic-only V1 schema fixture for package self-test and regression tests."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as con:
        con.executescript(SCHEMA)
        for table, cols in MIGRATIONS.items():
            for name, decl in cols:
                con.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
        con.executescript(LIVE_ORIGIN + ";")
        con.execute("INSERT INTO source(id,root,synth,type,pack) VALUES(1,'synthetic','take5','factory','Example Pack')")
        con.execute("INSERT INTO source_file(id,source_id,path,rel,status) VALUES(1,1,'synthetic/file','Factory/test.syx','ok')")
        for i in range(n):
            key = f"demo-{i:04d}"
            con.execute("INSERT INTO patch(id,synth,name,hash,data,fmt,kind) VALUES(?,?,?,?,?,?,?)",
                        (i+1,"take5" if i%2==0 else "sub37", f"Test bass {i:04d}",key,b"synthetic-only","syx","sound"))
            con.execute("INSERT INTO pid VALUES(?, 'BA', ?)", (key,i+1))
            con.execute("INSERT INTO meta(hash,rating,notes) VALUES(?,?,?)", (key, 4 if i==0 else 2, "Synthetic self-test metadata"))
            con.execute("INSERT INTO type_guess VALUES(?, ',Lead,', 'name', 2)", (key,))
            con.execute("INSERT INTO type_user VALUES(?, ',Bass,')", (key,))
            con.execute("INSERT INTO patch_origin(patch_id,file_id,idx,name,bank,slot) VALUES(?,1,?, ?,1,1)", (i+1,i,f"Example {i}"))
        con.execute("INSERT INTO tag VALUES(1,'warm','character')")
        con.execute("INSERT INTO patch_tag VALUES('demo-0000',1,'you',1)")
        con.execute("INSERT INTO crate VALUES(1,'Demo crate',NULL)")
        con.execute("INSERT INTO crate_patch VALUES(1,'demo-0000',1)")
        con.execute("INSERT INTO slot_state(synth,bank,slot,hash,read_at,place,how) VALUES('take5',1,1,'demo-0000',123,'U1-01','read')")
        con.commit()


def add_synthetic_packs(path: Path):
    """Add secondary, similarly named, literal wildcard and inactive packs to a fixture."""
    with closing(sqlite3.connect(path)) as con:
        for i, kind, pack in [
            (2, "paid", "Example Pack Deluxe"),
            (3, "free", "100%_ Space's Pack"),
            (4, "paid", "Empty Pack"),
            (5, "paid", "Hidden Pack"),
            (6, "user", None),
        ]:
            con.execute("INSERT INTO source(id,root,synth,type,pack) VALUES(?,?,?,?,?)",
                        (i, f"synthetic-{i}", "take5", kind, pack))
            con.execute("INSERT INTO source_file(id,source_id,path,rel,status) VALUES(?,?,?,?,?)",
                        (i, i, f"synthetic/file-{i}", f"Fixture/{i}.syx", "ok"))
        # Preset 1 is in several packs and has two copies in Deluxe. Preset 2 is
        # only in the original pack and an unpacked source; Hidden is put aside.
        con.executemany("INSERT INTO patch_origin(patch_id,file_id,idx) VALUES(?,?,?)",
                        [(1,2,0),(1,2,1),(1,3,0),(1,5,0),(2,6,0)])
        con.execute("INSERT INTO dup_aside VALUES('demo-0000','Fixture/5.syx',0)")
        con.commit()


def selftest():
    with tempfile.TemporaryDirectory(prefix="studiomanager2-test-") as tmp:
        root = Path(tmp)
        source = root / "source" / "patches.db"
        dest = root / "v2" / "snapshot.db"
        synthetic_index(source, 3)
        add_synthetic_packs(source)
        before = hashlib.sha256(source.read_bytes()).hexdigest()
        result = import_index(source, dest)
        assert result["total"] == 3
        assert result["packs"] == ["100%_ Space's Pack", "Example Pack", "Example Pack Deluxe"]
        assert query(dest, {"pack": "Example Pack", "source": "paid"})["total"] == 0
        assert query(dest, {"pack": "Example Pack", "source": "factory"})["total"] == 3
        rs = query(dest, {"text": "type:bass rating:>=4", "sort": "id"})
        assert rs["total"] == 1 and rs["rows"][0]["id"] == "BA001"
        d = details(dest, "demo-0000")
        assert d["row"]["typeUser"] and d["row"]["factory"] and d["crates"] == ["Demo crate"]
        assert d["notes"] == "Synthetic self-test metadata" and d["slots"][0]["place"] == "U1-01"
        from preset_edits import edit
        edit(dest, {"op":"metadata","keys":["demo-0000"],"changes":{"rating":5,"notes":"V2 synthetic edit","types":["Pad"],"addTags":["test"]}})
        edit(dest, {"op":"crate_create","name":"Preview test","query":""})
        edit(dest, {"op":"crate_members","name":"Preview test","keys":["demo-0000"],"add":True})
        assert query(dest, {"crate":"Preview test","rating":5})["total"] == 1
        import_index(source,dest)
        assert details(dest,"demo-0000")["notes"] == "V2 synthetic edit"
        assert query(dest, {"crate":"Preview test","rating":5})["total"] == 1
        assert dest.with_name("previous-snapshot.db").exists()
        assert hashlib.sha256(source.read_bytes()).hexdigest() == before
        assert not Path(str(source) + "-wal").exists() and not Path(str(source) + "-shm").exists()
    return {"passed": True}


def preview_audio(path: Path, request: dict):
    """Resolve only indexed recordings under V1's configured library root.
    Stream bounded, recognized audio bytes; never accept a renderer file path.
    """
    if not isinstance(request, dict) or set(request) != {"key", "index"}:
        raise LibraryError("Invalid preview request.")
    key = bounded_text(request["key"], 128)
    index = request["index"]
    if type(index) is not int or index < 0:
        raise LibraryError("Invalid preview selection.")
    with read_snapshot(path) as con:
        root = con.execute("SELECT value FROM setting WHERE key='library_root'").fetchone()
        rows = con.execute("SELECT path FROM preview WHERE hash=? ORDER BY kind,path", (key,)).fetchall()
    if not root or not root[0] or index >= len(rows):
        raise LibraryError("The recording or its configured library folder is not available.")
    folder = Path(root[0])
    file = Path(rows[index][0])
    if not folder.is_absolute() or not file.is_absolute():
        raise LibraryError("Recording requires an absolute library location.")
    folder, file = folder.resolve(), file.resolve()
    if not file.is_relative_to(folder) or not file.is_file():
        raise LibraryError("Recording is missing or outside the configured library folder.")
    limit = 5 * 1024 * 1024
    with file.open("rb") as stream:
        data = stream.read(limit+1)
    if len(data)>limit:
        raise LibraryError("This recording exceeds the 5 MiB preview limit.")
    suffix = file.suffix.lower()
    mime = None
    if suffix == ".wav" and data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        mime = "audio/wav"
    elif suffix == ".mp3" and (data[:3] == b"ID3" or len(data)>=2 and data[0]==255 and data[1]&224==224):
        mime = "audio/mpeg"
    elif suffix == ".ogg" and data[:4] == b"OggS":
        mime = "audio/ogg"
    elif suffix == ".flac" and data[:4] == b"fLaC":
        mime = "audio/flac"
    if not mime:
        raise LibraryError("This recording format is not supported for playback (WAV, MP3, OGG, FLAC).")
    return {"mime": mime, "data": base64.b64encode(data).decode("ascii")}
