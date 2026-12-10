"""How each MPC pack was acquired, so its untouched originals can live in Sources (1.38).

Normalizing an MPC program rewrites Akai's own file in place, so before the first write the app copies the
file aside. Until 1.38 those copies went into `Kits\\_Studio Manager\\MPC originals\\<pack title>\\`, which is
the app's own folder — hidden from the library, skipped by every scanner, and named by a title two packs can
share.

They belong in Sources, and the reason is worth writing down, because the MPC inverts the arrangement every
other section has. Elsewhere Drive holds the source of truth and the device gets a copy. Here the CARD holds
the working copy (the program with its map rewritten) and the library holds **the vendor's untouched file** -
which is exactly what Sources means in Patches, Patterns and Samples. It is not a backup: `Backups\\` is a
dated dump of the current state, and this is the opposite of that.

    Kits\\MPC\\Sources\\Factory\\<pack>\\      shipped with the MPC
    Kits\\MPC\\Sources\\Paid\\<pack>\\         packs you bought
    Kits\\MPC\\Sources\\Free\\<pack>\\         (none of his, as it turns out - see DEFAULTS)
    Kits\\MPC\\Sources\\User\\                 kits made on the MPC itself (nothing writes here yet)

**Which kind a pack is cannot be read off the disk.** `Expansion.xml` gives `<manufacturer>` - who MADE the
pack - and never how it was acquired, and all twenty-one of Nigel's declare `com.akaipro.*` identifiers, so
there is no vendor level to group by either. So this is a decision per pack, keyed on the identifier (never the
title: two of his packs both declare `MPC Demos and Templates`), with the same arrangement as `genres.json`,
`standards.json`, `sample-types.json` and `mpc-genres.json`: `DEFAULTS` is only a start, and
`Kits\\_Studio Manager\\mpc-packs.json` wins once it exists.

**Two states, not three.** `mpcgenres` needs a deliberate "no genre" because a kit can honestly have none;
every pack, by contrast, came from somewhere, so a pack is either placed or not yet asked about. An unplaced
pack is never guessed: `keep_original` falls back to the old folder for it rather than inventing an
acquisition, and the kit is listed as needing a decision.

**The originals are proven pristine**, not merely pristine by construction (9 Dec 2026): five of Nigel's
kept Techno originals were compared against the same files in Akai's own PC install at
`C:\\ProgramData\\Akai\\MPC\\Content\\<identifier>\\` and all five matched SHA-1 and size exactly. So a pack
installed on the PC is the same bytes, which makes it a sound way to top Sources up later - and a wider one,
since the PC's Techno pack holds 38 `-Kit-` programs where the record has 33.
"""
from __future__ import annotations

import json
import logging
import os

from sm import marker

from . import layout as L

log = logging.getLogger("sm.kits")

FILE = "mpc-packs.json"
KINDS = ("factory", "paid", "free", "user")
KIND_LABEL = {"factory": "Factory", "paid": "Paid", "free": "Free", "user": "User"}

# Nigel's twenty-one, 10 December 2026, from Akai's own published lists rather than from the folder names.
#
# **What ships with an MPC is a fact Akai publishes, and it settles most of this.** The support article
# "MPC One G2 Included Sound Content" names nine Expansion Packs that come with the instrument: Classic Drum
# Machines, Percussion Tools, Acoustic Drum Tools, Marco Polo - LoFi Boom Vol 1, F9 Apollo - Retro Drum Kits,
# Welcome to ATL Melodics, Welcome to ATL Song Starters, Welcome to ATL Kits and Producer Kit Essentials. All
# nine are on Nigel's card, which is what makes the list evidence about HIS machine and not just about the
# model. They came with the hardware, so they are `factory` - the same thing Samples means by `Factory\MPC`.
#
# **This overrode his first pass, on his instruction** (10 Dec 2026: *use the research you found*). On 9 Dec
# he placed them from memory against the kit counts - "38, 36, 33, 21, 43 are paid, the rest are free" - which
# made six of the nine `free` and F9 Apollo (43 kits) `paid`. Seven pack folders moved in Sources as a result,
# and 236 of the record's 491 entries had their kept `original` repointed with them (`migrations._mpc_packs`).
# If he ever establishes he bought one of these outright, `mpc-packs.json` wins over this table and no release
# is needed - which is the whole reason that file exists.
#
# **The four MPC-branded packs are core content, not purchases**: Factory Kits, Factory Instruments, Core
# Oscillators and the two Demos and Templates ship with the MPC software itself.
#
# **`free` is now empty, and stays a kind.** Every pack Nigel owns either came with the hardware or was
# bought; nothing was given away. The kind, the folder and `KINDS` all stay, because the next pack may be.
#
# **The two F9 synth packs are the one place the model matters.** Akai describe F9 Gemini Future Classic
# Synths and F9 Orion Classic Workstations as included with MPC Live III and MPC XL - not with the One - so on
# a One they were bought. F9 Neptune is sold on its own everywhere and is not in any bundle list.
DEFAULTS = {
    # ------------------------------------------------ came with the instrument (MPC One G2 included content)
    "com.akaipro.mpc.expansion.classicdrummachines": "factory",       # 71 kits
    "com.akaipro.mpc.expansion.producerkitessentials": "factory",     # 40
    "com.akaipro.mpc.expansion.f9apolloretrodrumkits": "factory",     # 43 - he had this as paid; see above
    "com.akaipro.mpc.expansion.marcopololofiboomvol1": "factory",     # 30
    "com.akaipro.mpc.expansion.welcometoatlkits": "factory",          # 25
    "com.akaipro.mpc.expansion.acousticdrumtools": "factory",         # 20
    "com.akaipro.mpc.expansion.percussiontools": "factory",           # 7
    "com.akaipro.mpc.expansion.welcometoatlmelodics": "factory",      # melodic, no kits of its own
    "com.akaipro.mpc.expansion.welcometoatlsongstarters": "factory",  # melodic
    # ------------------------------------------------ core MPC software content
    "com.akaipro.mpc.expansion.mpcfactorykits": "factory",            # 90, ships with the MPC
    "com.akaipro.mpc.expansion.mpcfactoryinstruments": "factory",
    "com.akaipro.mpc.expansion.mpccoreoscillators": "factory",
    "com.akaipro.mpc.expansion.mpcdemosandtemplates": "factory",      # title shared with the one below
    "com.akaipro.mpc.expansion.mpcdemosandtemplates-2026": "factory",
    # ------------------------------------------------ bought
    "com.akaipro.mpc.expansion.infiniteescapempcexpansion": "paid",   # 38
    "com.akaipro.mpc.expansion.progressivetechno": "paid",            # 37, his 13th; copied to the card 9 Dec
    "com.akaipro.mpc.expansion.loneforestmpcexpansion": "paid",       # 36
    "com.akaipro.mpc.expansion.techno": "paid",                       # 33
    "com.akaipro.mpc.expansion.f9neptune": "paid",                    # 21
    "com.akaipro.mpc.expansion.f9geminifutureclassicsynths": "paid",  # bundled with Live III / XL, not the One
    "com.akaipro.mpc.expansion.f9orionclassicworkstations": "paid",   # same
}


