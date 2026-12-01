"""1.5: a drum pattern written into a kit pattern as trigs (library/demo.py), checked against what Nigel's Syntakt
itself wrote in the Syntakt Kit Bench Test, tab 6 (30 Nov 2026)."""
import os

from sm.patches.library import demo as D
from sm.patches.library import kits as K
from sm.patterns import model as M

DATA = os.path.join(os.path.dirname(__file__), "..", "data")


def _load(name):
    with open(os.path.join(DATA, name), "rb") as f:
        return f.read()


TESTBEAT = _load("syntakt_testbeat_68.syx")      # the test beat the app wrote, read back; it played (T27)
BEFORE = _load("syntakt_h16_before_68.syx")      # H16 before the bench cleared it
TRIG1 = _load("syntakt_trig1_68.syx")            # H16 cleared, then one trig placed by hand on track 1 step 1
NOTE_LOCK = _load("syntakt_note_lock_68.syx")    # … and later NOTE +5 on that trig


def payload(m):
    return K.unpack7(m[10:-5])


def pattern(notes, bars=1, bpm=(120, 130), layout="DRUMS-2"):
    rows = M.rows(layout)
    d = {"format": M.PATTERN_FORMAT, "schema": 1, "id": "IBDR099", "name": "Test", "revision": 1,
         "genre": "idm braindance", "part": "drums", "kind": "kit", "layout": layout, "bars": bars, "bpm": list(bpm),
         "notes": [[t, ln, row, vel, prob, it, fill] for t, ln, row, vel, prob, it, fill in notes]}
    assert rows
    return M.pattern_from_dict(d)


def word(p, track, step):
    at = D.FIRST + (track - 1) * D.BLOCK + 2 * step
    return p[at] << 8 | p[at + 1]


def test_clear_matches_what_the_syntakt_holds_after_a_clear():
    p = bytearray(payload(BEFORE))
    D._clear(p)
    p[4], p[5] = 0x03, 0x81                               # then the one trig placed by hand
    assert bytes(p) == payload(TRIG1)


def test_one_kick_is_the_word_the_syntakt_writes():
    out, notes = D.build(payload(BEFORE), pattern([[0, 24, "kick", 100, 100, None, None]]))
    assert word(out, 9, 0) == 0x0381 and notes == []          # the kick row plays on track 9
    assert all(word(out, t, 0) == 0 for t in range(1, 13) if t != 9)
    assert word(out, 9, 1) == D.SWING_BIT                    # the step's swing flag is kept


def test_values_go_where_the_bench_found_them():
    notes = [[5, 24, "snare", 40, 50, None, None],             # 5 ticks late, VEL 40, 50%
             [24 + 3, 24, "snare", 90, 100, "2/4", None],      # iterance 2:4
             [48, 24, "snare", 90, 100, None, "fill"],
             [72, 24, "snare", 90, 100, None, "notfill"]]
    pat = pattern(notes, bpm=(160, 170))
    out, _ = D.build(payload(BEFORE), pat, D.tempo_for(pat))
    b = D.FIRST + 9 * D.BLOCK                                  # the snare is track 10
    assert [word(out, 10, s) & 0x0FFF for s in range(4)] == [0x0381, 0x0391, 0x0381, 0x0391]
    assert out[b + D.VEL] == 40 and out[b + D.MICRO] == 5 and out[b + D.MICRO + 1] == 3
    assert out[b + D.COND] == 10                               # 50% (seen on the Syntakt as 0x0A)
    assert out[b + D.COND + 1] == 0x2A                         # 2:4 (seen as 0x2A)
    assert out[b + D.COND + 2] == 0x16 and out[b + D.COND + 3] == 0x17
    assert out[D.PSET + 2:D.PSET + 4] == bytes.fromhex("4d58")  # 165 BPM = 165 × 120, as the bench's T26 read
    assert out[D.PSET + 5] == 16 and out[D.FIRST + D.SETTINGS + 10] == 16


def test_the_kit_and_name_are_never_touched():
    p = payload(TESTBEAT)
    out, _ = D.build(p, pattern([[0, 24, "kick", 100, 100, None, None]], bars=4))
    assert out[23552:] == p[23552:] and out[23183:23199] == p[23183:23199]


def test_a_roll_in_one_step_is_a_retrig():
    notes = [[t, 6, "snare", 40 + i * 10, 100, None, None] for i, t in enumerate(range(96, 120, 6))]
    out, info = D.build(payload(BEFORE), pattern(notes))
    b = D.FIRST + 9 * D.BLOCK
    assert word(out, 10, 4) & D.RETRIG and out[b + D.RATE + 4] == 0x0F    # 1/64 (seen as 0x0F)
    assert out[b + D.FADE + 4] == 30 and any("retrig" in n for n in info)


def test_toms_lock_their_note_like_the_syntakt_does():
    out, _ = D.build(payload(BEFORE), pattern([[0, 24, "tomm", 100, 100, None, None],
                                                 [24, 24, "tomh", 100, 100, None, None]]))
    at = D.LOCKS
    assert out[at] == D.NOTE_PARAM and out[at + 1] == 7       # track 8
    assert out[at + 2:at + 4] == bytes([64 - 5, 0x02])        # mid tom = note 55
    assert out[at + 4:at + 6] == b"\xff\xff"                  # the high tom is the track's own note
    seen = payload(NOTE_LOCK)
    assert seen[at:at + 4] == bytes([0x12, 0x00, 0x45, 0x02])  # what the Syntakt wrote for NOTE +5 on track 1


def test_conditions():
    assert D.condition(100, 0, 0) == 0xFF and D.condition(25, 0, 0) == 7
    assert D.ab_code(M.iter_code("1/2")) == 0x20 and D.ab_code(M.iter_code("2,4/4")) == 0x28   # folds to 2:2
    assert D.ab_code(M.iter_code("1/1")) is None


def test_send_demo_reads_first_and_checks(monkeypatch):
    monkeypatch.setattr(K.time, "sleep", lambda s: None)     # the waits live in kits.send_pattern since 1.5.2

    class Dev:
        def __init__(self):
            self.held, self.programs = BEFORE, []

        def send(self, msg):
            msg = bytes(msg)
            if (msg[0] & 0xF0) == 0xC0:
                self.programs.append(msg[1])
            elif msg[6] == K.SEND_ID:
                self.held = K.rebuild(msg, K.unpack7(msg[10:-5]), K.REQ_PATTERN - 0x10)

        def request(self, msg, test, timeout):
            return self.held if test(self.held) else None

    kit = K.Kit("B02", "IDM Braindance", "idm braindance")
    dev = Dev()
    r = D.send_demo(dev, 14, kit, pattern([[0, 24, "kick", 100, 100, None, None]]))
    assert r["ok"] and r["backup"] == BEFORE and dev.programs == [17, 17]
    assert word(payload(dev.held), 9, 0) == 0x0381


def test_build_refuses_a_pattern_of_another_size():
    """The trigs go in at fixed places, so a dump of another size must be refused, not written into."""
    import pytest
    pat = pattern([[0, 24, "kick", 100, 100, None, None]])
    whole = payload(BEFORE)
    assert len(whole) == K.PATTERN_LEN
    D.build(whole, pat)                                           # the right size is fine
    for bad in (whole[:-1], whole + b"\x00"):
        with pytest.raises(K.KitReadError) as e:
            D.build(bad, pat)
        assert "not the 31,744" in str(e.value)
