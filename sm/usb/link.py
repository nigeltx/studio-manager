"""Talk to the Deluge's SD card over its USB cable (Community Firmware 1.3+ SysEx file commands).

Protocol, as checked on Nigel's Deluge on 19 Nov 2026 (project note deluge-bench-test/usb-file-protocol.md):
  request  F0 00 21 7B 01 04 <msgId> {json} [00 <7-bit packed data>] F7
  reply    F0 00 21 7B 01 05 <msgId> {json} [00 <packed data>] F7
  ping     F0 00 21 7B 01 00 00 F7  ->  F0 00 21 7B 01 7F 00 F7
Commands: session, dir, open, read, write, close, delete, mkdir, rename, move. File data goes in 512-byte
blocks (larger writes have lost bytes). Every call here blocks until the reply arrives; one call at a
time (a lock keeps the app's background jobs from interleaving).
"""
from __future__ import annotations

import json
import logging
import queue
import re
import sys
import threading
import time

from sm.usb import driver

log = logging.getLogger("sm.usb")

HDR = bytes([0xF0, 0x00, 0x21, 0x7B, 0x01])
REQ, REPLY, PING, PONG = 0x04, 0x05, 0x00, 0x7F
BLOCK = 512
# What to ask for in one go. 512 is what the firmware's own examples use and is certainly safe; bigger is
# worth a great deal, because every block is a round trip and a Deluge song is the biggest file on the card.
# A song of 1.5 MB is three thousand round trips at 512 bytes and under four hundred at 4,096, which is the
# difference between a scan that looks dead and one that does not (Nigel, 2 Dec 2026: SONGS/Ht01.XML, the
# one file on his card that had never once been read to the end). The app does not assume the bigger size
# works: it asks, and drops back to BLOCK for the rest of the session the first time the Deluge objects.
BIG_BLOCK = 4096

# No folder on a Deluge card has anywhere near this many entries; it is only here to stop listdir looping.
MAX_ENTRIES = 20000


class UsbError(RuntimeError):
    pass


def pack7(data: bytes) -> bytes:
    out = bytearray()
    for i in range(0, len(data), 7):
        chunk = data[i:i + 7]
        hi = 0
        for j, b in enumerate(chunk):
            if b & 0x80:
                hi |= 1 << j
        out.append(hi)
        out.extend(b & 0x7F for b in chunk)
    return bytes(out)


def unpack7(data: bytes) -> bytes:
    out = bytearray()
    for i in range(0, len(data), 8):
        hi = data[i]
        for j, b in enumerate(data[i + 1:i + 8]):
            out.append(b | (0x80 if hi & (1 << j) else 0))
    return bytes(out)


def encode(cmd: str, args: dict, mid: int, data: bytes | None = None) -> bytes:
    text = json.dumps({cmd: args}, separators=(",", ":"), ensure_ascii=True)
    msg = HDR + bytes([REQ, mid]) + text.encode("ascii")
    if data is not None:
        msg += b"\x00" + pack7(data)
    return msg + b"\xF7"


def decode(m: bytes):
    """Reply message -> (msgId, dict, data bytes)."""
    body = bytes(m[7:-1])
    cut = body.find(b"\x00")
    text_b, data = (body, b"") if cut < 0 else (body[:cut], unpack7(body[cut + 1:]))
    text = text_b.decode("latin-1")
    obj = None
    for t in (text, re.sub(r",\s*([}\]])", r"\1", text)):
        try:
            obj = json.loads(t)
            break
        except ValueError:
            pass
    return m[6], obj or {}, data


def fat_time(date: int, tm: int) -> float:
    """FAT date and time words -> seconds since the epoch (local time)."""
    try:
        y, mo, d = 1980 + (date >> 9), (date >> 5) & 15, date & 31
        h, mi, s = tm >> 11, (tm >> 5) & 63, (tm & 31) * 2
        return time.mktime((y, max(mo, 1), max(d, 1), h, mi, s, 0, 0, -1))
    except (OverflowError, ValueError):
        return 0.0


