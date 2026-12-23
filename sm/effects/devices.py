"""The outboard devices (spec 30.2, 30.3, 30.4, 30.8). A device is a DEFINITION, not code: a name, a two-letter
code, and a list of controls. The four built in here are the studio's on 14 Dec 2026; Nigel's own definitions live
in Effects\\_Studio Manager\\Devices\\<code>.json and win for a code they both hold, the same arrangement as
genres.json and standards.json, so a new pedal — or a correction to one of these — needs no release.

A control:
    key      unique within the device; what a setting's `values` is keyed by. Defaults to the name
    name     what the editor and the sheet print
    kind     knob · fader · switch · number · onoff
    positions  for a switch (and an onoff, which is On · Off)
    unit     for a number ("dB", "ms", "%")
    group    panel · hold-bypass · power-up · inside · midi · preset, or for the mixer channels · outputs ·
             fx1 … fx4 · scene
    reach    how to get at it on the box ("Hold Bypass, turn Mod")
    cc       the MIDI CC, kept for a later version; nothing is sent (records only, Nigel's choice)
    when     {key: value} or {key: [values]}: shown only while another control holds that value — an FX unit's
             parameters belong to its model. Values for a hidden control are KEPT in the file, so switching back loses nothing
    grid     (row, column) for the mixer's channel table on the sheet and in the editor

Values are written as the box shows them (spec Table 30.3): a knob is a clock position 7:00 to 5:00 in half
hours, a fader 0 to 10, a switch one of its positions, a number with its unit. An empty value is NOT NOTED — a
value nobody has written down yet, printed as a box to fill in, never guessed.
"""
from __future__ import annotations

import json
import os
import re

FORMAT = "studio-manager-effect-device"

KNOB = [f"{h}:{m}" for h in (7, 8, 9, 10, 11, 12, 1, 2, 3, 4) for m in ("00", "30")] + ["5:00"]
FADER = [str(i) for i in range(11)]
ONOFF = ["On", "Off"]
# 1.72: the Mercury X's pages, named as the pedal names them. Its definition is sm/effects/mercuryx.py.
KINDS = ("knob", "fader", "switch", "number", "onoff")

GROUPS = {"panel": "Panel", "hold-bypass": "Hold Bypass", "power-up": "Power-up", "inside": "Inside",
          "midi": "MIDI only", "preset": "Preset",
          "channels": "Channels", "outputs": "Outputs", "fx1": "FX 1", "fx2": "FX 2", "fx3": "FX 3", "fx4": "FX 4",
          "scene": "Scene",
          "mix": "Mix", "predelay": "Predelay", "reverb": "Reverb", "dynamics": "Dynamics", "preamp": "Preamp",
          "filter": "Filter", "pitch": "Pitch", "modulate": "Modulate", "globals": "Globals"}
GROUP_ORDER = list(GROUPS)
CODE_RX = re.compile(r"^[A-Z]{2}$")


class Device:
    def __init__(self, d: dict, builtin: bool = False):
        self.d = d
        self.builtin = builtin
        self.name = (d.get("device") or "").strip()
        self.code = (d.get("code") or "").strip().upper()
        self.role = d.get("role") or "other"
        self.patched = d.get("patched") or ""
        self.note = d.get("note") or ""
        self.reads = d.get("reads") or ""           # 1.72: the module that reads its presets over USB, if one does
        self.controls = []
        for c in d.get("controls") or []:
            c = dict(c)
            c.setdefault("key", c.get("name", ""))
            c.setdefault("kind", "knob")
            c.setdefault("group", "panel")
            self.controls.append(c)
        self.defaults = dict(d.get("defaults") or {})

    @property
    def folder(self) -> str:
        """The device's folder in Effects: its name, made safe for Windows."""
        return re.sub(r'[<>:"/\\|?*]', "-", self.name) or self.code

    @property
    def label(self) -> str:
        return f"{self.name} · {self.role}" if self.role and self.role != "other" else self.name

    def control(self, key):
        return next((c for c in self.controls if c["key"] == key), None)

    def keys(self):
        return [c["key"] for c in self.controls]

    def to_dict(self) -> dict:
        d = dict(self.d)
        d["format"] = FORMAT
        d["controls"] = [{k: v for k, v in c.items() if not (k == "key" and v == c.get("name"))}
                         for c in self.controls]
        return d


