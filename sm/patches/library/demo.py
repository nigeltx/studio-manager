"""A drum pattern as trigs in a Syntakt kit pattern (1.5, Nigel 30 Nov 2026): select the genre's kit pattern on the
Syntakt, press [PLAY], and hear the pattern on the kit's own sequencer. The Deluge still does the real sequencing; the
trigs are only a demo, so the Syntakt's transport receive is turned off (otherwise the Deluge would start them too).

The layout of a pattern dump (decoded payload, 31,744 bytes) comes from the Syntakt Kit Bench Test, tab 6, run on
Nigel's Syntakt (OS 1.41) on 30 Nov 2026 — claude/syntakt-kit-bench-test/findings in the Music Studio project:

  4 + 983·t        track t's block (t = 0–11 the twelve tracks, 12 the FX track)
    +0    64 step words, big-endian. 0x0010 = the step's swing flag (every second step), 0x0381 = a trig,
          0x8000 = retrig on. A test beat written this way played on the Syntakt (T27).
    +128  (64)  ?               left as it is
    +192  (64)  velocity        0xFF = the track's
    +256  (64)  length          0xFF = the track's
    +320  (64)  micro timing    signed, 1/384 of a bar: 24 = a whole step (the Deluge's own ticks)
    +384  (64)  trig condition  0xFF none; percents 0–20 (25% = 7, 50% = 10); FILL 0x16, NOT FILL 0x17;
                                A:B = 0x20 | (A-1) << 3 | (B-2) (1:2 = 0x20 and 2:4 = 0x2A seen)
    +448  (64)  retrig length?  0x0E, left as it is
    +512  (64)  retrig rate     0x0C 1/32, 0x0D 1/40, 0x0E 1/48, 0x0F 1/64 (Elektron's list from 1/1 = 0)
    +576  (64)  retrig fade     signed velocity fade, -128 … 127
    +960  (23)  track settings; +10 = the track's length in steps
  12783 + 130·n    parameter locks, 80 slots: [parameter, track] then 64 big-endian words, 0xFFFF = no lock.
                   NOTE is parameter 0x12; NOTE +5 was 0x4502 (64 + 5 in the high byte). A free slot is FF FF.
  23199            pattern settings: +2 tempo × 120 (u16), +5 length in steps, +8 swing − 50
  23552            the kit (5,632 bytes) — never touched here
"""
from __future__ import annotations

import time

from sm.patterns import model as M

from . import kits as K

TRACKS, BLOCK, FIRST = 13, 983, 4
WORDS, VEL, LEN, MICRO, COND, RLEN, RATE, FADE, SETTINGS = 0, 192, 256, 320, 384, 448, 512, 576, 960
TRIG, SWING_BIT, RETRIG = 0x0381, 0x0010, 0x8000
LOCKS, LOCK_SLOTS, LOCK_LEN, NOTE_PARAM = 12783, 80, 130, 0x12
PSET = 23199
MAX_STEPS = 64
PERCENTS = [1, 2, 4, 6, 9, 13, 19, 25, 33, 41, 50, 59, 67, 75, 81, 87, 91, 94, 96, 98, 99]
FILL, NOT_FILL, NONE = 0x16, 0x17, 0xFF
RATES = {24: 0x09, 16: 0x0B, 12: 0x0C, 8: 0x0E, 6: 0x0F}     # gap in ticks -> 1/16, 1/24, 1/32, 1/48, 1/64


def track_of(row_name: str):
    """A DRUMS-2 row -> (Syntakt track 1–12, its MIDI note) or (None, None) for TRIG."""
    return M.SYNTAKT.get(M.D1_TO_D2.get(row_name, row_name) if row_name not in M.SYNTAKT else row_name, (None, None))


def percent_code(p: int) -> int:
    return min(range(len(PERCENTS)), key=lambda i: abs(PERCENTS[i] - p))


def ab_code(code: int):
    """The Deluge's iterance code -> a Syntakt A:B condition, or None. A repeating mask is folded first, so 2,4/4
    is 2:2. Of several hits the first is kept (the Syntakt has one condition per trig)."""
    div, mask = code >> 8, code & 0xFF
    if div < 2 or not mask:
        return None
    for d in range(1, div + 1):
        if div % d == 0 and all((mask >> i & 1) == (mask >> (i % d) & 1) for i in range(div)):
            div, mask = d, mask & ((1 << d) - 1)
            break
    if div < 2 or div > 8:
        return None
    a = next(i for i in range(div) if mask >> i & 1) + 1
    return 0x20 | (a - 1) << 3 | (div - 2)


