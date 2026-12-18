"""The Waldorf Iridium MK2 as a TARGET (1.67, spec section 32; Nigel, 17 Dec 2026: *I really need to be able to
manage presets on the iridium. I need to be able to have the same treatment as the take 5 or sub37*).

There is still no SysEx route to the instrument (CLAUDE.md, and the 17 Dec MIDI-CI bench: Property Exchange
answers, but every resource is `canSet: none`). So patches travel as FILES on a transfer card - a microSD card
or a USB stick carrying our marker - and Nigel presses Import and Export on the Iridium. Everything here reads
or writes the card and the library; nothing talks to the instrument.

What the bench proved on 17 Dec 2026, and what this module rests on:

- **Import asks for a start slot** and has an *overwrite existing entries* box. Without the tick a taken slot
  pushes the patch to the next free one; with it the slot is replaced (bench checks 45, 47).
- **Several files import in FILE-NAME order** into consecutive slots (bench check 50: three files written in
  reverse order landed by name). That is what lets a whole range be written back exactly.
- **Export names every file `<five-digit slot>-<name>.qpat`** inside a numbered `export-NNN` folder (46). So
  the factory library's `00001-` ... `01248-` prefixes ARE the factory slots, and an export says where every
  patch sits.
- **A patch comes back byte for byte** (48): a factory patch and a renamed one, imported and exported again,
  matched the files that went in exactly. So a file's hash is an Iridium patch's identity across the trip,
  as it is everywhere else in Patches.
- **The name the Load page shows is the FIRST layer's** (47), and a song copy's bank field takes it into bank
  Songs though the Load page does not show a bank.

Nigel's choices the same evening: no backups; factory patches shown at their factory slots; the rest of the
record kept by hand; **song patches in 7000-7999, kept in step by Sync 7000s**; and (18:10) a way to put back a
factory slot he changed or deleted by accident.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import time

from sm import marker

from sm.patches.library.formats import FormatError, sha

from . import qpat

SYNTH = "iridium"
SONG_FIRST, SONG_LAST = 7000, 7999            # Nigel's song range (17 Dec 2026: "use 7000s for all of my song slots")
LAST_SLOT = 9999                              # Export names slots with five digits; nothing above is ever written
# The card's layout (1.68.4, Nigel: *the structure of the iridium card is confusing*). Two folders say which way
# things go - you IMPORT from 1 To Iridium, which only the app writes, and EXPORT into 2 From Iridium, which only the
# app reads - and the numbers keep them in that order on the Iridium's own file list. Studio Manager holds only the
# card's marker and the app's trash.
HOME = "Studio Manager"                       # the marker and the trash
MARKER = "studio-manager-card.json"
TO = "1 To Iridium"
FROM = "2 From Iridium"
SYNC_DIR = os.path.join(TO, "Song presets")                   # the Sync song presets set
OUTGOING = os.path.join(TO, "Factory presets")               # Restore factory presets
FROM_ALL = os.path.join(FROM, "All presets")                  # Get from synth, Back up, Update the slot list
FROM_FACTORY = os.path.join(FROM, "Factory presets")          # Mark factory presets
FROM_SONGS = os.path.join(FROM, "Song presets")               # Sync song presets
FOLDERS = (SYNC_DIR, OUTGOING, FROM_ALL, FROM_FACTORY, FROM_SONGS)
TRASH = os.path.join(HOME, "Trash")
OLD_TRASH = "SM_TRASH"                        # 1.67-1.68.3 put the trash at the card's root
RECORD = "iridium.json"
SONG_BANK = "Songs"

SLOT_NAME = re.compile(r"^(\d{5})-(.+)\.qpat$", re.I)
SKIP_DIRS = {"$RECYCLE.BIN", "System Volume Information", OLD_TRASH}


def show(rel: str) -> str:
    """A card folder as the Iridium's file list shows the way to it: '1 To Iridium › Song presets'."""
    return rel.replace("\\", "/").replace("/", " › ")


def _mine(root: str, dp: str, d: str) -> bool:
    """A folder no read may walk into: the app's own (marker and trash) and everything it writes for import."""
    return dp == root and d in (HOME, TO)


# ---------------------------------------------------------------- the transfer card

def is_ours(root: str) -> bool:
    try:
        return os.path.isfile(os.path.join(root, HOME, MARKER))
    except OSError:
        return False


def drives() -> list[str]:
    from sm.samples.mpc.card import drives as _drives
    return _drives()