def choices(c: dict) -> list[str]:
    """What the editor offers for a control. A number takes anything typed; the rest offer their positions."""
    k = c.get("kind")
    if k == "knob":
        return KNOB
    if k == "fader":
        return FADER
    if k == "onoff":
        return ONOFF
    if k == "switch":
        return list(c.get("positions") or [])
    return []


def shown(device: Device, values: dict) -> list[dict]:
    """The controls that apply to these values — an FX unit's parameters only for the model it holds."""
    out = []
    for c in device.controls:
        w = c.get("when") or {}
        if all((values.get(k) or "") in (v if isinstance(v, list) else [v]) for k, v in w.items()):
            out.append(c)
    return out


# ------------------------------------------------------------------------------------------------ built in
def _c(name, kind="knob", group="panel", **kw):
    d = {"name": name, "kind": kind, "group": group}
    d.update(kw)
    return d


def _julianna():
    return {"device": "Julianna", "code": "JU", "role": "chorus",
            "patched": "In line: Sub 37 -> Julianna -> CQ IN 11+12",          # 1.72: the Mercury X has its old loop
            "note": "No presets and no MIDI: this record is the only memory it has. In line on the Sub 37, so D-C-V makes "
                    "the blend of dry and wet.",
            "controls": [
                _c("Rate"), _c("Depth"), _c("Lag"), _c("D-C-V"),
                _c("Shape", "switch", positions=["Sine", "Triangle", "Random"]),
                _c("Div", "switch", positions=["♩", "♩3", "♪"], reach="Scales a tapped tempo only"),
                _c("Rate from", "switch", positions=["Knob", "Tapped"], reach="Tap the Tap switch to change"),
                _c("Momentary rate", group="hold-bypass", reach="Engaged: hold Bypass, turn Rate"),
                _c("Drift", group="hold-bypass", reach="Engaged: hold Bypass, turn Depth (fully down = off)"),
                _c("Tap/Exp DIP switches", "switch", "inside", positions=["Tap", "Expression"],
                   reach="Under the back plate"),
                _c("Expression assigned to", "switch", "power-up", positions=["Depth", "Rate", "Both", "None"],
                   reach="Hold Bypass and Tap until the LED blinks fast, turn the knobs"),
            ],
            "defaults": {"Rate": "9:00", "Depth": "9:00", "Lag": "12:00", "D-C-V": "12:00", "Shape": "Sine",
                         "Div": "♩", "Rate from": "Knob", "Expression assigned to": "None"}}


