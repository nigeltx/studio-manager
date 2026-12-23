"""The Meris Mercury X (1.72, spec 35): what its controls are, what its preset bytes mean, and reading them over USB.

Everything here was proven on Nigel's pedal on 23 Dec 2026, against Meris's own editor showing the same presets.
Meris publishes no preset format, so the rules that keep this honest are:

- **Only two things are ever sent**: a Program Change (choose a preset) and the Preset Request (hand it over). The
  pedal has write and save commands; none is built here, and tests/test_mercuryx.py reads the source for it. No
  command is ever guessed: the Sub 37 lost its firmware to an opcode sweep (7 Dec 2026).
- **A scale nobody has proven is left empty**, never estimated. An empty value reads "not noted".

The messages. The header is F0 00 02 10 <MIDI channel - 1> 02 01 - NOT the 00 20 10 older Meris pedals document, which
cost a bench run. Request = header + 25 F7, on the pedal's own channel or it is ignored. Reply = header + 26 <preset> <221 bytes> F7, 231 in all. The last 16 of the 221 are
the name. The request returns the preset LOADED NOW, so each one is chosen first and the reply's own number checked.

The bytes (`p`, 0-127 each). A percentage is byte/128, with 127 shown as 100. A list is `byte * choices // 128`.
The predelay time is a little-endian FLOAT in milliseconds, split into eight 7-bit halves at p193-200; p41 is the
same time in 20 ms steps, which all 99 presets agree with.
"""
from __future__ import annotations

import hashlib
import logging
import math
import struct
import time

log = logging.getLogger("sm.effects.mercuryx")

MAKER, PEDAL = bytes([0xF0, 0x00, 0x02, 0x10]), bytes([0x02, 0x01])


def request(channel: int) -> bytes:
    """The Preset Request. The byte between the maker's ID and the pedal's is ITS MIDI CHANNEL, from 0, and it ignores
    a question on any other (1.72.2: 1.72.0 had channel 1's in it, so a pedal set to the guide's 14 never answered)."""
    return MAKER + bytes([channel - 1]) + PEDAL + bytes([0x25, 0xF7])


REPLY_LEN, DATA_LEN = 231, 221
PORT_WORD = "mercuryx"
PRESETS = 99
FACTORY = 93                         # 1-93 are Meris's; 94-99 ship as BLANK
CHANNELS = (14, 1)                   # the Setup Guide's channel, then the pedal's own default
SETTLE = 0.35                        # seconds between choosing a preset and asking for it (bench, 99 of 99)

OFF = "Off"
STRUCTURES = ["Ultraplate", "Cathedra", "Spring", "78 Room", "78 Plate", "78 Hall", "Prism", "Gravity"]
M7, S78 = STRUCTURES[:2], STRUCTURES[3:6]
LOCATIONS = ["Pre + dry", "Pre", "Feedback", "Pre tank", "Post"]
DIVISIONS = [OFF, "Whole", "Dotted half", "Half", "Triplet half", "Dotted quarter", "Quarter", "Triplet quarter",
             "Dotted 8th", "8th", "Triplet 8th", "Dotted 16th", "16th", "Triplet 16th", "Dotted 32nd", "32nd",
             "Triplet 32nd"]
DYNAMICS = [OFF, "Compressor", "Compressor link", "Swell", "Diffusion", "Limiter", "Limiter link", "Freeze"]
PREAMPS = [OFF, "Volume pedal", "Tube", "Transistor", "Op-amp"]
FILTERS = [OFF, "Ladder", "State variable", "Parametric"]
PITCHES = [OFF, "Poly chroma", "Micro shift", "Lo-fi"]
MODS = [OFF, "79 Chorus", "Vibrato", "Vowel mod", "Tremolo", "Hazy"]
VOWELS = ["Eah", "Ehh", "Ihh", "Ooo", "Uhh", "Ahh", "Eee"]
LMH, FMS = ["Low", "Medium", "High"], ["Fast", "Medium", "Slow"]


# ------------------------------------------------------------------------------------------------ the scales
def _n(x, places=1):
    s = f"{math.floor(x * 10 ** places + 0.5) / 10 ** places:.{places}f}"      # a half goes up, as on the screen
    return s.rstrip("0").rstrip(".") if "." in s else s


