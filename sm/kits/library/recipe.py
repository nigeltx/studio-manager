"""Writing a kit from its recipe (1.6): kit.json's machines and values turned into the bytes of a sound block.

Worked out on 30 Nov 2026 from Nigel's seven built kits — each kit.json says what every value was meant to be and
the dump says which byte holds it, so 84 tracks gave the map without a knob being turned. Findings in the Music
Studio project at claude/syntakt-kit-bench-test/findings-2026-11-30-parameters.md.

  * the raw byte IS the number the Syntakt shows: DEC 55 is the byte 55, no scaling
  * a bipolar parameter is centred at 64: TUNE -5 is the byte 59 (and TUNE 0 = 0x40, proven 19 Nov)
  * values are big-endian pairs and the number lives in the HIGH byte, which is the one named here
  * bytes 62-80 are the SYN page's ten slots, and which knob sits where depends on the machine
  * SHARED holds the bytes that mean the same thing whatever the machine
"""
from __future__ import annotations

from . import kits as K

# The machine, at sound byte 172. Bench test round A, 30 Nov 2026: 0-44 are machines, anything above is refused.
MACHINES = ["BD Modern", "SD Basic", "CY Alloy", "PC Carbon", "SY Tone", "SY Chord", "SD Vintage", "CP Vintage",
            "BD Hard", "BD Classic", "BD FM", "BD Plastic", "BD Silky", "BD Sharp", "SD Hard", "SD Classic",
            "SD FM", "SD Natural", "RS Hard", "RS Classic", "Dual VCO", "CP Classic", "CH Classic", "OH Classic",
            "CY Classic", "CB Classic", "CH Metallic", "OH Metallic", "CY Metallic", "CB Metallic", "CY Ride",
            "HH Basic", "UT Noise", "UT Impulse", "Disable", "MIDI", "SY Toy", "SY Bits", "SY Swarm", "SY Raw",
            "SY Chip", "BD Acoustic", "SD Acoustic", "HH Lab", "SP Twinshot"]
CODE = {n.upper(): i for i, n in enumerate(MACHINES)}
MACHINE_BYTE = 172

# The bytes that hold the same thing on every machine.
SHARED = {"FTYPE": (82, 0), "FREQ": (84, 0), "RESO": (86, 0), "ENV": (88, 64), "FDEC": (94, 0), "DEL": (116, 0),
          "REV": (118, 0), "LEVEL": (122, 0)}
# FTYPE was proved on BD MODERN only (round E, 30 Nov): it sits just under FREQ, so it is taken to be the
# filter page's own byte like the rest of SHARED. Its number is the raw byte, whatever the Syntakt calls
# that option - 1 showed HP.

