"""Synthetic-only MIDI peer used in tests and the packaged self-test."""
from pathlib import Path
import tempfile

from sm.patches.drivers import take5
from sm.patches.library import formats
import take5_preview as t5
import take5_backup as backup


def dump(name,program=False):
    un=bytearray(4096)
    raw=name.encode("ascii")[:20]
    un[195:195+len(raw)]=raw
    return (b"\xf0\x01\x35"+(b"\x02\x00\x00" if program else b"\x03")
            +formats.pack_ms(bytes(un),pad=True)+b"\xf7")


class FakeTake5:
    def __init__(self,original,*,mismatch=False,restore_fail=False,no_identity=False,missing=None,wrong_slot=None):
        self.original=original
        self.current=original
        self.sent=[]
        self.mismatch=mismatch
        self.restore_fail=restore_fail
        self.no_identity=no_identity
        self.edit_count=0
        self.missing=missing
        self.wrong_slot=wrong_slot
        self.bank_selected=None
        self.program_selected=None
        self.ignore_program_change=False
        self.transport_running=False
        self.transport_ticks=0

    def request(self,msg,test,timeout):
        msg=bytes(msg)
        self.sent.append(msg)
        if msg==bytes(take5.INQUIRY):
            answer=None if self.no_identity else bytes([0xf0,0x7e,15,6,2,1,0x35,0,0,0,2,1,0,0,0xf7])
        elif msg==bytes(take5.REQ_EDIT):
            answer=self.current
        elif len(msg)==7 and msg.startswith(b"\xf0\x01\x35\x05") and msg[-1]==0xf7:
            b,s=msg[4]+1,msg[5]+1
            if self.missing==(b,s):
                answer=None
            else:
                answer=program(b,s if self.wrong_slot!=(b,s) else s%16+1)
        else:
            raise AssertionError("unexpected synthetic request")
        return answer if answer is not None and test(answer) else None

    def send(self,msg):
        msg=bytes(msg)
        self.sent.append(msg)
        if len(msg)==3 and msg[0]&0xf0==0xb0 and msg[1]==32:
            self.bank_selected=msg[2]+1
        elif len(msg)==2 and msg[0]&0xf0==0xc0 and self.bank_selected is not None:
            if not self.ignore_program_change:
                self.program_selected=(self.bank_selected,msg[1]+1)
                data=getattr(self,"stored",{}).get(self.program_selected,program(*self.program_selected))
                self.current=take5.edit_from(data)
        elif msg==b"\xfa":
            self.transport_running=True
            self.transport_ticks=0
        elif msg==b"\xf8":
            assert self.transport_running
            self.transport_ticks+=1
        elif msg==b"\xfc":
            self.transport_running=False
        if msg.startswith(b"\xf0\x01\x35\x03"):
            self.edit_count+=1
            if msg==self.original and self.restore_fail:
                raise OSError("simulated disconnected device")
            if not (self.mismatch and self.edit_count==1):
                self.current=msg