def find_cards() -> list[str]:
    """Every mounted drive carrying our marker. A drive letter is never proof (the Deluge's ping, the MPC's card):
    a card is ours only once Set up a transfer card has written the marker to it."""
    return [r for r in drives() if is_ours(r)]


def claim(root: str) -> str:
    """Write our marker. Asked for, never done on the app's own initiative. -> the card's folder."""
    d = os.path.join(root, HOME)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, MARKER), "w", encoding="utf-8") as f:
        json.dump({"for": SYNTH, "made": time.strftime("%Y-%m-%d %H:%M"),
                   "note": "Studio Manager's transfer card for the Waldorf Iridium MK2"}, f, indent=2)
    lay_out(root)
    return d


def lay_out(root: str):
    """Every folder of the layout, so the Iridium's file list shows where each export goes before the first one."""
    for rel in FOLDERS:
        os.makedirs(os.path.join(root, rel), exist_ok=True)


# Where 1.67-1.68.3 put things, and where they go now. ALL / FACTORY / SONGS are the folders Nigel made on his card
# on 17 Dec 2026 for his first exports (by name, his).
OLD_PLACES = ((os.path.join(HOME, "7000s"), SYNC_DIR), (os.path.join(HOME, "To Iridium"), OUTGOING),
              ("ALL", FROM_ALL), ("FACTORY", FROM_FACTORY), ("SONGS", FROM_SONGS), (OLD_TRASH, TRASH),
              (os.path.join(TO, "Restore a factory preset"), OUTGOING))     # its 1.68.4 name


def _free(path: str) -> str:
    k, base = 2, path
    while os.path.exists(path):
        path = f"{base} ({k})"; k += 1
    return path


def tidy(root: str) -> dict:
    """Move a card set up before 1.68.4 into the layout, once. Everything is MOVED, never deleted: what was in an old
    folder goes inside its new one, and the emptied old folder only goes when nothing is left in it.
    -> {old card-relative path: new} for every folder or file that moved (the record's sync_export follows it)."""
    moved = {}
    if not is_ours(root):
        return moved
    lay_out(root)
    for old, new in OLD_PLACES:
        src = os.path.join(root, old)
        if not os.path.isdir(src):
            continue
        dst = os.path.join(root, new)
        os.makedirs(dst, exist_ok=True)
        for n in sorted(os.listdir(src)):
            to = _free(os.path.join(dst, n))
            shutil.move(os.path.join(src, n), to)
            moved[os.path.join(old, n)] = os.path.relpath(to, root)
        try:
            os.rmdir(src)                            # empty by now; a folder still holding something stays
        except OSError:
            pass
    return moved


def follow_moves(rec: dict, moved: dict) -> bool:
    """The record's last-sync export follows the folder it lived in. -> True when it changed."""
    old = rec.get("sync_export") or ""
    for a, b in moved.items():
        if os.path.normcase(old) == os.path.normcase(a) or os.path.normcase(old).startswith(os.path.normcase(a) + os.sep):
            rec["sync_export"] = b + old[len(a):]
            return True
    return False


def _home(root: str) -> str:
    if not is_ours(root):
        raise ValueError(f"{root} is not a transfer card: Set up a transfer card first")
    return os.path.join(root, HOME)


def _write_atomic(path: str, data: bytes):
    """Beside the destination, then renamed into place: a card pulled half-way never leaves a half patch where
    the Iridium's Import list would show it."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".~sm"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def to_trash(root: str, path: str) -> str:
    """Move a file or folder the app put on the card into the card's Studio Manager › Trash. Nothing on the card is deleted."""
    dest = os.path.join(root, TRASH, time.strftime("%Y-%m-%d %H%M%S"), os.path.relpath(path, root))
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    shutil.move(path, dest)
    return dest


def safe(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*]', "_", name or "").strip().rstrip(".") or "patch"


# ---------------------------------------------------------------- names and slots in files

def slot_in_name(fname: str):
    """'07003-PG04.qpat' -> 7003; a file not named by slot -> None. The Iridium's Export names every file this way
    (bench check 46), and so does the factory library."""
    m = SLOT_NAME.match(os.path.basename(fname or ""))
    if not m:
        return None
    n = int(m.group(1))
    return n if 1 <= n <= LAST_SLOT else None


def slot_file(slot: int, name: str) -> str:
    return f"{slot:05d}-{safe(name)}.qpat"


