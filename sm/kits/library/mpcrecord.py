"""What was normalized on the MPC, and whether it is still normalized (1.33).

Akai's own content gets updated. MPC 3 rewrites a program when you save it, an expansion can be reinstalled,
and a firmware update can replace factory kits outright — and every one of those puts Akai's pad-to-note map
back, silently, in a file that looks untouched from the outside. A normalized kit that has been overwritten
does not fail: it plays, and plays the wrong instrument on every row. That is the failure this module exists
to notice.

So each normalization is recorded with **two** fingerprints, and they answer different questions:

    written_sha1   the file exactly as this app left it. Differs -> something wrote to the file.
    map            voice -> pad, and the standard's note for each. Differs -> the normalization is gone.

Both are needed because they come apart. Bench check 38 — whether the MPC rewrites a card file when it loads
one — is still open, so a file may well change without the map changing, and reporting that as "your
normalization is gone" would train Nigel to ignore the warning. The states below keep them apart:

    ok          the file is byte for byte as the app wrote it
    rewritten   the file changed, but every recorded voice still answers its note. Nothing to do
    lost        the file changed and the map no longer matches. Normalize it again
    missing     the file is not there any more
    unknown     the file is there and was never normalized by this app

`lost` is the only state that calls for action, and `Revert` is its opposite number: it puts back the original
this app kept, for a kit Nigel would rather have as Akai shipped it.

**The originals live in the library, not on the card** (Nigel's choice, 8 December 2026). A backup kept on the
card it protects dies with the card, and Drive backs the library up.

Since 1.38 they go into **Sources** — `Kits\\MPC\\Sources\\<Factory|Paid|Free>\\<pack>\\` — because the
vendor's untouched file is precisely what Sources means in every other section; `mpcsources.py` has the
reasoning and the per-pack decision that places them. A pack nobody has placed yet still goes to the app's
own folder, `Kits\\_Studio Manager\\MPC originals\\<pack>\\`, which is where all of them lived up to 1.37 and
which every scanner and `sm/freshness.py` skip; `original_for` reads both.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import time

from sm import marker

from . import mpcids, mpcsources
from sm.kits.library import mpcnorm

log = logging.getLogger("sm.kits.mpcrecord")

FILE = "mpc-normalized.json"
ORIGINALS = "MPC originals"

OK, REWRITTEN, LOST, MISSING, UNKNOWN = "ok", "rewritten", "lost", "missing", "unknown"

STATE_LABEL = {
    OK: "Normalized",
    REWRITTEN: "Normalized (file changed)",
    LOST: "Overwritten — normalize again",
    MISSING: "Not on the device",
    UNKNOWN: "Not normalized",
}

# Said plainly, because this line is what Nigel reads in the list and acts on.
STATE_WHY = {
    OK: "exactly as the app left it",
    REWRITTEN: "something rewrote the file, but every voice still answers its note",
    LOST: "the pad-to-note map is no longer the app's — an update or a save on the MPC put Akai's back",
    MISSING: "the program is not on the device any more",
    UNKNOWN: "this program has never been normalized",
}


def record_dir(kits_root: str) -> str:
    return os.path.join(kits_root, marker.NAME)


def record_path(kits_root: str) -> str:
    return os.path.join(record_dir(kits_root), FILE)


def originals_dir(kits_root: str, pack: str = "") -> str:
    out = os.path.join(record_dir(kits_root), ORIGINALS)
    return os.path.join(out, pack) if pack else out


def key_of(pack_id: str, name: str) -> str:
    """The identity of a program in the record: its pack's IDENTIFIER and its file name.

    Deliberately not the full path. The same card is D: one day and E: the next, and the same pack sits on the
    card and on the internal drive — so a path would make one program look like two, and a drive letter would
    make every entry go stale when Windows felt like it.

    1.33.6: `pack_id` is `<identifier>` from the pack's `Expansion.xml`, not its folder and not its title.
    The folder was the program's PARENT folder, which Akai's nesting turns into "Drums" for every pack that
    has a Drums subfolder — two packs, one key. The title is not unique either: Nigel has two packs that both
    declare "MPC Demos and Templates". The identifier is unique across all of his. The TITLE is still what
    names the originals folder, because a human has to find it.
    """
    return f"{pack_id}/{name}" if pack_id else name


# 1.48: reading a program's name back. `-1` is what the MPC appends when a program name would collide with
# one already in the project; it is only ever stripped as a second attempt (see `Record.by_program_name`).
_DEDUP = re.compile(r"-\d+$")


def _stem(path: str) -> str:
    """The file name of a recorded path, without its extension. '' for a missing field."""
    if not path:
        return ""
    return os.path.splitext(os.path.basename(str(path).replace("\\", "/")))[0]


def pack_id_for(path: str) -> str:
    """The pack identifier for a program, worked out from the disk.

    1.33.6. `state_of` and `revert` used to default the pack to `basename(dirname(path))`, which was the bug
    itself. Now that the key is an identifier that default could never match anything, so instead of guessing
    they ask the disk: walk up to the nearest `Expansion.xml`, stopping at the drive.
    """
    drive = os.path.splitdrive(os.path.abspath(path))[0] + os.sep
    return mpcnorm.pack_for(path, drive).pid


class Record:
    """`Kits\\_Studio Manager\\mpc-normalized.json`, read and written whole.

    Small by nature — one short entry per drum program, a few hundred at most — so there is no database and
    no partial write. It is merged on save the way `sm/idfile.py` merges IDs, so a second PC that normalized a
    different pack does not lose it.
    """

    def __init__(self, kits_root: str = ""):
        self.root = kits_root
        self.entries: dict[str, dict] = {}
        if kits_root:
            self.load()

    # ---------------------------------------------------------------- file
    def load(self) -> "Record":
        path = record_path(self.root)
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            self.entries = {}
            return self
        if isinstance(data, dict):
            self.entries = {k: v for k, v in (data.get("programs") or {}).items() if isinstance(v, dict)}
        return self

    def save(self, drop=()) -> str:
        """Merge with what is on disk and write. Returns the path.

        `drop` names the keys this save RETIRES, and it exists because the merge would otherwise make
        forgetting impossible (1.33.7). The merge is there so a second PC that normalized a kit does not lose
        it — but it also means an entry removed in memory comes straight back off the disk. The 1.33.6
        rebuild dropped 655 superseded entries from Nigel's record and then merged every one of them back,
        so the record stayed double and the rebuild offered itself again on the next open, for ever.

        Anything NOT named in `drop` still merges as before, so concurrent work is as safe as it was: only
        what this caller deliberately retired is taken out.
        """
        on_disk = Record().__class__.__new__(Record)
        on_disk.root, on_disk.entries = self.root, {}
        on_disk.load()
        merged = dict(on_disk.entries)
        merged.update(self.entries)
        for key in drop:
            merged.pop(key, None)
        self.entries = merged
        os.makedirs(record_dir(self.root), exist_ok=True)
        path = record_path(self.root)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"format": "studio-manager-mpc-normalized", "programs": merged}, fh,
                      indent=1, sort_keys=True)
        os.replace(tmp, path)
        return path

    # ---------------------------------------------------------------- entries
    def get(self, pack_id: str, name: str) -> dict | None:
        return self.entries.get(key_of(pack_id, name))

    def put(self, plan: "mpcnorm.Plan", path: str, where: str = "", by: str = "app",
            original: str = "") -> dict:
        """Record one finished normalization. `path` is the file as the app has just left it."""
        entry = {
            "pack": plan.pack,                    # the title, for display and for the originals folder
            "pack_id": plan.pack_id,              # 1.33.6: what the key is made of
            "name": plan.name,
            "where": where,
            "normalized": time.strftime("%Y-%m-%d %H:%M"),
            "by": by,
            "standard": getattr(plan, "standard", mpcnorm.STANDARD),   # 1.57: what it was WRITTEN in
            "written_sha1": mpcnorm.sha1(path),
            "map": plan.map_of(),
            "silent": list(plan.missing),
            "original": original,
        }
        # 1.38.1: the kit's ID, read back off its file name when the caller hasn't got one.
        #
        # `revert` drops the whole entry, so a kit reverted and then normalized again came back with no ID -
        # which is what happened to Nigel's KAMP002 on 9 Dec, the first time Revert was exercised after the
        # rename. The ID was never really lost, because a renamed file carries it (that is the whole point of
        # putting it in the name), but nothing read it back until a fresh mint ran. Now `put` does.
        kid = mpcids.id_in_name(plan.name)
        if kid:
            entry["id"] = kid
        self.entries[key_of(plan.pack_id, plan.name)] = entry
        return entry

    def by_program_name(self, name: str) -> dict | None:
        """The entry for a program named `name`, whichever of its two names that is (1.48).

        A project embeds a COPY of the program, and that copy keeps whatever the program was called when the
        project was saved — so one of two names reaches us, and the record knows both: `name` is the file as
        the app left it (`KEMP011 SFM 727 Natural 118.xtd`) and `original` points at Akai's untouched copy,
        whose own file name is what the program was called before the 1.37 rename
        (`Kit-SFM 727 Natural 118.xtd`). Both are matched, and the live name is tried first, because that is
        the one an ID can be read straight off.

        The MPC appends `-1`, `-2` … when a program name would collide with one already in the project, so
        Nigel's HT01 embeds `TPMP038 Zion Am 126-1`. The suffix is stripped **only when the name carries an
        MPC kit ID**, and trying the whole name first is not enough on its own: `Techno-Kit-1` is a real kit
        name that ends the same way, so a record holding `Techno-Kit` would match the stripped form and hand
        back a kit that has nothing to do with it. An ID is the evidence that the APP wrote this file name,
        which makes a trailing `-N` the MPC's addition rather than part of the name — and a name with no ID
        was never ours to reinterpret. (A test asserted the weaker rule and caught exactly this.)

        The ID itself never needs the strip: `mpcids.id_in_name` reads it off the prefix either way. What
        the strip buys is the kit's filed NAME, which is why it is worth having at all.

        Returns None when no entry claims the name. Several entries claiming it is not possible for the live
        name (it carries a unique ID) and is possible for Akai's (32 of Nigel's kits are the same name in two
        packs), so an ambiguous original match returns None rather than a guess.
        """
        want = (name or "").strip()
        if not want:
            return None
        probes = [want]
        if mpcids.id_in_name(want):                 # ours, so a trailing -N is the MPC's own addition
            probes.append(_DEDUP.sub("", want))
        for probe in probes:
            if not probe:
                continue
            hits = [e for e in self.entries.values() if _stem(e.get("name")) == probe]
            if len(hits) == 1:
                return hits[0]
            hits = [e for e in self.entries.values() if _stem(e.get("original")) == probe]
            if len(hits) == 1:
                return hits[0]
            if hits:
                return None                 # the same name in two packs: say nothing rather than pick one
        return None

    def forget(self, pack_id: str, name: str) -> None:
        self.entries.pop(key_of(pack_id, name), None)

    # ---------------------------------------------------------------- the check
    def state_of(self, path: str, pack_id: str = "", name: str = "") -> tuple[str, str]:
        """(state, a sentence saying why) for one program on a device."""
        pack = pack_id or pack_id_for(path)
        name = name or os.path.basename(path)
        entry = self.get(pack, name)
        if not os.path.exists(path):
            return (MISSING, STATE_WHY[MISSING]) if entry else (MISSING, "not on the device")
        if not entry:
            return UNKNOWN, STATE_WHY[UNKNOWN]
        if entry.get("written_sha1") and mpcnorm.sha1(path) == entry["written_sha1"]:
            return OK, STATE_WHY[OK]
        # The file changed. Which kind of change is it?
        try:
            notes = mpcnorm.current_notes(path)
        except (mpcnorm.Unreadable, OSError) as e:
            return LOST, f"the file changed and will not read as a program ({e})"
        if entry.get("standard") == mpcnorm.STANDARD:
            # 1.57, DRUMS-3: the sounds were moved, so it is the layout that must still hold, not a note map
            from sm.kits.library import mpcmove
            if mpcmove.is_drums3_layout(path):
                return REWRITTEN, STATE_WHY[REWRITTEN]
            return LOST, f"{STATE_WHY[LOST]} (the pads are no longer in DRUMS-3 order)"
        want = mpcnorm.notes_of_standard(entry.get("standard") or mpcnorm.OLD_STANDARD)
        off = [v for v, pad in (entry.get("map") or {}).items()
               if v in want and (not 1 <= int(pad) <= 128 or notes[int(pad) - 1] != want[v])]
        if off:
            # How many moved matters more than which four happen to come first in the alphabet, so lead with
            # the count: one voice off is a kit somebody edited, ten is an update that replaced the file.
            some = ", ".join(sorted(off)[:3])
            more = f" and {len(off) - 3} more" if len(off) > 3 else ""
            return LOST, f"{STATE_WHY[LOST]} ({len(off)} voices moved: {some}{more})"
        return REWRITTEN, STATE_WHY[REWRITTEN]

    def check(self, paths) -> list[tuple]:
        """[(path, state, why)] for a list of programs, in the order given."""
        return [(p, *self.state_of(p)) for p in paths]

    # ---------------------------------------------------------------- keeping and putting back
    def keep_original(self, path: str, pack: str, pid: str = "") -> str:
        """Copy a program into the library's kept originals, before it is first normalized.

        Never overwrites: the first copy is the one Akai shipped, and a second normalization of an already
        normalized file must not be allowed to replace it with the app's own output.

        Since 1.38 the copy goes into **Sources** - `Kits\\MPC\\Sources\\<kind>\\<pack>\\` - because the
        vendor's untouched file is what Sources means everywhere else in the app (`mpcsources.py` says why
        the MPC inverts the usual arrangement). That needs the pack's IDENTIFIER, since the kind is a
        decision recorded per identifier; given only a title, or an identifier nobody has placed yet, this
        falls back to the app's own folder rather than guessing an acquisition and filing a paid pack under
        Free.

        The path is returned relative to the Kits root when it is inside it, so Revert still works from a PC
        where Drive mounts on another letter.

        **A kit renamed to its ID would otherwise be kept twice** (1.38.1). Revert puts Akai's original back
        over the card file, which since 1.37 is named by ID - so normalizing again looks for
        `KAMP002 BFD Funk Kit 103.xtd` beside the kept `Acoustic-Kit-BFD Funk Kit 103.xtd`, does not find it,
        and saves the same bytes a second time under the new name. `_same_file_here` catches exactly that: a
        copy is skipped only when a file already in the folder is byte-for-byte identical, so nothing is ever
        skipped on a guess, and the first copy - the one Akai shipped - stays the one that is kept.
        """
        dest_dir = mpcsources.originals_dir(self.root, pid, pack) if pid else ""
        dest_dir = dest_dir or originals_dir(self.root, pack)
        os.makedirs(dest_dir, exist_ok=True)
        dest = os.path.join(dest_dir, os.path.basename(path))
        if not os.path.exists(dest):
            same = _same_file_here(dest_dir, path)
            if same:
                return mpcsources.rel_to_root(self.root, same)
            shutil.copy2(path, dest)
        return mpcsources.rel_to_root(self.root, dest)

    def original_for(self, pack_id: str, name: str) -> str:
        """The kept original's path, or "" when there isn't one.

        The entry's own `original` wins, read relative to the Kits root when it is not absolute (1.38) so
        that the library survives a drive letter. An absolute path from before 1.38 is still honoured.

        **The fallback is vestigial and cannot be relied on.** It builds the path from the kit's CURRENT
        name, and since the 1.37 rename that is the kit's ID name (`KAMP001 BFD Funk Kit 103.xtd`) while the
        kept original is still under Akai's (`Acoustic-Kit-BFD Funk Kit 103.xtd`), so it misses for every
        renamed kit. It is kept only for an entry whose `original` was never written. The stored path is what
        Revert actually rests on, which is why 1.38 made it relative.
        """
        entry = self.get(pack_id, name) or {}
        stored = entry.get("original") or ""
        for kept in (mpcsources.abs_from_root(self.root, stored),
                     os.path.join(originals_dir(self.root, entry.get("pack") or pack_id), name)):
            if kept and os.path.exists(kept):
                return kept
        return ""

    def revert(self, path: str, pack: str = "", name: str = "") -> str:      # pack = the pack's identifier
        """Put Akai's original back over `path` and drop the entry. Returns the path written.

        Raises FileNotFoundError when no original was kept, rather than leaving a half-reverted kit: there is
        nothing this app could reconstruct, because the original map is not derivable from the normalized one.
        """
        pack = pack or pack_id_for(path)
        name = name or os.path.basename(path)
        kept = self.original_for(pack, name)
        if not kept:
            raise FileNotFoundError(f"no kept original for {key_of(pack, name)}")
        shutil.copy2(kept, path)
        self.forget(pack, name)
        return path


def _same_file_here(folder: str, path: str) -> str:
    """A file already in `folder` with the same bytes as `path`, or "".

    Candidates are picked by SIZE first, so this costs a listing and almost never a hash: two kept originals
    in one pack rarely weigh the same to the byte. Only identical content counts, which is what makes it safe
    to act on - skipping a copy that would have been a duplicate can lose nothing.
    """
    try:
        want = os.path.getsize(path)
        names = os.listdir(folder)
    except OSError:
        return ""
    mine = mpcnorm.sha1(path)
    for n in sorted(names):
        here = os.path.join(folder, n)
        try:
            if os.path.getsize(here) != want or not os.path.isfile(here):
                continue
            if mpcnorm.sha1(here) == mine:
                return here
        except OSError:
            continue
    return ""


def rekey(rec: "Record", found: list[tuple]) -> dict:
    """Plan a re-key of the whole record. Writes nothing.

    1.33.6. The record was keyed `<pack folder>/<file name>`, where the pack folder was the program's PARENT
    folder. That is wrong twice over, and Nigel's record showed both: 655 entries for 432 kits.

      * It made one kit look like two. The internal drive's label was part of the key, so moving the
        expansions onto the card re-keyed 90 kits and they were normalized a second time - and because
        `keep_original` guards per pack FOLDER, the guard was looking in the wrong place and saved the
        already-normalized file as the "original" for 87 of them.
      * It made two kits look like one. Akai nests, so `Infinite Escape - MPC Expansion/Drums/X.xtd` and
        `Lone Forest - MPC Expansion/Drums/X.xtd` both key as `Drums/X.xtd`, and the second normalization
        silently overwrote the first's bookkeeping.

    `found` is `(pack_id, pack_title, name, sha1)` for every program now on the device. The new key is the
    pack's `<identifier>` from its `Expansion.xml`, which is unique where the title is not.

    Matching is by CONTENT first: `written_sha1` is what the app recorded writing, so a file whose hash still
    matches is certainly that entry whatever it used to be keyed as. Only then by file name, and a name that
    could be two old entries is reported as `vague` rather than guessed.
    """
    by_sha: dict[str, list[str]] = {}
    by_name: dict[str, list[str]] = {}
    for key, e in rec.entries.items():
        if e.get("written_sha1"):
            by_sha.setdefault(e["written_sha1"], []).append(key)
        by_name.setdefault(e.get("name") or key.rsplit("/", 1)[-1], []).append(key)

    moves, vague, fresh, used = [], [], [], set()
    for pid, title, name, sha in found:
        new_key = key_of(pid, name)
        hit = by_sha.get(sha) or []
        if not hit:
            hit = [k for k in by_name.get(name, []) if k not in used]
            if len(hit) > 1:
                vague.append((new_key, name, title, sorted(hit)))
                continue
        if not hit:
            fresh.append((new_key, name, title))          # never normalized: nothing to carry over
            continue
        old = hit[0]
        used.add(old)
        entry = dict(rec.entries[old])
        entry["pack"] = title
        entry["name"] = name
        # the kept original: among every old entry for this file name, the EARLIEST one is closest to what
        # Akai shipped - a later entry's "original" may be an already-normalized file (the 87 above).
        cands = [rec.entries[k] for k in by_name.get(name, []) if rec.entries[k].get("original")]
        cands.sort(key=lambda e: e.get("normalized") or "")
        if cands:
            entry["original"] = cands[0]["original"]
        moves.append((old, new_key, entry))

    # An unmatched entry is only SUPERSEDED when this run re-keyed another entry for the same file name -
    # that is what makes it a leftover. An entry for a name this card does not have is simply somewhere
    # else: another card, a drive that is not plugged in, or a second PC's work. Retiring those would
    # quietly delete bookkeeping for kits that still exist (1.33.7), so they are kept and reported.
    done_names = {e["name"] for _o, _n, e in moves}
    orphans, absent = [], []
    for k in sorted(rec.entries):
        if k in used:
            continue
        (orphans if (rec.entries[k].get("name") in done_names) else absent).append(k)
    return {"moves": moves, "vague": vague, "fresh": fresh, "orphans": orphans, "absent": absent}


def apply_rekey(rec: "Record", plan: dict) -> dict:
    """Carry out a `rekey` plan: re-key the entries, and file each kept original under its new pack.

    An original is **copied, never moved and never overwritten.** A copy costs a couple of hundred KB and
    leaves the old one where it is; a move that is interrupted halfway leaves the library with some originals
    in the old folder and some in the new, and the one thing this whole feature rests on is that Akai's
    untouched file is always findable. The leftovers are reported so they can be cleared deliberately.

    Superseded entries are dropped only AFTER their `original` has been carried onto the new entry, which
    `rekey` has already done.
    """
    entries, copied, failed = {}, [], []
    for _old, new_key, entry in plan["moves"]:
        src = entry.get("original") or ""
        if src and os.path.exists(src):
            dest_dir = originals_dir(rec.root, entry.get("pack") or "")
            dest = os.path.join(dest_dir, entry["name"])
            if os.path.abspath(dest) != os.path.abspath(src):
                try:
                    os.makedirs(dest_dir, exist_ok=True)
                    if not os.path.exists(dest):
                        shutil.copy2(src, dest)
                        copied.append(dest)
                    entry["original"] = dest
                except OSError as e:                      # out of space, or Drive offline: keep the old path
                    failed.append((entry["name"], str(e)))
        entries[new_key] = entry
    # anything the plan could not place keeps its old key, so no bookkeeping is thrown away in silence
    for new_key, name, title, olds in plan["vague"]:
        for k in olds:
            entries[k] = rec.entries[k]
    rec.entries = entries
    # `retire` must be handed to `save(drop=...)`: dropping an entry in memory is not enough, because the
    # merge on save reads it straight back off the disk. It is the superseded entries AND the old key of
    # every entry that moved - a move leaves its old key behind, which is just as stale as an orphan.
    retire = list(plan["orphans"]) + [old for old, new, _e in plan["moves"] if old != new]
    return {"kept": len(entries), "dropped": len(plan["orphans"]), "retire": retire,
            "copied": copied, "failed": failed}


def adopt(root: str, originals_root: str, found: dict[str, str], where: str = "") -> tuple[int, int]:
    """Take normalizations done before this feature existed into the record (the 1.33 migration).

    `originals_root` is the folder tonight's by-hand run kept its originals in, and `found` maps
    `<pack title>/<file name>` — the way the ORIGINALS are filed on disk, which is by title because a human
    has to find them — to the program's path on the device. The record key is worked out from that path
    (1.33.6), because the key is the pack's identifier and only the disk knows it. Each entry is written with `by: "hand"` and the file's current hash, so the
    drift check starts working from now rather than reporting every one of them as never normalized.

    It does not re-normalize anything. The by-hand run used an earlier classifier that placed fewer voices,
    so the maps it wrote are poorer than this version's — but they are not wrong, and silently rewriting 441
    files that Nigel has already heard working is not this function's business. The window marks them
    `by: hand` so Normalize again can offer it where he wants it.
    """
    rec = Record(root)
    taken = skipped = 0
    # 1.33.8: what counts as "already adopted" is the FILE, not the key. Checking the key made adopt stop
    # recognising its own work the moment the record was re-keyed, so it re-added 411 of Nigel's kits under
    # a second set of keys. A content hash cannot be fooled by a re-key or by a pack being renamed.
    recorded = {e.get("written_sha1") for e in rec.entries.values() if e.get("written_sha1")}
    for filed_as, path in sorted(found.items()):
        pack, _, name = filed_as.rpartition("/")
        kept = os.path.join(originals_root, pack, name)
        if not os.path.exists(kept) or not os.path.exists(path):
            skipped += 1
            continue
        here_sha = mpcnorm.sha1(path)
        pid = pack_id_for(path)
        key = key_of(pid, name)
        if key in rec.entries or here_sha in recorded:      # idempotent: adopting twice changes nothing
            skipped += 1
            continue
        # 1.41.2, and the check this function always needed. Everything above asks whether the file has
        # been adopted before; nothing asked whether there is any normalization to adopt. Two guards, each
        # on its own sufficient for what went wrong on 9 Dec 2026:
        #
        #   1. A file identical to the original it was supposedly made from has had nothing done to it. A
        #      by-hand normalization differs from its source by definition.
        #   2. The map must not be Akai's own, and the kick must answer the kick's note.
        #
        # Akai's installer restored the Techno pack's 33 original programs to the card. Their names matched
        # the by-hand backup folder, which is all the gate upstream looks at, so all 33 were adopted —
        # recorded as normalized, given IDs and renamed, while still carrying Akai's chromatic map. 220
        # voices across them answered the wrong note and the record said they were fine.
        if here_sha == mpcnorm.sha1(kept):
            skipped += 1
            log.info("not adopting %s: it is byte-identical to its own original", name)
            continue
        try:
            if not mpcnorm.looks_normalized(path):
                skipped += 1
                log.info("not adopting %s: its map is not a normalized one", name)
                continue
        except (mpcnorm.Unreadable, OSError):
            skipped += 1
            continue
        # Read the map out of the file, never re-plan it: this version's classifier places more voices than
        # the by-hand run did, so a re-plan would record voices the file never had on their notes and every
        # adopted kit would read as `lost` the moment it was checked.
        try:
            by_voice, silent = mpcnorm.map_from_file(path)
        except (mpcnorm.Unreadable, OSError):
            skipped += 1
            continue
        rec.entries[key] = {
            # 1.33.9: `pack_id` as well as the title. Without it an adopted entry read as never re-keyed,
            # which is what `_rekey_record` tests, so three of Nigel's kits kept the rebuild offer alive.
            "pack": pack, "pack_id": pid, "name": name, "where": where,
            "normalized": time.strftime("%Y-%m-%d", time.localtime(os.path.getmtime(path))),
            "by": "hand",
            # 1.57: by-hand work is in whichever standard its map says - chromatic is DRUMS-3's
            "standard": (mpcnorm.STANDARD if mpcnorm.is_akai_default(mpcnorm.current_notes(path))
                         else mpcnorm.OLD_STANDARD),
            "written_sha1": here_sha,
            "map": by_voice,
            "silent": silent,
            "original": rec.keep_original(kept, pack, pid),
        }
        taken += 1
    if taken:
        rec.save()
    return taken, skipped
