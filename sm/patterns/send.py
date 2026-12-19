"""Send to Deluge (spec 0.2, section 13): plan, apply and undo.

Every change is planned against what is on the Deluge now (read again first) and shown before anything is written.
Each file is written to a temporary name, read back and compared byte for byte, then given its real name. Replaced
files go to SM_TRASH at the top of the card (outside PATTERNS, so the Deluge's pattern browser never lists them);
nothing is ever deleted. A file the app didn't write is never overwritten.

Two ways to reach the Deluge, with the same calls: CardTarget (the card in a reader) and UsbTarget (the Deluge's own
USB cable and the Community Firmware's file commands, pm/usb/link.py).
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import time
from dataclasses import asdict, dataclass, field

from sm.patterns import deluge as dl
from sm.patterns import model as m
from sm import marker, trash
from sm.patterns import standards as S    # 1.22: 'standards' is make_plan's parameter, so the registry is S

log = logging.getLogger("sm.patterns.send")
SONGS = "SONGS"                    # 1.65: where the Deluge keeps its songs (sm.deluge.TOP)
TRASH = trash.NAME                 # 1.23: one name for both sections (sm/trash.py)
KINDS = ("new", "replace", "rename", "uptodate", "blocked")
SECONDS_PER_FILE_USB = 1.0


class SendError(RuntimeError):
    pass


# ------------------------------------------------------------------ where files go (spec Table 7.3)
def safe(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*]', "_", name).strip().rstrip(".")


def translated_name(p, standard: str = "", many: bool = True) -> bool:
    """1.21: whether the file this send writes is a translation, and so carries the standard in its name. A pattern
    written to its own standard keeps the name it has always had, so nothing already on the card is renamed.

    1.33.3: `many` is whether this send writes MORE THAN ONE standard, and with one it is False and nothing
    carries a suffix. The suffix exists so two files can sit on the card at once - 1.21 wrote it for two
    machines at once, when Nigel had two. He has one since 1.46 and `DEFAULT_SENDS` is one standard,
    so with one ticked the suffix only buys a second file per pattern, the other of them stale. One standard
    therefore writes the plain name whatever it is in, and a send lands on the file already there as a new
    revision; tick a second and the suffix comes back, because then it is telling two files apart.

    The name no longer says which standard a file holds, which is fine because it never decided that: a file
    is matched by `model.translated_hash(p, std)`, the hash of what was written (1.21). Only a person reading
    the Deluge's screen loses the label, and with one standard there is nothing there to tell apart."""
    return bool(standard) and many and p.kind in ("kit", "drum") and standard != p.kit_layout


def target_path(p, lib, standard: str = "", many: bool = True) -> str:
    """Where Send puts a pattern (spec Table 11.7): a library pattern in its genre's folder, a song copy in its song's
    folder, an imported or kept pattern in Imported or User; always named by its ID.

    1.21: a pattern sent in a standard that is not its own gets that standard on the end of the name —
    "PCDR014 Drums GM1.XML" beside "PCDR014 Drums.XML" — so the same pattern can sit on the card in two
    standards at the same time, one per machine, and each send knows which file is its own."""
    if p.source == "song":
        folder = os.path.basename(lib.song_folders.get(p.song, "")) or p.song
    elif p.source == "claude":
        folder = p.genre_folder or "No genre"       # 1.12: Psy/Chill, the two levels the library has
    else:
        folder = "Imported" if p.source == "imported" else "User"
    top = "PATTERNS/MELODIC" if p.kind == "melodic" else \
        "PATTERNS/RHYTHMIC/DRUM" if p.kind == "drum" else "PATTERNS/RHYTHMIC/KIT"
    where = "/".join(safe(x) for x in str(folder).replace("\\", "/").split("/") if x)
    name = safe(p.label) + (f" {safe(standard)}" if translated_name(p, standard, many) else "")
    return f"{top}/{where}/{name}.XML"


@dataclass
class Line:
    kind: str                    # new, replace, rename, uptodate, blocked
    pid: str
    label: str
    path: str                    # where the pattern ends up
    old: str = ""                # replace: the file that goes to the trash; rename: the file's current name
    note: str = ""
    tick: bool = True
    data: bytes = b""            # what is written (new and replace)
    hash: str = ""
    result: str = ""             # done, failed: …, skipped: …
    trash: str = ""              # where the old file went
    standard: str = ""           # 1.22: which standard this file is written in ("" = the pattern's own)