# machine -> {parameter: (byte, centre)}  — centre 64 means the value is bipolar.
# The first round came from fitting Nigel's seven built kits; round E of the bench test (30 Nov 2026) named
# the rest by changing one parameter per track and reading which byte moved. PNCH is a switch: 0 off, 1 on.
# BD MODERN has no MENV - the one reading for it caught the filter type instead, and was thrown away.
# machine -> {parameter: (byte, centre)}  — centre 64 means the value is bipolar.
# The sweep of 30 Nov 2026 (Syntakt Kit Bench Test 3.2) found these without a knob being turned: the
# Syntakt takes a control change for each of the eight SYN-page knobs, so the tool set each knob to 0,
# read the pattern, set it to 127, read again, and the byte that differs between those two reads is
# that knob's. The knob's name comes from the machine list in the Syntakt manual, in knob order.
# Everything the earlier fitting and round E had proved came back identical, and nothing they had is
# lost. A parameter is centred where the two reads are symmetric about 64, or where the app already
# knew it was. OVER was missed on nine machines and filled in from the rest: 80 digital, 62 analog.
# Left out, because the published knob list does not match the knobs the sweep found: CP Classic,
# HH Lab, SY Chip. See findings-2026-11-30-sweep.md.
PARAMS = {
    "BD ACOUSTIC": {"OVER": (62, 0), "TUNE": (64, 64), "DEC": (66, 0), "HOLD": (68, 0), "STIM": (70, 0), "SDEP": (72, 0), "WAVE": (74, 0), "IMP": (76, 0)},
    "BD CLASSIC": {"OVER": (62, 0), "TUNE": (64, 64), "DEC": (66, 0), "HOLD": (68, 0), "STIM": (70, 0), "SDEP": (72, 0), "WAVE": (74, 0), "TRAN": (76, 0)},
    "BD FM": {"OVER": (62, 0), "TUNE": (64, 64), "DEC": (66, 0), "FMA": (68, 0), "STIM": (70, 0), "FMS": (72, 0), "FMD": (74, 0), "FMT": (76, 0)},
    "BD HARD": {"OVER": (62, 0), "TUNE": (64, 64), "DEC": (66, 0), "HOLD": (68, 0), "STIM": (70, 0), "SNAP": (72, 0), "WAV": (74, 0), "TICK": (76, 0)},
    "BD MODERN": {"TUNE": (64, 64), "SMOD": (66, 0), "TMOD": (68, 0), "SWEP": (70, 0), "MENV": (72, 0), "PNCH": (74, 0), "DEC": (78, 0), "OVER": (80, 0), "FREQ": (84, 0), "REV": (118, 0)},
    "BD PLASTIC": {"OVER": (62, 0), "TUNE": (64, 64), "DEC": (66, 0), "TYPE": (68, 0), "MOD": (70, 0), "STIM": (72, 0), "SDEP": (74, 0), "TICK": (76, 0)},
    "BD SHARP": {"OVER": (62, 0), "TUNE": (64, 64), "DEC": (66, 0), "HOLD": (68, 0), "STIM": (70, 0), "SDEP": (72, 0), "WAVE": (74, 0), "TICK": (76, 0)},
    "BD SILKY": {"OVER": (62, 0), "TUNE": (64, 64), "DEC": (66, 0), "HOLD": (68, 0), "STIM": (70, 0), "SDEP": (72, 0), "DUST": (74, 0), "CLIK": (76, 0)},
    "CB CLASSIC": {"OVER": (62, 0), "TUNE": (64, 64), "DEC": (66, 0), "DET": (68, 0)},
    "CB METALLIC": {"OVER": (62, 0), "TUNE": (64, 64), "DEC": (66, 0), "DET": (68, 0)},
    "CH CLASSIC": {"OVER": (62, 0), "TUNE": (64, 64), "DEC": (66, 0), "NCOL": (68, 0)},
    "CH METALLIC": {"OVER": (62, 0), "TUNE": (64, 64), "DEC": (66, 0)},
    "CP VINTAGE": {"TUNE": (64, 64), "BODY": (66, 0), "BAL": (68, 0), "SPCR": (70, 0), "BENV": (72, 0), "PNCH": (74, 0), "DEC": (78, 0), "OVER": (80, 0), "REV": (118, 0)},
    "CY ALLOY": {"TUNE": (64, 64), "RADIO": (66, 0), "MOD": (68, 0), "SHIM": (70, 0), "MENV": (72, 0), "PNCH": (74, 0), "DEC": (78, 0), "OVER": (80, 0), "FREQ": (84, 0), "REV": (118, 0)},
    "CY CLASSIC": {"OVER": (62, 0), "TUNE": (64, 64), "DEC": (66, 0), "NCOL": (68, 0), "TONE": (70, 0)},
    "CY METALLIC": {"OVER": (62, 0), "TUNE": (64, 64), "DEC": (66, 0), "TONE": (68, 0), "TDEC": (70, 0)},
    "CY RIDE": {"OVER": (62, 0), "TUNE": (64, 64), "DEC": (66, 0), "TYPE": (68, 0), "HITD": (70, 0), "HIT": (72, 0), "TIMB": (74, 0), "WASH": (76, 0)},
    "DUAL VCO": {"OVER": (62, 0), "TUNE": (64, 64), "DEC1": (66, 0), "DET": (68, 64), "DEC2": (70, 0), "BAL": (72, 0), "BEND": (74, 0), "CNFG": (76, 0)},
    "HH BASIC": {"OVER": (62, 0), "TUNE": (64, 64), "DEC": (66, 0), "TONE": (68, 0), "TDEC": (70, 0), "RST": (72, 0)},
    "OH CLASSIC": {"OVER": (62, 0), "TUNE": (64, 64), "DEC": (66, 0), "NCOL": (68, 0)},
    "OH METALLIC": {"OVER": (62, 0), "TUNE": (64, 64), "DEC": (66, 0)},
    "PC CARBON": {"TUNE": (64, 64), "INHM": (66, 0), "MOD": (68, 0), "SWEP": (70, 0), "MENV": (72, 0), "PNCH": (74, 0), "DEC": (78, 0), "OVER": (80, 0), "FREQ": (84, 0), "RESO": (86, 0), "ENV": (88, 64), "FDEC": (94, 0), "DEL": (116, 0)},
    "RS CLASSIC": {"OVER": (62, 0), "TUN1": (64, 64), "DEC": (66, 0), "BAL": (68, 0), "TUN2": (70, 64), "SYM": (72, 0), "NLEV": (74, 0), "TICK": (76, 0)},
    "RS HARD": {"OVER": (62, 0), "TUNE": (64, 64), "DEC": (66, 0), "SDEP": (68, 0), "TICK": (70, 0), "NLEV": (72, 0), "SYM": (74, 0), "STIM": (76, 0), "DEL": (116, 0), "REV": (118, 0)},
    "SD ACOUSTIC": {"OVER": (62, 0), "TUNE": (64, 64), "BDEC": (66, 0), "NDEC": (68, 0), "NLEV": (70, 0), "HOLD": (72, 0), "SDEP": (74, 0), "IMP": (76, 0)},
    "SD BASIC": {"TUNE": (64, 64), "INHM": (66, 0), "MDFB": (68, 0), "SWEP": (70, 0), "MENV": (72, 0), "PNCH": (74, 0), "DEC": (78, 0), "OVER": (80, 0)},
    "SD CLASSIC": {"OVER": (62, 0), "TUNE": (64, 64), "DEC": (66, 0), "DET": (68, 0), "SNAP": (70, 0), "NDEC": (72, 0), "NLEV": (74, 0), "BAL": (76, 0)},
    "SD FM": {"OVER": (62, 0), "TUNE": (64, 64), "DEC": (66, 0), "FMT": (68, 0), "FMD": (70, 0), "NDEC": (72, 0), "NLEV": (74, 0), "FMA": (76, 0)},
    "SD HARD": {"OVER": (62, 0), "TUNE": (64, 64), "DEC": (66, 0), "SDEP": (68, 0), "TICK": (70, 0), "NDEC": (72, 0), "NLEV": (74, 0), "STIM": (76, 0), "REV": (118, 0)},
    "SD NATURAL": {"OVER": (62, 0), "TUNE": (64, 64), "DEC": (66, 0), "NDEC": (68, 0), "BAL": (70, 0), "LPF": (72, 0), "HPF": (74, 0), "RESO": (76, 0)},
    "SD VINTAGE": {"TUNE": (64, 64), "INHM": (66, 0), "FCMP": (68, 0), "SWEP": (70, 0), "MENV": (72, 0), "PNCH": (74, 0), "DEC": (78, 0), "OVER": (80, 0)},
    "SP TWINSHOT": {"TUN1": (64, 64), "SMP1": (66, 0), "FLT1": (68, 64), "MIX": (70, 64), "TUN2": (72, 64), "SMP2": (74, 0), "DEC1": (78, 0), "OVER": (80, 0), "REV": (118, 0)},
    "SY BITS": {"TUNE": (64, 64), "DET": (66, 64), "BAL": (68, 0), "SRR": (70, 0), "WAVE": (72, 0), "BR": (74, 0), "DEC": (78, 0), "OVER": (80, 0)},
    "SY CHORD": {"TUNE": (64, 64), "BAL": (66, 0), "TYPE": (68, 0), "WAVE": (70, 0), "FENV": (72, 0), "PNCH": (74, 0), "DEC": (78, 0), "OVER": (80, 0)},
    "SY RAW": {"OVER": (62, 0), "TUNE": (64, 64), "DEC2": (66, 0), "DET": (68, 64), "NLEV": (70, 0), "WAV1": (72, 0), "WAV2": (74, 0), "LEV2": (76, 0)},
    "SY SWARM": {"TUNE": (64, 64), "NMOD": (66, 0), "ANIM": (68, 0), "DET": (70, 0), "MIX": (72, 64), "SUB": (74, 0), "DEC": (78, 0), "OVER": (80, 0)},
    "SY TONE": {"TUNE": (64, 64), "RATIO": (66, 0), "MOD": (68, 0), "FDBK": (70, 0), "MENV": (72, 0), "PNCH": (74, 0), "DEC": (78, 0), "OVER": (80, 0)},
    "SY TOY": {"TUNE": (64, 64), "FORM": (66, 0), "IMP": (68, 0), "BRIG": (70, 0), "PAR": (72, 0), "PNCH": (74, 0), "DEC": (78, 0), "OVER": (80, 0)},
    "UT IMPULSE": {"LEV": (62, 0), "ATK": (64, 0), "DEC": (66, 0), "POL": (76, 0)},
    "UT NOISE": {"LEV": (62, 0), "LPF": (64, 0), "DEC": (66, 0), "HPF": (68, 0), "RESO": (70, 0), "ATK": (72, 0), "STIM": (74, 0), "SDEP": (76, 0)},
}