def path_of(kits_root: str) -> str:
    return os.path.join(kits_root, marker.NAME, FILE)


def usable(table: dict) -> dict:
    """The entries worth keeping: a known identifier shape is not checked, but the kind must be one of ours.

    A kind this version does not know - a newer release's, or a typo someone put in the file by hand - would
    otherwise become a folder name on Drive, so it is dropped and the pack reads as not yet placed.
    """
    out = {}
    for pid, kind in (table or {}).items():
        k = str(kind or "").strip().lower()
        if pid and k in KINDS:
            out[str(pid)] = k
        elif pid:
            log.warning("mpc-packs.json: %s has kind %r, which isn't one of %s", pid, kind, ", ".join(KINDS))
    return out


def read(kits_root: str) -> dict:
    """{identifier: kind}. The file wins over DEFAULTS for an identifier they both hold."""
    table = dict(DEFAULTS)
    p = path_of(kits_root)
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
    except FileNotFoundError:
        return usable(table)
    except (OSError, ValueError) as e:
        log.warning("Couldn't read %s (%s); using the built-in pack list", p, e)
        return usable(table)
    table.update(d.get("packs") or {})
    return usable(table)


def save(kits_root: str, table: dict) -> str:
    """Write the list. Only the placed packs are kept; an unplaced one is simply absent."""
    p = path_of(kits_root)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"packs": usable(table)}, f, indent=2, sort_keys=True)
        f.write("\n")
    os.replace(tmp, p)
    return p


def kind_for(pid: str, table: dict | None = None, kits_root: str = "") -> str:
    """The kind a pack was acquired as, or "" when it has not been placed."""
    t = table if table is not None else read(kits_root)
    return t.get(str(pid or ""), "")


# ------------------------------------------------------------------ where a pack's originals live
def folder_name(title: str, pid: str, titles: dict | None = None) -> str:
    """The folder a pack's originals sit in: its title, which is what a human reads.

    A title is NOT unique - Nigel has two packs that both declare `MPC Demos and Templates` - so where
    `titles` shows the title is shared, the identifier's last segment is appended to tell them apart.
    `titles` maps identifier -> title for every pack in play; without it the title is used as it stands.
    """
    name = (title or pid or "").strip() or pid
    if titles:
        sharing = [p for p, t in titles.items() if (t or "").strip().lower() == name.lower()]
        if len(sharing) > 1:
            name = f"{name} ({str(pid).rpartition('.')[2] or pid})"
    return name.replace("/", "-").replace("\\", "-").strip()


def originals_dir(kits_root: str, pid: str, title: str = "", table: dict | None = None,
                  titles: dict | None = None) -> str:
    """Where this pack's untouched originals belong, or "" when the pack has not been placed.

    "" is the honest answer for an unplaced pack rather than a guess at the kind, and it is what makes
    `mpcrecord.keep_original` fall back to the app's old folder instead of filing a paid pack under Free.
    """
    kind = kind_for(pid, table, kits_root)
    if not kind:
        return ""
    return os.path.join(L.source_dir(kits_root, "mpc", kind), folder_name(title, pid, titles))


def rel_to_root(kits_root: str, path: str) -> str:
    """`path` written relative to the Kits root, so it survives a drive letter.

    Every `original` in the record was written absolute until 1.38 - `G:\\My Drive\\Studio\\Kits\\...` - and
    `original_for`'s name fallback has been broken since the rename, because it builds the path from the
    kit's CURRENT name while the kept original is still under Akai's. So Revert depended entirely on that
    absolute path: open the library on a PC where Drive mounts as H: and it would have been dead for all 454
    with nothing to fall back on.
    """
    if not (kits_root and path):
        return path or ""
    try:
        rel = os.path.relpath(path, kits_root)
    except ValueError:                           # a different drive: nothing relative to say
        return path
    return path if rel.startswith("..") else rel


def abs_from_root(kits_root: str, stored: str) -> str:
    """A stored `original` read back: absolute as it stands, relative joined to the Kits root."""
    if not stored:
        return ""
    return stored if os.path.isabs(stored) else os.path.join(kits_root or "", stored)