def _meraki():
    lr = lambda name, **kw: [_c(f"{name} L", **kw), _c(f"{name} R", **kw)]     # noqa: E731
    return {"device": "Meraki", "code": "MR", "role": "delay", "patched": "CQ OUT 3+4 -> IN 3+4",
            "midi": {"channel": 16},
            "note": "Mix, Feedback and Tone are analog and have no CC.",
            "controls": [
                _c("Mix"), *lr("Feedback"),
                _c("Mod L", cc=22, reach="Sync switch on L or R sets one side"),
                _c("Mod R", cc=23, reach="Sync switch on L or R sets one side"),
                _c("Time L", "number", unit="ms", cc=14, reach="80-1200 ms, or Clock"),
                _c("Time R", "number", unit="ms", cc=15, reach="80-1200 ms, or Clock"),
                _c("Tone"),
                _c("Div L", "switch", positions=["♪.", "♪", "♩"], cc=27),
                _c("Div R", "switch", positions=["♪.", "♪", "♩"], cc=28),
                _c("Feedback mode", "switch", positions=["Parallel", "Ping-Pong", "Series"], cc=31),
                _c("Sync switch", "switch", positions=["S", "L", "R"], cc=26, reach="Which side the knobs set"),
                _c("Mod rate L", group="hold-bypass", cc=24, reach="Hold Bypass, turn Mod"),
                _c("Mod rate R", group="hold-bypass", cc=25, reach="Hold Bypass, turn Mod"),
                _c("Mod shape L", "switch", "hold-bypass", positions=["Sine", "Square", "Random"], cc=102,
                   reach="Hold Bypass, move Div L"),
                _c("Mod shape R", "switch", "hold-bypass", positions=["Sine", "Square", "Random"], cc=103,
                   reach="Hold Bypass, move Div L"),
                _c("Mod phase", "switch", "hold-bypass", positions=["0", "90", "180"], cc=104,
                   reach="Hold Bypass, move Div R"),
                _c("Bypass mode", "switch", "power-up", positions=["Trails", "No trails"], cc=87,
                   reach="Hold Bypass while plugging in power"),
                _c("MIDI channel", "number", "power-up", reach="Hold both switches while plugging in; never OMNI"),
                _c("Expression destination", "switch", "power-up",
                   positions=["Time", "Mod", "Time R", "Mod R", "Mod rate", "Mod rate R"], cc=86,
                   reach="Engaged: hold both switches, move Time or Mod"),
                _c("Tap/Exp DIP switches", "switch", "inside", positions=["Tap", "Expression"],
                   reach="Under the back plate"),
                _c("Oscillation trim L", "knob", "inside", reach="Trim pot under the back plate"),
                _c("Oscillation trim R", "knob", "inside", reach="Trim pot under the back plate"),
                _c("Feedback ramp", "onoff", "midi", cc=85),
                _c("Clock bypass", "onoff", "midi", cc=89, reach="Off: follows the clock on M6"),
            ],
            "defaults": {"Mix": "5:00", "Feedback L": "9:00", "Feedback R": "9:00", "Mod L": "9:00",
                         "Mod R": "9:00", "Time L": "Clock", "Time R": "Clock", "Tone": "12:00", "Div L": "♩",
                         "Div R": "♪.", "Feedback mode": "Ping-Pong", "Bypass mode": "Trails", "MIDI channel": "16",
                         "Clock bypass": "Off"}}


SLOER_X = {"Dream": "vibrato", "Light": "shimmer", "Rain": "diffusion", "Dark": "octave down", "Rise": "swell time"}


def _sloer():
    return {"device": "Slöer", "code": "SL", "role": "reverb", "patched": "CQ OUT 5+6 -> IN 5+6",
            "note": "Walrus say Rise works best in front of an amp, not in an effects loop.",
            "controls": [
                _c("Mode", "switch", positions=list(SLOER_X)),
                _c("Decay"), _c("Filter"), _c("Depth"), _c("Mix"),
                _c("Width", "switch", positions=["Narrow", "Middle", "Wide"]),
                _c("X", "fader", reach="Its job depends on Mode"),
                _c("Stretch", "fader"),
                _c("Rate", group="hold-bypass", reach="Engaged: hold Bypass, turn Depth"),
                _c("Wave shape", "switch", "hold-bypass", positions=["Sine", "Warp", "Sink", "Square", "Random"],
                   reach="Engaged: hold Bypass, turn Mode"),
                _c("Pan", group="hold-bypass", reach="Engaged: hold Bypass, turn Mix. 12:00 is centre"),
                _c("Saved to", "switch", "preset", positions=["Red", "Green", "Blue", "Not saved"],
                   reach="Both switches to step; hold Bypass and Sustain to save"),
                _c("Trails mode", "switch", "power-up", positions=["Trails", "No trails"],
                   reach="Hold Bypass for a second while plugging in"),
            ],
            "defaults": {"Mode": "Dream", "Decay": "12:00", "Filter": "12:00", "Depth": "12:00", "Mix": "5:00",
                         "Width": "Wide", "X": "5", "Stretch": "5", "Saved to": "Red", "Trails mode": "Trails"}}