def place(machine: str, name: str):
    """Where a named value goes in a sound block: (byte, centre), or None when it isn't known for that machine."""
    return PARAMS.get((machine or "").upper(), {}).get(name) or SHARED.get(name)


def write_sound(block: bytearray, machine: str, values: dict):
    """One track's sound block, given a machine and the values from a kit.json. -> the names it couldn't place."""
    code = CODE.get((machine or "").upper())
    if code is None:
        raise K.KitReadError(f"'{machine}' isn't a machine this Syntakt knows")
    block[MACHINE_BYTE] = code
    missed = []
    for name, v in sorted(values.items()):
        if not isinstance(v, (int, float)):
            missed.append(name)
            continue
        at = place(machine, name)
        if at is None:
            missed.append(name)
            continue
        byte, centre = at
        raw = int(round(v)) + centre
        if not 0 <= raw <= 255:
            missed.append(f"{name} (out of range)")
            continue
        block[byte] = raw
    return missed


# ---------------------------------------------------------------- the other way: a pattern back into a kit
# 1.17 (Nigel, 1 Dec 2026: "I need the ability to make a pattern on the Syntakt and grab it as a kit"). The
# same table read backwards: the machine is the byte at MACHINE_BYTE, and every parameter the sweep proved for
# that machine is the byte at its place, less its centre. Nothing is guessed — a machine the table doesn't
# cover (CP Classic, HH Lab, SY Chip, whose published knob lists didn't match the sweep) gives its name and no
# values, and says so, rather than a kit that looks complete and isn't.

