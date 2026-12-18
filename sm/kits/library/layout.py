"""The Kits library on Drive (1.14, Nigel 1 Dec 2026: "make Kits a separate item at the same level as samples
and patches"). It covered the Syntakt and the Deluge then; it is the Deluge and the MPC now.

A kit is a named set of slots, each one a sample, a patch, or a sound written into the kit itself. Because a kit
can draw on either library, it is not part of either: Kits is its own section with its own folder, laid out the
same way Patches is, so the rules you already know hold here too.

    Studio\\Kits\\
      Deluge\\
        Sources\\Factory\\            what came with the instrument
        Sources\\Paid\\<pack>\\
        Sources\\Free\\<pack>\\
        Sources\\User\\               kits you made on the synth and saved
        Sources\\AI\\Claude\\         kits Claude designed — the genre kits and their guides
        Songs\\<song>\\               a song's own kits
        Backups\\                     dated dumps; never a source, never scanned
      MPC\\                            Sources\\{Factory,Paid,Free,User} and Backups only (1.38) — an MPC kit is
                                     Akai's own program file, so there is no AI or Songs folder here
      _Studio Manager\\ids.json       the kit IDs, kept beside the library so another PC agrees

Sources is never written except by new reads — Get from synth saving into User, and Claude writing into AI —
exactly as in Patches.

One more place is written, and it is deliberate (1.25): **Songs\\<song ID>**, by Read kits from the Deluge
(`delugeread.keep`). `ADDED_TO` below names the *sources* the app adds to, and a song's own kits are not a
source — they are a song's working material, read off the Deluge where Nigel programmed them. Nothing else
writes there, and nothing in a Songs folder is ever overwritten: each read is stamped and kept. There is no rebuilt "Kits" view the way Patches has one: a kit is already a folder of its
own with its kit.json, its guide and what has been read from the synth, so copying it somewhere else by genre
would only make a second copy to keep in step.
"""
from __future__ import annotations
from sm import marker

import os

ROOT = "Kits"
# 1.26: the Syntakt side is gone (see kits.py for why). The name stays in SYNTH_DIR and SYNTH_LABEL, and
# **stays for ever**, like `marker.OLD` and `ids.SYNTH_CODE["syntakt"]`: a Syntakt folder is still on his
# Drive, and a path out of it has to resolve to a readable label rather than to nothing. Nothing scans or
# writes one.
from sm import instruments as _instruments     # noqa: E402 - 1.69: the registry (spec 33)
SYNTHS = _instruments.keys("kits")
# 1.38: the instruments the section covers (SYNTHS) and the ones whose Sources holds kit FOLDERS to walk
# (SCANNED) are not the same list any more. An MPC kit is Akai's single program file, not a folder with a
# kit.json in it, and what the library holds for it is the untouched original the app copied before its
# first write - so Sources\<kind>\<pack> here is a folder of program FILES. Walking it looking for kit.json
# would stat 453 files on Drive every Rescan and find nothing, and `make_library` laying down an AI or a
# Songs folder would promise features the MPC side has not got. See `mpcsources.py`.
SCANNED = ("deluge",)
SYNTH_DIR = {k: v["label"] for k, v in _instruments.RETIRED.items()}
SYNTH_DIR.update({i.key: i.dir_name for i in _instruments.with_role("kits")})
SYNTH_LABEL = {k: _instruments.label(k) for k in SYNTH_DIR}

SOURCES = "Sources"
SONGS = "Songs"
BACKUPS = "Backups"
MINE = marker.NAME                      # 1.19: was "_Kit Manager"; see sm/marker.py
AI_WHO = "Claude"

# a source's folder name, and whether the app itself ever adds to it
TYPES = {"factory": "Factory", "paid": "Paid", "free": "Free", "user": "User", "ai": "AI", "songs": "Songs",
         # 1.39: an MPC kit's source is the PACK it came in. It has no folder of its own under Sources -
         # what sits there is its untouched original, filed by how the pack was acquired (mpcsources.py) -
         # so this kind names where the kit came from in the list, not a path.
         "pack": "Packs"}