# ------------------------------------------------------------------ transports
class MidiTransport:
    """rtmidi output; input through winmm big buffers on Windows (proven in the bench test), rtmidi elsewhere."""

    def __init__(self, in_name: str, out_name: str):
        self.q: queue.Queue = queue.Queue()
        self.inp = None
        with driver.PORTS:          # no port may be opened while anything else is using the MIDI stack
            self._open(in_name, out_name)
        self.name = f"in '{in_name}' · out '{out_name}'"

    def _open(self, in_name: str, out_name: str) -> None:
        import rtmidi
        outs = _rtmidi_outs()
        self.out = rtmidi.MidiOut()
        self.out.open_port(outs.index(out_name))
        if sys.platform == "win32":
            from sm.usb import winmm_in
            ins = winmm_in.input_names()
            self.inp = winmm_in.WinMMIn(ins.index(in_name), on_sysex=lambda m: self.q.put(m), on_raw=lambda n: None,
                                        on_short=lambda m: None, on_error=lambda e: log.warning("MIDI in: %s", e))
        else:
            from sm.usb.winmm_in import Reassembler
            self.inp = rtmidi.MidiIn()
            self.inp.ignore_types(sysex=False, timing=True, active_sense=True)
            self.inp.open_port(_rtmidi_ins().index(in_name))
            ra = Reassembler()

            def cb(ev, _=None):
                for m in ra.feed(bytes(ev[0])):
                    self.q.put(m)
            self.inp.set_callback(cb)

    def send(self, msg: bytes):
        # Held for the send itself: python-rtmidi does not release the interpreter's global lock here, so a
        # send that blocks in the driver stops the whole app. It must never overlap a port being opened.
        with driver.PORTS:
            self.out.send_message(list(msg))

    def close(self):
        with driver.PORTS:
            self._close()

    def _close(self):
        try:
            if hasattr(self.inp, "closing"):
                self.inp.close()
            elif self.inp is not None:
                self.inp.close_port()
        except Exception:  # noqa: BLE001
            pass
        try:
            self.out.close_port()
        except Exception:  # noqa: BLE001
            pass


def _rtmidi_outs():
    import rtmidi
    o = rtmidi.MidiOut()
    try:
        return o.get_ports()
    finally:
        o.delete()


def _rtmidi_ins():
    import rtmidi
    i = rtmidi.MidiIn()
    try:
        return i.get_ports()
    finally:
        i.delete()


def _deluge_port(name: str) -> int:
    """Which of the Deluge's three USB ports a Windows MIDI port name means: 1, 2 or 3.

    Windows names the first port after the device itself ("Deluge") and gives the rest a MIDIIN2 / MIDIOUT3
    prefix, then appends its own enumeration number to any name it has already used: "Deluge 3",
    "MIDIIN2 (Deluge) 4". That trailing number is Windows' count of ports, NOT the Deluge's port, which is
    what 1.18.1 read it as — so on Nigel's PC ("Deluge 3" in, "Deluge 4" out) the pair that serves the file
    commands looked mismatched and sorted last, while MIDIIN2/MIDIOUT2 looked like a match and was tried
    first. Port 2 answers a ping but not the file commands, so Samples settled on it and then sat forever on
    the first file it tried to read (Nigel, 2 Dec 2026: "Samples seems to get stuck when scanning, this time
    on SONGS/Ht01.XML"). Only the prefix says the port, so only the prefix is read.
    """
    m = re.match(r"\s*MIDI(?:IN|OUT)(\d+)\b", str(name), re.I)
    return int(m.group(1)) if m else 1


def all_port_names() -> tuple:
    """1.24.1: every MIDI port name this PC is showing, in and out. The failure path logs it, because when the
    Deluge does not answer the single most useful fact is what the PC can see — and until now the log said
    nothing at all on failure while saying plenty on success. The port bug of 1.18.1 took six releases to find
    without it."""
    try:
        with driver.PORTS:
            outs = _rtmidi_outs()
            if sys.platform == "win32":
                from sm.usb import winmm_in
                ins = winmm_in.input_names()
            else:
                ins = _rtmidi_ins()
        return list(ins), list(outs)
    except Exception as e:  # noqa: BLE001
        return [f"(could not list: {e})"], []