def condition(prob: int, it: int, fill: int):
    """One trig condition from a note's chance, iterance and fill: fill first, then iterance, then chance."""
    if fill == 2:
        return FILL
    if fill == 1:
        return NOT_FILL
    ab = ab_code(it) if it else None
    if ab is not None:
        return ab
    if prob and prob < 100:
        return percent_code(prob)
    return NONE


def plan(pattern) -> tuple[dict, list[str]]:
    """A kit pattern -> ({(track, step): trig}, notes about what had to be approximated).
    trig = {"vel", "micro", "cond", "note", "rate", "fade"}. Each 16th holds one trig: hits inside one step
    become a retrig, a fill note gives way to the note it replaces, and hits with a different chance or iterance
    from the step's first hit are left out."""
    names = M.rows(pattern.layout or M.DEFAULT_LAYOUT)
    steps = min(pattern.bars * 16, MAX_STEPS)
    notes = []
    if pattern.bars * 16 > MAX_STEPS:
        notes.append(f"the Syntakt holds 64 steps, so only the first {MAX_STEPS // 16} bars of {pattern.bars} are in "
                     "the demo")
    groups: dict = {}
    for t, ln, key, vel, prob, it, fill in pattern.notes:
        name = names[key] if 0 <= key < len(names) else ""
        track, note = track_of(name)
        if track is None:
            continue
        step = t // M.STEP
        if step >= steps:
            continue
        groups.setdefault((track, step), []).append((t, vel, prob, it, fill, note, name))
    out = {}
    clashes = rolls = swaps = dropped = 0
    for (track, step), hits in sorted(groups.items()):
        hits.sort()
        rows_here = {h[6] for h in hits}
        if len(rows_here) > 1:                       # the three toms share track 8: keep the loudest
            clashes += 1
            best = max(rows_here, key=lambda r: max(h[1] for h in hits if h[6] == r))
            hits = [h for h in hits if h[6] == best]
        if any(h[4] == 2 for h in hits) and any(h[4] != 2 for h in hits):
            hits = [h for h in hits if h[4] != 2]   # a fill and what it replaces: the demo plays without fills
            swaps += 1
        same = [h for h in hits[1:] if h[2:4] == hits[0][2:4]]
        if len(same) < len(hits) - 1:              # a roll keeps the first hit's condition; odd ones out go
            dropped += len(hits) - 1 - len(same)
            hits = [hits[0]] + same
        t0, vel, prob, it, fill, note, _ = hits[0]
        trig = {"vel": vel, "micro": max(-23, min(23, t0 - step * M.STEP)), "cond": condition(prob, it, fill),
                "note": note, "rate": None, "fade": 0}
        if len(hits) > 1:                            # a roll on one step: a retrig at the hits' spacing
            gaps = [b[0] - a[0] for a, b in zip(hits, hits[1:])]
            gap = min(RATES, key=lambda g: abs(g - min(gaps)))
            trig["rate"] = RATES[gap]
            trig["fade"] = max(-128, min(127, hits[-1][1] - vel))
            rolls += 1
        out[(track, step)] = trig
    if clashes:
        notes.append(f"{clashes} step(s) had two toms at once on track 8; the louder one plays")
    if swaps:
        notes.append(f"{swaps} step(s) had a fill note and the note it replaces; the demo plays the plain one")
    if dropped:
        notes.append(f"{dropped} note(s) sharing a 16th with a hit of another chance or iterance were left out (one trig per step)")
    if rolls:
        notes.append(f"{rolls} roll(s) inside a step became retrigs")
    return out, notes


def _clear(p: bytearray):
    for tr in range(TRACKS):
        b = FIRST + tr * BLOCK
        for s in range(MAX_STEPS):
            at = b + WORDS + 2 * s
            w = p[at] << 8 | p[at + 1]
            p[at], p[at + 1] = 0, w & SWING_BIT
            p[b + VEL + s] = p[b + LEN + s] = p[b + COND + s] = NONE
            p[b + MICRO + s] = p[b + FADE + s] = 0
            p[b + RATE + s] = 0x0C
    for n in range(LOCK_SLOTS):
        at = LOCKS + n * LOCK_LEN
        p[at:at + LOCK_LEN] = b"\xff\xff" + bytes(LOCK_LEN - 2)