def name_of(data: bytes) -> str:
    return qpat.layers(data)[0].name


def rename(data: bytes, name: str, bank: str | None = None) -> bytes:
    """The same patch under a new name (and bank), written into the FIRST layer's header - the name the Load page
    lists (bench check 47). Only those two 32-byte fields change; the result is parsed again and every other byte
    compared, so a wrong offset can only refuse, never corrupt."""
    raw = name.encode("ascii", "replace")
    if len(raw) > qpat.FIELD:
        raise ValueError(f"'{name}' is longer than the Iridium's {qpat.FIELD} characters")
    first = qpat.layers(data)[0]
    out = bytearray(data)
    at = first.start + qpat.NAME_AT
    out[at:at + qpat.FIELD] = raw + bytes(qpat.FIELD - len(raw))
    touched = {range(at, at + qpat.FIELD)}
    if bank is not None:
        b = bank.encode("ascii", "replace")[:qpat.FIELD]
        at2 = first.start + qpat.BANK_AT
        out[at2:at2 + qpat.FIELD] = b + bytes(qpat.FIELD - len(b))
        touched.add(range(at2, at2 + qpat.FIELD))
    out = bytes(out)
    again = qpat.layers(out)                                   # still a whole, self-accounting patch
    if again[0].name != name or (bank is not None and again[0].bank != bank[:qpat.FIELD]):
        raise FormatError("the rename did not read back")
    if len(out) != len(data) or any(out[i] != data[i] for i in range(len(data))
                                    if not any(i in r for r in touched)):
        raise FormatError("the rename changed more than the name")
    return out


# ---------------------------------------------------------------- the record (on Drive)

def record_path(root: str) -> str:
    return os.path.join(root, marker.NAME, RECORD)


