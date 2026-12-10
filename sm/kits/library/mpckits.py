"""The MPC's kits, as the Kits library lists them (1.39).

A Deluge kit is a folder with a `kit.json` in it, so the library is a walk over Drive. **An MPC kit is not**:
it is Akai's single program file, living on the card, which the app only ever patches the pad map of. What
the library holds for it is the untouched original (`mpcsources.py`) and a line in the normalization record.

So this module builds the list from **the record**, not from a scan. That has one property worth stating
plainly: *the card does not have to be plugged in*. Everything shown here - the kit, its ID, its genre, its
pack, the voices it got and the ones it could not place - was written down when the kit was normalized, so
the list reads the same on a second PC with no MPC in the room. What it deliberately does NOT claim is
whether the file is still as the app left it; that question needs the card, and **MPC kits…** is where it is
asked and answered (`rewritten` / `lost`).

**The genre comes from the ID**, not from Akai's name. After the 1.37 rename the file is
`KEMP001 SFM 808 Classy 124.xtd` with Akai's genre field gone, and the ID's first two letters are the
sub-genre - which is the same reasoning `mpcids.plan` follows. A kit with no ID has no genre here, which is
honest: of Nigel's 454 that is exactly one, `Multi-F9 Neptune Kick`, left undecided on his say-so.
"""
from __future__ import annotations

import logging
import os

from sm import genres as _genres

from . import ids as kitids
from . import mpcids
from . import mpcrecord
from . import mpcsources

log = logging.getLogger("sm.kits")

SYNTH = "mpc"
KIND = "pack"                      # where an MPC kit "came from" is its pack; see layout.TYPES

# A kit that places fewer than this many of DRUMS-2's voices cannot carry a basic beat: kick, snare, the two
# hats and a clap is five, and that is the floor a pattern needs before it plays as anything. Measured
# against Nigel's 454 it picks out 26 - a list short enough to act on. "Has a silent voice" would have
# matched 450 of them, because a typical kit places six to eight of the fourteen and silence is the norm.
THIN = 5


