"""Synthetic-only MIDI peer used in tests and the packaged self-test."""
from pathlib import Path
import tempfile

from sm.patches.drivers import take5
from sm.patches.library import formats
import take5_preview as t5


def dump(name,program=False):
    un=bytearray(4096)
    raw=name.encode("ascii")[:20]
    un[195:195+len(raw)]=raw
    return (b"\xf0\x01\x35"+(b"\x02\x00\x00" if program else b"\x03")
            +formats.pack_ms(bytes(un),pad=True)+b"\xf7")


class FakeTake5:
    def __init__(self,original,*,mismatch=False,restore_fail=False,no_identity=False):
        self.original=original
        self.current=original
        self.sent=[]
        self.mismatch=mismatch
        self.restore_fail=restore_fail
        self.no_identity=no_identity
        self.edit_count=0

    def request(self,msg,test,timeout):
        msg=bytes(msg)
        self.sent.append(msg)
        if msg==bytes(take5.INQUIRY):
            answer=None if self.no_identity else bytes([0xf0,0x7e,15,6,2,1,0x35,0,0,0,2,1,0,0,0xf7])
        elif msg==bytes(take5.REQ_EDIT):
            answer=self.current
        else:
            raise AssertionError("unexpected synthetic request")
        return answer if answer is not None and test(answer) else None

    def send(self,msg):
        msg=bytes(msg)
        self.sent.append(msg)
        if msg.startswith(b"\xf0\x01\x35\x03"):
            self.edit_count+=1
            if msg==self.original and self.restore_fail:
                raise OSError("simulated disconnected device")
            if not (self.mismatch and self.edit_count==1):
                self.current=msg

def driver(peer):
    device=t5.EditOnlyDevice(peer)
    drv=take5.Take5(device)
    pre=drv.preflight()
    if pre.ok:
        device.channel=drv.channel-1
    return drv,pre

def selftest(require_native=False):
    if require_native and t5.hub.rtmidi is None:
        raise RuntimeError("Packaged python-rtmidi failed to import")
    original=dump("Original")
    peer=FakeTake5(original)
    drv,pre=driver(peer)
    assert pre.ok and drv.channel==16
    p=t5.parse_dump(dump("Preview",True))
    with tempfile.TemporaryDirectory(prefix="sm2-t5-selftest-") as tmp:
        journal=Path(tmp)/"recovery.json"
        result=t5.audition_with_driver(drv,pre,p,t5.PHRASES["single"],70,journal,"Synthetic Take 5 In","Synthetic Take 5 Out",wait=lambda _:None)
        assert result["restored"] and not journal.exists() and peer.current==original
        assert bytes(take5.edit_from(p.data)) in peer.sent
        assert bytes([0x9f,60,70]) in peer.sent
        assert bytes([0x8f,60,0]) in peer.sent
        assert all(not (m.startswith(b"\xf0\x01\x35\x02")) for m in peer.sent)
    return {"passed":True,"nativeMidiImported":t5.hub.rtmidi is not None}