def load(root: str) -> dict:
    """{"slots": {"7003": {"hash", "name", "how", "at"}}, "sync": {name: hash}, "sent": [...]}.
    `slots` holds only what is NOT a factory slot as the factory library says - the factory slots come from
    the file names every time, so a factory patch is never recorded twice. A factory slot Nigel changed is
    recorded here too, and that entry wins."""
    try:
        with open(record_path(root), encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    d.setdefault("slots", {}); d.setdefault("sync", {}); d.setdefault("sent", [])
    return d


def save(root: str, rec: dict):
    p = record_path(root)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(rec, f, indent=1, sort_keys=True)
    os.replace(tmp, p)


def factory_slots(db, rec: dict | None = None) -> dict:
    """{slot: (hash, name)}: the Iridium's factory layout. Once Mark factory presets has read a factory-reset
    Iridium (1.68) that read IS the layout (`rec["factory"]`); before it, every factory file whose name carries its
    slot (00001- ... 01248-) stands in for it."""
    if rec and rec.get("factory"):
        return {int(k): (v["hash"], v.get("name", "")) for k, v in rec["factory"].items()}
    out = {}
    for r in db.q("SELECT p.hash, p.name, sf.rel FROM patch p JOIN live_origin po ON po.patch_id=p.id "
                  "JOIN source_file sf ON sf.id=po.file_id JOIN source s ON s.id=sf.source_id "
                  "WHERE p.synth=? AND s.type='factory'", (SYNTH,)):
        n = slot_in_name(r["rel"])
        if n and n not in out:
            out[n] = (r["hash"], r["name"])
    return out


def on_iridium(db, rec: dict) -> dict:
    """{slot: {"hash", "name", "how"}} - the whole picture: factory slots, then the record over them. An entry
    whose hash is None is a slot known to be EMPTY (deleted on the instrument) and is left out."""
    out = {n: {"hash": h, "name": nm, "how": "factory"} for n, (h, nm) in factory_slots(db, rec).items()}
    for k, v in rec["slots"].items():
        n = int(k)
        if v.get("hash"):
            out[n] = {"hash": v["hash"], "name": v.get("name", ""), "how": v.get("how", "marked")}
        else:
            out.pop(n, None)
    return out


def to_db(db, rec: dict, when=None):
    """Put the record into slot_state, so the list's bold rows, the details' "On the Iridium 7003", the song
    card's slot and every other reader of slot_state see the Iridium the way they see the Take 5."""
    rows = [{"bank": 0, "slot": n, "place": str(n), "name": v["name"], "hash": v["hash"], "info": v["how"]}
            for n, v in sorted(on_iridium(db, rec).items())]
    db.set_slots(SYNTH, rows, how="record", replace_all=True, when=when)


def mark(rec: dict, slot: int, h: str | None, name: str = "", how: str = "marked"):
    """Mark a slot as holding a patch (h), or as empty (h None)."""
    if not 1 <= slot <= LAST_SLOT:
        raise ValueError(f"slot {slot} is outside 1-{LAST_SLOT}")
    rec["slots"][str(slot)] = {"hash": h, "name": name, "how": how, "at": time.strftime("%Y-%m-%d %H:%M")}


def unmark(rec: dict, slot: int):
    """Forget what the record says about a slot, so a factory slot reads as factory again."""
    rec["slots"].pop(str(slot), None)


# ---------------------------------------------------------------- writing restores

def send(root: str, items: list) -> list[str]:
    """Write presets into 1 To Iridium › Factory presets. items: [(file name, bytes)]. -> the card paths."""
    _home(root)
    out_dir = os.path.join(root, OUTGOING)
    paths = []
    for fname, data in items:
        p = os.path.join(out_dir, fname)
        _write_atomic(p, data)
        paths.append(p)
    return paths


def clear_outgoing(root: str) -> int:
    """Move everything in 1 To Iridium › Factory presets to the card's trash. -> how many files."""
    _home(root)
    d = os.path.join(root, OUTGOING)
    n = 0
    if os.path.isdir(d):
        for f in sorted(os.listdir(d)):
            to_trash(root, os.path.join(d, f)); n += 1
    return n


def restore_factory(root: str, db, slots: list[int]) -> list[tuple]:
    """Put factory patches back on the card, each named by its own factory slot, for Import with overwrite on.
    -> [(slot, name, card path)]. Raises for a slot the factory library has no patch for."""
    fac = factory_slots(db, load_for(db))
    items, got = [], []
    for s in sorted(set(slots)):
        if s not in fac:
            raise ValueError(f"slot {s} is not a factory slot")
        h, name = fac[s]
        data = db.one("SELECT data FROM patch WHERE hash=?", (h,))
        items.append((slot_file(s, name), data))
        got.append((s, name))
    paths = send(root, items)
    return [(s, n, p) for (s, n), p in zip(got, paths)]


# ---------------------------------------------------------------- reading the card

def card_patches(root: str, skip_own: bool = True) -> list[dict]:
    """Every .qpat on the card except what the app itself put there (To Iridium, 7000s) and the card's trash.
    -> [{"path", "rel", "slot", "data", "hash", "name", "problem"}]. A file that will not parse is listed with
    its problem, never dropped."""
    out = []
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in SKIP_DIRS and not (skip_own and _mine(root, dp, d))]
        for fn in sorted(fns):
            if not fn.lower().endswith(".qpat"):
                continue
            path = os.path.join(dp, fn)
            item = {"path": path, "rel": os.path.relpath(path, root), "slot": slot_in_name(fn), "data": b"",
                    "hash": "", "name": os.path.splitext(fn)[0], "problem": ""}
            try:
                with open(path, "rb") as f:
                    data = f.read()
                item.update(data=data, hash=sha(data), name=name_of(data) or item["name"])
            except (OSError, FormatError) as e:
                item["problem"] = str(e)
            out.append(item)
    return out


def newest_export(root: str, first: int = SONG_FIRST, last: int = SONG_LAST) -> str:
    """The newest folder on the card holding slot-named patches in [first, last]: what Export of the 7000s made.
    -> '' when there is none."""
    best, when = "", -1.0
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in SKIP_DIRS and not _mine(root, dp, d)]
        hits = [f for f in fns if (slot_in_name(f) or 0) and first <= slot_in_name(f) <= last]
        if hits:
            t = max(os.path.getmtime(os.path.join(dp, f)) for f in hits)
            t = max(t, os.path.getmtime(dp))
            if t > when:
                best, when = dp, t
    return best


def read_export(folder: str, first: int = SONG_FIRST, last: int = SONG_LAST, progress=None) -> dict:
    """{slot: {"name", "hash", "data", "file"}} for the slot-named patches in one export folder, in range."""
    out = {}
    names = [fn for fn in sorted(os.listdir(folder)) if (slot_in_name(fn) or 0) and first <= slot_in_name(fn) <= last]
    for i, fn in enumerate(names):
        s = slot_in_name(fn)
        if progress:
            progress(i, len(names), fn)
        with open(os.path.join(folder, fn), "rb") as f:
            data = f.read()
        out[s] = {"name": name_of(data), "hash": sha(data), "data": data, "file": fn}
    return out