def build(payload: bytes, pattern, tempo: float = 0) -> tuple[bytes, list[str]]:
    """The decoded kit pattern `payload` with its trigs replaced by `pattern`'s. The kit, the name and everything
    else stay as they are. -> (new payload, notes)."""
    if len(payload) != K.PATTERN_LEN:
        raise K.KitReadError(f"that pattern is {len(payload):,} bytes, not the {K.PATTERN_LEN:,} this was mapped "
                             "from — the trigs are written at fixed places, so nothing was sent")
    trigs, notes = plan(pattern)
    p = bytearray(payload)
    _clear(p)
    steps = min(pattern.bars * 16, MAX_STEPS)
    for tr in range(TRACKS):
        p[FIRST + tr * BLOCK + SETTINGS + 10] = steps
    p[PSET + 5] = steps
    p[PSET + 8] = 0                                  # swing 50%: the pattern's own timing is in the micro timing
    if tempo:
        v = round(tempo * 120)
        p[PSET + 2], p[PSET + 3] = v >> 8 & 0xFF, v & 0xFF
    notes_by_track: dict = {}
    for (track, step), t in trigs.items():
        b = FIRST + (track - 1) * BLOCK
        at = b + WORDS + 2 * step
        w = (p[at] << 8 | p[at + 1]) & SWING_BIT | TRIG | (RETRIG if t["rate"] is not None else 0)
        p[at], p[at + 1] = w >> 8, w & 0xFF
        p[b + VEL + step] = max(1, min(127, t["vel"]))
        p[b + MICRO + step] = t["micro"] & 0xFF
        p[b + COND + step] = t["cond"]
        if t["rate"] is not None:
            p[b + RATE + step] = t["rate"]
            p[b + FADE + step] = t["fade"] & 0xFF
        if t["note"] not in (None, 60):
            notes_by_track.setdefault(track, {})[step] = t["note"] - 60
    for n, (track, locks) in enumerate(sorted(notes_by_track.items())):
        at = LOCKS + n * LOCK_LEN
        p[at], p[at + 1] = NOTE_PARAM, track - 1
        vals = bytearray(b"\xff" * 128)
        for step, semis in locks.items():
            vals[2 * step], vals[2 * step + 1] = 64 + semis, 0x02
        p[at + 2:at + LOCK_LEN] = vals
    return bytes(p), notes


def tempo_for(pattern) -> float:
    bpm = pattern.bpm or ()
    return round((bpm[0] + bpm[-1]) / 2, 1) if bpm else 0


def send_demo(dev, auto_channel: int, kit, pattern, wait: float = 0.45, settle: float = 2.0,
              timeout: float = 6.0) -> dict:
    """Put `pattern` as trigs into the kit's pattern on the Syntakt and check it arrived. The kit is not changed.
    -> {"backup", "sent", "ok", "note", "notes"}. Nothing is written until the slot has been read."""
    dev.send([0xC0 | (auto_channel - 1), kit.pgm])
    time.sleep(wait)

    def ask():
        return dev.request(K.request_message(K.REQ_PATTERN),
                           lambda m: m.startswith(K.DUMP) and len(m) > 9 and m[6] == K.REQ_PATTERN - 0x10, timeout)
    before = ask()
    if before is None or not K.valid(bytes(before)):
        raise K.KitReadError("the Syntakt didn't answer — is it connected over USB and not in a menu?")
    before = bytes(before)
    payload, notes = build(K.unpack7(before[10:-5]), pattern, tempo_for(pattern))
    msg = K.rebuild(before, payload, K.SEND_ID, kit.pgm)
    dev.send(msg)
    time.sleep(settle)
    dev.send([0xC0 | (auto_channel - 1), kit.pgm])
    time.sleep(wait)
    after = ask()
    if after is None or not K.valid(bytes(after)):
        return {"backup": before, "sent": msg, "ok": False, "notes": notes,
                "note": "the Syntakt stopped answering after the send; the pattern it had is kept in the kit's Read "
                        "folder"}
    got = K.unpack7(bytes(after)[10:-5])
    ok = got == payload
    if ok:
        note = "the demo is in the slot: read back and checked, byte for byte"
    elif got == K.unpack7(before[10:-5]):
        note = ("the Syntakt ignored it and the slot is unchanged — is SYSEX RECEIVE waiting "
                "(SETTINGS › SYSEX DUMP › SYSEX RECEIVE)?")
    else:
        note = f"the slot changed but is not what was sent ({sum(a != b for a, b in zip(payload, got))} bytes differ)"
    return {"backup": before, "sent": msg, "read": bytes(after), "ok": ok, "note": note, "notes": notes}
