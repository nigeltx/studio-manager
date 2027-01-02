"""Stored-program audition: select, verify, play, leave selected.

Separate from temporary library-sound audition and stored-program writes.
No edit-buffer dump, store SysEx, global/controller reset or parameter change
may be transmitted by this gate. Existing recovery journals still block MIDI.
"""
from contextlib import contextmanager
import time

import take5_preview as t5
from sm.patches.drivers import take5
from sm.patches.library import formats

NOTE = 60
VELOCITY = 70
NOTE_SECONDS = 2.0
SEQUENCE_SECONDS = 3.0
SEQUENCE_BPM = 120
CLOCKS_PER_BEAT = 24
SELECT_SETTLE = 0.2


def take5_selection(bank, slot, firmware):
    """CC32 + zero-based PC. Older 8-bank firmware differs from OS 2.x.

    Sequential Take 5 MIDI Implementation V2, p.2 still lists the legacy
    8+8 bank layout; OS 2.0 addendum expands to 16+16. Use the OS 2.x
    linear bank addresses already validated for stored dumps and independently
    compare the selected edit buffer before playing. Never guess/write a dump
    if a particular hardware firmware does not confirm this mapping.
    """
    if type(bank) is not int or type(slot) is not int or not 1 <= bank <= 32 or not 1 <= slot <= 16:
        t5.fail("Choose a Take 5 bank and program.")
    try:
        major = int(firmware.split(".")[0])
    except (ValueError, AttributeError):
        t5.fail("Could not identify the Take 5 firmware.")
    if major < 2:
        if 9 <= bank <= 16 or bank > 24:
            t5.fail("This bank requires Take 5 OS 2.x or later.")
        return bank-1 if bank <= 8 else bank-9, slot-1
    return bank-1, slot-1


class SlotAuditionDevice(t5.EditOnlyDevice):
    """Only the exact selection and one bounded audition on identified hardware."""
    def __init__(self, raw, selected):
        super().__init__(raw, selected)
        self.allowed = frozenset()

    def arm(self, channel, bank_byte, program_byte, mode):
        if not self.identified or not 0 <= channel <= 15 or not 0 <= bank_byte <= 31 or not 0 <= program_byte <= 15:
            t5.fail("Unverified stored-program selection.")
        self.channel=channel
        messages=[bytes([0xb0|channel,32,bank_byte]), bytes([0xc0|channel,program_byte])]
        if mode=="sound":
            messages += [bytes([0x90|channel,NOTE,VELOCITY]), bytes([0x80|channel,NOTE,0])]
        elif mode=="sequence":
            messages += [b"\xfa", b"\xf8", b"\xfc"]
        else:
            t5.fail("Choose Sound or Sequence audition.")
        self.allowed=frozenset(messages)

    def send(self, msg):
        data=bytes(msg)
        if data not in self.allowed:
            t5.fail("Blocked unsupported stored-program audition message.")
        self.raw.send(data)


@contextmanager
def device_for(i,o,selected):
    i,o=t5.port_pair(i,o)
    raw=None
    try:
        raw=t5.hub.Device("take5",i,o)
        drv=take5.Take5(SlotAuditionDevice(raw,selected))
        pre=drv.preflight()
        if not pre.ok:
            t5.fail(" ".join(text for _,text in pre.lines))
        yield drv,pre
    finally:
        if raw is not None:
            raw.close()


def same_sound(edit, program):
    try:
        t5.parse_dump(edit,edit_only=True)
        t5.parse_dump(program)
        return formats.unpack_ms(formats.t5_payload(edit))[:4096] == formats.unpack_ms(formats.t5_payload(program))[:4096]
    except t5.lib.LibraryError:
        return False


def audition_with_driver(drv,pre,bank,slot,mode,wait=time.sleep,clock=time.monotonic):
    # The bank is first read, not loaded: only MIDI program selection changes
    # the active panel sound. The existing unsaved panel edit is intentionally
    # replaced exactly as when selecting a preset on the instrument.
    p=t5.parse_dump(drv.read_program(bank,slot))
    if p.fmt!="program" or (p.bank,p.slot)!=(bank,slot):
        t5.fail("Could not read the selected stored program. Nothing was auditioned.")
    ch=drv.channel-1
    bb,pc=take5_selection(bank,slot,pre.os_version)
    drv.dev.arm(ch,bb,pc,mode)
    drv.dev.send([0xb0|ch,32,bb])
    drv.dev.send([0xc0|ch,pc])
    # 2.x expanded-bank mapping needs real hardware validation: readback is
    # authoritative before notes/transport. No edit-buffer restore or retry of
    # the program change. The panel remains on whichever program it selected.
    wait(SELECT_SETTLE)
    for delay in (0,0.15,0.35):
        if delay: wait(delay)
        if same_sound(drv.read_edit_buffer(),p.data):
            break
    else:
        t5.fail("Program selection did not match the requested stored sound. No audition was played. Check MIDI Program Receive and the Take 5 panel.")
    if mode=="sound":
        try:
            drv.dev.send([0x90|ch,NOTE,VELOCITY])
            wait(NOTE_SECONDS)
        finally:
            # Release only the one audition note, never sustain/reset controls.
            try:
                drv.dev.send([0x80|ch,NOTE,0])
            except Exception as e:
                raise t5.lib.LibraryError("Audition note-off failed. Check the Take 5 connection and release the note on the instrument.") from e
        message="Sound played; selected program remains active."
    else:
        # User explicitly confirms a dedicated USB clock input (IN, not THRU)
        # and idle external transport. Do not change globals or send tempo CC.
        # 120 BPM is an audition clock, not a stored preset modification.
        period=60/(SEQUENCE_BPM*CLOCKS_PER_BEAT)
        ticks=round(SEQUENCE_SECONDS/period)
        try:
            drv.dev.send([0xfa])
            started=clock()
            for i in range(ticks):
                drv.dev.send([0xf8])
                wait(max(0,started+(i+1)*period-clock()))
        finally:
            try:
                drv.dev.send([0xfc])
            except Exception as e:
                raise t5.lib.LibraryError("Sequence Stop could not be sent. Press Stop on the Take 5 before continuing.") from e
        message="Sequence audition sent for 3 seconds; selected program remains active."
    return {"auditioned":p.name,"mode":mode,"message":message}


def audition(dest,body):
    t5.guard(body,("bank","slot","mode","sequenceReady"))
    b,s,mode=body["bank"],body["slot"],body["mode"]
    if type(b) is not int or type(s) is not int or not 1<=b<=32 or not 1<=s<=16:
        t5.fail("Choose a Take 5 bank and program.")
    if mode not in ("sound","sequence") or type(body["sequenceReady"]) is not bool:
        t5.fail("Choose Sound or Sequence audition.")
    if mode=="sequence" and not body["sequenceReady"]:
        t5.fail("Confirm the Take 5 USB clock input is isolated and the other studio transport is stopped.")
    folder=t5.location(dest)
    if (folder/"take5-recovery.json").exists() or (folder/"take5-slot-recovery.json").exists():
        t5.fail("Resolve pending Take 5 recovery before auditioning again.")
    cfg=t5.configured_ports(dest,discover=True)
    with device_for(cfg["input"],cfg["output"],(b,s)) as (drv,pre):
        if mode=="sequence" and not (t5.hub.match(cfg["input"],"take5") and t5.hub.match(cfg["output"],"take5")):
            t5.fail("Choose the dedicated Take 5 USB port for sequence audition.")
        return audition_with_driver(drv,pre,b,s,mode)