# ---------------------------------------------------------------- Sync 7000s

class Change:
    """One line of a Sync 7000s plan."""

    # what: in step | from iridium | from app | both | new on iridium | gone on iridium | gone in app | not a song
    def __init__(self, name, what, iridium=None, app=None, base=None):
        self.name, self.what = name, what
        self.iridium, self.app, self.base = iridium, app, base   # {"hash", "data", ...} or None; base a hash
        self.choice = {"both": "", "gone on iridium": "drop"}.get(what, "")   # "iridium" | "app" | "drop" | "keep"

    def __repr__(self):
        return f"Change({self.name!r}, {self.what!r})"


def plan_sync(export: dict, app: dict, base: dict) -> list:
    """Compare three views of the song range, BY NAME, decided by each file's hash, never by a date:

    export  {slot: {"name", "hash", "data"}}   what the Iridium holds now (the export just read)
    app     {name: {"hash", "data", "path"}}   the library's Iridium song copies, newest per name
    base    {name: hash}                       what the last sync wrote

    A song patch's slot is not part of its identity: the set is PACKED from 7000 at every sync, and the patch is
    loaded by hand, so moving it costs nothing. Its name is.
    """
    on = {}
    for s in sorted(export):
        e = export[s]
        on.setdefault(e["name"], e)                  # two slots with one name: the lower slot is the song's
    names = sorted(set(on) | set(app) | set(base), key=str.upper)
    out = []
    from sm.patches.library.songcopy import song_of
    for n in names:
        i, a, b = on.get(n), app.get(n), base.get(n)
        ih, ah = (i or {}).get("hash"), (a or {}).get("hash")
        if i and not song_of(n):
            out.append(Change(n, "not a song", i, a, b)); continue
        if i and a:
            if ih == ah:
                what = "in step"
            elif ah == b:
                what = "from iridium"
            elif ih == b:
                what = "from app"
            else:
                what = "both"
        elif i and not a:
            what = "new on iridium" if not b else ("gone in app" if ih == b else "both")
        elif a and not i:
            what = "from app" if not b else ("gone on iridium" if ah == b else "both")
        else:
            continue                                  # only in the base: gone on both sides
        out.append(Change(n, what, i, a, b))
    return out


def unresolved(plan: list) -> list:
    return [c for c in plan if c.what in ("both", "gone on iridium") and not c.choice]


def result_set(plan: list) -> list:
    """[(name, data)] - what the 7000s will hold after this sync, sorted by name so the slot order is stable.
    Raises if a choice is still to be made: nothing is written until every change is decided."""
    if unresolved(plan):
        raise ValueError("choose for: " + ", ".join(c.name for c in unresolved(plan)))
    keep = []
    for c in plan:
        if c.what in ("in step", "from app"):
            src = c.app or c.iridium
        elif c.what in ("from iridium", "new on iridium", "not a song"):
            src = c.iridium
        elif c.what == "gone in app":
            continue
        elif c.what == "gone on iridium":
            src = c.app if c.choice == "keep" else None
        else:                                         # both
            src = {"iridium": c.iridium, "app": c.app}.get(c.choice)
        if src and src.get("data"):
            keep.append((c.name, src["data"]))
    keep.sort(key=lambda x: x[0].upper())
    if len(keep) > SONG_LAST - SONG_FIRST + 1:
        raise ValueError(f"{len(keep)} song presets do not fit in {SONG_FIRST}-{SONG_LAST}")
    return keep


def taken_in(plan: list) -> list:
    """The changes whose Iridium copy should come into the library as the song's new version."""
    return [c for c in plan if (c.what in ("from iridium", "new on iridium"))
            or (c.what == "both" and c.choice == "iridium")]


def write_set(root: str, keep: list) -> list[str]:
    """Write the whole set to the card's 7000s folder, packed from 7000 and named by slot, after moving the last
    set to the card's trash. -> the card paths, in slot order."""
    _home(root)
    d = os.path.join(root, SYNC_DIR)
    if os.path.isdir(d) and os.listdir(d):
        to_trash(root, d)
    os.makedirs(d, exist_ok=True)
    paths = []
    for k, (name, data) in enumerate(keep):
        p = os.path.join(d, slot_file(SONG_FIRST + k, name))
        _write_atomic(p, data)
        paths.append(p)
    return paths


