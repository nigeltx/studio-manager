"""The Effects library on Drive (spec 30.5):

    Effects\\<Device>\\Default\\<code>000 STUDIO.json        the studio default — one per device, never deleted
    Effects\\<Device>\\User\\<code><nnn> <name>.json          your own named settings (MR004 Slapback)
    Effects\\<Device>\\Songs\\<song label>\\<song ID>.json    a song's own copy, one per device per song
    Effects\\<Device>\\Factory\\factory.json                the maker's presets, read from the pedal (1.72); read only
    Effects\\_Studio Manager\\Devices\\<code>.json            device definitions (sm/effects/devices.py)
    Effects\\_Studio Manager\\ids.json                        the numbers handed out, merged across PCs

**A song copy's ID is its FILE name, never a field inside it**, and the card says only that it uses the song's
own copy (`"effects": {"MR": "song"}`), not an ID. That is what lets Change genre and Rename song carry the copies
with nothing of their own: `sm/regenre.py` renames the song folder in every library and every file in it named
after the old ID, and the copy is found again by the folder, exactly as a pattern copy is.

**A full copy** (Nigel's choice, 14 Dec 2026): the copy holds every value. It remembers what it came from and what
that looked like at the time (`from`, `from_values`), which is what tells "differs from the studio default" apart
from "the studio default has moved since this copy was made".

Nothing here deletes: a setting leaves through sm/deletion.py, like everything else.
"""
from __future__ import annotations

import json
import os
import re
import time

from sm import idfile
from sm import songcopies
from sm.effects import devices as DV

FORMAT = "studio-manager-effect-setting"
APP_DIR = "_Studio Manager"
DEFAULT, USER, SONGS, FACTORY = "Default", "User", "Songs", "Factory"
STUDIO = "STUDIO"
SONG = "song"                       # the card's word for "this song's own copy"
ID_RX = re.compile(r"^([A-Z]{2})(\d{3,})\b")


def effects_root(studio_root: str) -> str:
    return os.path.join(studio_root, "Effects")


class Setting:
    def __init__(self, device: DV.Device, kind: str, sid: str, name: str, path: str, d: dict):
        self.device = device
        self.kind = kind            # "default" | "user" | "song" | "factory"
        self.sid = sid              # MR000, MR004, or the song's ID
        self.name = name
        self.path = path
        self.d = d

    @property
    def values(self) -> dict:
        return self.d.setdefault("values", {})

    @property
    def label(self) -> str:
        return f"{self.sid} {self.name}".strip()

    @property
    def what(self) -> str:
        return {"default": "studio default", "user": "your own", "song": "song copy",
                "factory": "factory preset"}[self.kind]

    def get(self, key) -> str:
        return (self.values.get(key) or "").strip()

    def save(self):
        if self.kind == "factory":
            raise PermissionError(f"{self.label} is a factory preset. Use Save as or Make song copy to change it.")
        self.d["format"] = FORMAT
        self.d["device"] = self.device.code
        if self.device.code == "CQ" and self.device.builtin:
            self.d["channels"] = DV.CQ_LAYOUT
            self.d.pop("carried", None)
        if self.kind != "song":
            self.d["name"] = self.name
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.d, f, indent=1, ensure_ascii=False)
        os.replace(tmp, self.path)


def _read(path) -> dict | None:
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) and d.get("format") == FORMAT else None


def _setting(dev, path) -> dict | None:
    """A device's setting file, with a mixer one from before 1.72.1 brought across to today's channel names. The old
    file is only rewritten when it is next saved, which migrations._cq_channels does once for all of them."""
    d = _read(path)
    if d is not None and dev.code == "CQ" and dev.builtin and DV.cq_is_old(d):
        for k in ("values", "from_values"):
            if isinstance(d.get(k), dict):
                d[k] = DV.cq_carry(d[k])
        d["carried"] = True
    return d


def _safe(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*]', "-", name).strip(" .") or "Untitled"