# The mixer as Setup Guide v3.5 has it (1.72.1), named as the CQ's own screen names them.
CQ_CHANNELS = ["SYNTAKT", "MPC", "SUB 37", "TAKE 5", "IRIDIUM", "GTR/OP", "ROOM", "DELAY", "SLOER",
               "FX 1", "FX 2", "FX 3", "FX 4"]
SENDS = ["To room", "To delay", "To Sloer"]
CQ_COLUMNS = ["Fader", "Pan", "Mute", *SENDS, "FX 1", "FX 2", "FX 3", "FX 4"]
RETURNS = ("ROOM", "DELAY", "SLOER")
# Setup Guide Table 4.3. The delay and the Sloer are special effects: every send to them rests at -inf.
TO_ROOM = {"SYNTAKT": "−18", "MPC": "−12", "SUB 37": "−∞", "TAKE 5": "−8", "IRIDIUM": "−6", "GTR/OP": "−12"}
CQ_LAYOUT = "setup-guide-3.5"           # stamped on every mixer setting saved, so a file says whose names it uses
# 1.62-1.72.0's names -> today's, BY SOCKET: IN 7+8 was the Deluge and is the MPC, IN 9+10 was the MPC (with the
# Syntakt already standing in for it in ER01) and is the Syntakt, IN 1+2 was the chorus's return and is the room's.
CQ_OLD_CHANNELS = {"DELUGE": "MPC", "MPC": "SYNTAKT", "CHORUS": "ROOM", "REVERB": "SLOER"}
CQ_OLD_COLUMNS = {"To chorus": "To room", "To reverb": "To Sloer"}
CQ_MODELS = {
    "Easy Verb": ["Type", "Reverb Size", "FX Assist"],
    "Echo Verb": ["Echo Level", "Echo Time", "Size", "Colour", "Delay Level", "Tap Delay Time", "FX Assist"],
    "Space Verb": ["Space", "Decay Time", "FX Assist"],
    "Echo": ["Repeat Rate", "Intensity", "Treble", "Bass"],
    "Tap Delay": ["Tap Delay Time", "Low Cut", "High Cut", "Thicken", "Feedback", "HF Damping", "FX Assist"],
    "Stereo Delay": ["Width", "Left", "Right", "Link", "Low Cut", "High Cut", "Ping Pong", "Feedback",
                     "HF Damping", "FX Assist"],
    "Beat Delay": ["Width", "Note Left", "Note Right", "Link", "Low Cut", "High Cut", "BPM", "Feedback",
                   "HF Damping", "FX Assist"],
    "Double Tracker": ["Delay", "Thickness", "Tracking", "Width"],
    "Chorus": ["Rate", "Shape", "Intensity", "Pan"],
    "Flanger": ["Speed", "Depth", "Width", "Regeneration", "Flange Mode"],
    "Phaser": ["Rate", "Tone", "Width", "Resonance", "Phaser Mode"],
}
NOT_USED = "Not used"


def cq_key(ch, col):
    return f"{ch} · {col}"


def cq_carry(values: dict) -> dict:
    """A mixer setting's values under 1.62's names -> the same values under today's. Nothing is dropped."""
    out = {}
    for k, v in values.items():
        ch, _, col = k.partition(" · ")
        if ch in CQ_CHANNELS or ch in CQ_OLD_CHANNELS:
            if col in CQ_COLUMNS or col in CQ_OLD_COLUMNS:       # a cell of the channel table, not an FX unit's own
                k = cq_key(CQ_OLD_CHANNELS.get(ch, ch), CQ_OLD_COLUMNS.get(col, col))
            elif col == "Inserted on":
                v = CQ_OLD_CHANNELS.get(v, v)
        out[k] = v
    return out


def cq_is_old(d: dict) -> bool:
    """Whether a mixer setting file is in 1.62's names: unstamped, and with none of the names only today's has."""
    if d.get("channels"):
        return False
    return not any(k.startswith(("SYNTAKT · ", "ROOM · ", "SLOER · ")) or k.endswith((" · To room", " · To Sloer"))
                   for k in d.get("values") or {})