def stale_export(rec: dict, card: str, folder: str) -> bool:
    """An export read by an earlier sync, or made before it, says nothing about the Iridium NOW - and reading one
    would turn every change made in the app since into a "change on the Iridium" and undo it. Files keep their old
    dates through Export (bench check 48), so the FOLDER's date and name are what is compared."""
    if not folder or not rec.get("synced_ts"):
        return False
    if rec.get("sync_export") and os.path.normcase(rec["sync_export"]) == os.path.normcase(os.path.relpath(folder, card)):
        return True
    return os.path.getmtime(folder) <= rec["synced_ts"]


def last_set(card: str, rec: dict) -> str:
    """1.68.3: the set the last sync wrote, still on the card - or '' when there is none, or it no longer holds exactly
    what the record says that sync wrote. Read in place of a new export only when Nigel says nothing has changed on
    the Iridium since that sync (it is what the Iridium was given, so it is what it holds unless he edited there)."""
    if not rec.get("sync") or not is_ours(card):
        return ""
    d = os.path.join(card, SYNC_DIR)
    if not os.path.isdir(d):
        return ""
    try:
        have = {e["name"]: e["hash"] for e in read_export(d).values()}
    except (OSError, FormatError):
        return ""
    return d if have == rec["sync"] else ""


def after_sync(rec: dict, keep: list, export_rel: str = ""):
    """When the set is written: the 7000s ARE the set, slot for slot, and the set is the new base."""
    for k in [k for k in rec["slots"] if SONG_FIRST <= int(k) <= SONG_LAST]:
        del rec["slots"][k]
    for i, (name, data) in enumerate(keep):
        mark(rec, SONG_FIRST + i, sha(data), name, how="sync")
    rec["sync"] = {name: sha(data) for name, data in keep}
    rec["synced_at"] = time.strftime("%Y-%m-%d %H:%M")
    rec["synced_ts"] = time.time()
    rec["sync_export"] = export_rel


def in_song_range(slot: int) -> bool:
    return SONG_FIRST <= slot <= SONG_LAST


# ---------------------------------------------------------------- the app's song copies

def app_songs(db, root: str) -> dict:
    """{name: {"hash", "data", "path"}} - the Iridium song copies in Patches\\Iridium\\Songs, one per name. Two files
    with one name (a copy kept twice) give the newer file."""
    out, when = {}, {}
    for r in db.q("SELECT p.name, p.hash, p.data, sf.path, sf.mtime FROM patch p JOIN live_origin po "
                  "ON po.patch_id=p.id JOIN source_file sf ON sf.id=po.file_id JOIN source s ON s.id=sf.source_id "
                  "WHERE p.synth=? AND s.type='songs'", (SYNTH,)):
        name = (r["name"] or "").strip()
        if name and (r["mtime"] or 0) >= when.get(name, -1):
            when[name] = r["mtime"] or 0
            path = r["path"] or ""                   # the scanner stores the whole path (1.68.2: this used to
            if not os.path.isabs(path):             # join it onto root again, which found no file at all)
                path = os.path.join(root, *path.split("/"))
            out[name] = {"hash": r["hash"], "data": r["data"], "path": path}
    return out


# ---------------------------------------------------------------- song presets under an old song ID (1.68.2)
# Nigel, 17 Dec 2026: ZZ06 became ER01 before 1.68.1 renamed presets with their song, so the Iridium and the library
# still had a preset called ZZ06 - and Get from synth filed it under Songs › ZZ06, a song that no longer exists.
# Studio's history.txt holds every Change genre (sm.patterns.songmove.id_changes, followed through), so a preset
# named by an ID that has no card follows it to the ID that has one - the same catch-up the Deluge's song files got
# in 1.65. `ids` is {old ID: ID now}; `cards` the IDs that have a song card.

def follow_name(name: str, ids: dict, cards) -> str:
    """'ZZ06' -> 'ER01' and 'ZZ06A' -> 'ER01A' when ZZ06 has no card and became ER01, which has one; else ''."""
    from sm.patches.library.songcopy import song_of
    sid = song_of(name)
    if not sid or sid in cards:
        return ""
    to = (ids or {}).get(sid, "")
    if not to or to == sid or to not in cards:
        return ""
    return to + (name or "").strip()[len(sid):].upper()