def deluge_port_pairs():
    """Every (input, output) pair whose names mention the Deluge, best guess first.

    The Deluge presents several port pairs and answers on one of them, so the order matters a great deal: the
    full cross product of three inputs and three outputs is nine pairs, and trying them in an arbitrary order
    means opening up to eighteen MIDI ports and waiting for nine pings before giving up. Nigel saw that as the
    Samples screen hanging on "Looking for the Deluge on USB" (2 Dec 2026). So:

      * a pair that answered earlier in this run is tried first — a refresh then costs one ping, not nine;
      * then pairs that are both the same Deluge port, port 1 ahead of 2 and 3, because port 1 is the one
        that serves the file commands;
      * then the rest, so a Deluge named some other way is still found.
    """
    try:
        with driver.PORTS:          # asking the driver what it has is driver work like any other
            outs = _rtmidi_outs()
            if sys.platform == "win32":
                from sm.usb import winmm_in
                ins = winmm_in.input_names()
            else:
                ins = _rtmidi_ins()
    except Exception as e:  # noqa: BLE001 — no MIDI system at all
        raise UsbError(f"MIDI isn't available on this PC: {e}") from e
    din = [n for n in ins if "deluge" in n.lower()]
    dout = [n for n in outs if "deluge" in n.lower()]
    pairs = [(i, o) for o in dout for i in din]

    def rank(pair):
        if pair == _LAST_GOOD[0]:
            return (0, 0)
        pi, po = _deluge_port(pair[0]), _deluge_port(pair[1])
        return (1, pi) if pi == po else (2, pi + po)
    return sorted(pairs, key=rank)


# The port pair that answered last, so a refresh tries it first instead of searching again. Per run only:
# a cable moved between runs should be found afresh.
_LAST_GOOD: list = [None]


