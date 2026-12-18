"""The Studio folder as the Songs section sees it (spec sections 2.5, 3, 8, 9.3).

- Studio\\Songs: one folder per song, named "<ID> <name>" (TR01 and PS01 already exist from before the app). The card
  is <ID>.song inside it; Deluge, Sheets and Recordings sub-folders hold the Deluge copies, song sheets and recordings.
  Studio\\Songs\\_Studio Manager holds the ID registry (ids.json) and the History.
- Studio\\Patterns: the patterns a card lists (1.1, spec 11): AI\\Claude\\<Genre>\\<Part>\\*.pmpat and the song copies in
  Songs\\<song>\\*.pmpat, read directly (Archive folders are older revisions).
- The Patches and Samples databases (patch_db, sample_db): the patches and samples a card can point at, by ID.

Nothing here writes anywhere but Studio\\Songs — except a song copy of a song, which also copies the old song's
pattern copies into Studio\\Patterns\\Songs (spec 15.2).
"""
from __future__ import annotations
from sm import marker

import glob
import json
import logging
import os
import re
import shutil
import time
from dataclasses import dataclass, field

from sm import genres, idfile
from sm import song as S
from sm.patterns import model as PM

log = logging.getLogger("sm.studio")
OWN = "_Studio Manager"
# A sample ID is two letters and a number of AT LEAST four digits (1.43.1). `ids.label` formats with
# `{num:04d}`, which is a MINIMUM width in Python, so the 10,000th sample of a type is `PC10000` and nothing
# about minting it fails — only reading it back did. Nigel's Percussion crossed on 10 Dec 2026 and 126 samples
# carry seven-character IDs today, all of them from the MPC import; Synth was 1,119 away. `\d{4}` with this
# lookahead matched nothing at all for those, so a card file named after one lost its ID entirely.
SAMPLE_ID = re.compile(r"^([A-Z]{2}\d{4,})(?=[ _.\-]|$)")
AI, AI_WHO = "AI", "Claude"                   # 1.10: AI is a source in every library (spec 19)
PATTERNS_AI = os.path.join(AI, AI_WHO)        # the AI source in Studio\\Patterns (spec 19.1)


@dataclass
class PatternInfo:
    """What a card shows of a pattern (1.1): read from its .pmpat."""
    pid: str
    name: str
    part: str
    genre: str
    bars: int
    key: dict
    bpm: tuple
    origin: str = ""
    song: str = ""
    path: str = ""

    @property
    def label(self) -> str:
        return f"{self.pid} {self.name}".strip()

    @property
    def key_text(self) -> str:
        return f"{self.key.get('root', '')} {self.key.get('scale', '')}".strip()


