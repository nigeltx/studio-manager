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
PARAMS = {
    "BD HARD": {"OVER": (62, 0), "TUNE": (64, 64), "DEC": (66, 0), "HOLD": (68, 0), "STIM": (70, 0), "SNAP": (72, 0), "WAV": (74, 0), "TICK": (76, 0)},
    "BD MODERN": {"TUNE": (64, 64), "SMOD": (66, 0), "TMOD": (68, 0), "SWEP": (70, 0), "PNCH": (74, 0), "DEC": (78, 0), "OVER": (80, 0), "FREQ": (84, 0), "REV": (118, 0)},
    "CH CLASSIC": {"OVER": (62, 0), "TUNE": (64, 64), "DEC": (66, 0), "NCOL": (68, 0)},
    "CP VINTAGE": {"BODY": (66, 0), "BAL": (68, 0), "SPCR": (70, 0), "BENV": (72, 0), "PNCH": (74, 0), "DEC": (78, 0), "OVER": (80, 0), "REV": (118, 0)},
    "CY ALLOY": {"TUNE": (64, 64), "RADIO": (66, 0), "MOD": (68, 0), "SHIM": (70, 0), "MENV": (72, 0), "PNCH": (74, 0), "DEC": (78, 0), "OVER": (80, 0), "FREQ": (84, 0), "REV": (118, 0)},
    "PC CARBON": {"TUNE": (64, 64), "INHM": (66, 0), "MOD": (68, 0), "SWEP": (70, 0), "MENV": (72, 0), "PNCH": (74, 0), "DEC": (78, 0), "OVER": (80, 0), "FREQ": (84, 0), "RESO": (86, 0), "ENV": (88, 64), "FDEC": (94, 0), "DEL": (116, 0)},
    # RS HARD lays its page out as SD HARD does: OVER, TUNE, DEC, SDEP and TICK were each proved in the same
    # place (round E). STIM was one of two bytes that moved, 72 and 76; 76 is where SD HARD keeps it, and that
    # is the one that matches the RS HARD track of the kit Nigel built (A05). NLEV is NOT at SD HARD's 74 -
    # that byte holds 64 in A05 where the recipe asks for 25 - and round E saw nothing move for it, so it is
    # left unplaced rather than guessed.
    "RS HARD": {"OVER": (62, 0), "TUNE": (64, 64), "DEC": (66, 0), "SDEP": (68, 0), "TICK": (70, 0), "STIM": (76, 0), "DEL": (116, 0), "REV": (118, 0)},
    "SD HARD": {"OVER": (62, 0), "TUNE": (64, 64), "DEC": (66, 0), "SDEP": (68, 0), "TICK": (70, 0), "NDEC": (72, 0), "NLEV": (74, 0), "STIM": (76, 0), "REV": (118, 0)},
    "SP TWINSHOT": {"FLT1": (68, 64), "MIX": (70, 64), "DEC1": (78, 0), "REV": (118, 0)},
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