# What 1.62 wrote as the mixer's studio default. One still holding exactly this was never touched.
CQ_OLD_DEFAULT = {**{f"{c} · Fader": "0" for c in ("DELUGE", "MPC", "SUB 37", "TAKE 5", "IRIDIUM", "GTR/OP")},
                  **{f"{r} · {s}": "−∞" for r in ("CHORUS", "DELAY", "REVERB")
                     for s in ("To chorus", "To delay", "To reverb")},
                  "OUT 1+2": "−20", "OUT 3+4": "−20", "OUT 5+6": "−20", "Main LR": "0", "Scene": "STUDIO"}


def _cq():
    cs, defaults = [], {}
    for ch in CQ_CHANNELS:
        for col in CQ_COLUMNS:
            kind = {"Pan": "number", "Mute": "onoff"}.get(col, "number")
            cs.append({"key": cq_key(ch, col), "name": f"{ch} {col}", "kind": kind,
                       "unit": "" if col in ("Pan", "Mute") else "dB", "group": "channels", "grid": [ch, col]})
        if ch in RETURNS:                       # Setup Guide 4.3: every send on a return stays down, always
            for col in SENDS:
                defaults[cq_key(ch, col)] = "−∞"
        elif not ch.startswith("FX"):
            defaults[cq_key(ch, "Fader")] = "0"   # gain staging: instrument faders at 0 dB (Setup Guide 10.2)
            defaults.update({cq_key(ch, "To room"): TO_ROOM[ch], cq_key(ch, "To delay"): "−∞",
                             cq_key(ch, "To Sloer"): "−∞"})
    for out in ("OUT 1+2", "OUT 3+4", "OUT 5+6"):
        cs.append(_c(out, "number", "outputs", unit="dB"))
        defaults[out] = "−10" if out == "OUT 1+2" else "−20"      # the Mercury X is at line level (Setup Guide 4.2)
    cs.append(_c("Main LR", "number", "outputs", unit="dB", reach="Always 0 dB: it is upstream of the limiter"))
    defaults["Main LR"] = "0"
    for n in (1, 2, 3, 4):
        g, u = f"fx{n}", f"FX {n}"
        m = f"{u} · Model"
        cs.append({"key": m, "name": "Model", "kind": "switch", "group": g, "positions": [NOT_USED, *CQ_MODELS]})
        for name, kind, extra in (("Mode", "switch", {"positions": ["Shared", "Inserted"]}),
                                  ("FX Send Level", "number", {"unit": "dB"}),
                                  ("FX Level to LR", "number", {"unit": "dB"}),
                                  ("Mute Mode", "switch", {"positions": ["Trails", "Hard"]}),
                                  ("Muted", "onoff", {}),
                                  ("PEQ", "onoff", {}),
                                  ("PEQ LF", "number", {"unit": "dB"}), ("PEQ LF freq", "number", {"unit": "Hz"}),
                                  ("PEQ HF", "number", {"unit": "dB"}), ("PEQ HF freq", "number", {"unit": "Hz"})):
            c = {"key": f"{u} · {name}", "name": name, "kind": kind, "group": g, **extra}
            cs.append(c)
        cs.append({"key": f"{u} · Inserted on", "name": "Inserted on", "kind": "switch", "group": g,
                   "positions": [c for c in CQ_CHANNELS if not c.startswith("FX")],
                   "when": {f"{u} · Mode": "Inserted"}})
        cs.append({"key": f"{u} · Mix", "name": "Mix", "kind": "number", "unit": "%", "group": g,
                   "when": {f"{u} · Mode": "Inserted"}})
        for model, params in CQ_MODELS.items():
            for p in params:
                cs.append({"key": f"{u} · {model} · {p}", "name": p, "kind": "number", "group": g,
                           "when": {m: model}})
    cs.append(_c("Scene", "number", "scene", reach="The name the CQ stores this mix under"))
    defaults["Scene"] = "STUDIO"
    return {"device": "CQ-18T", "code": "CQ", "role": "mixer", "patched": "",
            "note": "Gains, phantom and channel processing stay in the Scene and Setup Guide chapter 10.",
            "controls": cs, "defaults": defaults}


