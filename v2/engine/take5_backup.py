"""Read-only Take 5 slot capture. V2-local, immutable, verified backup ZIPs.

No capture code can send edit dumps, notes, program changes or write commands.
Original bank/program bytes are retained, even for repeated or init sounds.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import uuid
import zipfile
import zlib

import preset_library as lib
import take5_preview as t5
from sm.patches.drivers import take5
from sm.patches.library import formats

ARCHIVE_RE = re.compile(r"Take5-(?:slot|bank|user)-\d{8}T\d{6}Z-[0-9a-f]{12}\.zip")
MAX_MANIFEST = 512 * 1024
MAX_ARCHIVE = 4 * 1024 * 1024
MAX_CATALOG = 50


def folder(dest):
    return t5.location(dest) / "backups" / "take5"


def addresses(scope, bank=None, slot=None):
    if scope == "user" and bank is None and slot is None:
        return [(b,s) for b in take5.USER_BANKS for s in range(1,17)]
    if type(bank) is int and bank in take5.ALL_BANKS:
        if scope == "bank" and slot is None:
            return [(bank,s) for s in range(1,17)]
        if scope == "slot" and type(slot) is int and 1<=slot<=16:
            return [(bank,slot)]
    t5.fail("Choose a valid Take 5 user/factory bank and slot, or all user banks.")


def parse_program(data,bank,slot):
    p=t5.parse_dump(data)
    if p.fmt!="program" or p.bank!=bank or p.slot!=slot:
        t5.fail(f"Wrong Take 5 program returned for {formats.place('take5',bank,slot)}.")
    return p


def valid_program(data,bank,slot):
    try:
        parse_program(data,bank,slot)
        return True
    except lib.LibraryError:
        return False


class ReadOnlyDevice:
    """Independent outbound gate: only inquiry, edit read, selected program reads."""
    key="take5"
    def __init__(self,raw,selected):
        self.raw=raw
        self.allowed={bytes(take5.req_program(b,s)):(b,s) for b,s in selected}
        self.identified=False

    def request(self,msg,test,timeout=2.0):
        raw=bytes(msg)
        if raw==bytes(take5.INQUIRY):
            result=self.raw.request(msg,lambda b:t5.identity(b) and test(b),timeout)
            self.identified=bool(result is not None and t5.identity(result))
            return result
        if not self.identified:
            t5.fail("Identify the Take 5 before requesting preset data.")
        if raw==bytes(take5.REQ_EDIT):
            predicate=t5.valid_edit
        elif raw in self.allowed:
            bank,slot=self.allowed[raw]
            predicate=lambda data:valid_program(data,bank,slot)
        else:
            t5.fail("Blocked unsupported Take 5 read request.")
        return self.raw.request(msg,lambda b:predicate(b) and test(b),timeout)

    def send(self,msg):
        t5.fail("Preset capture is read-only; all MIDI sends are blocked.")


@contextmanager
def read_device(i,o,selected):
    i,o=t5.port_pair(i,o)
    raw=None
    try:
        # Same V1 MIDI stack serialization as the proven audition operation.
        raw=t5.hub.Device("take5",i,o)
        dev=ReadOnlyDevice(raw,selected)
        drv=take5.Take5(dev)
        pre=drv.preflight()
        if not pre.ok or not t5.valid_edit(pre.original_edit):
            t5.fail(" ".join(text for _,text in pre.lines) or "Take 5 preflight failed.")
        yield drv,pre
    finally:
        if raw is not None:
            raw.close()


def bank_file(bank):
    return f"{'U' if bank<=16 else 'F'}{(bank-1)%16+1:02d}.syx"


def row(data,bank,slot):
    p=parse_program(data,bank,slot)
    return {"bank":bank,"slot":slot,"place":formats.place("take5",bank,slot),
            "name":p.name,"hash":p.sound_hash,"sha256":hashlib.sha256(data).hexdigest(),
            "file":bank_file(bank)}


def archive_path(dest,name):
    if not isinstance(name,str) or not ARCHIVE_RE.fullmatch(name):
        t5.fail("Choose an existing V2 Take 5 backup.")
    path=folder(dest)/name
    if path.is_symlink() or not path.is_file():
        t5.fail("Backup file not found in the local V2 folder.")
    return path


def selected_from_manifest(manifest):
    if not isinstance(manifest,dict) or manifest.get("schema")!=1 or manifest.get("instrument")!="take5":
        t5.fail("Unsupported Take 5 backup manifest.")
    selected=addresses(manifest.get("scope"),manifest.get("bank"),manifest.get("slot"))
    if manifest.get("count")!=len(selected) or not isinstance(manifest.get("rows"),list) or len(manifest["rows"])!=len(selected):
        t5.fail("Backup does not contain the complete requested slot set.")
    # Only well-formed, finite dates and bounded strings are accepted from disk.
    stamp=manifest.get("capturedAt")
    if not isinstance(stamp,str) or len(stamp)>40:
        t5.fail("Invalid backup capture time.")
    datetime.fromisoformat(stamp)
    if not isinstance(manifest.get("firmware"),str) or len(manifest["firmware"])>32:
        t5.fail("Invalid backup firmware metadata.")
    return selected


def verify_archive(path):
    """Read the archive back, check exact member names, limits and every slot/hash.
    Never extract or execute any contents; ZIP's CRC is checked on every read.
    """
    try:
        if path.stat().st_size>MAX_ARCHIVE:
            t5.fail("Take 5 backup exceeds its size limit.")
        with zipfile.ZipFile(path,"r") as z:
            infos=z.infolist()
            names=[x.filename for x in infos]
            if names.count("manifest.json")!=1 or len(infos)>33 or len(set(names))!=len(names):
                t5.fail("Invalid Take 5 backup ZIP members.")
            if z.getinfo("manifest.json").file_size>MAX_MANIFEST:
                t5.fail("Take 5 backup manifest exceeds its size limit.")
            m=json.loads(z.read("manifest.json"))
            selected=selected_from_manifest(m)
            expected={}
            for b,s in selected:
                expected.setdefault(bank_file(b),[]).append((b,s))
            if set(names)!={"manifest.json",*expected}:
                t5.fail("Take 5 backup ZIP does not contain the exact expected banks.")
            actual=[]
            for name,slots in expected.items():
                size=len(slots)*formats.T5_PROG_LEN
                if z.getinfo(name).file_size!=size:
                    t5.fail(f"Incomplete or invalid backup bank {name}.")
                data=z.read(name)
                for idx,(b,s) in enumerate(slots):
                    raw=data[idx*formats.T5_PROG_LEN:(idx+1)*formats.T5_PROG_LEN]
                    actual.append(row(raw,b,s))
            if actual!=m["rows"]:
                t5.fail("Take 5 backup bytes do not match the manifest or slot hashes.")
            return m
    except (OSError,ValueError,TypeError,KeyError,zipfile.BadZipFile,RuntimeError,zlib.error) as e:
        if isinstance(e,lib.LibraryError):
            raise
        raise lib.LibraryError("Take 5 backup could not be verified: "+str(e)) from e


def save_archive(dest,scope,bank,slot,records,firmware):
    selected=addresses(scope,bank,slot)
    if [(b,s) for b,s,_ in records]!=selected:
        t5.fail("The full requested Take 5 capture was not received; no backup published.")
    capture_time=datetime.now(timezone.utc)
    name=f"Take5-{scope}-{capture_time.strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:12]}.zip"
    directory=folder(dest)
    directory.mkdir(parents=True,exist_ok=True)
    path=directory/name
    manifest={"schema":1,"instrument":"take5","scope":scope,"bank":bank,"slot":slot,
              "capturedAt":capture_time.isoformat(),"firmware":firmware,"count":len(records),
              "rows":[row(data,b,s) for b,s,data in records]}
    by_bank={}
    for b,s,data in records:
        by_bank.setdefault(bank_file(b),bytearray()).extend(data)
    fd,temp=tempfile.mkstemp(prefix=".capture-",suffix=".partial",dir=directory)
    os.close(fd)
    temp=Path(temp)
    try:
        with zipfile.ZipFile(temp,"w",compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr("manifest.json",json.dumps(manifest,ensure_ascii=True,indent=2))
            for member,data in by_bank.items():
                z.writestr(member,bytes(data))
        with temp.open("r+b") as f:
            f.flush();os.fsync(f.fileno())
        verified=verify_archive(temp)
        if verified!=manifest:
            t5.fail("Backup did not verify after writing.")
        # Publish without overwriting: Windows rename refuses existing target;
        # POSIX hard-link also refuses it. Only a fully verified ZIP is visible.
        if os.name=="nt":
            os.rename(temp,path)
        else:
            os.link(temp,path)
        return path,verified
    finally:
        if temp.exists():
            temp.unlink()


def summary(name,m):
    return {"name":name,"scope":m["scope"],"bank":m["bank"],"slot":m["slot"],
            "count":m["count"],"capturedAt":m["capturedAt"],"firmware":m["firmware"]}


def comparison(dest,rows):
    """Read V2 snapshot only; a missing or unavailable index is not a mismatch."""
    if not dest.is_file():
        return [{**r,"inLibrary":None} for r in rows]
    try:
        with lib.read_snapshot(dest) as con:
            hashes={r[0] for r in con.execute("SELECT hash FROM patch WHERE synth='take5' AND kind='sound'")}
        return [{**r,"inLibrary":r["hash"] in hashes} for r in rows]
    except (sqlite3.Error,lib.LibraryError):
        return [{**r,"inLibrary":None} for r in rows]


def detail(dest,path,m):
    return {"capture":summary(path.name,m),"rows":comparison(dest,m["rows"]),
            "path":str(path),"folder":str(folder(dest))}


def catalog(dest):
    # List newest first; opening a capture performs full byte verification.
    directory=folder(dest)
    captures=[];invalid=[]
    for path in sorted(directory.glob("Take5-*.zip"),key=lambda p:p.name.split("-")[2] if len(p.name.split("-"))>2 else "",reverse=True):
        if ARCHIVE_RE.fullmatch(path.name) and not path.is_symlink() and path.is_file():
            try:
                if path.stat().st_size>MAX_ARCHIVE:
                    t5.fail("Backup exceeds its size limit.")
                with zipfile.ZipFile(path,"r") as z:
                    if z.getinfo("manifest.json").file_size>MAX_MANIFEST:
                        t5.fail("Backup manifest exceeds its size limit.")
                    m=json.loads(z.read("manifest.json"))
                    selected_from_manifest(m)
                    captures.append(summary(path.name,m))
            except (lib.LibraryError,OSError,ValueError,TypeError,KeyError,zipfile.BadZipFile,RuntimeError,zlib.error):
                invalid.append(path.name)
            if len(captures)+len(invalid)>=MAX_CATALOG:
                break
    captures.sort(key=lambda x:x["capturedAt"],reverse=True)
    return {"captures":captures,"invalid":invalid,"folder":str(directory)}


def capture(dest,body,progress=lambda _done,_total,_place:None):
    t5.guard(body,("scope","bank","slot"))
    selected=addresses(body["scope"],body["bank"],body["slot"])
    if (t5.location(dest)/"take5-recovery.json").exists():
        t5.fail("Recover the original edit buffer before reading presets.")
    cfg=t5.read_json(t5.location(dest)/"take5.json")
    if not cfg:
        t5.fail("Check the Take 5 connection and save its MIDI ports first.")
    records=[]
    with read_device(cfg["input"],cfg["output"],selected) as (drv,pre):
        for b,s in selected:
            where=formats.place("take5",b,s)
            progress(len(records),len(selected),where)
            message=drv.read_program(b,s)
            if message is None:
                t5.fail(f"No valid reply for {where}. Stopped after {len(records)} of {len(selected)} slots; no backup published. Check USB and SysEx settings and retry.")
            parse_program(message,b,s)
            records.append((b,s,message))
        # Reading stored presets must not alter the current edit buffer. Never
        # try to restore here: this operation's gate cannot send writes.
        final=drv.read_edit_buffer()
        if final!=pre.original_edit:
            t5.fail("The current edit buffer could not be verified unchanged. No backup published; no write commands were sent.")
    progress(len(records),len(selected),"Verifying backup")
    path,m=save_archive(dest,body["scope"],body["bank"],body["slot"],records,pre.os_version)
    return detail(dest,path,m)


def handle(dest,op,body=None,progress=lambda _done,_total,_place:None):
    if op=="presets_midi_catalog":
        return catalog(dest)
    if op=="presets_midi_backup_detail":
        if not isinstance(body,dict) or set(body)!={"name"}:
            t5.fail("Choose a saved backup.")
        path=archive_path(dest,body["name"])
        return detail(dest,path,verify_archive(path))
    if op=="presets_midi_capture":
        return capture(dest,body,progress)
    t5.fail("Unsupported Take 5 backup operation.")