@dataclass
class Plan:
    lines: list = field(default_factory=list)
    how: str = ""
    standards: list = field(default_factory=list)   # 1.22: the standards this send writes, "" = each pattern's own

    def counts(self) -> dict:
        c = {k: 0 for k in KINDS}
        for ln in self.lines:
            c[ln.kind] += 1
        return c

    def todo(self) -> list:
        return [ln for ln in self.lines if ln.tick and ln.kind in ("new", "replace", "rename")]


def make_plan(patterns: list, files: list[dict], lib, standards=("",)) -> Plan:
    """files: the Deluge as just read (deluge.read). Pairs each pattern with the file that already holds it, if any.

    1.22: `standards` is every standard this send writes, so one send can put a pattern on the card in
    DRUMS-3 and in MPC at once. "" means each pattern's own. A string is still accepted.
    Two standards that would write one pattern to the same file (its own and the one it is written in) are the
    same job, so the pattern is planned once."""
    stds = [standards] if isinstance(standards, str) else list(standards) or [""]
    # 1.33.2: a tick saved before a standard was renamed still says the old name. Resolve here, at the one
    # boundary every send comes through, so the file written is named for the standard as it is called NOW -
    # otherwise a stale tick would translate correctly and then write "<pattern> MPC Factory.XML".
    seen_std: set = set()
    stds = [x for x in (m.standards.resolve(x) for x in stds) if not (x in seen_std or seen_std.add(x))]
    # 1.33.3: worked out AFTER resolving and de-duplicating, so two old names for one standard are one
    # standard here too and do not put a suffix on a send that writes a single file.
    many = len(stds) > 1
    by_path = {f["path"].lower(): f for f in files}
    ours_hashes = set(lib.old_hashes) | written_hashes(lib.root)      # 1.33.4: what the app recorded writing
    for q in lib.patterns():
        ours_hashes |= set(m.all_translated_hashes(q))
    claimed: set = set()
    plan = Plan(standards=list(stds))
    # 1.21: a pattern's identity here is the hash of the file THIS send writes, not of the pattern in its own
    # standard. Before, sending as GM1 over the DRUMS-2 file compared the library hash against the file's and
    # called it up to date, so the GM1 file never reached the card; the reverse read as a file of Nigel's own and
    # was blocked. The same hash is what Undo compares against, so it has to be what was really written.
    jobs = []                                         # (pattern, standard, path, identity), one per file written
    seen: set = set()
    for p in patterns:
        for standard in stds:
            path = target_path(p, lib, standard, many)
            if path.lower() in seen:                  # the pattern's own standard named twice: one file, one job
                continue
            seen.add(path.lower())
            try:
                ph = m.translated_hash(p, standard)
            except m.PatternFileError:
                ph = p.hash                           # the translation itself is refused below, with its reason
            jobs.append((p, standard, path, ph))
    # targets first, so a pattern already in place under its ID is never taken as another cell's rename
    for _p, _std, path, ph in jobs:
        f = by_path.get(path.lower())
        if f and f.get("hash") == ph:
            claimed.add(f["path"].lower())
    for p, standard, path, ph in jobs:
        here = by_path.get(path.lower())
        # 1.20: the kit rows are translated into the target's standard. A voice it can't express is named in
        # the plan rather than quietly dropped, and a pattern that would lose its kick is blocked outright.
        left: dict = {}
        if standard and p.kind in ("kit", "drum"):
            try:
                _rows, left = m.translated_rows(p, standard)
            except m.PatternFileError as e:
                plan.lines.append(Line("blocked", p.pid, p.label, path, tick=False, hash=ph, standard=standard,
                                       note=str(e)))
                continue
            stops = [v for v in S.CRITICAL if v in left]
            if stops:
                names = ", ".join(S.VOICE_LABELS.get(v, v).lower() for v in stops)
                plan.lines.append(Line("blocked", p.pid, p.label, path, tick=False, hash=ph, standard=standard,
                                       note=f"{standard} has no place for the {names}: {left[stops[0]]}"))
                continue
        data = m.deluge_xml(p, standard).encode("utf-8")
        gone = ", ".join(S.VOICE_LABELS.get(v, v).lower() for v in left) if left else ""
        if here is not None:
            if here.get("hash") == ph:
                plan.lines.append(Line("uptodate", p.pid, p.label, here["path"], hash=ph, standard=standard,
                                       tick=False))
            elif here.get("hash") in ours_hashes:
                # 1.21: it may not be an older revision at all — it may be this very pattern in another standard,
                # left at this name by 1.20 or by a change of target. Say which, so the plan reads true.
                was = m.all_translated_hashes(p).get(here.get("hash")) if p.kind in ("kit", "drum") else ""
                why = f"the same pattern in {was}, in place" if was else "an older revision, in place"
                plan.lines.append(Line("replace", p.pid, p.label, here["path"], old=here["path"], data=data,
                                       hash=ph, standard=standard, note=_note(why, gone)))
            else:
                plan.lines.append(Line("blocked", p.pid, p.label, path, tick=False, hash=ph, standard=standard,
                                       note=f"{here['path']} is a file of yours with that name; it is left alone"))
            continue
        same = [f for f in files if f.get("hash") == ph and f["path"].lower() not in claimed
                and _in_set_folder(f["path"], path)]
        same.sort(key=lambda f: not dl._same_cell(f["path"], p))
        if same:
            f = same[0]
            claimed.add(f["path"].lower())
            plan.lines.append(Line("rename", p.pid, p.label, path, old=f["path"], hash=ph, standard=standard,
                                   note=f"currently {os.path.basename(f['path'])}"))
            continue
        olds = [f for f in files if lib.old_hashes.get(f.get("hash")) == p.pid and f["path"].lower() not in claimed
                and _in_set_folder(f["path"], path)]
        if olds:
            f = olds[0]
            claimed.add(f["path"].lower())
            plan.lines.append(Line("replace", p.pid, p.label, path, old=f["path"], data=data, hash=ph,
                                   standard=standard,
                                   note=_note(f"older revision {os.path.basename(f['path'])}", gone)))
            continue
        plan.lines.append(Line("new", p.pid, p.label, path, data=data, hash=ph, standard=standard,
                               note=_note("", gone)))
    return plan