TYPE_LABEL = {"factory": "Factory", "paid": "Paid", "free": "Free", "user": "User", "ai": "AI",
              "songs": "Song kits", "pack": "Pack"}
ADDED_TO = ("user", "ai")                      # the only two the app writes into (spec 19)
NEVER_SCANNED = {BACKUPS.lower(), "archive", "read", *marker.SKIP}


def kits_root(studio_root: str) -> str:
    return os.path.join(studio_root, ROOT) if studio_root else ""


def synth_dir(root: str, synth: str) -> str:
    return os.path.join(root, SYNTH_DIR[synth])


def sources_dir(root: str, synth: str) -> str:
    return os.path.join(synth_dir(root, synth), SOURCES)


def source_dir(root: str, synth: str, kind: str, who: str = "") -> str:
    """Sources\\Factory, Sources\\Paid\\<pack>, Sources\\AI\\Claude …"""
    out = os.path.join(sources_dir(root, synth), TYPES[kind])
    if kind == "ai":
        out = os.path.join(out, who or AI_WHO)
    elif who:
        out = os.path.join(out, who)
    return out


def ai_dir(root: str, synth: str, who: str = AI_WHO) -> str:
    return source_dir(root, synth, "ai", who)


def user_dir(root: str, synth: str) -> str:
    return source_dir(root, synth, "user")


def songs_dir(root: str, synth: str, song: str = "") -> str:
    out = os.path.join(synth_dir(root, synth), SONGS)
    return os.path.join(out, song) if song else out


def backups_dir(root: str, synth: str) -> str:
    return os.path.join(synth_dir(root, synth), BACKUPS)


def mine_dir(root: str) -> str:
    return os.path.join(root, MINE)


def is_library(root: str) -> bool:
    """A folder is the Kits library once one synth's Sources is there."""
    return bool(root) and any(os.path.isdir(sources_dir(root, s)) for s in SYNTHS)


def make_library(root: str) -> str:
    """Make the empty folders. Safe to call again: nothing that exists is touched.

    The MPC gets its four Sources kinds (1.38) and, since 1.63, a Songs folder - song kits are built now
    (`mpcbuild`). Still no AI folder: Claude does not design MPC kits, and an empty folder is a promise.
    """
    for synth in SCANNED:
        for kind in ("factory", "paid", "free", "user"):
            os.makedirs(source_dir(root, synth, kind), exist_ok=True)
        os.makedirs(ai_dir(root, synth), exist_ok=True)
        os.makedirs(songs_dir(root, synth), exist_ok=True)
        os.makedirs(backups_dir(root, synth), exist_ok=True)
    for kind in ("factory", "paid", "free", "user"):
        os.makedirs(source_dir(root, "mpc", kind), exist_ok=True)
    os.makedirs(songs_dir(root, "mpc"), exist_ok=True)      # 1.63: song kits are a feature now (mpcbuild)
    os.makedirs(mine_dir(root), exist_ok=True)
    return root


def where(root: str, folder: str) -> tuple:
    """(synth, kind, who) for a kit's folder — ('deluge', 'ai', 'Claude'), ('deluge', 'songs', 'PG04') — or
    ('', '', '') when the folder isn't under a synth's Sources or Songs."""
    try:
        rel = os.path.relpath(folder, root).split(os.sep)
    except ValueError:                                  # a different drive
        return ("", "", "")
    if len(rel) < 3 or rel[0] in ("..", "."):
        return ("", "", "")
    synth = next((s for s, d in SYNTH_DIR.items() if d.lower() == rel[0].lower()), "")
    if not synth:
        return ("", "", "")
    if rel[1].lower() == SONGS.lower():
        return (synth, "songs", rel[2] if len(rel) > 2 else "")
    if rel[1].lower() != SOURCES.lower() or len(rel) < 3:
        return ("", "", "")
    kind = next((k for k, d in TYPES.items() if d.lower() == rel[2].lower()), "")
    if not kind:
        return ("", "", "")
    who = rel[3] if len(rel) > 3 and kind in ("paid", "free", "ai") else ""
    return (synth, kind, who)