def follow_export(export: dict, ids: dict, cards) -> dict:
    """The export with every preset under an old song ID renamed INSIDE to the ID it became (`was` says what it was
    called). Used where the result is the song's preset - Sync song presets and what Get from synth keeps - never for
    the slot record, which says what the Iridium really holds."""
    out = {}
    for s, e in export.items():
        to = follow_name(e.get("name", ""), ids, cards)
        if to:
            data = rename(e["data"], to)
            e = dict(e, name=to, data=data, hash=sha(data), was=e["name"])
        out[s] = e
    return out


def behind(app: dict, ids: dict, cards) -> list[dict]:
    """The library's Iridium song copies still under an old song ID: [{"name", "to", "path"}], sorted by name."""
    out = []
    for name, a in sorted(app.items(), key=lambda kv: kv[0].upper()):
        to = follow_name(name, ids, cards)
        if to and a.get("path"):
            out.append({"name": name, "to": to, "path": a["path"]})
    return out


def catch_up(root: str, items: list, song_label=None) -> tuple[dict, list]:
    """Write each one renamed inside into the song it now belongs to. Nothing is written over: a copy already there
    with the same bytes is left as it is. -> ({old hash: new hash} for the song cards, [old paths to take out]).
    The old files are NOT removed here - that is sm/deletion.py's job, so Undo can bring them back."""
    from sm.patches.library import songcopy
    pairs, old = {}, []
    for it in items:
        with open(it["path"], "rb") as f:
            data = f.read()
        new = rename(data, it["to"])
        sid = songcopy.song_of(it["to"])
        folder = songcopy.folder_for(root, SYNTH, sid, song_label(sid) if song_label else sid)
        path = os.path.join(folder, songcopy.file_name(SYNTH, it["to"]))
        stem, ext = os.path.splitext(path)
        k = 2
        while os.path.exists(path):
            with open(path, "rb") as f:
                if f.read() == new:
                    break
            path = f"{stem} ({k}){ext}"; k += 1
        if not os.path.exists(path):
            _write_atomic(path, new)
        pairs[sha(data)] = sha(new)
        old.append(it["path"])
    return pairs, old


def leftovers(paths: list) -> list:
    """What to take out after a catch-up: an old song folder that held nothing else goes whole, so no empty ZZ06
    folder is left in Songs; otherwise just the file."""
    out, by = [], {}
    for p in paths:
        by.setdefault(os.path.dirname(p), []).append(p)
    for d, ps in by.items():
        try:
            rest = [n for n in os.listdir(d) if os.path.join(d, n) not in ps]
        except OSError:
            rest = ["?"]
        out += [d] if not rest else ps
    return out


def user_pack_dir(root: str, pack: str) -> str:
    from sm.patches.library.layout import sources_dir
    return os.path.join(sources_dir(root, SYNTH, "User"), safe(pack))



# ---------------------------------------------------------------- reading the whole Iridium (1.68)
# Nigel, 17 Dec 2026: the app showed 1,245 presets on the Iridium and the instrument holds 3,099, and he chose to
# read it the way the other synths are read - Get from synth, Mark factory presets, Back up, Update the slot list -
# from an Export of every slot on the card. Export writes every file as <slot>-<name>.qpat (bench check 46) and
# byte for byte (check 48), so an export IS a read of the instrument.

def load_for(db) -> dict:
    root = db.setting("library_root") if hasattr(db, "setting") else ""
    return load(root) if root else {"slots": {}, "sync": {}, "sent": []}


def exports(card: str) -> list[dict]:
    """Every folder on the card holding presets named by slot, newest first:
    [{"folder", "rel", "count", "first", "last", "when"}]. The app's own folders and the card's trash are left out,
    so the 7000s set or a restore waiting to be imported is never taken for a read."""
    out = []
    for dp, dns, fns in os.walk(card):
        dns[:] = sorted(d for d in dns if d not in SKIP_DIRS and not _mine(card, dp, d))
        slots = [slot_in_name(f) for f in fns]
        slots = [x for x in slots if x]
        if slots:
            out.append({"folder": dp, "rel": os.path.relpath(dp, card), "count": len(slots), "first": min(slots),
                        "last": max(slots), "when": os.path.getmtime(dp)})
    out.sort(key=lambda e: -e["when"])
    return out


def read_folder(folder: str, progress=None) -> dict:
    """{slot: {"name", "hash", "data", "file"}} for every preset in one export folder."""
    return read_export(folder, 1, LAST_SLOT, progress)