# ------------------------------------------------------------------ the link
class DelugeLink:
    def __init__(self, transport, timeout: float = 5.0):
        self.t = transport
        self.timeout = timeout
        self.lock = threading.RLock()
        self.mid_lo, self.mid_hi, self.seq = 1, 7, 0
        self.version = ""
        self.block = BIG_BLOCK

    # ---- low level
    def _next_mid(self):
        span = self.mid_hi - self.mid_lo + 1
        self.seq = (self.seq + 1) % span
        return self.mid_lo + self.seq

    def _drain(self):
        try:
            while True:
                self.t.q.get_nowait()
        except queue.Empty:
            pass

    def ping(self, timeout: float = 1.0) -> bool:
        with self.lock:
            self._drain()
            self.t.send(HDR + bytes([PING, 0x00, 0xF7]))
            end = time.time() + timeout
            while time.time() < end:
                try:
                    m = self.t.q.get(timeout=max(0.01, end - time.time()))
                except queue.Empty:
                    break
                if m[:6] == HDR + bytes([PONG]):
                    return True
            return False

    def request(self, cmd: str, args: dict, data: bytes | None = None, timeout: float | None = None):
        """-> (reply body dict, data bytes). Raises UsbError on timeout or a FatFs error."""
        with self.lock:
            mid = self._next_mid()
            sent = encode(cmd, args, mid, data)
            self.t.send(sent)
            end = time.time() + (timeout or self.timeout)
            while True:
                left = end - time.time()
                if left <= 0:
                    raise UsbError(f"The Deluge didn't answer '{cmd}'. Is it still connected?")
                try:
                    m = self.t.q.get(timeout=left)
                except queue.Empty:
                    continue
                if len(m) < 8 or m[:5] != HDR or m[5] not in (REQ, REPLY):
                    continue
                if bytes(m) == sent:
                    continue  # our own message back again: a port that loops SysEx round is not the Deluge
                rid, obj, d = decode(m)
                # The firmware answers "session" as a fresh message with id 0 (smsysex.cpp startDirect), not as a
                # reply carrying our id — found when Pattern Manager 0.1.0 timed out on it (27 Nov 2026). The one copy of this
                # module since Studio Manager 1.0.1: Songs, Patterns and Samples all use it.
                if rid != mid and not (rid == 0 and ("^" + cmd) in obj):
                    continue
                body = obj.get("^" + cmd) or obj.get(cmd) or {}
                return body, d

    def _ok(self, cmd, args, data=None, what=""):
        body, d = self.request(cmd, args, data)
        err = body.get("err", 0)
        if err:
            raise UsbError(f"{what or cmd} failed on the Deluge (error {err}{_FR.get(err, '')})")
        return body, d

    # ---- session and listing
    def start_session(self):
        body, _ = self.request("session", {"tag": "StudioManager"})
        lo, hi = body.get("midMin"), body.get("midMax")
        if isinstance(lo, int) and isinstance(hi, int) and 0 < lo <= hi < 128:
            self.mid_lo, self.mid_hi = lo, hi

    def listdir(self, path: str) -> list[dict]:
        out, offset = [], 0
        while True:
            body, _ = self.request("dir", {"path": path, "offset": offset, "lines": 20})
            items = body.get("list") or []
            out.extend(items)
            if body.get("err"):
                if body.get("err") in (4, 5):
                    raise FileNotFoundError(path)
                raise UsbError(f"Listing {path} failed (error {body.get('err')})")
            if len(items) < 20:
                return out
            offset += len(items)
            if offset > MAX_ENTRIES:
                # A full page every time means the firmware is ignoring the offset and handing back the same
                # page for ever. The loop would never end and never raise, which is the one way this module
                # can hang outright rather than time out, so it is stopped by the count.
                raise UsbError(f"Listing {path} gave more than {MAX_ENTRIES} entries; giving up")

    # ---- files
    def open(self, path: str, write: bool = False):
        body, _ = self._ok("open", {"path": path, "write": 1 if write else 0}, what=f"Opening {path}")
        return body.get("fid"), body.get("size", 0)

    def close(self, fid):
        try:
            self.request("close", {"fid": fid})
        except UsbError:
            pass

    def read_at(self, fid, addr: int, size: int) -> bytes:
        body, d = self._ok("read", {"fid": fid, "addr": addr, "size": size}, what="Reading")
        return d[: body.get("size", len(d))] if isinstance(body.get("size"), int) else d

    def read(self, path: str, progress=None) -> bytes:
        with self.lock:
            fid, size = self.open(path)
            buf, started = bytearray(), time.time()
            if size >= 64 * 1024:
                # Logged when the read STARTS, not only when it finishes: 1.18.3 logged the finish, which
                # told us nothing whatever about the one file that never finished.
                log.info("Reading %s: %d KB in %d byte blocks", path, size // 1024, self.block)
            try:
                while len(buf) < size:
                    try:
                        chunk = self.read_at(fid, len(buf), min(self.block, size - len(buf)))
                    except UsbError:
                        if self.block > BLOCK:
                            # This firmware won't take a block that big. Drop back for the rest of the
                            # session and ask again from the same place; nothing is lost but one round trip.
                            log.info("The Deluge refused a %d byte read; using %d from here on",
                                 self.block, BLOCK)
                            self.block = BLOCK
                            continue
                        raise
                    if not chunk:
                        raise UsbError(f"Reading {path} stopped at {len(buf)} of {size} bytes")
                    buf.extend(chunk)
                    if progress:
                        progress(len(buf), size)
            finally:
                self.close(fid)
            took = time.time() - started
            if size >= 64 * 1024:
                log.info("Read %s: %d KB in %.1fs", path, size // 1024, took)
            return bytes(buf)

    def write(self, path: str, data: bytes, progress=None):
        with self.lock:
            fid, _ = self.open(path, write=True)
            pos = 0
            try:
                while pos < len(data):
                    chunk = data[pos:pos + BLOCK]
                    body, _ = self._ok("write", {"fid": fid, "addr": pos, "size": len(chunk)}, data=chunk,
                                       what=f"Writing {path}")
                    if body.get("size") != len(chunk):
                        raise UsbError(f"Writing {path} stopped at {pos} bytes")
                    pos += len(chunk)
                    if progress:
                        progress(pos, len(data))
            finally:
                self.close(fid)

    def move(self, src: str, dst: str):
        self._ok("move", {"from": src, "to": dst}, what=f"Moving {src}")

    def rename(self, src: str, dst: str):
        self._ok("rename", {"from": src, "to": dst}, what=f"Renaming {src}")

    def delete(self, path: str):
        self._ok("delete", {"path": path}, what=f"Removing {path}")

    def mkdir(self, path: str):
        body, _ = self.request("mkdir", {"path": path})
        if body.get("err") not in (0, None, 8):          # 8 = FR_EXIST
            raise UsbError(f"Making folder {path} failed (error {body.get('err')})")

    def close_link(self):
        self.t.close()


_FR = {4: ": no such file", 5: ": no such folder", 7: ": not allowed", 8: ": already exists",
       3: ": card not ready", 1: ": card read/write error"}


def connect(patience: float = 2.5, quick: float = 0.7) -> DelugeLink:
    """Find the Deluge on USB: try the Deluge-named port pairs, best guess first, and keep the one that answers.

    The first candidate gets `patience` seconds, because a Deluge that has just been switched on or plugged in
    can take a moment to answer its first message and then be immediate afterwards. The rest get `quick`, since
    by then we are only searching."""
    pairs = deluge_port_pairs()
    if not pairs:
        raise UsbError("No Deluge MIDI ports found. Check the Deluge is plugged into the PC with its USB cable and "
                       "switched on.")
    problems = []
    for n, (i, o) in enumerate(pairs):
        try:
            t = MidiTransport(i, o)
        except Exception as e:  # noqa: BLE001
            problems.append(f"{i} / {o}: {e}")
            continue
        link = DelugeLink(t)
        if link.ping(patience if n == 0 else quick):
            try:
                link.start_session()
            except UsbError as e:            # the file commands work without a session, on ids 1–7
                log.warning("No session from the Deluge (%s); using message ids 1–7", e)
            try:
                # A ping alone is not proof: the Deluge's ports 2 and 3 answer it and then never serve a file,
                # which is a worse failure than not finding the Deluge at all — the app connects, looks right,
                # and hangs on the first read. So ask for the card's root directory before keeping the port.
                link.listdir("/")
            except FileNotFoundError:
                # A proper "no such path" means the port IS the Deluge and spoke the protocol; it is the card
                # that is missing. Keep the port and let the section say there is no card, which it knows how
                # to say well.
                log.info("%s answers, but there is no card in the Deluge", t.name)
            except UsbError as e:
                log.info("%s answers a ping but serves no files (%s); still looking", t.name, e)
                problems.append(f"{i} / {o}: answers a ping but serves no files")
                t.close()
                continue
            _LAST_GOOD[0] = (i, o)
            log.info("Deluge found on %s", t.name)
            link.port_name = t.name
            return link
        t.close()
    # 1.24.1: say what actually happened and write down what was seen. The old message blamed Community
    # Firmware whenever `problems` was empty — but empty means the ports were found and opened and simply never
    # answered a ping, which is a Deluge that is off, asleep or on a charge-only cable far more often than it is
    # a firmware version. Nigel spent a search on that wording (3 Dec 2026).
    ins, outs = all_port_names()
    log.warning("No Deluge answered on USB. Tried %d pair(s): %s", len(pairs),
                "; ".join(f"{i} / {o}" for i, o in pairs) or "none")
    log.warning("MIDI ports this PC is showing — in: %s", ", ".join(ins) or "none")
    log.warning("MIDI ports this PC is showing — out: %s", ", ".join(outs) or "none")
    for line in problems:
        log.warning("  %s", line)
    if problems:
        hint = (" Another program may have the Deluge's ports open — close any DAW or editor using it and try "
                "again.")
    else:
        hint = (" Its ports are there, and they opened, but nothing answered on any of them — so the Deluge is "
                "most likely switched off, asleep, or on a cable that carries power and not data. Switch it off "
                "and on again, then Rescan. (A Deluge this app has never read also needs Community Firmware 1.3 "
                "or later.)")
    seen = " · ".join(f"{i} / {o}" for i, o in pairs[:3])
    raise UsbError("The Deluge didn't answer on USB." + hint
                   + (f"\n\nPorts tried: {seen}" if seen else "")
                   + ("\n\n" + "\n".join(problems[:4]) if problems else ""))