def program(bank,slot):
    data=dump(f"Synthetic {bank}-{slot}",True)
    return data[:4]+bytes([bank-1,slot-1])+data[6:]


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
    # Installed-package test exercises the exact read-only gate and compressed
    # archive writer, with a synthetic peer and temporary storage only.
    selected=backup.addresses("bank",17,None)
    peer=FakeTake5(original)
    read=take5.Take5(backup.ReadOnlyDevice(peer,selected))
    assert read.preflight().ok
    records=[(b,s,read.read_program(b,s)) for b,s in selected]
    assert read.read_edit_buffer()==original
    with tempfile.TemporaryDirectory(prefix="sm2-t5-backup-") as tmp:
        dest=Path(tmp)/"v2"/"presets"/"snapshot.db"
        path,m=backup.save_archive(dest,"bank",17,None,records,"2.1.0")
        assert backup.verify_archive(path)==m and m["count"]==16
        assert len(backup.catalog(dest)["captures"])==1
        studio=Path(tmp)/"Studio"
        take5_dir=studio/"Patches"/"Take 5"
        (take5_dir/"Sources").mkdir(parents=True)
        (take5_dir/"Backups").mkdir()
        t5.atomic_json(Path(tmp)/"StudioManager"/"settings.json",{"studio_root":str(studio)})
        assert backup.sync_saved(dest)=={"copied":1,"already":0,"failed":[]}
        target=backup.drive.target(dest)/path.name
        assert target.read_bytes()==path.read_bytes() and backup.verify_archive(target)==m
        assert backup.sync_saved(dest)=={"copied":0,"already":1,"failed":[]}
        assert backup.detail(dest,path,m)["delivery"]["state"]=="copied"
    assert all(m==bytes(take5.INQUIRY) or m==bytes(take5.REQ_EDIT) or m in {bytes(take5.req_program(b,s)) for b,s in selected} for m in peer.sent)
    return {"passed":True,"nativeMidiImported":t5.hub.rtmidi is not None,"backupVerified":True,"driveCopyVerified":True,"slotRestoreVerified":restore_selftest()}


class StoredPeer(FakeTake5):
    """Synthetic writable stored slots. Never connects to physical MIDI."""
    def __init__(self, original, **kwargs):
        super().__init__(original,**kwargs)
        self.stored={}
        self.writes=[]
        self.fail_at=None
        self.mismatch_at=None
        self.change_edit_at=None
        self.reload_edit_at=None
        self.delayed_at=None
        self.delay_reads=0
        self.stale={}
        self.padding_at=None

    def request(self,msg,test,timeout):
        msg=bytes(msg)
        if len(msg)==7 and msg[:4]==b"\xf0\x01\x35\x05":
            key=(msg[4]+1,msg[5]+1)
            if key in self.stale:
                count,answer=self.stale[key]
                if count>1:self.stale[key]=(count-1,answer)
                else:self.stale.pop(key)
                self.sent.append(msg)
                return answer if test(answer) else None
            if key in self.stored:
                self.sent.append(msg)
                answer=self.stored[key]
                return answer if test(answer) else None
        return super().request(msg,test,timeout)

    def send(self,msg):
        msg=bytes(msg)
        if msg[:4]!=b"\xf0\x01\x35\x02":
            return super().send(msg)
        self.sent.append(msg)
        key=(msg[4]+1,msg[5]+1)
        assert 1<=key[0]<=16 and 1<=key[1]<=16
        self.writes.append(key)
        if key==self.fail_at:
            raise OSError("synthetic disconnect during write")
        old=self.stored.get(key,program(*key))
        self.stored[key]=program(*key) if key==self.mismatch_at else msg
        if key==self.delayed_at and self.delay_reads:
            self.stale[key]=(self.delay_reads,old)
        if key==self.padding_at:
            # The final six unpacked bytes are transport padding, not part of
            # the 4096-byte program. Address and actual program stay unchanged.
            self.stored[key]=self.stored[key][:-2]+b"\x01\xf7"
        if key==self.reload_edit_at:
            self.current=take5.edit_from(msg)
        if key==self.change_edit_at:
            self.current=dump("Unexpected edit")