class Library:
    """Every device's settings, read from Drive. Small JSON files, so it is read straight from the folder."""

    def __init__(self, studio_root: str):
        self.studio_root = studio_root
        self.root = effects_root(studio_root)
        self.devices: list[DV.Device] = []          # in use - what the card, the list and the sheet show
        self.all_devices: list[DV.Device] = []      # retired ones too (1.69): their files still move with a song
        self.problems: list[str] = []
        self.defaults: dict[str, Setting] = {}
        self.user: dict[str, list[Setting]] = {}
        self.songs: dict[str, list[Setting]] = {}
        self.factory: dict[str, list[Setting]] = {}
        self.scan()

    # -------------------------------------------------------------------------------- reading
    def device(self, code) -> DV.Device | None:
        return next((d for d in self.all_devices if d.code == code), None)

    def dev_dir(self, dev, *more) -> str:
        return os.path.join(self.root, dev.folder, *more)

    def default_path(self, dev) -> str:
        return self.dev_dir(dev, DEFAULT, f"{dev.code}000 {STUDIO}.json")

    def scan(self):
        self.all_devices, self.problems = DV.load(self.root, with_retired=True)
        gone = DV.retired(self.root)
        self.devices = [d for d in self.all_devices if d.code not in gone]
        self.defaults, self.user, self.songs, self.factory = {}, {}, {}, {}
        for dev in self.all_devices:
            self.defaults[dev.code] = self._default(dev)
            self.user[dev.code] = self._user(dev)
            self.songs[dev.code] = self._songs(dev)
            self.factory[dev.code] = self._factory(dev)
        return self

    def pedal_values(self, dev, n: int, p: bytes) -> dict:
        """What a preset's bytes say, with its slot — and the studio default's Globals, which belong to the pedal
        and not to any preset, so a preset must not read as having left them out."""
        from sm.effects import mercuryx as M
        g = {k: self.defaults[dev.code].get(k) for k in M.GLOBALS}
        return {**M.decode(p), "Preset number": str(n), **{k: v for k, v in g.items() if v}}

    def factory_path(self, dev) -> str:
        return self.dev_dir(dev, FACTORY, "factory.json")

    def _factory(self, dev) -> list[Setting]:
        """The maker's presets as the pedal gave them. The file holds the BYTES and the values are worked out here,
        so a control the app learns to read later shows on presets already read."""
        path = self.factory_path(dev)
        d = _read(path) if dev.reads else None
        if d is None:
            return []
        from sm.effects import mercuryx as M
        out = []
        for x in d.get("presets") or []:
            try:
                p = bytes.fromhex(x["raw"])
                values = self.pedal_values(dev, x["number"], p)
            except (KeyError, TypeError, ValueError) as e:
                self.problems.append(f"{dev.name} › Factory › preset {x.get('number', '?')}: {e}")
                continue
            out.append(Setting(dev, "factory", f"{dev.code}-{x['number']:02d}", M.name_of(p),
                               f"{path}#{x['number']}", {"values": values, "pedal": {"raw": x["raw"]}}))
        return out

    def _default(self, dev) -> Setting:
        path = self.default_path(dev)
        d = _setting(dev, path)
        if d is None:                     # made at once from the definition's defaults, the rest not noted
            d = {"values": dict(dev.defaults), "made": time.strftime("%Y-%m-%d")}
            s = Setting(dev, "default", f"{dev.code}000", STUDIO, path, d)
            try:
                s.save()
            except OSError as e:
                self.problems.append(f"Couldn't write {dev.name}'s studio default: {e}")
            return s
        return Setting(dev, "default", f"{dev.code}000", STUDIO, path, d)

    def _user(self, dev) -> list[Setting]:
        out, base = [], self.dev_dir(dev, USER)
        if os.path.isdir(base):
            for n in sorted(os.listdir(base)):
                m = ID_RX.match(n)
                if not n.lower().endswith(".json") or not m:
                    continue
                d = _setting(dev, os.path.join(base, n))
                if d is None:
                    self.problems.append(f"{dev.name} › User › {n} isn't a setting")
                    continue
                sid = m.group(0)
                name = d.get("name") or os.path.splitext(n)[0][len(sid):].strip()
                out.append(Setting(dev, "user", sid, name, os.path.join(base, n), d))
        return out

    def _songs(self, dev) -> list[Setting]:
        out, base = [], self.dev_dir(dev, SONGS)
        if os.path.isdir(base):
            for folder in sorted(os.listdir(base)):
                fp = os.path.join(base, folder)
                if not os.path.isdir(fp) or folder.startswith("_"):
                    continue
                for n in sorted(os.listdir(fp)):
                    if not n.lower().endswith(".json"):
                        continue
                    sid = os.path.splitext(n)[0]
                    if not songcopies.names_song(folder, sid):
                        continue              # only the file named after the folder's song is its copy
                    d = _setting(dev, os.path.join(fp, n))
                    if d is None:
                        self.problems.append(f"{dev.name} › Songs › {folder} › {n} isn't a setting")
                        continue
                    name = folder[len(sid):].strip(" -_.")
                    out.append(Setting(dev, "song", sid, name, os.path.join(fp, n), d))
        return out

    def every(self, code) -> list[Setting]:
        """The studio default, your own and the songs' - not the maker's, which are `factory`."""
        return [self.defaults[code], *self.user.get(code, []), *self.songs.get(code, [])]

    def song_copy(self, code, sid) -> Setting | None:
        return next((s for s in self.songs.get(code, []) if s.sid.upper() == sid.upper()), None)

    def by_id(self, code, sid) -> Setting | None:
        return next((s for s in [*self.every(code), *self.factory.get(code, [])]
                     if s.kind != "song" and s.sid == sid), None)

    def for_song(self, card_effects: dict | None, code: str, sid: str) -> Setting:
        """The setting a song uses on one device: its own copy, one of yours it points at, or the default.
        A card that says `song` but has no copy (deleted, or a second PC not synced) falls back to the default
        rather than printing nothing."""
        want = (card_effects or {}).get(code) or ""
        if want == SONG:
            s = self.song_copy(code, sid)
            if s is not None:
                return s
        elif want:
            s = self.by_id(code, want)
            if s is not None:
                return s
        return self.defaults[code]

    # -------------------------------------------------------------------------------- comparing
    def differs(self, s: Setting) -> list[str]:
        """The shown controls whose value is not the studio default's."""
        if s.kind == "default":
            return []
        base = self.defaults[s.device.code]
        return [c["key"] for c in DV.shown(s.device, s.values) if s.get(c["key"]) != base.get(c["key"])]

    def default_moved(self, s: Setting) -> list[str]:
        """Controls where the studio default has changed since this copy was made from it."""
        if s.kind == "default" or s.d.get("from") != self.defaults[s.device.code].sid:
            return []
        then = s.d.get("from_values") or {}
        now = self.defaults[s.device.code]
        return [c["key"] for c in DV.shown(s.device, s.values)
                if (then.get(c["key"]) or "").strip() != now.get(c["key"])]

    @staticmethod
    def not_noted(s: Setting) -> list[str]:
        return [c["key"] for c in DV.shown(s.device, s.values) if not s.get(c["key"])]

    # -------------------------------------------------------------------------------- writing
    def make_song_copy(self, source: Setting, sid: str, label: str) -> Setting:
        """The song's own copy of `source`, in Effects\\<Device>\\Songs\\<song label>\\<song ID>.json. A song has
        one copy per device: making it again over an existing one is refused, never overwritten."""
        dev = source.device
        base = self.dev_dir(dev, SONGS)
        folder = songcopies.find_dir(base, sid) or os.path.join(base, _safe(label or sid))
        path = os.path.join(folder, f"{sid}.json")
        if os.path.exists(path):
            raise FileExistsError(f"{sid} already has its own {dev.name} setting")
        d = {"values": dict(source.values), "from": source.sid, "from_values": dict(source.values),
             "made": time.strftime("%Y-%m-%d")}
        s = Setting(dev, "song", sid, os.path.basename(folder)[len(sid):].strip(), path, d)
        s.save()
        self.songs.setdefault(dev.code, []).append(s)
        return s

    def save_as(self, source: Setting, name: str) -> Setting:
        """One of your own, copied from any setting, with the next number for the device."""
        dev = source.device
        sid = self.next_id(dev)
        path = self.dev_dir(dev, USER, f"{sid} {_safe(name)}.json")
        d = {"values": dict(source.values), "from": source.sid, "from_values": dict(source.values),
             "made": time.strftime("%Y-%m-%d")}
        s = Setting(dev, "user", sid, name.strip(), path, d)
        s.save()
        self.user.setdefault(dev.code, []).append(s)
        return s

    def ids_path(self) -> str:
        return os.path.join(self.root, APP_DIR, "ids.json")

    def next_id(self, dev) -> str:
        """The next number for a device. Never reused: the highest in ids.json, on any PC, or on Drive."""
        _ids, last = idfile.read(self.ids_path())
        n = last.get(dev.code, 0)
        for s in self.user.get(dev.code, []):
            m = ID_RX.match(s.sid)
            n = max(n, int(m.group(2)) if m else 0)
        sid = f"{dev.code}{n + 1:03d}"
        os.makedirs(os.path.dirname(self.ids_path()), exist_ok=True)
        idfile.save(self.ids_path(), {}, {dev.code: n + 1})
        return sid

    def make_folders(self):
        for dev in self.devices:
            for sub in (DEFAULT, USER, SONGS):
                os.makedirs(self.dev_dir(dev, sub), exist_ok=True)
        os.makedirs(DV.devices_dir(self.root), exist_ok=True)


