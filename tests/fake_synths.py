"""Pretend Take 5 and Sub 37 for Prepare song tests: they answer the calls sm/synths.py makes."""
from sm import synths as Y


def blank_t5(bank, prog, src):
    return Y.t5_program(src, "Basic Program", bank, prog)


class FakeTake5:
    def __init__(self, src: bytes, broken=False):
        self.src = src
        self.slots = {}             # (bank, prog) → program message
        self.sent = []
        self.broken = broken        # stores something else: read-back fails

    def program(self, b, p):
        return self.slots.get((b, p)) or blank_t5(b, p, self.src)

    def send(self, msg):
        msg = bytes(msg)
        self.sent.append(msg)
        if msg[:4] == b"\xF0\x01\x35\x02":
            b, p = msg[4] + 1, msg[5] + 1
            self.slots[(b, p)] = Y.t5_program(msg, "Wrong", b, p) if self.broken else msg
            self.broken = False             # only the first write goes wrong

    def request(self, msg, test, timeout=2.0):
        msg = bytes(msg)
        if msg[:4] == b"\xF0\x01\x35\x05":
            m = self.program(msg[4] + 1, msg[5] + 1)
            return m if test(m) else None
        return None

    def close(self):
        pass


class FakeSub37:
    def __init__(self):
        self.sent = []
        self.selected = None
        self.slots = {}

    def send(self, msg):
        msg = bytes(msg)
        self.sent.append(msg)
        if msg[0] == 0xB0 + 14 and msg[1] == 32:
            self._half = msg[2]
        elif msg[0] == 0xC0 + 14:
            self.selected = self._half * 128 + msg[1]
        elif msg[:4] == b"\xF0\x04\x0C\x02":
            self.slots[self.selected] = msg

    def close(self):
        pass
