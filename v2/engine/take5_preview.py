"""Take 5 only, explicit operations, V1 driver + a stricter outbound gate.

Only the temporary edit buffer and test notes may be sent. No slot store,
program change, clock, factory operations, persistent ports, or source writes.
Keep an on-disk recovery record before any temporary sound/notes are sent.
"""
from __future__ import annotations

from contextlib import contextmanager
import base64
import ctypes
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time

import preset_library as lib
from sm.patches.drivers import take5
from sm.patches.library import formats
from sm.patches.midi import hub, phrases

PHRASES = {p.key:p for p in phrases.builtins() if p.key in ("single","pulse","rolling","pad","stab")}
MAX_PORT = 256


def fail(message):
    raise lib.LibraryError(message)


def parse_dump(data, *, edit_only=False):
    """Require exactly one complete, validated Take 5 sound."""
    if not isinstance(data, bytes) or not data.startswith(formats.T5_ID) or data[-1:] != b"\xF7":
        fail("Not a complete Take 5 preset.")
    if len(data) not in (formats.T5_PROG_LEN,formats.T5_EDIT_LEN) or any(x>127 for x in data[1:-1]):
        fail("Invalid Take 5 preset message length or data.")
    if data[3]==formats.T5_PROGRAM:
        if edit_only or len(data)!=formats.T5_PROG_LEN or data[4]>31 or data[5]>15:
            fail("Invalid Take 5 stored-program message.")
    elif data[3]!=formats.T5_EDIT or len(data)!=formats.T5_EDIT_LEN:
        fail("Only Take 5 program/edit-buffer data is supported.")
    try:
        return formats.read_take5(data,"snapshot.syx")[0]
    except (formats.FormatError,IndexError,ValueError) as e:
        raise lib.LibraryError("Invalid Take 5 preset format.") from e


def valid_edit(data):
    try:
        parse_dump(data,edit_only=True)
        return True
    except lib.LibraryError:
        return False


def identity(data):
    return (isinstance(data,bytes) and len(data)>=14 and data[0]==0xF0
            and data[-1]==0xF7 and all(v<128 for v in data[1:-1])
            and (data[2]<=15 or data[2]==127) and take5.is_inquiry_reply(data))


class EditOnlyDevice:
    """Defense in depth: even future changes to V1 driver can't store a slot."""
    key="take5"
    def __init__(self,raw,selected=None):
        self.raw=raw
        self.channel=None
        self.selected=selected
        self.identified=False

    def request(self,msg,test,timeout=2.0):
        raw=bytes(msg)
        if raw==bytes(take5.INQUIRY):
            pred=identity
        elif raw==bytes(take5.REQ_EDIT):
            pred=valid_edit
        elif self.identified and self.selected and raw==bytes(take5.req_program(*self.selected)):
            def pred(data):
                try:
                    p=parse_dump(data)
                    return p.fmt=="program" and (p.bank,p.slot)==self.selected
                except lib.LibraryError:
                    return False
        else:
            fail("Blocked unsupported Take 5 request.")
        result=self.raw.request(msg,lambda b: pred(b) and test(b),timeout)
        if raw==bytes(take5.INQUIRY):
            self.identified=bool(result is not None and identity(result))
        return result

    def send(self,msg):
        data=bytes(msg)
        if valid_edit(data):
            self.raw.send(data)
            return
        if len(data)==3 and self.channel is not None and data[0]&15==self.channel and all(x<128 for x in data[1:]):
            status=data[0]&0xF0
            if status in (0x80,0x90) or (status==0xB0 and data[1] in (64,123) and data[2]==0):
                self.raw.send(data)
                return
        fail("Blocked unsupported Take 5 MIDI message.")


def v1_closed():
    """Check the installed V1 process without opening any MIDI port.
    Fail closed when Windows cannot enumerate processes. Source/dev V1 or a
    DAW still needs to be manually closed (explicit acknowledgement required).
    """
    if os.name!="nt":
        fail("Take 5 hardware operations are only supported on Windows.")
    from ctypes import wintypes as w
    class ProcessEntry(ctypes.Structure):
        _fields_=[("dwSize",w.DWORD),("cntUsage",w.DWORD),("th32ProcessID",w.DWORD),
                  ("th32DefaultHeapID",ctypes.c_size_t),("th32ModuleID",w.DWORD),
                  ("cntThreads",w.DWORD),("th32ParentProcessID",w.DWORD),
                  ("pcPriClassBase",w.LONG),("dwFlags",w.DWORD),("szExeFile",w.WCHAR*260)]
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    snap=kernel.CreateToolhelp32Snapshot
    snap.argtypes=[w.DWORD,w.DWORD];snap.restype=w.HANDLE
    first=kernel.Process32FirstW;next_=kernel.Process32NextW
    for fn in (first,next_):
        fn.argtypes=[w.HANDLE,ctypes.POINTER(ProcessEntry)];fn.restype=w.BOOL
    close=kernel.CloseHandle;close.argtypes=[w.HANDLE];close.restype=w.BOOL
    handle=snap(2,0)
    if not handle or handle==ctypes.c_void_p(-1).value:
        fail("Cannot check whether V1 is closed.")
    try:
        entry=ProcessEntry();entry.dwSize=ctypes.sizeof(entry)
        if not first(handle,ctypes.byref(entry)):
            fail("Cannot check whether V1 is closed.")
        while True:
            if entry.szExeFile.lower() in ("studiomanager.exe","studio manager.exe"):
                fail("Close Studio Manager V1 before using MIDI in V2.")
            if not next_(handle,ctypes.byref(entry)):
                if ctypes.get_last_error()!=18: # ERROR_NO_MORE_FILES
                    fail("Unable to complete the V1 process check.")
                break
    finally:
        close(handle)