def restore_selftest():
    """Exercise the exact packaged restore handler, with synthetic device/data."""
    from contextlib import contextmanager
    from unittest.mock import patch
    import take5_restore as restore
    with tempfile.TemporaryDirectory(prefix="sm2-t5-restore-") as tmp:
        root=Path(tmp);dest=root/"v2"/"presets"/"snapshot.db"
        studio=root/"Studio"
        (studio/"Patches"/"Take 5"/"Sources").mkdir(parents=True)
        (studio/"Patches"/"Take 5"/"Backups").mkdir()
        t5.atomic_json(root/"StudioManager"/"settings.json",{"studio_root":str(studio)})
        t5.atomic_json(t5.location(dest)/"take5.json",{"input":"Synthetic Take 5 In","output":"Synthetic Take 5 Out"})
        path,_=backup.save_archive(dest,"slot",1,1,[(1,1,program(1,1))],"2.1.0")
        peer=StoredPeer(dump("Original"))
        @contextmanager
        def device(cfg,selected):
            drv=take5.Take5(restore.WriteGate(peer,selected))
            pre=drv.preflight()
            assert pre.ok
            yield drv,pre
        body={"closed":True,"name":path.name,"scope":"slot","sourceBank":1,"sourceSlot":1,"targetBank":16,"targetSlot":16}
        with patch.object(t5,"guard"),patch.object(restore,"device_for",device):
            plan=restore.handle(dest,"presets_midi_slot_restore_preview",body,lambda *_:None)
            assert plan["changed"]==1 and not peer.writes
            result=restore.handle(dest,"presets_midi_slot_restore_apply",{"closed":True,"token":plan["token"],"confirm":True},lambda *_:None)
            assert result["changed"]==1 and peer.writes==[(16,16)]
            assert peer.stored[16,16]==take5.program_to(program(1,1),16,16)
            assert not restore.status(dest)["pending"] and not restore.edit_path(dest).exists()
            assert peer.current==peer.original
            # The selected slot may load the new stored preset and a slow
            # reply may still show the previous sound. No second stored send.
            peer.reload_edit_at=(2,1)
            peer.delayed_at=(2,1);peer.delay_reads=1
            plan=restore.arrange_preview(dest,{"closed":True,"action":"move","source":[16,16],"target":[2,1]},lambda *_:None)
            assert plan["changed"]==2 and len(peer.writes)==1
            assert restore.apply(dest,{"closed":True,"token":plan["token"],"confirm":True},lambda *_:None)["changed"]==2
            assert peer.stored[2,1]==take5.program_to(program(1,1),2,1)
            assert peer.stored[16,16]==restore.basic_program(16,16)
            assert peer.writes==[(16,16),(2,1),(16,16)] and peer.current==peer.original
            receipt=t5.status(dest)["slotResult"]
            assert receipt["operation"]=="move" and receipt["changed"]==2 and len(receipt["rows"])==2
            # Actual native selection gate (including factory), no stored
            # writes, no edit-buffer sends, and a bounded sequence transport.
            import bank_audition as aud
            writes=list(peer.writes)
            for bank,slot,mode in ((17,1,"sound"),(32,16,"sequence")):
                gate=aud.SlotAuditionDevice(peer,(bank,slot))
                drv=take5.Take5(gate);pre=drv.preflight()
                assert pre.ok
                sent=len(peer.sent)
                result=aud.audition_with_driver(drv,pre,bank,slot,mode,wait=lambda _:None)
                assert result["mode"]==mode and peer.writes==writes and peer.current==take5.edit_from(program(bank,slot))
                assert not any(m[:4] in (b"\xf0\x01\x35\x02",b"\xf0\x01\x35\x03") for m in peer.sent[sent:])
                assert not restore.edit_path(dest).exists() and not peer.transport_running
            assert peer.transport_ticks==144
            peer.reload_edit_at=None;peer.delayed_at=None;peer.mismatch_at=(3,1)
            plan=restore.arrange_preview(dest,{"closed":True,"action":"swap","source":[2,1],"target":[3,1]},lambda *_:None)
            try:
                restore.apply(dest,{"closed":True,"token":plan["token"],"confirm":True},lambda *_:None)
                raise AssertionError("mismatched slot was accepted")
            except t5.lib.LibraryError:
                assert restore.status(dest)["pending"] and t5.status(dest)["slotFailure"]
            peer.mismatch_at=None
            plan=restore.recovery_preview(dest,{"closed":True},lambda *_:None)
            assert restore.apply(dest,{"closed":True,"token":plan["token"],"confirm":True},lambda *_:None)["changed"]==0
            assert t5.status(dest)["slotResult"]["operation"]=="recovery" and not restore.status(dest)["pending"]
    return True
