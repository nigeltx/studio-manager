"""TARGETS › DELUGE, read-only (spec 12.3): list every file under PATTERNS on the Deluge — over USB with the Community
Firmware's file commands (sm.usb.link, proven for the Sample Manager), or from the card in a reader — read each one
and work out which library pattern it is. Nothing is ever written to the Deluge in version 0.1."""
from __future__ import annotations

import logging
import os
import time

from sm.patterns import model as m

log = logging.getLogger("sm.patterns.deluge")
TOP = "PATTERNS"


def kind_for(rel: str) -> str:
    parts = [x.upper() for x in rel.replace("\\", "/").split("/")]
    if "RHYTHMIC" in parts and "DRUM" in parts:
        return "drum"
    if "RHYTHMIC" in parts:
        return "kit"
    return "melodic"


def find_cards() -> list[str]:
    """Drive roots that look like a Deluge card (a PATTERNS folder, or SAMPLES and KITS)."""
    roots = []
    try:
        import psutil
        for p in psutil.disk_partitions(all=False):
            r = p.mountpoint
            if os.path.isdir(os.path.join(r, TOP)) or (os.path.isdir(os.path.join(r, "SAMPLES"))
                                                       and os.path.isdir(os.path.join(r, "KITS"))):
                roots.append(r)
    except Exception:  # noqa: BLE001
        pass
    return roots


def _entry(rel: str, size: int, mtime: float, data: bytes) -> dict:
    e = {"path": rel, "size": size, "mtime": mtime, "data": data, "kind": kind_for(rel), "hash": "", "problem": ""}
    try:
        p = m.read_deluge(data, os.path.splitext(os.path.basename(rel))[0], e["kind"])
        e["hash"] = p.hash
    except m.PatternFileError as ex:
        e["problem"] = str(ex)
    return e


def read_card(root: str, progress=None) -> list[dict]:
    base = os.path.join(root, TOP)
    if not os.path.isdir(base):
        return []
    paths = []
    for dirpath, _dirs, names in os.walk(base):
        for n in names:
            if n.lower().endswith(".xml"):
                paths.append(os.path.join(dirpath, n))
    out = []
    for i, p in enumerate(sorted(paths)):
        rel = os.path.relpath(p, root).replace("\\", "/")
        if progress:
            progress(i, len(paths), rel)
        st = os.stat(p)
        with open(p, "rb") as f:
            out.append(_entry(rel, st.st_size, st.st_mtime, f.read()))
    return out


def read_usb(progress=None, link=None, cache: dict | None = None) -> list[dict]:
    """cache: {(path, size, mtime): data} from the last read, so unchanged files aren't fetched again."""
    from sm.usb.link import connect, fat_time
    own = link is None
    link = link or connect()
    try:
        found = []

        def walk(path):
            try:
                items = link.listdir(path)
            except FileNotFoundError:
                return
            for it in items:
                name = it.get("name", "")
                if name in (".", ".."):
                    continue
                full = f"{path}/{name}"
                if it.get("attr", 0) & 0x10:
                    walk(full)
                elif name.lower().endswith(".xml"):
                    found.append((full.lstrip("/"), int(it.get("size", 0)),
                                  fat_time(it.get("date", 0), it.get("time", 0))))
        walk("/" + TOP)
        out = []
        for i, (rel, size, mtime) in enumerate(sorted(found)):
            if progress:
                progress(i, len(found), rel)
            data = (cache or {}).get((rel, size, mtime))
            if data is None:
                data = link.read("/" + rel)
            out.append(_entry(rel, size, mtime, data))
        return out
    finally:
        if own:
            link.close_link()


def read(source: str, progress=None, cache=None) -> tuple[list[dict], str]:
    """source 'usb' or a card's drive / folder. -> (files, how it was read)."""
    if source == "usb":
        return read_usb(progress, cache=cache), "USB"
    return read_card(source, progress), f"card {source}"


# ------------------------------------------------------------------ matching (spec Table 12.2)
def match(files: list[dict], lib) -> dict:
    """-> {path: (state, pattern or None)}: 'current' (a library pattern or song copy), 'old' (an older revision of
    one), 'kept' (an imported or kept pattern), 'retired' (from a pattern set retired in 1.1), 'yours' or 'problem'.

    1.21: a file holding a pattern translated into another standard — the GM1 copy sent for the MPC — is that
    pattern, so it matches as 'current' or 'kept' like the one in its own standard. Before, its rows were in the target's order,
    its hash matched nothing the library knew, and the grid called it a file of Nigel's own."""
    current = lib.by_hash()
    trans = lib.translated_index() if hasattr(lib, "translated_index") else {}
    out = {}
    for f in files:
        h = f.get("hash")
        if f.get("problem"):
            out[f["path"]] = ("problem", None)
        elif h in current and current[h].source in ("claude", "song"):
            out[f["path"]] = ("current", current[h])
        elif h in lib.old_hashes:
            out[f["path"]] = ("old", lib.find(lib.old_hashes[h]))
        elif h in current:                    # one of your own, already kept on the PC (or an import)
            out[f["path"]] = ("kept", current[h])
        elif h in trans:                      # 1.21: the same pattern, written in another standard
            p = trans[h][0]
            out[f["path"]] = ("current" if p.source in ("claude", "song") else "kept", p)
        elif h in getattr(lib, "retired", ()):
            out[f["path"]] = ("retired", None)
        else:
            out[f["path"]] = ("yours", None)
    return out


def states_by_pattern(files: list[dict], lib) -> dict:
    """-> {pattern id: 'current' | 'old'}: on the Deluge as it is, or an older revision of it."""
    res = {}
    for f in files:
        st, obj = match([f], lib)[f["path"]]
        if obj is None:
            continue
        if st in ("current", "kept"):
            res[obj.pid] = "current"
        elif st == "old":
            res.setdefault(obj.pid, "old")
    return res


def standards_by_pattern(files: list[dict], lib) -> dict:
    """1.22: {pattern id: [standard, …]} — which standards each pattern is on the Deluge in, so the list can say
    that a pattern is there twice (in two standards, one per machine) instead of showing one dot for both.
    A pattern's own standard is named by its layout, not by "". Sorted with its own first."""
    trans = lib.translated_index() if hasattr(lib, "translated_index") else {}
    out: dict = {}
    for f in files:
        hit = trans.get(f.get("hash"))
        if hit is None:
            continue
        p, std = hit
        own = p.kit_layout
        name = std or own
        seen = out.setdefault(p.pid, [])
        if name not in seen:
            seen.append(name)
    for pid, names in out.items():
        names.sort(key=lambda n: (n != _own_of(lib, pid), n))
    return out


def _own_of(lib, pid: str) -> str:
    p = lib.find(pid)
    return p.kit_layout if p is not None else ""


def _same_cell(path: str, p) -> bool:
    """A file named by the pattern's ID (PCBS014 …, PG01 DR …)."""
    base = os.path.splitext(os.path.basename(path))[0]
    return base == p.pid or base.startswith(p.pid + " ")


def when_text(t: float) -> str:
    return time.strftime("%d %b %H:%M", time.localtime(t)) if t else "never"