def set_whole(db, rec: dict, export: dict):
    """The record becomes exactly what the export holds: a slot in it holds that preset, a slot not in it is empty.
    Only what differs from the factory layout is written down, as always."""
    fac = factory_slots(db, rec)
    rec["slots"] = {}
    for s, e in export.items():
        if fac.get(s, (None,))[0] != e["hash"]:
            mark(rec, s, e["hash"], e["name"], "read")
    for s in fac:
        if s not in export:
            mark(rec, s, None, "", "read")
    rec["read_at"] = time.strftime("%Y-%m-%d %H:%M")


def set_factory(rec: dict, export: dict):
    """Mark factory presets: the export of a factory-reset Iridium is its factory layout. Every slot then holds its
    factory preset, so nothing else is recorded - and the last sync no longer describes the Iridium (a reset
    clears the 7000s too), so it is forgotten, and the next Sync song presets puts every song preset back."""
    rec["factory"] = {str(s): {"hash": e["hash"], "name": e["name"]} for s, e in sorted(export.items())}
    rec["slots"] = {}
    rec["sync"] = {}
    rec.pop("sync_export", None)
    rec["factory_at"] = time.strftime("%Y-%m-%d %H:%M")


def kinds_of(db) -> dict:
    """{hash: set of source types} for every Iridium preset in the library."""
    out = {}
    for r in db.q("SELECT p.hash, s.type FROM patch p JOIN live_origin po ON po.patch_id=p.id JOIN source_file sf "
                  "ON sf.id=po.file_id JOIN source s ON s.id=sf.source_id WHERE p.synth=?", (SYNTH,)):
        out.setdefault(r["hash"], set()).add(r["type"])
    return out


def to_keep(db, export: dict, factory: bool) -> list[dict]:
    """What a read should add to the library: for Get from synth, presets the library has not got; for Mark
    factory presets, every preset that has no copy in Sources › Factory yet (that copy is what marks it F)."""
    have = kinds_of(db)
    out = []
    for s, e in sorted(export.items()):
        k = have.get(e["hash"])
        if (factory and "factory" not in (k or ())) or (not factory and not k):
            out.append(dict(e, slot=s))
    return out


def keep(root: str, items: list, pack: str, factory: bool, song_label=None) -> list[str]:
    """Write kept presets into the library. A preset named by a song ID becomes that song's copy (not for a
    factory read); the rest go to Sources › Factory or Sources › User › <pack>, under the export's own file name,
    so a factory file still says its slot. Nothing is written over. -> the paths written."""
    from sm.patches.library import songcopy
    from sm.patches.library.layout import sources_dir
    out = []
    base = os.path.join(sources_dir(root, SYNTH, "Factory" if factory else "User"), safe(pack))
    for e in items:
        sid = "" if factory else songcopy.song_of(e["name"])
        if sid:
            folder = songcopy.folder_for(root, SYNTH, sid, song_label(sid) if song_label else sid)
            name = songcopy.file_name(SYNTH, e["name"])
        else:
            folder, name = base, e.get("file") or slot_file(e["slot"], e["name"])
        path = os.path.join(folder, name)
        stem, ext = os.path.splitext(path)
        k = 2
        while os.path.exists(path):
            path = f"{stem} ({k}){ext}"; k += 1
        _write_atomic(path, e["data"])
        out.append(path)
    return out


def backup(root: str, folder: str, when: str | None = None, progress=None) -> tuple[str, int]:
    """Back up: the export, copied whole into Patches › Iridium › Backups › <date>. Backups is never scanned, so a
    backup never comes back as presets; to put one back, copy its folder to the card and Import it. -> (folder, n)."""
    from sm.patches.library.layout import backups_dir
    when = when or time.strftime("%Y-%m-%d %H%M")
    dest = os.path.join(backups_dir(root, SYNTH), f"Iridium {when}")
    k = 2
    while os.path.exists(dest):
        dest = os.path.join(backups_dir(root, SYNTH), f"Iridium {when} ({k})"); k += 1
    os.makedirs(dest)
    files = [f for f in sorted(os.listdir(folder)) if f.lower().endswith(".qpat")]
    for n, f in enumerate(files):
        if progress:
            progress(n, len(files), f)
        shutil.copy2(os.path.join(folder, f), os.path.join(dest, f))
    return dest, len(files)


def outgoing(root: str) -> list[str]:
    d = os.path.join(root, OUTGOING)
    return sorted(os.listdir(d)) if os.path.isdir(d) else []