class MpcKit:
    """One MPC drum program as the library sees it.

    Deliberately the same attribute surface as `kits.Kit` - `kid`, `name`, `synth`, `kind`, `who`, `genre`,
    `code`, `family`, `song`, `source_label`, `problem`, `folder`, `rows` - so the window's filter, search
    and table need no special case. It is a separate class rather than a `Kit` because the two really are
    different things: this one has no folder of its own and no rows to show, and pretending otherwise is how
    a Deluge-shaped assumption would quietly get applied to Akai's file.

    `folder` is "" on purpose. Delete works on a kit's folder, and an MPC kit has none - what would be
    deleted is Akai's program on the card, which this app never removes.
    """

    __slots__ = ("key", "kid", "name", "ext", "pack", "pack_id", "normalized", "standard",
                 "where", "voices", "silent", "original", "by")

    def __init__(self, key: str, entry: dict):
        self.key = key
        filename = str(entry.get("name") or "")
        self.kid = str(entry.get("id") or mpcids.id_in_name(filename) or "")
        stem, self.ext = os.path.splitext(mpcids.bare_name(filename))
        self.name = stem
        self.pack = str(entry.get("pack") or "")
        self.pack_id = str(entry.get("pack_id") or key.rpartition("/")[0])
        self.normalized = str(entry.get("normalized") or "")
        self.standard = str(entry.get("standard") or "")
        self.where = str(entry.get("where") or "")
        self.by = str(entry.get("by") or "")
        self.voices = dict(entry.get("map") or {})
        self.silent = list(entry.get("silent") or [])
        self.original = str(entry.get("original") or "")

    def __repr__(self) -> str:
        return f"MpcKit({self.kid or '?'} {self.name!r} {self.pack!r})"

    # ------------------------------------------------------------------ what the window reads
    @property
    def synth(self) -> str:
        return SYNTH

    @property
    def kind(self) -> str:
        return KIND

    @property
    def who(self) -> str:
        return self.pack

    @property
    def label(self) -> str:
        return self.name

    @property
    def folder(self) -> str:
        return ""

    @property
    def rows(self) -> list:
        return []

    @property
    def problem(self) -> str:
        return ""

    @property
    def song(self) -> str:
        return ""

    @property
    def is_ai(self) -> bool:
        return False

    @property
    def source_label(self) -> str:
        """The pack, which is where an MPC kit came from. Not 'Pack › <title>': the title says it."""
        return self.pack or "Elsewhere"

    @property
    def code(self) -> str:
        """The sub-genre's two letters, taken from the ID. "" when the kit has no ID."""
        try:
            return kitids.split(self.kid)[0]
        except ValueError:
            return ""

    @property
    def genre(self) -> str:
        return _genres.GENRES.get(self.code, "").lower()

    @property
    def family(self) -> str:
        """The genre's family, or the bare code when this install's list has never heard of it.

        A kit with an ID has a genre by definition — the ID's first two letters are the sub-genre — so
        calling it "No genre yet" because `genres.json` is missing that code would be a lie. It cannot
        happen on the PC that minted the IDs (`Studio.save_genres` locks a code an ID uses), but it can on a
        second PC whose list has not caught up, and that is exactly when a straight answer matters.
        """
        return _genres.family_of(self.code) or self.code

    @property
    def sub(self) -> str:
        return _genres.sub_of(self.code)

    # ------------------------------------------------------------------ what the list shows
    @property
    def placed(self) -> int:
        """How many of DRUMS-2's voices this kit actually has a pad for."""
        return len(self.voices)

    @property
    def thin(self) -> bool:
        return self.placed < THIN

    @property
    def state(self) -> str:
        """What the RECORD knows, which is not the same as what the card holds.

        The record can say the kit was normalized, when, and how many voices it found pads for. Whether the
        file on the card still matches needs the card itself, so this never says 'ok' - that word belongs to
        `mpcrecord.state_of`, and **MPC kits…** is where it is earned.

        It counts the voices PLACED rather than the ones silent, which is the same fact read the useful way
        round: six to eight of fourteen is an ordinary kit, so "8 silent" on 450 rows says nothing, while
        "6 of 14" sorts the rich kits from the thin ones at a glance.
        """
        if not self.normalized:
            return "Not normalized"
        return f"Normalized · {self.placed} of {len(self.silent) + self.placed}"

    def kind_of_source(self, table: dict | None = None, kits_root: str = "") -> str:
        """'factory' | 'paid' | 'free' | 'user', or "" when the pack has not been placed."""
        return mpcsources.kind_for(self.pack_id, table, kits_root)


def read(kits_root: str) -> list:
    """Every MPC kit the record knows, newest-named first by pack then name. Reads Drive, not the card."""
    if not kits_root:
        return []
    rec = mpcrecord.Record(kits_root)
    try:
        rec.load()
    except OSError as e:                              # a library that isn't there yet
        log.warning("Couldn't read the MPC record: %s", e)
        return []
    out = [MpcKit(k, e) for k, e in rec.entries.items()]
    out.sort(key=lambda k: (k.pack.lower(), k.name.lower()))
    return out


def by_pack(kits: list) -> dict:
    """{pack title: [kit]} — the pack view."""
    out: dict = {}
    for k in kits:
        out.setdefault(k.pack or "Elsewhere", []).append(k)
    return out


def packs_by_kind(kits: list, table: dict | None = None, kits_root: str = "") -> dict:
    """{kind: {pack title: [kit]}} for SOURCES, with an unplaced pack under "".

    The kind is how the pack was acquired, which is a decision rather than anything on the disk - see
    `mpcsources.py`. An unplaced pack is grouped on its own rather than guessed into Free.
    """
    t = table if table is not None else mpcsources.read(kits_root)
    out: dict = {}
    for k in kits:
        out.setdefault(t.get(k.pack_id, ""), {}).setdefault(k.pack or "Elsewhere", []).append(k)
    return out