def read_sound(block: bytes) -> tuple[str, dict, str]:
    """One track's sound block -> (machine, {name: value}, a note when its values can't be read)."""
    if len(block) < MACHINE_BYTE + 1:
        return ("", {}, "the sound block is too short to read")
    code = block[MACHINE_BYTE]
    if code >= len(MACHINES):
        return ("", {}, f"machine {code} isn't one this app knows")
    machine = MACHINES[code]
    known = PARAMS.get(machine.upper())
    if known is None:
        return (machine, {}, f"{machine}: values not read — this machine isn't in the app's table")
    values = {}
    for name, (byte, centre) in {**known, **SHARED}.items():
        if byte < len(block):
            values[name] = block[byte] - centre
    return (machine, values, "")


def read_tracks(payload: bytes) -> tuple[list, list]:
    """A pattern (or a kit) as read from the Syntakt -> (tracks for a kit.json, notes about what couldn't be read).

    The tracks come out in the shape kit.json uses, so what is read can be written straight back out and sent
    again without anything in between having to understand it."""
    at0 = K.kit_at(payload) if len(payload) == K.PATTERN_LEN else 0
    if at0 < 0:
        raise K.KitReadError("there is no kit in that pattern")
    base = at0 + K.KIT_BEFORE_MARK if len(payload) == K.PATTERN_LEN else K.KIT_BEFORE_MARK
    tracks, notes = [], []
    for n in range(1, 13):
        at = base + K.SOUND_LEN * (n - 1)
        block = payload[at:at + K.SOUND_LEN]
        if len(block) < K.SOUND_LEN:
            notes.append(f"track {n}: not in the dump")
            continue
        machine, values, why = read_sound(block)
        if why:
            notes.append(f"track {n}: {why}")
        tracks.append({"track": n, "voice": "", "machine": machine, "rows": "",
                       "values": {k: v for k, v in sorted(values.items())},
                       "you": "values not read — set this track by hand" if why else ""})
    if not tracks:
        raise K.KitReadError("no tracks could be read from that pattern")
    return tracks, notes