# ------------------------------------------------------------------------------------ what the card shows
def card_lines(lib: Library, card) -> list[dict]:
    """One line per device for a song card, in the devices' order (signal chain, then the mixer)."""
    eff = card.d.get("effects") or {}
    out = []
    for dev in lib.devices:
        s = lib.for_song(eff, dev.code, card.sid)
        line = {"code": dev.code, "device": dev.name, "setting": s, "differs": lib.differs(s),
                "moved": lib.default_moved(s), "missing": eff.get(dev.code) == SONG and s.kind != "song"}
        if dev.code == "CQ":
            line["scene"] = s.get("Scene") or (card.d.get("mix") or {}).get("cq_scene", "")
        out.append(line)
    return out


def set_on_card(card, code: str, value: str | None):
    """Point a card's device at the song's own copy (`song`), one of yours (an ID), or the default (None)."""
    eff = dict(card.d.get("effects") or {})
    if value:
        eff[code] = value
    else:
        eff.pop(code, None)
    card.d["effects"] = eff


# ------------------------------------------------------------------------------------ what a pedal gave us (1.72)
def take_in(lib: Library, code: str, presets: dict[int, bytes]) -> dict:
    """File every preset read from a pedal. -> {"factory": how many there are, "new": [...], "updated": [...]}.

    The first read of slots 1-93 is the maker's set and is kept for good. After that a slot there which no longer
    matches is one HE saved, and goes with his own; so does anything in 94-99 that isn't the pedal's empty BLANK.
    One of his that he saved again on the pedal is brought up to date in place, keeping what it was before in
    `earlier` - unless he has changed its values here, when the pedal's comes in beside it instead."""
    from sm.effects import mercuryx as M
    dev = lib.device(code)
    path, today = lib.factory_path(dev), time.strftime("%Y-%m-%d")
    fac = _read(path) or {"device": code, "presets": []}
    known = {x["number"]: x["raw"] for x in fac["presets"]}
    fresh = {n: p.hex() for n, p in presets.items() if n <= M.FACTORY and n not in known}
    if fresh:
        known.update(fresh)
        fac.update({"format": FORMAT, "read": today,
                    "presets": [{"number": n, "name": M.name_of(bytes.fromhex(known[n])), "raw": known[n]}
                                for n in sorted(known)]})
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(fac, f, indent=1, ensure_ascii=False)
        os.replace(tmp, path)
    new, updated = [], []
    for n, p in sorted(presets.items()):
        raw = p.hex()
        if known.get(n) == raw or (n > M.FACTORY and M.name_of(p) == "BLANK"):
            continue
        mine = [s for s in lib.user.get(code, []) if s.d.get("pedal")]
        if any(s.d["pedal"].get("raw") == raw and s.d["pedal"].get("slot") == n for s in mine):
            continue
        values, name = lib.pedal_values(dev, n, p), M.name_of(p) or f"Preset {n}"
        old = next((s for s in mine if s.d["pedal"].get("slot") == n), None)
        preset = lambda v: {k: x for k, x in v.items() if k not in M.GLOBALS}      # noqa: E731
        if old is not None and preset(old.values) == preset(
                lib.pedal_values(dev, n, bytes.fromhex(old.d["pedal"]["raw"]))):
            was = old.d["pedal"]
            old.d["pedal"] = {"slot": n, "raw": raw, "read": today, "earlier": [
                *was.get("earlier", []), {"name": old.name, "raw": was["raw"], "read": was.get("read", "")}]}
            old.d["values"], old.name, before = values, name, old.path
            old.save()
            old.path = os.path.join(os.path.dirname(before), f"{old.sid} {_safe(name)}.json")
            if old.path != before:
                os.replace(before, old.path)
            updated.append(old)
            continue
        sid = lib.next_id(dev)
        s = Setting(dev, "user", sid, name, lib.dev_dir(dev, USER, f"{sid} {_safe(name)}.json"),
                    {"values": values, "pedal": {"slot": n, "raw": raw, "read": today}, "made": today})
        s.save()
        lib.user.setdefault(code, []).append(s)
        new.append(s)
    return {"factory": len(known), "new": new, "updated": updated}