def _note(note: str, gone: str) -> str:
    """1.20: a translation that couldn't place a voice says so on the line, so the plan shows it before you agree."""
    if not gone:
        return note
    left = f"no place in the target for: {gone}"
    return f"{note} · {left}" if note else left


def _in_set_folder(a: str, b: str) -> bool:
    return os.path.dirname(a).lower() == os.path.dirname(b).lower()


# ------------------------------------------------------------------ reaching the Deluge
class CardTarget:
    how = "card"

    def __init__(self, root: str):
        self.root = root
        self.how = f"card {root}"
        if not os.path.isdir(root):
            raise SendError(f"The card isn't at {root}. Put it in the reader, or choose USB in Settings.")

    def _p(self, rel):
        return os.path.join(self.root, *rel.split("/"))

    def read_all(self, progress=None, cache=None):
        return dl.read_card(self.root, progress)

    def exists(self, rel):
        return os.path.exists(self._p(rel))

    def read(self, rel) -> bytes:
        with open(self._p(rel), "rb") as f:
            return f.read()

    def write(self, rel, data: bytes):
        os.makedirs(os.path.dirname(self._p(rel)), exist_ok=True)
        with open(self._p(rel), "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())

    def move(self, src, dst):
        if self.exists(dst):
            raise SendError(f"{dst} is already there")
        os.makedirs(os.path.dirname(self._p(dst)), exist_ok=True)
        shutil.move(self._p(src), self._p(dst))

    def song_files(self) -> list[str]:
        """1.65: the file names directly in SONGS — the folder Read Deluge reads. Empty when there is none."""
        d = self._p(SONGS)
        if not os.path.isdir(d):
            return []
        return sorted(n for n in os.listdir(d) if n.lower().endswith(".xml") and os.path.isfile(os.path.join(d, n)))

    def close(self):
        pass


class UsbTarget:
    def __init__(self, link=None):
        from sm.usb.link import connect
        self.link = link or connect()
        self.how = "USB"

    def read_all(self, progress=None, cache=None):
        return dl.read_usb(progress, link=self.link, cache=cache)

    def exists(self, rel):
        folder, name = rel.rsplit("/", 1)
        try:
            return any(i.get("name", "").lower() == name.lower() for i in self.link.listdir("/" + folder))
        except FileNotFoundError:
            return False

    def read(self, rel) -> bytes:
        return self.link.read("/" + rel)

    def _mkdirs(self, folder):
        path = ""
        for part in folder.split("/"):
            path += "/" + part
            self.link.mkdir(path)

    def write(self, rel, data: bytes):
        self._mkdirs(rel.rsplit("/", 1)[0])
        self.link.write("/" + rel, data)

    def move(self, src, dst):
        if self.exists(dst):
            raise SendError(f"{dst} is already there")
        self._mkdirs(dst.rsplit("/", 1)[0])
        if src.rsplit("/", 1)[0].lower() == dst.rsplit("/", 1)[0].lower():
            self.link.rename("/" + src, "/" + dst)
        else:
            self.link.move("/" + src, "/" + dst)

    def song_files(self) -> list[str]:
        try:
            items = self.link.listdir("/" + SONGS)
        except FileNotFoundError:
            return []
        return sorted(i.get("name", "") for i in items
                      if not i.get("attr", 0) & 0x10 and i.get("name", "").lower().endswith(".xml"))

    def close(self):
        try:
            self.link.close_link()
        except Exception:  # noqa: BLE001
            pass


def open_target(source: str):
    return UsbTarget() if source == "usb" else CardTarget(source)


# ------------------------------------------------------------------ applying
def trash_path(rel: str, stamp: str) -> str:
    return f"{TRASH}/{stamp}/{rel}"


def free_name(t, rel: str) -> str:
    """rel, or 'name (2).XML' … if something is already there: the trash never overwrites."""
    if not t.exists(rel):
        return rel
    stem, ext = os.path.splitext(rel)
    n = 2
    while t.exists(f"{stem} ({n}){ext}"):
        n += 1
    return f"{stem} ({n}){ext}"


def apply(plan: Plan, target, progress=None, stamp: str | None = None) -> Plan:
    """Carry out the ticked lines in order. Stops at the first failure that means the Deluge can't be reached;
    a line whose read-back doesn't match is marked failed and the rest carry on."""
    stamp = stamp or time.strftime("%Y-%m-%d %H%M%S")
    todo = plan.todo()
    for i, ln in enumerate(todo):
        if progress:
            progress(i, len(todo), ln.label)
        try:
            _apply_line(ln, target, stamp, i)
        except SendError as e:
            ln.result = f"failed: {e}"
        except Exception as e:  # noqa: BLE001 — the Deluge went away, or the card: stop here
            ln.result = f"failed: {e}"
            for rest in todo[i + 1:]:
                rest.result = "not done: the send stopped"
            break
    return plan


def _apply_line(ln: Line, t, stamp: str, i: int):
    if ln.kind == "rename":
        if not t.exists(ln.old):
            raise SendError(f"{ln.old} has gone since the plan was made")
        t.move(ln.old, ln.path)
        ln.result = "done"
        return
    folder = ln.path.rsplit("/", 1)[0]
    tmp = f"{folder}/~PM{i % 10000:04d}.TMP"
    if ln.kind == "new" and t.exists(ln.path):
        raise SendError(f"{ln.path} appeared since the plan was made; it is left alone")
    if ln.kind == "replace" and not t.exists(ln.old):
        raise SendError(f"{ln.old} has gone since the plan was made")
    t.write(tmp, ln.data)
    back = t.read(tmp)
    if back != ln.data:
        t.move(tmp, free_name(t, trash_path(f"{folder}/failed {i:04d}.TMP", stamp)))
        raise SendError("the copy read back from the Deluge didn't match; nothing was replaced")
    if ln.kind == "replace":
        ln.trash = free_name(t, trash_path(ln.old, stamp))
        t.move(ln.old, ln.trash)
    try:
        t.move(tmp, ln.path)
    except Exception:
        # 1.71: between the two moves the Deluge has neither file under its name. Put the old one back.
        if ln.kind == "replace" and not t.exists(ln.old):
            t.move(ln.trash, ln.old)
            ln.trash = ""
        raise
    ln.result = "done"


# ------------------------------------------------------------------ undo
def undo_plan(record: dict) -> list[dict]:
    """The steps that reverse a send, newest line first. Each: {action, src, dst, label, expect}."""
    stamp = time.strftime("%Y-%m-%d %H%M%S") + " undo"
    steps = []
    for ln in reversed(record["lines"]):
        if ln.get("result") != "done":
            continue
        if ln["kind"] == "new":
            steps.append({"action": "remove", "src": ln["path"], "dst": trash_path(ln["path"], stamp),
                          "label": ln["label"], "expect": ln["hash"]})
        elif ln["kind"] == "replace":
            steps.append({"action": "restore", "src": ln["path"], "dst": trash_path(ln["path"], stamp),
                          "back": ln["trash"], "to": ln["old"], "label": ln["label"], "expect": ln["hash"]})
        elif ln["kind"] == "rename":
            steps.append({"action": "rename back", "src": ln["path"], "dst": ln["old"], "label": ln["label"],
                          "expect": ln["hash"]})
    return steps


def file_hash(data: bytes) -> str:
    """1.65: what identifies a SONG file on the card for Undo. A pattern file is known by its pattern's hash
    (what `read_all` gives); a song file is not a pattern, so it is known by its bytes."""
    import hashlib
    return hashlib.sha1(data).hexdigest()


def song_entries(target, rels: list) -> list[dict]:
    """The song files among `rels` as `read_all` would give them — path and hash — so `apply_undo` can check
    a song file the same way it checks a pattern. A file that is not there is simply missing from the list,
    which `apply_undo` already reports as gone."""
    out = []
    for rel in dict.fromkeys(r for r in rels if r.upper().startswith(SONGS + "/")):
        try:
            if target.exists(rel):
                out.append({"path": rel, "hash": file_hash(target.read(rel))})
        except Exception:  # noqa: BLE001 - one unreadable file must not stop the undo of the rest
            continue
    return out


def apply_undo(steps: list[dict], target, files: list[dict], progress=None) -> list[dict]:
    now = {f["path"].lower(): f for f in files}
    for i, s in enumerate(steps):
        if progress:
            progress(i, len(steps), s["label"])
        f = now.get(s["src"].lower())
        if f is None:
            s["result"] = "skipped: the file isn't on the Deluge any more"
            continue
        if f.get("hash") != s["expect"]:
            s["result"] = "skipped: the Deluge has changed this file since"
            continue
        try:
            t = target
            if s["action"] == "rename back":
                t.move(s["src"], s["dst"])
            else:
                t.move(s["src"], free_name(t, s["dst"]))
                if s["action"] == "restore":
                    t.move(s["back"], s["to"])
            s["result"] = "done"
        except Exception as e:  # noqa: BLE001
            s["result"] = f"failed: {e}"
    return steps


# ------------------------------------------------------------------ history
def record(plan: Plan, when: float | None = None) -> dict:
    lines = []
    for ln in plan.lines:
        if ln.kind in ("new", "replace", "rename") and ln.tick:
            d = asdict(ln)
            d.pop("data")
            lines.append(d)
    return {"when": when or time.time(), "how": plan.how, "lines": lines}


WROTE = ("new", "replace", "rename")       # the plan kinds that put content on the card


def written_hashes(root: str) -> set:
    """1.33.4: every content hash the app has RECORDED writing to the card, read from the send history.

    `ours_hashes` in `make_plan` is built from the library as it stands - each pattern's hash in every
    standard, plus the Archive revisions in `lib.old_hashes`. Neither covers a file the app wrote under an
    OLDER SHAPE OF A STANDARD. Nigel's DBDR001 was sent on 1 Dec 2026, when DRUMS-2 was fourteen rows; 1.25
    made it sixteen two days later. The pattern never changed and the card file is the app's own output, but
    its hash is no longer any hash the library can compute, so the plan called it "a file of yours with that
    name" and blocked the send - and `history.json`, the app's own record of writing exactly that hash to
    exactly that path, was sitting there unread.

    Every hash here was produced by this app, so trusting it can never overwrite something Nigel made by
    hand: for his file to match, he would have had to write a byte-identical one. Undone runs count too - the
    content was still the app's - and so do lines that failed, because a half-written file is the app's to
    replace. Only kinds that put content on the card are taken (`WROTE`); `blocked` wrote nothing and
    `uptodate` found a hash that was already ours by another route."""
    try:
        with open(os.path.join(root, marker.NAME, "history.json"), encoding="utf-8") as f:
            hist = json.load(f)
    except (OSError, ValueError):
        return set()                       # no history yet, or it is unreadable: fall back to the library
    out = set()
    for rec in hist if isinstance(hist, list) else []:
        for ln in (rec.get("lines") or []) if isinstance(rec, dict) else []:
            if isinstance(ln, dict) and ln.get("kind") in WROTE and ln.get("hash"):
                out.add(ln["hash"])
    return out


def save_history(path: str, rec: dict):
    try:
        with open(path, encoding="utf-8") as f:
            hist = json.load(f)
    except (OSError, ValueError):
        hist = []
    hist.insert(0, rec)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(hist[:500], f, indent=1)
    os.replace(tmp, path)