@dataclass
class Studio:
    root: str
    songs: list = field(default_factory=list)            # Song
    folders: dict = field(default_factory=dict)          # song ID → folder with no card yet (TR01, PS01)
    patterns: dict = field(default_factory=dict)         # pattern ID → PatternInfo (1.1)
    patches: list = field(default_factory=list)          # one line per patch (sm.patches.library.index.build)
    samples: list = field(default_factory=list)          # one line per sample (sm.samples.library.index.build)
    problems: list = field(default_factory=list)         # (path, reason)
    notes: list = field(default_factory=list)            # what is missing, for the status bar
    deluge_names: set = field(default_factory=set)       # song files last seen on the Deluge (for next_id)
    ai_songs: set = field(default_factory=set)           # 1.10: IDs of songs an AI wrote (Songs\\AI\\<AI>, spec 19.4)
    scanned_at: float = 0.0
    patch_db: object = None                              # 0.4: the Patches section's database 
    sample_db: object = None                             # 0.6: the Samples section's database 

    # ---------------------------------------------------------------- places
    @property
    def songs_dir(self) -> str:
        return os.path.join(self.root, "Songs")

    @property
    def own_dir(self) -> str:
        return os.path.join(self.songs_dir, OWN)

    @property
    def patterns_dir(self) -> str:
        return os.path.join(self.root, "Patterns")

    # ---------------------------------------------------------------- scan
    def scan(self) -> "Studio":
        self.songs, self.folders, self.patterns, self.problems, self.notes = [], {}, {}, [], []
        self._pat_hashes = None
        self._pat_notes = None
        os.makedirs(self.own_dir, exist_ok=True)
        genres.apply(genres.read(self.genres_path) or genres.DEFAULT_GENRES,      # 1.1.3: Settings › Genres
                     {**genres.DEFAULT_SHORTS, **genres.read_shorts(self.genres_path)})
        self._add_sketch_genre()
        self.ai_songs = set()
        for where, by in self._song_folders():
            d = os.path.basename(where)
            files = sorted(glob.glob(os.path.join(where, "*" + S.EXT)))
            if files:
                try:
                    song = S.load(files[0])
                except S.SongError as e:
                    self.problems.append((files[0], str(e)))
                    continue
                self.songs.append(song)
                if by:
                    self.ai_songs.add(song.sid)            # 1.10: written by an AI, and marked as such (spec 19.4)
            elif S.id_in(d):
                self.folders[S.id_in(d)] = where
        self.read_patterns()
        self.read_libraries()
        self.scanned_at = time.time()
        return self

    def _song_folders(self):
        """Every song folder, as (path, the AI that wrote it or ""). A song of yours is straight under Songs;
        one an AI wrote is under Songs\\AI\\<AI> (1.10, spec 19.4)."""
        out = []
        for d in sorted(os.listdir(self.songs_dir)):
            full = os.path.join(self.songs_dir, d)
            if not os.path.isdir(full) or d.startswith("_"):
                continue
            if d.lower() == AI.lower():
                for who in sorted(os.listdir(full)):
                    wdir = os.path.join(full, who)
                    if not os.path.isdir(wdir):
                        continue
                    out += [(os.path.join(wdir, x), who) for x in sorted(os.listdir(wdir))
                            if os.path.isdir(os.path.join(wdir, x)) and not x.startswith("_")]
                continue
            out.append((full, ""))
        return out

    def ai_dir(self, who: str = AI_WHO) -> str:
        """Where an AI's own songs live. A source like any other: added to, never edited in place."""
        return os.path.join(self.songs_dir, AI, who)

    def read_patterns(self):
        """1.1: every library pattern and song copy, from their files (cheap: small JSON files)."""
        self.patterns = {}
        self._pat_hashes = None
        self._pat_notes = None                  # 1.47: dropped with the patterns, so it cannot go stale
        for where in (PATTERNS_AI, "Songs"):
            for path in sorted(glob.glob(os.path.join(self.patterns_dir, where, "**", "*.pmpat"), recursive=True)):
                if "archive" in [x.lower() for x in os.path.relpath(path, self.patterns_dir).split(os.sep)]:
                    continue
                try:
                    with open(path, encoding="utf-8") as f:
                        d = json.load(f)
                    pid = d["id"]
                except (OSError, ValueError, KeyError, TypeError):
                    continue
                bpm = d.get("bpm") or ()
                if isinstance(bpm, (int, float)):
                    bpm = (bpm, bpm)
                old = self.patterns.get(pid)
                if old is None or where == "Songs" or int(d.get("revision", 1) or 1) >= 1:
                    self.patterns[pid] = PatternInfo(pid, d.get("name", ""), d.get("part", ""), d.get("genre", ""),
                                                     int(d.get("bars", 0) or 0), dict(d.get("key") or {}),
                                                     tuple(bpm), d.get("from") or "", d.get("song") or "", path)

    def pattern(self, pid: str):
        return self.patterns.get(pid)

    def pattern_hashes(self) -> dict:
        """{content hash: pattern ID} for every library pattern and song copy (1.47).

        This is how a clip inside a Deluge song finds its way back to the library: a clip has no name and no
        reference to the file it came from, so its notes are all there is. Every standard a pattern can be
        written in is indexed (`model.all_translated_hashes`), because the file on the card may have been
        translated on the way out - the same reason Patterns indexes them.

        **Built on demand and cached**, not in `read_patterns`: it opens every .pmpat and hashes it, and the
        only thing that needs it is Read Deluge. `read_patterns` runs on every rescan, and the app has paid
        for work put on a path like that more than once. The cache is dropped whenever the patterns are read
        again, so it cannot go stale behind a rescan."""
        if self._pat_hashes is not None:
            return self._pat_hashes
        from sm.patterns import model as PM
        out: dict = {}
        notes: dict = {}
        for pid, info in self.patterns.items():
            try:
                with open(info.path, encoding="utf-8") as f:
                    d = json.load(f)
                p = PM.pattern_from_dict(d, info.path)
            except (OSError, ValueError, KeyError, TypeError, PM.PatternFileError):
                continue
            for h in PM.song_hashes(p):
                out.setdefault(h, pid)
            notes[pid] = PM.note_positions(p)
            if p.kind in ("kit", "drum"):
                # 1.58: the library is DRUMS-3 but every song saved before 1.57 holds its clips in DRUMS-2's
                # rows, so an edited old clip is measured against both, not read as a stranger
                notes[pid] = (notes[pid],) + tuple(PM.translated_positions(p, n) for n in PM.standards.FROZEN)
        self._pat_hashes = out
        self._pat_notes = notes
        return out

    def pattern_notes(self) -> dict:
        """{pattern ID: where its notes are} - what a clip that matched nothing is measured against (1.48.1).

        Filled by `pattern_hashes`, which already opens every pattern, so saying how close a clip is costs
        set arithmetic rather than a second pass over the library."""
        self.pattern_hashes()
        return self._pat_notes or {}

    def misfits(self, song, pid: str) -> list[str]:
        """1.1 (spec 3.3): 'key', 'tempo' when a pattern's key or tempo range doesn't fit the song's."""
        p = self.pattern(pid)
        if p is None:
            return []
        out = []
        sk = song.d.get("key") or {}
        if p.key.get("root") and sk.get("root") and (p.key.get("root"), p.key.get("scale")) != (sk.get("root"),
                                                                                                 sk.get("scale")):
            out.append("key")
        bpm = song.d.get("bpm")
        if p.bpm and bpm and not (min(p.bpm) <= float(bpm) <= max(p.bpm)):
            out.append("tempo")
        return out

    def read_libraries(self):
        """The patch and sample lists, straight from the Patches and Samples databases. A full scan calls this; so
        does coming back to Songs from another section (1.0.1), which needs nothing else re-read."""
        self.patches = []
        if self.patch_db is not None:                    # 0.4: straight from the Patches section (spec 2.5)
            from sm.patches.library import index as patch_index
            try:
                self.patches = patch_index.build(self.patch_db)
            except Exception as e:  # noqa: BLE001
                self.problems.append(("Patches", f"Can't read the preset library: {e}"))
                self.patches = []
        self.follow_ids()
        self.samples = []
        if self.sample_db is not None:                   # 0.6: straight from the Samples section
            from sm.samples.library import index as sample_index
            try:
                self.samples = sample_index.build(self.sample_db)
            except Exception as e:  # noqa: BLE001
                self.problems.append(("Samples", f"Can't read the sample library: {e}"))
        self.follow_sample_ids()
        return self

    # ---------------------------------------------------------------- lookups
    def song(self, sid: str):
        return next((s for s in self.songs if s.sid == sid), None)

    def patch(self, pid: str):
        return next((p for p in self.patches if p.get("id") == pid), None)

    def patch_by_hash(self, h: str):
        return next((p for p in self.patches if h and p.get("hash") == h), None) if h else None

    def follow_ids(self) -> list:
        """0.4 (spec 10.4): each sound line keeps its patch's sound hash too. A line whose patch ID is gone (Set type
        gave the patch a new one) is moved to the ID its hash now has; a line with no hash yet gets one. Returns
        [(song ID, old ID, new ID)] for the IDs that changed."""
        if not self.patches:
            return []
        changed = []
        for song in self.songs:
            dirty = False
            for line in song.sounds():
                pid = line.get("origin")
                if not pid:
                    # 1.68.1: a line whose preset was rewritten (an Iridium preset renamed inside by Change genre)
                    # keeps only the new sound's hash until the library has read it - then it is placed by hash
                    q = self.patch_by_hash(line["hash"]) if line.get("hash") else None
                    if q:
                        line["origin"] = q["id"]; dirty = True
                    continue
                p = self.patch(pid)
                if p and line.get("hash") != p.get("hash"):
                    line["hash"] = p.get("hash"); dirty = True
                elif not p and line.get("hash"):
                    q = self.patch_by_hash(line["hash"])
                    if q:
                        line["origin"] = q["id"]; dirty = True
                        changed.append((song.sid, pid, q["id"]))
                        self.journal("patch ID followed", song.sid, f"{pid} → {q['id']}")
            if dirty:
                try:
                    song.save()
                except OSError as e:
                    self.problems.append((song.path, f"Can't save: {e}"))
        return changed

    def sample(self, sid: str):
        return next((p for p in self.samples if p.get("id") == sid), None)

    def sample_by_audio(self, a: str):
        return next((s for s in self.samples if a and s.get("audio") == a), None) if a else None

    @staticmethod
    def _stem(path: str) -> str:
        """A card or library file name reduced to something comparable: 'HO0046_FUN_HAT.WAV' and 'Fun Hat.wav' both
        become 'FUN HAT'. The card's copy is named '<ID> <the library stem>' in capitals with underscores (0.11), so
        dropping the ID leaves the library file's own name."""
        base = path.replace("\\", "/").rsplit("/", 1)[-1]
        base = re.sub(r"\.(wav|aiff?|flac|mp3|ogg)$", "", base, flags=re.I)
        base = re.sub(r"[_\s]+", " ", base).strip().upper()
        # `\d{4,}`, not `\d{4}` (1.43.1): on `PC10125_FUN_PERC.WAV` the fixed four stripped `PC1012` and left
        # `5 FUN PERC`, which is a WRONG stem rather than a missing one — it matches no library file and says
        # nothing about why. Of the three places that assumed four digits this was the only one that answered
        # confidently instead of failing.
        return re.sub(r"^[A-Z]{2}\d{4,}\s*", "", base).strip()

    def sample_by_path(self, path: str):
        """The library sample a card path points at, by file name — the same rule Read Deluge falls back on, and
        then without the ID the card's copy is named after, so a line still carrying a retired ID can be placed."""
        stem = self._stem(path)
        if not stem:
            return None
        return next((s for s in self.samples if self._stem(s.get("file") or "") == stem), None)

    def follow_sample_ids(self) -> list:
        """1.19.2: each sample line on a card keeps its sample's audio identity too, the way a sound line keeps its
        patch's hash (follow_ids). A line whose sample ID is gone — Set type gave that sample a new one — is moved to
        the ID its audio now has; a line with no identity yet gets one. Returns [(song ID, old ID, new ID)]."""
        if not self.samples:
            return []
        changed = []
        for song in self.songs:
            dirty = False
            for line in song.samples():
                if (line.get("path") or "").upper().startswith("SAMPLES/SONGS/"):
                    continue                     # a song copy: its ID is the copy's own name, not a library ID
                sid = line.get("id")
                s = self.sample(sid) if sid else None
                if s:
                    if line.get("audio") != s.get("audio"):
                        line["audio"] = s.get("audio"); dirty = True
                    continue
                # the ID is gone, or the line is from before 1.19.2 and has no identity to follow by
                q = self.sample_by_audio(line.get("audio", "")) or (self.sample_by_path(line.get("path", ""))
                                                                    if not line.get("audio") else None)
                if q and q.get("id") != sid:
                    line["id"] = q["id"]
                    line["audio"] = q.get("audio")
                    dirty = True
                    changed.append((song.sid, sid, q["id"]))
                    self.journal("sample ID followed", song.sid, f"{sid} → {q['id']}")
            if dirty:
                try:
                    song.save()
                except OSError as e:
                    self.problems.append((song.path, f"Can't save: {e}"))
        return changed

    def label_for(self, ident: str) -> str:
        """'BS014 Rolling Sub' for a patch, 'HO0046 Fun Hat' for a sample, 'PCBS014 Velvet Roll' for a pattern,
        'PG04 Ember Gate' for a song."""
        p = self.patch(ident)
        if p:
            return f"{p['id']} {p.get('name', '')}"
        smp = self.sample(ident)
        if smp:
            return smp.get("label") or smp["id"]
        pt = self.pattern(ident)
        if pt:
            return pt.label
        s = self.song(ident)
        return s.label if s else ident

    def songs_using(self, ident: str) -> list:
        ident = (ident or "").strip().upper()
        return [s for s in self.songs if ident in {u.upper() for u in s.uses()}]

    def genre_groups(self) -> dict:
        """{genre name: [Song]} — cards, by ID."""
        out: dict = {}
        for s in self.songs:
            out.setdefault(self._genre_name(s.sid, s.genre), []).append(s)
        return {g: sorted(v, key=lambda x: x.sid) for g, v in sorted(out.items())}

    @staticmethod
    def _genre_name(sid, genre):
        code, _ = S.split_id(sid)
        return genres.genre_for(code) or (genre or "No genre").title()

    # ---------------------------------------------------------------- where a sound is on its synth
    def slots_of(self, line) -> list:
        """The user slots where the Patch Manager last saw this sound on its synth: [[bank, slot], …]."""
        p = self.patch(line.get("origin", "")) if line.get("origin") else None
        synth = line.get("synth")
        out = []
        for x in (p or {}).get("slots") or []:
            sl = S.parse_slot(synth, x.get("place", ""))
            if sl and sl not in out:
                out.append(sl)
        return out

    def name_of(self, line) -> str:
        """The sound's name: the patch's own name from the Patch Manager (e.g. PT01A), else what the card says."""
        p = self.patch(line.get("origin", "")) if line.get("origin") else None
        return (p or {}).get("name") or line.get("name", "")

    def slot_of(self, line):
        """The one slot to show for a sound line: the first user slot it was seen in, or None."""
        found = self.slots_of(line)
        return found[0] if found else None

    # ---------------------------------------------------------------- genres (1.1.3, Settings › Genres)
    @property
    def genres_path(self) -> str:
        return os.path.join(self.own_dir, genres.FILE)

    def genres_in_use(self) -> dict:
        """{code: "2 songs and 5 patterns"} for every genre code an ID uses or has used (the registries count too:
        a number once given is never given again, so its code stays)."""
        songs, pats = {}, {}
        ids = {s.sid for s in self.songs} | set(self.folders) | {S.id_in(n) for n in self.deluge_names}
        for i in ids:
            c, _ = S.split_id(i or "")
            if c:
                songs[c] = songs.get(c, 0) + 1
        for c, n in (self.registry().get("last") or {}).items():
            if n:
                songs.setdefault(c, 0)
        for pid in self.patterns:
            if PM.PATTERN_ID.match(pid):
                pats[pid[:2]] = pats.get(pid[:2], 0) + 1
        for c in idfile.read(os.path.join(self.patterns_dir, marker.NAME, "ids.json"))[1]:
            if len(c) == 4 and c[2:] in PM.PART_OF_CODE:
                pats.setdefault(c[:2], 0)
        out = {}
        for c in set(songs) | set(pats):
            bits = [f"{n} song{'s' if n != 1 else ''}" for n in [songs.get(c)] if n] + \
                   [f"{n} pattern{'s' if n != 1 else ''}" for n in [pats.get(c)] if n]
            out[c] = " and ".join(bits) or "earlier IDs"
        return out

    def _add_sketch_genre(self) -> None:
        """Make sure the sketch genre exists, once (1.51).

        `DEFAULT_GENRES` seeds a NEW install only — Nigel's `genres.json` is the list on his PC, so adding
        `ZZ` to the defaults does nothing for him. It goes in through `save_genres`, the one path that
        checks the list against the codes IDs already use, applies it everywhere, saves and journals;
        writing `genres.json` here would also lose the race with Settings › Genres…, which holds the list in
        memory while it is open (the `ui.json` trap, 9 Dec 2026).

        It is added UNUSED, so he can rename it in Settings › Genres… — a genre locks only once a song or
        pattern ID uses it.
        """
        if genres.SKETCH in genres.SUBS:
            return
        table = {c: (genres.family_of(c), genres.sub_of(c)) for c in genres.SUBS}
        table[genres.SKETCH] = (genres.DEFAULT_FAMILIES[genres.SKETCH[0]],
                                genres.DEFAULT_SUBS[genres.SKETCH])
        problems = self.save_genres(table)
        if problems:                       # his own list wins; a clash is his to resolve, not ours to force
            log.warning("Couldn't add the sketch genre: %s", "; ".join(problems))

    def save_genres(self, table: dict, shorts: dict | None = None) -> list:
        """Check, write genres.json and use the new list. shorts (1.3): {code: short name}. -> problems (nothing is
        written when there are any)."""
        was = {c: (genres.family_of(c), genres.sub_of(c)) for c in genres.SUBS}
        problems = genres.check(table, self.genres_in_use(), was)
        shorts = dict(genres.SHORTS if shorts is None else shorts)
        problems += genres.check_shorts(table, shorts)
        if problems:
            return problems
        old, old_sh = dict(genres.GENRES), dict(genres.SHORTS)
        genres.apply(table, shorts)
        genres.save(self.genres_path, table)
        now = {c: genres.whole(c, p) for c, p in table.items()}
        added = [f"{n} ({c})" for c, n in now.items() if c not in old]
        gone = [f"{n} ({c})" for c, n in old.items() if c not in now]
        renamed = [f"{old[c]} → {n} ({c})" for c, n in now.items() if c in old and old[c] != n]
        short = [f"{c} {old_sh[c]} → {genres.SHORTS[c]}" for c in table if c in old_sh and old_sh[c] != genres.SHORTS[c]]
        bits = [f"added {', '.join(added)}"] * bool(added) + [f"removed {', '.join(gone)}"] * bool(gone) + \
               [f"renamed {', '.join(renamed)}"] * bool(renamed) + [f"short names {', '.join(short)}"] * bool(short)
        self.journal("Genres", "", "; ".join(bits) if bits else "order changed")
        return []

    # ---------------------------------------------------------------- the ID registry (spec 9.3)
    def _registry_path(self):
        return os.path.join(self.own_dir, "ids.json")

    def registry(self) -> dict:
        try:
            with open(self._registry_path(), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {"last": {}}

    def used_numbers(self, code: str) -> set:
        ids = {s.sid for s in self.songs} | set(self.folders)
        ids |= {S.id_in(n) for n in self.deluge_names}
        out = set()
        for i in ids:
            c, n = S.split_id(i or "")
            if c == code:
                out.add(n)
        return out

    def next_id(self, code: str) -> str:
        reg = self.registry()
        last = max([int(reg.get("last", {}).get(code, 0))] + list(self.used_numbers(code)) + [0])
        return S.fmt_id(code, last + 1)

    def take_id(self, sid: str):
        code, num = S.split_id(sid)
        reg = self.registry()
        last = reg.setdefault("last", {})
        last[code] = max(int(last.get(code, 0)), num)
        os.makedirs(self.own_dir, exist_ok=True)
        tmp = self._registry_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(reg, f, indent=1, sort_keys=True)
        os.replace(tmp, self._registry_path())

    def sync_registry(self):
        """First run (spec 11.1): start the registry from the IDs already in use."""
        reg = self.registry()
        last = reg.setdefault("last", {})
        for code in set(genres.GENRES) | set(genres.EXTRA_SERIES):
            used = self.used_numbers(code)
            if used and max(used) > int(last.get(code, 0)):
                last[code] = max(used)
        os.makedirs(self.own_dir, exist_ok=True)
        with open(self._registry_path(), "w", encoding="utf-8") as f:
            json.dump(reg, f, indent=1, sort_keys=True)

    # ---------------------------------------------------------------- making cards
    def folder_name(self, sid: str, name: str) -> str:
        """What a song's folder is called: "PT01 Obsidian Current", or just the ID when it has no name."""
        return re.sub(r'[<>:"/\\|?*]', "", f"{sid} {name}".strip()).rstrip(". ") or sid

    def folder_for(self, sid: str, name: str) -> str:
        if sid in self.folders:
            return self.folders[sid]
        for s in self.songs:
            if s.sid == sid and s.folder:
                return s.folder
        return os.path.join(self.songs_dir, self.folder_name(sid, name))

    def _add(self, s) -> "S.Song":
        if self.song(s.sid):
            raise S.SongError(f"{s.sid} already has a card")
        folder = self.folder_for(s.sid, s.name)
        for sub in ("Deluge", "Sheets", "Recordings"):
            os.makedirs(os.path.join(folder, sub), exist_ok=True)
        s.save(os.path.join(folder, s.sid + S.EXT))
        self.take_id(s.sid)
        self.songs.append(s)
        self.folders.pop(s.sid, None)
        self.journal("make card", s.sid, s.path)
        return s

    def new_song(self, genre_code: str, name: str) -> "S.Song":
        sid = self.next_id(genre_code)
        return self._add(S.new(sid, name, genres.genre_for(genre_code)))

    def card_for_folder(self, sid: str) -> "S.Song":
        """A song folder from before the app (TR01, PS01): a card in it."""
        name = os.path.basename(self.folders.get(sid, sid))[len(sid):].strip()
        code, _ = S.split_id(sid)
        return self._add(S.new(sid, name, genres.genre_for(code)))

    def make_song_copy(self, src, name: str = "") -> "S.Song":
        """Make a song copy of a song (spec 15.2): the next free number, a copy of the card — sounds and library
        patterns still pointing at the same items — and the old song's pattern copies copied as the new song's own.
        Patch and sample copies are made by the window (they need the Patches and Samples sections)."""
        code, _ = S.split_id(src.sid)
        sid = self.next_id(code)
        name = name or src.name
        s = src.clone()
        s.d.update({"id": sid, "name": name, "from": src.sid, "status": "in-progress", "deluge": {},
                    "started": time.strftime("%Y-%m-%d"), "recordings": []})
        s.d.pop("set", None)
        # the old song's own copies are replaced by the new song's (made below and by the window)
        s.d["samples"] = [x for x in s.samples() if not (x.get("path") or "").upper().startswith("SAMPLES/SONGS/")]
        s.d["sounds"] = [x for x in s.sounds() if not (self.patch(x.get("origin", "")) or {}).get("song_copy")]
        s = self._add(s)
        from sm.patterns import library as PL
        made = dict(PL.copy_song_copies(self.patterns_dir, src.sid, sid, s.label))     # new ID -> old ID
        if made or any(S.is_copy_id(x.get("id", "")) for x in s.patterns()):
            new_of = {old: new for new, old in made.items()}
            lines = []
            for x in s.patterns():
                if S.is_copy_id(x.get("id", "")):
                    if x["id"] in new_of:
                        lines.append({"id": new_of.pop(x["id"]), "from": x["id"]})
                else:
                    lines.append(x)
            s.d["patterns"] = lines
            for old, new in new_of.items():           # copies the card didn't list yet
                s.add_pattern(new, old)
            s.save()
            self.journal("pattern copies", sid, ", ".join(made))
        self.read_patterns()
        return s

    copy_as_new = make_song_copy

    def rename(self, s, name: str):
        s.d["name"] = name
        s.save()

    # ---------------------------------------------------------------- history
    def journal(self, action: str, sid: str, path: str):
        try:
            os.makedirs(self.own_dir, exist_ok=True)
            with open(os.path.join(self.own_dir, "history.txt"), "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}\t{action}\t{sid}\t{path}\n")
        except OSError:
            pass

    def history(self, limit=200) -> list[str]:
        try:
            with open(os.path.join(self.own_dir, "history.txt"), encoding="utf-8") as f:
                return f.read().splitlines()[-limit:][::-1]
        except OSError:
            return []


def is_studio(root: str) -> bool:
    return bool(root) and os.path.isdir(root) and any(
        os.path.isdir(os.path.join(root, d)) for d in ("Songs", "Patterns", "Patches", "Samples"))


def open_studio(root: str, patch_db=None, sample_db=None) -> Studio:
    os.makedirs(os.path.join(root, "Songs"), exist_ok=True)
    return Studio(root, patch_db=patch_db, sample_db=sample_db).scan()


def copy_file(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(src, dst)