def differences(old: list, new: list) -> list:
    """What changed between a kit's tracks and the ones just read, in words — so an update can be read before
    it is accepted rather than after."""
    out = []
    by_old = {int(t.get("track", 0)): t for t in old or []}
    for t in new:
        n = int(t.get("track", 0))
        was = by_old.get(n)
        if was is None:
            out.append(f"track {n}: new ({t.get('machine') or '?'})")
            continue
        if (was.get("machine") or "").upper() != (t.get("machine") or "").upper():
            out.append(f"track {n}: {was.get('machine') or '?'} → {t.get('machine') or '?'}")
        a, b = was.get("values") or {}, t.get("values") or {}
        moved = [k for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]
        if moved:
            out.append(f"track {n} ({t.get('machine') or '?'}): " + ", ".join(
                f"{k} {a.get(k, '—')}→{b.get(k, '—')}" for k in moved[:6])
                + (f" and {len(moved) - 6} more" if len(moved) > 6 else ""))
    for n in sorted(set(by_old) - {int(t.get("track", 0)) for t in new}):
        out.append(f"track {n}: no longer in the kit")
    return out


def build(payload: bytes, kit) -> tuple[bytes, list[str]]:
    """A decoded pattern with the kit's recipe written into its twelve sounds. The trigs and the name stay.
    -> (new payload, notes about what couldn't be written)."""
    if len(payload) != K.PATTERN_LEN:
        raise K.KitReadError(f"that pattern is {len(payload):,} bytes, not the {K.PATTERN_LEN:,} this was mapped from")
    p = bytearray(payload)
    at0 = K.kit_at(payload)
    if at0 < 0:
        raise K.KitReadError("there is no kit in that pattern")
    notes, done = [], 0
    for t in kit.tracks:
        n = int(t.get("track", 0))
        if not 1 <= n <= 12:
            continue
        at = at0 + K.KIT_BEFORE_MARK + K.SOUND_LEN * (n - 1)
        block = bytearray(p[at:at + K.SOUND_LEN])
        missed = write_sound(block, t.get("machine", ""), t.get("values") or {})
        p[at:at + K.SOUND_LEN] = block
        done += 1
        if missed:
            notes.append(f"track {n} ({t.get('machine', '?')}): {', '.join(missed)}")
    if not done:
        raise K.KitReadError("that kit has no tracks")
    return bytes(p), notes


def send_recipe(dev, auto_channel: int, kit, name: str = "", **kw) -> dict:
    """Write the kit's recipe into its pattern on the Syntakt. Goes through the one safe path, so the slot is read
    and kept first and read back after. -> that result, plus "notes"."""
    held: dict = {}

    def make(before):
        payload, notes = build(K.unpack7(before[10:-5]), kit)
        held["payload"], held["notes"] = payload, notes
        msg = K.rebuild(before, payload, K.SEND_ID, kit.pgm)
        return K.named(msg, name) if name else msg

    def check(sent, read):
        want, got = K.kit_payload(sent), K.kit_payload(read)
        return want == got, sum(a != b for a, b in zip(want, got))

    r = K.send_pattern(dev, auto_channel, kit, make, check,
                       "the kit is in the slot: what was read back matches the recipe, byte for byte", **kw)
    r["notes"] = held.get("notes", [])
    return r