def guard(body,expected):
    if not isinstance(body,dict) or set(body)!=set(expected)|{"closed"} or body.get("closed") is not True:
        fail("Confirm V1 and other MIDI applications are closed.")
    v1_closed()
    if hub.rtmidi is None:
        fail("The bundled MIDI driver is unavailable. Reinstall the verified V2 preview.")


def location(dest):
    return dest.parent.parent/"midi"


def read_json(path):
    if not path.exists():
        return None
    try:
        with path.open("rb") as f:
            data=f.read(32769)
        if len(data)>32768:
            fail("Local MIDI recovery record exceeds its size limit.")
        value=json.loads(data)
        if not isinstance(value,dict):
            fail("Local MIDI record is invalid.")
        return value
    except (OSError,ValueError,UnicodeError) as e:
        raise lib.LibraryError("Local MIDI settings or recovery record could not be read.") from e


def atomic_json(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,temp=tempfile.mkstemp(prefix="midi-",suffix=".tmp",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(value,f,ensure_ascii=True)
            f.flush();os.fsync(f.fileno())
        os.replace(temp,path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def last_slot_result(dest):
    """Historical verified receipt, never a live status or a recovery clearance."""
    try:
        r=read_json(location(dest)/"take5-slot-result.json")
        if not r or r.get("schema")!=1 or r.get("operation") not in ("recovery","restore","swap","move","delete"):
            return None
        rows=r.get("rows")
        if (not isinstance(rows,list) or len(rows)>16
                or type(r.get("verifiedAt")) not in (int,float) or not 0<r["verifiedAt"]<1e11
                or any(type(r.get(k)) is not int or not 0<=r[k]<=16 for k in ("changed","unchanged"))
                or r["changed"]+r["unchanged"]!=len(rows)
                or not isinstance(r.get("rollbackName"),str) or len(r["rollbackName"])>128
                or not isinstance(r.get("message"),str) or len(r["message"])>512
                or any(not isinstance(row,dict) or not isinstance(row.get("place"),str) or len(row["place"])>10
                       or not isinstance(row.get("name"),str) or len(row["name"])>128 for row in rows)):
            return None
        return r
    except (lib.LibraryError,OSError,ValueError,TypeError):
        return None


def last_slot_failure(dest):
    try:
        j=read_json(location(dest)/"take5-slot-recovery.json")
        return j["lastFailure"] if j and isinstance(j.get("lastFailure"),str) and len(j["lastFailure"])<=1500 else None
    except (lib.LibraryError,OSError):
        return None


def status(dest):
    folder=location(dest)
    settings=read_json(folder/"take5.json")
    pending=(folder/"take5-recovery.json").exists()
    return {"settings":settings,"recoveryPending":pending,"slotRecoveryPending":(folder/"take5-slot-recovery.json").exists(),
            "slotResult":last_slot_result(dest),"slotFailure":last_slot_failure(dest)}


def list_take5():
    ins,outs=hub.list_ports()
    return {"inputs":[n for n in ins if hub.match(n,"take5")],
            "outputs":[n for n in outs if hub.match(n,"take5")]}


def port_pair(inputs,outputs):
    i=lib.bounded_text(inputs,MAX_PORT)
    o=lib.bounded_text(outputs,MAX_PORT)
    ports=list_take5()
    if not i or not o or ports["inputs"].count(i)!=1 or ports["outputs"].count(o)!=1:
        fail("Choose one currently detected, unambiguous Take 5 input and output. Refresh MIDI ports.")
    return i,o


@contextmanager
def device_for(i,o,selected=None):
    i,o=port_pair(i,o)
    raw=None
    try:
        # V1 Device serializes enumerate/open/close/send using driver.PORTS.
        raw=hub.Device("take5",i,o)
        guarded=EditOnlyDevice(raw,selected)
        driver=take5.Take5(guarded)
        pre=driver.preflight()
        if not pre.ok:
            fail(" ".join(text for _,text in pre.lines))
        if not valid_edit(pre.original_edit):
            fail("The Take 5's original edit buffer was not validated.")
        guarded.channel=driver.channel-1
        yield driver,pre
    finally:
        if raw is not None:
            raw.close()


def check(dest,body):
    guard(body,("input","output"))
    i,o=body["input"],body["output"]
    with device_for(i,o) as (drv,pre):
        cfg={"input":i,"output":o,"channel":drv.channel,"osVersion":pre.os_version,
             "checkedAt":time.time(),"currentSound":parse_dump(pre.original_edit,edit_only=True).name,
             "messages":[text for _,text in pre.lines]}
        atomic_json(location(dest)/"take5.json",cfg)
    return status(dest)


def configured_ports(dest, *, discover=False):
    """Use the saved pair, or explicitly verify one unique pair on first use.

    Call only inside a guarded instrument operation. Never replace existing
    settings based on port-name guesses, or perform MIDI on UI mount.
    """
    cfg=read_json(location(dest)/"take5.json")
    if cfg is None and discover:
        ports=list_take5()
        if len(ports["inputs"])!=1 or len(ports["outputs"])!=1:
            fail("Connect the Take 5 over USB MIDI. If multiple ports are detected, open MIDI setup and select the correct pair.")
        cfg=check(dest,{"closed":True,"input":ports["inputs"][0],"output":ports["outputs"][0]})["settings"]
    if not cfg or not isinstance(cfg.get("input"),str) or not isinstance(cfg.get("output"),str) or not cfg["input"] or not cfg["output"]:
        fail("Check the Take 5 connection and save its MIDI ports first.")
    return {"input":cfg["input"],"output":cfg["output"]}


def get_sound(dest,key):
    key=lib.bounded_text(key,128)
    with lib.read_snapshot(dest) as con:
        row=con.execute("SELECT synth,kind,name,data FROM patch WHERE hash=? AND synth='take5' AND kind='sound' AND length(data) IN (4693,4695)",(key,)).fetchone()
    if row is None or row["synth"]!="take5" or row["kind"]!="sound":
        fail("Select a Take 5 sound from the real V2 library.")
    p=parse_dump(row["data"])
    if p.sound_hash!=key:
        fail("The selected preset data did not match its indexed identity.")
    return p


def cleanup(dev,channel,notes):
    """Try every note-off and both V1 cleanup controls even if one fails."""
    errors=[]
    for msg in [[0x80|channel,n,0] for n in notes]+[[0xB0|channel,64,0],[0xB0|channel,123,0]]:
        try:
            dev.send(msg)
        except Exception as e:
            errors.append(e)
    return not errors


def play(dev,channel,phrase,velocity,wait=time.sleep):
    """Use the existing V1 built-in phrases, synchronously and without clock.
    Note timings use monotonic time; errors propagate to restoration logic.
    """
    start=time.monotonic()
    for t,kind,note in sorted(phrase.events,key=lambda e:(e[0],e[1]=="on")):
        wait(max(0,t-(time.monotonic()-start)))
        dev.send([((0x90 if kind=="on" else 0x80)|channel),note,velocity if kind=="on" else 0])
    wait(max(0,phrase.length-(time.monotonic()-start)))


def audition_with_driver(drv,pre,p,phrase,velocity,recovery,input_name,output_name,wait=time.sleep):
    if recovery.exists():
        fail("An unfinished audition needs recovery before another audition.")
    original=pre.original_edit
    if not valid_edit(original):
        fail("Cannot safely capture the current Take 5 edit buffer.")
    notes=sorted({n for _,_,n in phrase.events})
    record={"schema":1,"input":input_name,"output":output_name,"channel":drv.channel,
            "sha256":hashlib.sha256(original).hexdigest(),"original":base64.b64encode(original).decode("ascii"),
            "notes":notes,"savedAt":time.time()}
    atomic_json(recovery,record)
    restored=False
    cleaned=False
    error=None
    try:
        drv.load(p.data,p.sound_hash,p.name)
        wait(take5.WRITE_SETTLE)
        if not drv.check_loaded(p.data):
            fail("Take 5 edit-buffer readback did not match the selected sound; no phrase was played.")
        play(drv.dev,drv.channel-1,phrase,velocity,wait)
    except Exception as e:
        error=e
    finally:
        cleaned=cleanup(drv.dev,drv.channel-1,notes)
        try:
            drv.put_back()
            wait(take5.WRITE_SETTLE)
            restored=drv.check_loaded(original)
        except Exception:
            restored=False
        if restored and cleaned:
            recovery.unlink()
    if not restored or not cleaned:
        fail("Audition interrupted: the original buffer is saved locally, but cleanup/restoration was not verified. Use Recover original sound before another audition.")
    if error:
        raise lib.LibraryError(str(error)+" The original edit buffer was restored.") from error
    return {"auditioned":p.name,"restored":True,"message":"Preview played; original edit buffer restored and verified."}


def audition(dest,body):
    guard(body,("key","phrase","velocity"))
    key=body["phrase"];vel=body["velocity"]
    if not isinstance(key,str) or key not in PHRASES or type(vel)!=int or not 1<=vel<=100:
        fail("Choose a supported test phrase and velocity from 1–100.")
    folder=location(dest);recovery=folder/"take5-recovery.json"
    if recovery.exists() or (folder/"take5-slot-recovery.json").exists():
        fail("Resolve pending Take 5 recovery before auditioning again.")
    cfg=read_json(folder/"take5.json")
    if not cfg:
        fail("Check the Take 5 connection and save its MIDI ports first.")
    p=get_sound(dest,body["key"])
    with device_for(cfg["input"],cfg["output"]) as (drv,pre):
        return audition_with_driver(drv,pre,p,PHRASES[key],vel,recovery,cfg["input"],cfg["output"])


def audition_slot(dest,body):
    guard(body,("bank","slot","phrase","velocity"))
    b,s=body["bank"],body["slot"]
    key,vel=body["phrase"],body["velocity"]
    if type(b) is not int or type(s) is not int or not 1<=b<=32 or not 1<=s<=16:
        fail("Choose a Take 5 bank and program.")
    if not isinstance(key,str) or key not in PHRASES or type(vel) is not int or not 1<=vel<=100:
        fail("Choose a supported test phrase and velocity from 1–100.")
    folder=location(dest);recovery=folder/"take5-recovery.json"
    if recovery.exists() or (folder/"take5-slot-recovery.json").exists():
        fail("Resolve pending Take 5 recovery before auditioning again.")
    cfg=configured_ports(dest,discover=True)
    with device_for(cfg["input"],cfg["output"],(b,s)) as (drv,pre):
        p=parse_dump(drv.read_program(b,s))
        if p.fmt!="program" or (p.bank,p.slot)!=(b,s) or drv.read_edit_buffer()!=pre.original_edit:
            fail("Could not verify the current slot and original edit buffer.")
        return audition_with_driver(drv,pre,p,PHRASES[key],vel,recovery,cfg["input"],cfg["output"])

def restore(dest,body):
    guard(body,("confirm",))
    if body["confirm"] is not True:
        fail("Confirm restoring the saved unsaved/edit-buffer sound.")
    path=location(dest)/"take5-recovery.json"
    record=read_json(path)
    if not record or record.get("schema")!=1:
        fail("No supported Take 5 recovery record found.")
    try:
        original=base64.b64decode(record["original"],validate=True)
        notes=record["notes"];ch=record["channel"]
        if (hashlib.sha256(original).hexdigest()!=record["sha256"] or not valid_edit(original)
            or type(ch)!=int or not 1<=ch<=16 or not isinstance(notes,list)
            or len(notes)>128 or any(type(n)!=int or not 0<=n<128 for n in notes)):
            fail("The recovery record is invalid. No MIDI data was sent.")
    except (KeyError,ValueError,TypeError):
        fail("The recovery record is invalid. No MIDI data was sent.")
    with device_for(record["input"],record["output"]) as (drv,pre):
        # Never send to a different channel than the interrupted audition.
        if drv.channel!=ch:
            fail("Take 5 MIDI channel changed. Restore its previous channel and retry recovery.")
        cleaned=cleanup(drv.dev,ch-1,notes)
        drv.dev.send(original)
        time.sleep(take5.WRITE_SETTLE)
        if not cleaned or not drv.check_loaded(original):
            fail("Recovery was not verified. Reconnect the same Take 5 and try again.")
        path.unlink()
    return {"restored":True,"message":"Original edit buffer restored and verified."}


def handle(dest,op,body):
    try:
        if op=="presets_midi_status":
            return status(dest)
        if op=="presets_midi_ports":
            guard(body,())
            return list_take5()
        if op=="presets_midi_check":
            return check(dest,body)
        if op=="presets_midi_slot_audition":
            return audition_slot(dest,body)
        if op=="presets_midi_audition":
            return audition(dest,body)
        if op=="presets_midi_restore":
            return restore(dest,body)
        fail("Unsupported MIDI operation.")
    except lib.LibraryError:
        raise
    except Exception as e:
        raise lib.LibraryError("Take 5 operation failed. Check USB, close other MIDI apps, and retry. If recovery is pending, recover first. "+str(e)) from e
