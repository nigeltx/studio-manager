"""Kit IDs for the MPC's drum programs (1.36).

`KEMP001 F9 Argon Kit 118.xtd` — the sub-genre's code, `MP` for the instrument, a number, then the name Akai
gave it. The same shape as a Deluge kit's `PGDL001` (Nigel, 9 Dec 2026: *same as deluge: TMMP001 F9 Argon Kit
118. Sub-genre+device+name*), and the same shape a sample's ID takes on the card, so one habit reads them all.

**An MPC program is Akai's file, not a folder of ours**, which changes two things against the Deluge side:

* a Deluge kit carries its ID inside its own `kit.json`; there is nowhere in a `.xtd` to put one that Akai
  would not overwrite, and this app only ever patches the pad map. So the ID is kept in the normalization
  record (`id` on the entry) and, once the file is renamed, **in the file name itself** — which is what lets a
  second PC read it back rather than mint a second one.
* `ids.json` still records every number, because that is what stops a number being handed out twice. Its key
  goes stale when a file is renamed; that does not matter, as the number is reserved either way.

**Numbers lock.** Within a code they are handed out alphabetically by kit name (Nigel, 9 Dec 2026), so
minting the same library twice gives the same answer and a pack bought later appends rather than renumbering.
Nothing is ever renumbered, and a number is never reused — the rule `sm/deletion.py` and `sm/regenre.py` keep
for songs, for the same reason: an ID has to mean one thing for ever.

**A kit with no genre takes no ID.** 1 of Nigel's 454 — `Multi-F9 Neptune Kick`, a multi-sampled kick rather
than a kit — and that is his decision, not a gap to fill with `UN`.
"""
from __future__ import annotations

import os
import re

from sm.kits.library import ids as kitids, mpcgenres as G

SYNTH = "mpc"

# `KEMP001 F9 Argon Kit 118.xtd` -> KEMP001. The same reading a sample's name gets on the card.
NAMED = re.compile(r"^([A-Z]{2}MP\d{3,})\s+")


def id_in_name(name: str) -> str:
    """The ID a file name already carries, or "". How a second PC agrees without ids.json reaching it."""
    m = NAMED.match(name or "")
    return m.group(1) if m else ""


def bare_name(name: str) -> str:
    """`KEMP001 F9 Argon Kit 118.xtd` -> `F9 Argon Kit 118.xtd`. Minting is idempotent because of this."""
    return NAMED.sub("", name or "", count=1)


def sort_key(name: str) -> tuple:
    """Alphabetical by the name Akai gave it, ignoring any ID already on the front and ignoring case."""
    return (bare_name(name).lower(), bare_name(name))


class Row:
    """One kit in the plan: what it is, what genre it takes, and the ID it would get."""

    __slots__ = ("key", "name", "pack", "pack_id", "code", "kid", "was")

    def __init__(self, key, name, pack, pack_id, code, kid="", was=""):
        self.key, self.name, self.pack, self.pack_id = key, name, pack, pack_id
        self.code, self.kid, self.was = code, kid, was

    @property
    def fresh(self) -> bool:
        """True when this mint would give it a new ID rather than keep the one it has."""
        return not self.was


def plan(entries: dict, words: dict, packs: dict, registry, seps: dict | None = None) -> list:
    """The IDs a mint would hand out. Reads only; `registry` is not changed.

    `entries` is `mpcrecord.Record.entries`. A kit already carrying an ID — in the record or on the front of
    its name — keeps it, so running this twice changes nothing. A kit whose genre is undecided or deliberately
    none is left out entirely.
    """
    rows, taken = [], dict(registry.last)
    wanted = []
    for key, entry in (entries or {}).items():
        pack_id = key.rpartition("/")[0]
        name = entry.get("name") or key.rpartition("/")[2]
        sep = (seps or {}).get(pack_id) or "-"
        was = entry.get("id") or id_in_name(name)
        if was:
            # **The genre comes from the ID once there is one.** After the rename pass the name is
            # `KEMP001 SFM 808 Classy 124.xtd` — Akai's genre field is gone, so asking the name again would
            # drop the kit out of the plan entirely and stop holding its number.
            try:
                code = kitids.split(was)[0]
            except ValueError:
                was, code = "", G.code_for_kit(name, pack_id, words, packs, sep)
        else:
            code = G.code_for_kit(name, pack_id, words, packs, sep)
        if not code:                                      # undecided, or deliberately no genre
            continue
        wanted.append((key, name, entry.get("pack") or pack_id, pack_id, code, was))

    # Alphabetical within each code, and the ones that already have an ID first so their numbers are
    # reserved before any new one is handed out.
    wanted.sort(key=lambda r: (kitids.code_for(r[4], SYNTH), not r[5], sort_key(r[1])))
    for key, name, pack, pack_id, code, was in wanted:
        full = kitids.code_for(code, SYNTH)
        if was:
            try:
                _g, _s, n = kitids.split(was)
                taken[full] = max(taken.get(full, 0), n)
            except ValueError:
                was = ""
        if not was:
            taken[full] = taken.get(full, 0) + 1
            kid = kitids.fmt(full, taken[full])
        else:
            kid = was
        rows.append(Row(key, name, pack, pack_id, code, kid, was))
    return rows


def mint(record, rows: list, registry) -> int:
    """Write the IDs: onto each record entry and into `ids.json`. Returns how many were newly given.

    Nothing on the card is touched — the file keeps the name Akai gave it until the rename pass, which is a
    separate step with its own plan, journal and undo.
    """
    given = 0
    for row in rows:
        entry = record.entries.get(row.key)
        if entry is None:
            continue
        if row.fresh:
            given += 1
        entry["id"] = row.kid
        registry.remember(row.kid, key=row.key)
    if given:
        record.save()
        registry.save()
    return given


def by_code(rows: list) -> dict:
    """`{KEMP: [row, …]}` for the dialog's summary, in the order they were handed out."""
    out: dict = {}
    for row in rows:
        out.setdefault(kitids.code_for(row.code, SYNTH), []).append(row)
    return out


def without_prefix(name: str, sep: str = "-") -> str:
    """Akai's `<genre>-<type>-` dropped: `80s-Kit-F9 Argon Kit 118.xtd` -> `F9 Argon Kit 118.xtd`.

    The ID already says the genre, so repeating it in the name buys nothing (Nigel, 9 Dec 2026, by example:
    *TMMP001 F9 Argon Kit 118*). Only a field that really is one of Akai's TYPE words is dropped, with the
    genre field in front of it when there is one — so `Kit-SFM 808 Classy 124` loses `Kit-` alone, and a kit
    whose own name happens to contain the separator keeps all of it (`split(sep, 2)`, never more).

    `.Drum` is Akai's own suffix on an MPC 3 program, not our doing, so it stays.
    """
    stem, ext = os.path.splitext(name or "")
    parts = stem.split(sep, 2)
    if len(parts) >= 3 and G.is_type_word(parts[1]):
        stem = parts[2]
    elif len(parts) >= 2 and G.is_type_word(parts[0]):
        stem = parts[1] if len(parts) == 2 else sep.join(parts[1:])
    return (stem.strip() or os.path.splitext(name or "")[0]) + ext


def card_name(kid: str, name: str, sep: str = "-") -> str:
    """What the file would be called after the rename pass: `KEMP001 F9 Argon Kit 118.xtd`.

    Here rather than in the rename, so the plan can show it and a test can hold the two to the same answer.
    """
    bare = without_prefix(bare_name(name), sep)
    return f"{kid} {bare}" if kid else (name or "")