def _x(v):
    return v / 127


def pct(v):
    return "100%" if v == 127 else _n(v / 1.28) + "%"


def bip(v):                                     # -100 to 100, 64 in the middle
    return "100%" if v == 127 else _n((v - 64) / 0.64) + "%"


def pick(names):
    return lambda v: names[v * len(names) // 128]


def curve(lo, hi, power, unit, places=0):
    return lambda v: _n(lo + (hi - lo) * _x(v) ** power, places) + " " + unit


def off_at_0(f, word=OFF):
    return lambda v: word if v == 0 else f(v)


def semitones(v):
    return f"{round((v - 64) * 12 / 63):+d} semitones" if v != 64 else "0 semitones"


def cents(v):
    return _n((v - 64) * 50 / 64) + " cents"


def ratio(v):                                   # read as far as 12:1; what lies above has not been seen
    return f"{1 + round(39 * _x(v))}:1" if v <= 37 else ""


def lo_cut(v):                                  # only two positions of this one have been seen
    return {0: "0 Hz", 35: "469 Hz"}.get(v, "")


def onoff(v):
    return "On" if v >= 64 else OFF


# ------------------------------------------------------------------------------------------------ the controls
class P:
    """One control: its key and name, its group, where its byte is, how to read it, and what it depends on."""

    def __init__(self, key, name, group, at, read, when=None, choices=None, cc=None, reach=""):
        self.key, self.name, self.group, self.at, self.read = key, name, group, at, read
        self.when, self.choices, self.cc, self.reach = when or {}, choices, cc, reach

    def control(self) -> dict:
        kind = "onoff" if self.choices == ["On", OFF] else "switch" if self.choices else "number"
        c = {"key": self.key, "name": self.name, "kind": kind, "group": self.group}
        if kind == "switch":
            c["positions"] = self.choices
        if self.when:
            c["when"] = self.when
        if self.cc is not None:
            c["cc"] = self.cc
        if self.reach:
            c["reach"] = self.reach
        return c


def _params() -> list[P]:
    out = []

    def add(group, title, name, at, read, when=None, choices=None, cc=None, reach="", tag=""):
        key = " · ".join(x for x in (title, tag, name) if x)
        out.append(P(key, name, group, at, read, when, choices, cc, reach))

    def lst(group, title, name, at, names, when=None, cc=None, tag=""):
        add(group, title, name, at, pick(names), when, names, cc, tag=tag)

    add("mix", "", "Mix", 98, pct, cc=1)
    add("mix", "", "Dry trim", 99, bip, cc=2)
    add("mix", "", "Wet trim", 100, bip, cc=3)
    g, t = "predelay", "Predelay"
    add(g, t, "Time", None, None, cc=15)
    lst(g, t, "Structure", 40, ["Standard", "Reverse"], cc=13)
    lst(g, t, "Type", 48, ["Digital", "BBD", "Magnetic"], cc=16)
    lst(g, t, "Left division", 45, DIVISIONS, cc=17)
    lst(g, t, "Right division", 46, DIVISIONS, cc=18)
    add(g, t, "Feedback", 43, pct, cc=19)
    add(g, t, "Cross feedback", 44, pct, cc=20)
    add(g, t, "Modulation", 49, pct, cc=21)
    add(g, t, "Damping", 50, off_at_0(pct, "Stock"), cc=22)
    add(g, t, "Dry blend", 42, pct, cc=23)
    add(g, t, "Half speed", 47, onoff, choices=["On", OFF], cc=24)
    lst(g, t, "MIDI clock", 53, ["Use global", "Force listen", "Force ignore"], cc=28)

    g, t, s = "reverb", "Reverb", "Reverb · Structure"
    lst(g, t, "Structure", 55, STRUCTURES, cc=32)

    def rev(where, rows):
        for i, (name, at, read, choices) in enumerate(rows):
            tag = where[0] if len(where) == 1 else "78" if where == S78 else "Mercury7"
            add(g, t, name, at, read, {s: where if len(where) > 1 else where[0]}, choices, tag=tag)
    rev(M7, [("Decay", 56, pct, None), ("Lo freq", 57, pct, None), ("Hi freq", 58, pct, None),
             ("Mod speed", 60, lambda v: _n(v * 0.0492) + " Hz", None), ("Mod depth", 59, pct, None),
             ("Pitch", 61, pick([OFF, "Oct down", "Pitch down", "Pitch up", "5th up", "Oct up"]),
              [OFF, "Oct down", "Pitch down", "Pitch up", "5th up", "Oct up"]),
             ("Pitch mix", 62, pct, None), ("Diffusion", 63, pct, None)])
    rev(["Spring"], [("Dwell", 56, pct, None), ("Lo freq", 57, pct, None), ("Hi freq", 58, pct, None)])
    rev(S78, [("Mids", 56, pct, None), ("Bass", 57, pct, None), ("Treble", 58, pct, None),
              ("Cross", 59, curve(0, 1700, 2, "Hz", 1), None), ("Tank mod", 60, pick(LMH), LMH),
              ("Diffusion", 61, pick(LMH), LMH)])
    rev(["Prism"], [("Decay", 56, pct, None), ("Size", 57, pct, None), ("Dispersion", 58, pct, None),
                    ("Distance", 59, lambda v: _n(68.6 * _x(v)) + " m", None), ("Lo cut", 63, lo_cut, None),
                    ("Highs", 65, curve(800, 24000, 3, "Hz"), None),
                    ("Mod speed", 60, curve(0, 10, 2, "Hz", 3), None), ("Mod depth", 62, pct, None),
                    ("Mod phase", 61, lambda v: _n((v - 64) * 180 / 64) + "°", None)])
    rev(["Gravity"], [("Decay", 56, pct, None), ("Tilt EQ", 57, bip, None),
                      ("Mod speed", 58, curve(0, 10, 3, "Hz", 3), None), ("Mod depth", 59, pct, None),
                      ("Mod feedback", 60, pct, None), ("Gain", 61, pct, None)])
    add(g, t, "Predelay blend", 64, pct, cc=42)
    add(g, t, "Gate attack", 68, off_at_0(curve(20, 1000, 3, "ms")), cc=43)
    add(g, t, "Gate hold", 66, off_at_0(curve(10, 1000, 1, "ms")), cc=44)
    add(g, t, "Gate decay", 67, off_at_0(curve(20, 1000, 1, "ms")), cc=45)

    def element(group, title, base, names, cc, rows):
        k = f"{title} · Type"
        lst(group, title, "Type", base, names, cc=cc)
        lst(group, title, "Location", base + 1, LOCATIONS, {k: names[1:]}, cc=cc + 1)
        for where, name, at, read, choices in rows:
            tag = where[0] if len(where) == 1 else ""
            add(group, title, name, at, read, {k: where if len(where) > 1 else where[0]}, choices, tag=tag)
    comp, lim = DYNAMICS[1:3], DYNAMICS[5:7]
    thresh = lambda v: _n((v - 127) * 65 / 127) + " dB"          # noqa: E731
    gain20 = curve(0, 20, 1, "dB", 1)
    element("dynamics", "Dynamics", 0, DYNAMICS, 62, [
        (comp + lim, "Threshold", 2, thresh, None),
        (comp, "Ratio", 3, ratio, None),
        (comp + lim, "Gain", 4, gain20, None),
        (comp, "Attack", 5, pick(FMS), FMS),
        (comp + lim, "Release", 6, pick(FMS), FMS),
        (comp, "Mix", 7, pct, None),
        (["Swell"], "Attack time", 2, curve(10, 1000, 1, "ms", 1), None),
        (["Swell"], "Gain", 3, curve(0, 6, 1, "dB", 1), None),
        (["Diffusion"], "Density", 2, pct, None),
        (["Diffusion"], "Low pass", 3, curve(0, 24000, 4, "Hz"), None),
        (["Freeze"], "Freeze", 6, onoff, ["On", OFF]),
        (["Freeze"], "Gain", 5, gain20, None),
        (["Freeze"], "Mix", 7, pct, None)])
    element("preamp", "Preamp", 16, PREAMPS, 5, [
        (["Volume pedal"], "Level", 18, pct, None), (["Volume pedal"], "Balance", 19, bip, None),
        (PREAMPS[2:], "Gain", 18, pct, None), (PREAMPS[2:], "Level", 22, pct, None)])
    q = curve(0.5, 10, 1, "", 1)
    topo = ["Low pass", "Band pass", "High pass"]
    element("filter", "Filter", 24, FILTERS, 78, [
        (["Ladder"], "Frequency", 26, curve(20, 15000, 3, "Hz"), None),
        (["State variable"], "Frequency", 26, curve(20, 10000, 3, "Hz"), None),
        (["Parametric"], "Frequency", 26, curve(40, 5000, 3, "Hz"), None),
        (FILTERS[1:], "Resonance", 27, lambda v: q(v).strip(), None),
        (FILTERS[1:], "Topology", 28, pick(topo), topo),
        (FILTERS[1:3], "Spread", 29, pct, None),
        (["Parametric"], "Gain", 29, lambda v: _n((v - 64) * 10 / 64, 2) + " dB", None)])
    element("pitch", "Pitch", 8, PITCHES, 70, [
        (["Poly chroma"], "Pitch", 10, semitones, None), (["Micro shift"], "Pitch left", 10, cents, None),
        (["Micro shift"], "Pitch right", 11, cents, None), (["Lo-fi"], "Pitch left", 10, semitones, None),
        (["Lo-fi"], "Pitch right", 11, semitones, None), (PITCHES[1:], "Mix", 12, pct, None)])
    hz = curve(0.1, 10, 2, "Hz", 3)
    element("modulate", "Modulate", 32, MODS, 86, [
        (["79 Chorus"], "Speed", 34, curve(0.26, 6, 3, "Hz", 3), None), (["Vibrato"], "Speed", 34, hz, None),
        (["Vowel mod"], "Speed", 34, off_at_0(hz, "Manual"), None),
        (["Tremolo"], "Speed", 34, curve(0, 10, 2, "Hz", 1), None),
        (MODS[1:3], "Depth", 35, pct, None),
        (["Vowel mod"], "Vowel A", 35, pick(VOWELS), VOWELS), (["Vowel mod"], "Vowel B", 36, pick(VOWELS), VOWELS),
        (["Vowel mod"], "Resonance", 37, pct, None), (["Vowel mod"], "Manual", 38, pct, None),
        (["Tremolo"], "Wave shape", 35, pick(["Sine", "Square"]), ["Sine", "Square"]),
        (["Tremolo"], "Mix", 38, pct, None),
        # No factory preset sets these, so which byte is which was never seen: read only while every byte that
        # could be theirs is 0, which is what "off" looked like on all of them.
        (MODS[1:5], "Note division", (36, 37, 38, 39), OFF, DIVISIONS),
        (["Tremolo"], "Spread", (36, 37, 39), "0%", None),
        (["Tremolo"], "Voice", (36, 37, 39), "Opto", ["Opto", "Harmonic"]),
        *[(["Hazy"], n, 34 + i, pct, None) for i, n in enumerate(("Decimate", "Warble", "Age", "Lows", "Mix",
                                                                "Highs"))]])
    return out


PARAMS = _params()

# The studio default: factory 15 MEDIUM HALL as it stands, with the two changes the CQ loop needs (Setup Guide
# chapter 7): all wet, and a 20 ms predelay. Its reverb is the 78 ROOM; that structure's decay is set by Mids, Bass
# and Treble, in %, and the pedal shows no seconds.
STUDIO = {
    "Preset number": "94", "Mix": "100%", "Dry trim": "0%", "Wet trim": "0%",
    "Predelay · Time": "20 ms", "Predelay · Structure": "Standard", "Predelay · Type": "Digital",
    "Predelay · Left division": OFF, "Predelay · Right division": OFF, "Predelay · Feedback": "0%",
    "Predelay · Cross feedback": "0%", "Predelay · Modulation": "0%", "Predelay · Damping": "Stock",
    "Predelay · Dry blend": "0%", "Predelay · Half speed": OFF, "Predelay · MIDI clock": "Use global",
    "Reverb · Structure": "78 Room", "Reverb · 78 · Mids": "69.5%", "Reverb · 78 · Bass": "50%",
    "Reverb · 78 · Treble": "39.8%", "Reverb · 78 · Cross": "274.1 Hz", "Reverb · 78 · Tank mod": "Low",
    "Reverb · 78 · Diffusion": "High", "Reverb · Predelay blend": "0%", "Reverb · Gate attack": OFF,
    "Reverb · Gate hold": OFF, "Reverb · Gate decay": OFF,
    "Dynamics · Type": "Freeze", "Dynamics · Location": "Pre + dry", "Dynamics · Freeze · Freeze": "On",
    "Dynamics · Freeze · Gain": "2.5 dB", "Dynamics · Freeze · Mix": "75%",
    "Preamp · Type": "Volume pedal", "Preamp · Location": "Post", "Preamp · Volume pedal · Level": "100%",
    "Preamp · Volume pedal · Balance": "-32.8%", "Filter · Type": OFF, "Pitch · Type": OFF, "Modulate · Type": OFF,
    "MIDI channel": "14", "Input level": "Line/Synth",
}


GLOBALS = ("MIDI channel", "Input level", "Kill dry")       # the pedal's own, the same for every preset


def definition() -> dict:
    preset = {"key": "Preset number", "name": "Preset number", "kind": "number", "group": "preset",
              "reach": "Where it is saved on the pedal: 94-99 are free, 1-93 are Meris's"}
    glob = [{"key": "MIDI channel", "name": "MIDI channel", "kind": "number", "group": "globals",
             "reach": "Push C3, turn left to Globals. Never OMNI"},
            {"key": "Input level", "name": "Input level", "kind": "switch", "positions": ["Instrument", "Line/Synth"],
             "group": "globals", "reach": "Globals"},
            {"key": "Kill dry", "name": "Kill dry", "kind": "onoff", "group": "globals",
             "reach": "Globals. On: silent when bypassed"}]
    return {"device": "Mercury X", "code": "MX", "role": "room reverb", "patched": "CQ OUT 1+2 -> IN 1+2",
            "midi": {"channel": 14}, "reads": "mercuryx",
            "note": "Read from pedal brings in every preset over USB. Its modifiers, expression pedal and favorite "
                    "knobs are not listed here.",
            "controls": [preset, *[p.control() for p in PARAMS], *glob], "defaults": dict(STUDIO)}


# ------------------------------------------------------------------------------------------------ reading bytes
def _time_ms(p) -> float:
    return struct.unpack("<f", bytes((p[193 + 2 * i] & 1) << 7 | p[194 + 2 * i] for i in range(4)))[0]


def name_of(p) -> str:
    return bytes(b for b in p[205:221] if 32 <= b < 127).decode("ascii").strip()


def decode(p: bytes) -> dict:
    """A preset's 221 bytes -> {control key: value as the pedal's screen shows it}. Only the controls that apply to
    its reverb structure and element types; one that can't be read honestly is left out."""
    if len(p) != DATA_LEN:
        raise ValueError(f"a Mercury X preset is {DATA_LEN} bytes, not {len(p)}")
    out = {}
    for c in PARAMS:
        if any(out.get(k) not in (v if isinstance(v, list) else [v]) for k, v in c.when.items()):
            continue
        if c.key == "Predelay · Time":
            ms = _time_ms(p)
            v = _n(ms, 0) + " ms" if 0 <= ms <= 5000 else ""
        elif isinstance(c.at, tuple):
            at = c.at
            if c.name == "Note division" and out.get("Modulate · Type") == "Vowel mod":
                v = pick(DIVISIONS)(p[39])                  # the one byte vowel mod leaves over
            else:
                if c.name == "Note division" and out.get("Modulate · Type") == "Tremolo":
                    at = (36, 37, 39)                       # 38 is its mix
                v = c.read if not any(p[i] for i in at) else ""
        else:
            v = c.read(p[c.at])
        if v:
            out[c.key] = v
    return out


def print_of(p: bytes) -> str:
    return hashlib.sha1(bytes(p)).hexdigest()[:10]


# ------------------------------------------------------------------------------------------------ the pedal
class PedalError(Exception):
    """Something to tell him, in his words."""


class Stopped(PedalError):
    pass


def is_reply(m: bytes) -> bool:
    return len(m) == REPLY_LEN and m[:4] == MAKER and m[5:7] == PEDAL and m[7] == 0x26 and m[-1] == 0xF7


def ports():
    from sm.patches.midi.hub import list_ports
    ins, outs = list_ports()
    pick1 = lambda names: next((n for n in names if PORT_WORD in n.lower()), None)      # noqa: E731
    return pick1(ins), pick1(outs)


def open_pedal():
    """The pedal's USB port through hub.Device, so behind the one MIDI-stack lock (sm/usb/driver.py)."""
    from sm.patches.midi.hub import Device, rtmidi, RTMIDI_ERROR
    if rtmidi is None:
        raise PedalError(RTMIDI_ERROR)
    i, o = ports()
    if not i or not o:
        raise PedalError("The Mercury X isn't connected by USB. Check its cable and that it is switched on.")
    try:
        return Device("mercuryx", i, o)
    except Exception as e:                                  # noqa: BLE001 - whatever the driver says
        raise PedalError("The Mercury X is there but its USB port is in use. Close Meris prEDITOR and try "
                         f"again. ({e})") from e


class Pedal:
    def __init__(self, dev, settle=SETTLE):
        self.dev, self.settle, self.channel, self.asks = dev, settle, None, CHANNELS[0]

    def current(self, timeout=2.5):
        """(the loaded preset's number, its 221 bytes)."""
        m = self.dev.request(request(self.asks), is_reply, timeout)
        if m is None:
            return None, b""
        return m[8], bytes(m[9:-1])

    def find(self, cancelled=None, wait=1.0):
        """Ask on each channel until it answers: the guide's and the factory's, the rest, then those two again for
        longer (it may have just been switched on). Returns the loaded preset's number, or None."""
        rest = tuple(c for c in range(1, 17) if c not in CHANNELS)
        for chans, t in ((CHANNELS, wait), (rest, wait / 2), (CHANNELS, wait * 3)):
            for self.asks in chans:
                if cancelled and cancelled():
                    raise Stopped("Stopped. Nothing was saved.")
                n = self.current(t)[0]
                if n is not None:
                    log.info("the Mercury X answers on MIDI channel %d", self.asks)
                    return n
        return None

    def choose(self, n: int, channel: int):
        self.dev.send([0xC0 | (channel - 1), n])
        time.sleep(self.settle)

    def find_channel(self, start: int) -> int:
        """The MIDI channel the pedal follows: ask it for another preset on each and see which one moves it."""
        other = 1 if start != 1 else 2
        for ch in dict.fromkeys((self.asks, *CHANNELS)):
            self.choose(other, ch)
            if self.current()[0] == other:
                self.channel = ch
                return ch
        raise PedalError(f"The Mercury X answers on MIDI channel {self.asks}, but it didn't change preset. Set its MIDI "
                         "channel to 14 (push C3, turn left to Globals), then try again.")

    def preset(self, n: int) -> bytes:
        self.choose(n, self.channel)
        for _ in range(4):                                  # a slow one: ask again rather than file it wrongly
            got, p = self.current()
            if got == n:
                return p
            time.sleep(self.settle)
        raise PedalError(f"Preset {n} didn't come back. Nothing was saved.")


def read_all(progress=None, cancelled=None, dev=None, settle=SETTLE) -> dict:
    """Every preset on the pedal -> {"presets": {number: bytes}, "channel": 1-16}. Ends on the preset it started
    on, whatever happens. All or nothing: a read that stops half way returns nothing to file."""
    own = dev is None
    dev = dev or open_pedal()
    ped = Pedal(dev, settle)
    start = None
    try:
        start = ped.find(cancelled)
        if start is None:
            log.warning("the Mercury X answered on no MIDI channel (%s / %s)", getattr(dev, "in_name", ""),
                        getattr(dev, "out_name", ""))
            raise PedalError("The Mercury X is connected but didn't answer. Switch it off and on, and close Meris "
                             "prEDITOR if it is open.")
        ped.find_channel(start)
        got = {}
        for n in range(1, PRESETS + 1):
            if cancelled and cancelled():
                raise Stopped("Stopped. Nothing was saved.")
            got[n] = ped.preset(n)
            if progress:
                progress(n, PRESETS, name_of(got[n]))
        log.info("read %d Mercury X presets on MIDI channel %d", len(got), ped.channel)
        return {"presets": got, "channel": ped.channel}
    finally:
        try:
            if ped.channel and start is not None and 1 <= start <= PRESETS:
                ped.choose(start, ped.channel)
        except Exception:                                   # noqa: BLE001
            log.exception("putting the Mercury X back on its preset")
        if own:
            dev.close()