def _mercuryx():
    from sm.effects import mercuryx
    return mercuryx.definition()


def builtin() -> list[Device]:
    return [Device(f(), builtin=True) for f in (_julianna, _meraki, _sloer, _mercuryx, _cq)]


# ------------------------------------------------------------------------------------------------ on Drive
def devices_dir(effects_root: str) -> str:
    return os.path.join(effects_root, "_Studio Manager", "Devices")


def read_user(effects_root: str) -> tuple[list[Device], list[str]]:
    """Nigel's own definitions. -> (devices, problems). A file that won't read is named, never half-read."""
    out, problems = [], []
    d = devices_dir(effects_root)
    if not os.path.isdir(d):
        return out, problems
    for n in sorted(os.listdir(d)):
        if not n.lower().endswith(".json"):
            continue
        try:
            with open(os.path.join(d, n), encoding="utf-8") as f:
                data = json.load(f)
            dev = Device(data)
        except (OSError, ValueError) as e:
            problems.append(f"{n}: {e}")
            continue
        why = check(dev)
        if why:
            problems.append(f"{n}: {why}")
            continue
        out.append(dev)
    return out, problems


def check(dev: Device) -> str:
    """Why a definition can't be used, or ''."""
    if not dev.name:
        return "it has no name"
    if not CODE_RX.match(dev.code):
        return f"its code {dev.code!r} isn't two capital letters"
    keys = dev.keys()
    if len(set(keys)) != len(keys):
        dup = sorted({k for k in keys if keys.count(k) > 1})
        return "two controls share a name: " + ", ".join(dup)
    for c in dev.controls:
        if c["kind"] not in KINDS:
            return f"{c['key']}: kind {c['kind']!r} isn't one of {', '.join(KINDS)}"
        if c["kind"] == "switch" and not c.get("positions"):
            return f"{c['key']}: a switch needs its positions"
    return ""


RETIRED_FILE = "retired-devices.json"


def retired(effects_root: str) -> set:
    """1.69 (spec 33.5): the codes of devices he has retired. A retired device leaves the song card, the Effects
    list and the sheet; every setting saved for it stays on Drive, and Bring back restores them all."""
    try:
        with open(os.path.join(effects_root, "_Studio Manager", RETIRED_FILE), encoding="utf-8") as f:
            return set(json.load(f).get("retired", []))
    except (OSError, ValueError):
        return set()


def set_retired(effects_root: str, code: str, on: bool) -> set:
    codes = retired(effects_root)
    (codes.add if on else codes.discard)(code)
    d = os.path.join(effects_root, "_Studio Manager")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, RETIRED_FILE)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"retired": sorted(codes)}, f, indent=2)
    os.replace(tmp, path)
    return codes


def load(effects_root: str, with_retired: bool = False) -> tuple[list[Device], list[str]]:
    """Every device in use: the built-ins, with Nigel's own winning for a code they both hold, then his new ones.
    A retired one is left out unless `with_retired` (the devices dialog, and anything that must still MOVE its
    files, like a song's copies when its genre changes)."""
    mine, problems = read_user(effects_root)
    by_code = {d.code: d for d in mine}
    out = [by_code.pop(b.code, b) for b in builtin()]
    out += sorted(by_code.values(), key=lambda d: d.name.lower())
    if not with_retired:
        gone = retired(effects_root)
        out = [d for d in out if d.code not in gone]
    return out, problems


def save_user(effects_root: str, dev: Device) -> str:
    why = check(dev)
    if why:
        raise ValueError(why)
    d = devices_dir(effects_root)
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f"{dev.code}.json")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dev.to_dict(), f, indent=1, ensure_ascii=False)
    os.replace(tmp, path)
    return path
