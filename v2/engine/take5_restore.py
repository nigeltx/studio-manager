"""Explicit, journaled Take 5 stored-program restore from verified V2 archives.

Never send factory writes, unknown bytes or notes. Restore an edit buffer only
when it matches the just-verified stored sound, using the saved original. Preview is
read-only; its rollback ZIP is verified locally and on the Drive sync mount.
The journal survives application interruption. Recovery is another explicit
read/preview/confirm cycle, limited to slots from the interrupted transaction.
"""
from __future__ import annotations

import base64
from contextlib import contextmanager
import hashlib
import io
import time
import uuid
import zipfile

import preset_library as lib
import take5_backup as backup
import take5_preview as t5
from sm.patches.drivers import take5
from sm.patches.library import formats, take5send
from sm.patches.library import take5 as t5_data

PLAN_TTL = 900
STORE_SETTLE = 1.0
READ_RETRY_DELAYS = (0.4, 0.8)


def plan_path(dest):
    return t5.location(dest)/"take5-slot-plan.json"


def journal_path(dest):
    return t5.location(dest)/"take5-slot-recovery.json"


def edit_path(dest):
    return t5.location(dest)/"take5-recovery.json"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def archive(dest,name,expected=None):
    """Verify a single immutable in-memory byte sequence, not two reads."""
    path=backup.archive_path(dest,name)
    with path.open("rb") as f:
        data=f.read(backup.MAX_ARCHIVE+1)
    digest=sha(data)
    if expected is not None and digest!=expected:
        t5.fail("The selected backup changed. Create a new restore preview.")
    manifest=backup.verify_archive(data)
    records={}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        offsets={}
        members={}
        for row in manifest["rows"]:
            member=row["file"]
            offset=offsets.get(member,0)
            if member not in members:
                members[member]=z.read(member)
            msg=members[member][offset:offset+formats.T5_PROG_LEN]
            offsets[member]=offset+formats.T5_PROG_LEN
            records[row["bank"],row["slot"]]=msg
    return path,digest,manifest,records


def snapshot_ref(dest,ref):
    if not isinstance(ref,dict) or set(ref)!={"name","sha256"} or not isinstance(ref["sha256"],str) or len(ref["sha256"])!=64:
        t5.fail("Invalid restore archive reference.")
    return archive(dest,ref["name"],ref["sha256"])


def valid_user(bank,slot):
    return type(bank) is int and 1<=bank<=16 and type(slot) is int and 1<=slot<=16


def mapping_for(scope,sb,ss,db,ds,source):
    if scope=="slot" and valid_user(db,ds) and type(sb) is int and type(ss) is int and (sb,ss) in source:
        return [[sb,ss,db,ds]]
    if scope=="bank" and valid_user(db,1) and type(sb) is int and ss is None and ds is None and all((sb,s) in source for s in range(1,17)):
        return [[sb,s,db,s] for s in range(1,17)]
    t5.fail("Select a saved preset or complete saved bank, and a user destination U1–U16. Factory destinations are not supported.")


def validate_mapping(mapping,source,targets):
    if not isinstance(mapping,list) or len(mapping)>16:
        t5.fail("Invalid restore slot mapping.")
    used=set()
    for row in mapping:
        if not isinstance(row,list) or len(row)!=4 or any(type(v) is not int for v in row):
            t5.fail("Invalid restore slot mapping.")
        sb,ss,b,s=row
        if not valid_user(b,s) or (b,s) not in targets or (sb,ss) not in source or (b,s) in used:
            t5.fail("Invalid, duplicate or factory restore destination.")
        used.add((b,s))
    return mapping


def program_matches(actual, expected, b, s):
    """Validate both addresses and compare all 4096 program bytes (not wire padding)."""
    try:
        backup.parse_program(actual,b,s)
        backup.parse_program(expected,b,s)
        return t5_data.data_of(actual)==t5_data.data_of(expected)
    except (lib.LibraryError,ValueError,TypeError):
        return False


def edit_matches(actual, expected):
    return (t5.valid_edit(actual) and t5.valid_edit(expected)
            and t5_data.data_of(actual)==t5_data.data_of(expected))


def records_match(actual, expected):
    return actual.keys()==expected.keys() and all(program_matches(actual[b,s],data,b,s) for (b,s),data in expected.items())


def readback(drv,b,s,expected,first=None,*,already_read=False):
    """Never repeat a stored write. Allow slow devices time to settle using reads only."""
    actual=first if already_read else drv.read_program(b,s)
    for delay in READ_RETRY_DELAYS:
        if program_matches(actual,expected,b,s):
            break
        time.sleep(delay)
        actual=drv.read_program(b,s)
    return actual


def stored_failure(actual,old,new,b,s):
    where=formats.place("take5",b,s)
    if actual is None:
        return f"{where}: the Take 5 did not return a valid stored-program readback after the write and read-only retries."
    if program_matches(actual,old,b,s):
        return f"{where}: the original preset is still stored; the Take 5 did not accept the write. Check its SysEx settings and leave its panel out of menus."
    try:
        got=backup.parse_program(actual,b,s)
        want=backup.parse_program(new,b,s)
        differing=sum(a!=v for a,v in zip(t5_data.data_of(actual),t5_data.data_of(new)))
        return f"{where}: stored readback differs from the incoming preset ({differing} of 4096 bytes; expected '{want.name}', read '{got.name}')."
    except lib.LibraryError:
        return f"{where}: invalid stored-program response."

class WriteGate(backup.ReadOnlyDevice):
    """One exact write per explicitly armed user slot, after a matching read.

    The V1 send helper itself reads before writing. The gate independently binds
    that read and exact outbound message to the verified preview. The only
    permitted edit write is the exact original edit after a verified stored
    write has replaced it with that exact incoming sound. No notes or other
    channel messages may leave this gate.
    """
    def __init__(self,raw,selected):
        super().__init__(raw,selected)
        self.arm_data=None
        self.seen=False
        self.original_edit=None
        self.last_edit=None
        self.last_program=None
        self.last_write=None

    def arm(self,b,s,before,desired):
        if self.arm_data is not None or not self.identified or not valid_user(b,s) or bytes(take5.req_program(b,s)) not in self.allowed:
            t5.fail("Blocked unplanned Take 5 write.")
        backup.parse_program(before,b,s)
        backup.parse_program(desired,b,s)
        self.arm_data=(b,s,before,desired)
        self.seen=False

    def request(self,msg,test,timeout=2.0):
        answer=super().request(msg,test,timeout)
        request=bytes(msg)
        if request==bytes(take5.REQ_EDIT):
            self.last_edit=answer
            if self.original_edit is None and t5.valid_edit(answer):
                self.original_edit=answer
        elif request in self.allowed:
            self.last_program=answer
        if self.arm_data and request==bytes(take5.req_program(*self.arm_data[:2])):
            b,s,before,_=self.arm_data
            self.seen=program_matches(answer,before,b,s)
        return answer

    def send(self,msg):
        if not self.arm_data or not self.seen or not self.identified or bytes(msg)!=self.arm_data[3]:
            t5.fail("Blocked unplanned Take 5 write or destination changed since preview.")
        self.arm_data=None
        self.seen=False
        self.last_write=None
        self.raw.send(bytes(msg))
        self.last_write=bytes(msg)

    def restore_original_edit(self,b,s,stored,original):
        # Called only after live readback. The device gate independently proves
        # the exact stored write, exact incoming edit and captured original.
        if (not self.identified or self.arm_data is not None or self.last_write!=stored
                or original!=self.original_edit or not t5.valid_edit(original)
                or not program_matches(self.last_program,stored,b,s)
                or not edit_matches(self.last_edit,take5.edit_from(stored))):
            t5.fail("Blocked unplanned Take 5 edit-buffer restore.")
        self.raw.send(original)
        # No second automatic edit send, even if confirmation fails.
        self.last_write=None


def ensure_original_edit(drv,pre,b,s,stored):
    current=drv.read_edit_buffer()
    if edit_matches(current,pre.original_edit):
        return
    # A write to the front-panel-selected program may load that stored sound.
    # Only restore automatically if both exact incoming sound and stored slot
    # have verified; an unrelated edit or missing reply stops the transaction.
    if edit_matches(current,take5.edit_from(stored)):
        try:
            drv.dev.restore_original_edit(b,s,stored,pre.original_edit)
            time.sleep(STORE_SETTLE)
            if edit_matches(drv.read_edit_buffer(),pre.original_edit):
                return
        except Exception as e:
            raise lib.LibraryError(f"{formats.place('take5',b,s)}: stored preset verified, but restoring the saved original edit buffer failed. Recover original sound first. {e}") from e
        t5.fail(f"{formats.place('take5',b,s)}: stored preset verified, but the saved original edit buffer could not be restored. Recover original sound first.")
    if current is None:
        t5.fail(f"{formats.place('take5',b,s)}: stored preset verified, but the Take 5 did not return its edit buffer. Recover original sound first.")
    t5.fail(f"{formats.place('take5',b,s)}: stored preset verified, but an unexpected edit-buffer change was detected. Recover original sound first.")


@contextmanager
def device_for(cfg,selected):
    i,o=t5.port_pair(cfg["input"],cfg["output"])
    raw=None
    try:
        raw=t5.hub.Device("take5",i,o)
        drv=take5.Take5(WriteGate(raw,selected))
        pre=drv.preflight()
        if not pre.ok or not t5.valid_edit(pre.original_edit):
            t5.fail("Take 5 identity and edit buffer could not be verified.")
        yield drv,pre
    finally:
        if raw is not None:
            raw.close()


def configured(dest, *, discover=False):
    if edit_path(dest).exists():
        t5.fail("Recover the original edit buffer before restoring stored presets.")
    return t5.configured_ports(dest,discover=discover)


def read_records(drv,selected,progress):
    records={}
    for b,s in selected:
        progress(len(records),len(selected),"Reading "+formats.place("take5",b,s))
        msg=drv.read_program(b,s)
        backup.parse_program(msg,b,s)
        records[b,s]=msg
    return records


def read_journal(dest):
    j=t5.read_json(journal_path(dest))
    if j is None:
        return None
    if j.get("schema")!=1 or not isinstance(j.get("plan"),dict) or not isinstance(j.get("attempted"),list):
        t5.fail("Stored-preset recovery record is invalid. No restore is permitted.")
    p=j["plan"]
    if p.get("mode")!="restore" or not isinstance(p.get("token"),str) or len(p["token"])!=32:
        t5.fail("Stored-preset recovery record is invalid.")
    # Rebuild allowed mapping from verified archive bytes, never trust a
    # journal-provided address without validating it.
    _,_,before_manifest,before=snapshot_ref(dest,p["before"])
    # Recovery must remain possible even if the original incoming archive
    # disappeared; only the verified rollback archive is needed.
    allowed=validate_mapping(p["mapping"],{(b,s) for b in range(1,33) for s in range(1,17)},before)
    if p["scope"]!=before_manifest["scope"] or p["bank"]!=before_manifest["bank"] or p["slot"]!=before_manifest["slot"]:
        t5.fail("Recovery backup does not match the recorded destination.")
    expected=[[b,s] for _,_,b,s in allowed]
    attempted=j["attempted"]
    if (len(attempted)>len(expected) or any(not isinstance(v,list) or len(v)!=2 or not valid_user(*v) or v not in expected for v in attempted)
        or len({tuple(v) for v in attempted})!=len(attempted)):
        t5.fail("Invalid attempted-slot list in recovery record.")
    return j


def status(dest):
    # Viewing status never opens a device or validates a large archive.
    path=journal_path(dest)
    if not path.exists():
        return {"pending":False,"rollbackName":None,"attempted":0,"lastResult":t5.last_slot_result(dest),"lastFailure":None}
    j=t5.read_json(path)
    if not j or not isinstance(j.get("plan"),dict) or not isinstance(j.get("attempted"),list):
        t5.fail("Stored-preset recovery record is unreadable. No restore is permitted.")
    return {"pending":True,"rollbackName":j["plan"].get("before",{}).get("name"),"attempted":len(j["attempted"]),
            "lastResult":t5.last_slot_result(dest),"lastFailure":j.get("lastFailure")}


def arrangement(spec):
    """Canonical user-only arrangement; destination first for move."""
    if not isinstance(spec,dict) or set(spec)!={"action","source","target"}:
        t5.fail("Invalid preset arrangement.")
    action=spec["action"]
    src=spec["source"];dst=spec["target"]
    if not isinstance(src,list) or len(src)!=2 or not valid_user(*src):
        t5.fail("Choose a user preset.")
    if action=="delete" and dst is None:
        return "slot",src[0],src[1],[src+src]
    if action not in ("swap","move") or not isinstance(dst,list) or len(dst)!=2 or not valid_user(*dst) or dst==src:
        t5.fail("Choose two different user presets.")
    a,b=sorted((src,dst))
    return "pair",[a[0],b[0]],[a[1],b[1]],[src+dst,dst+src]


def basic_program(b,s):
    """Existing V1 editor's stock Basic Program; never infer init from a name or slot."""
    raw=t5_data.init_data()
    if sha(raw)!= "78010f9ab56b45a7783ca8a138a96b77f50dce1708bf6bf00629f24699cb4a88":
        t5.fail("The bundled Take 5 Basic Program did not verify.")
    result=t5_data.message(raw,formats.T5_PROGRAM,b,s)
    if backup.parse_program(result,b,s).name.strip().casefold()!="basic program":
        t5.fail("The bundled Basic Program could not be validated.")
    return result


def desired_for(p,source,before):
    mapping=validate_mapping(p["mapping"],source,before)
    desired={(b,s):take5.program_to(source[sb,ss],b,s) for sb,ss,b,s in mapping}
    if "arrange" in p:
        scope,bank,slot,canonical=arrangement(p["arrange"])
        if p["mode"]!="restore" or p["source"]!=p["before"] or (scope,bank,slot,canonical)!=(p["scope"],p["bank"],p["slot"],mapping) or before!=source:
            t5.fail("Preset arrangement no longer matches its rollback archive.")
        a=p["arrange"]
        if a["action"] in ("move","delete"):
            b,s=a["source"]
            desired[b,s]=basic_program(b,s)
    return desired


def describe(p,source,before):
    rows=[]
    desired=desired_for(p,source,before)
    for sb,ss,b,s in p["mapping"]:
        old=before[b,s]
        new=desired[b,s]
        rows.append({"source":formats.place("take5",sb,ss),"destination":formats.place("take5",b,s),
                     "current":backup.parse_program(old,b,s).name,"incoming":backup.parse_program(new,b,s).name,
                     "changed":not program_matches(old,new,b,s)})
    return {"token":p["token"],"mode":p["mode"],"rows":rows,"changed":sum(r["changed"] for r in rows),
            "rollbackName":p["before"]["name"],"expires":p["expires"],"firmware":p["firmware"]}


def make_preview(dest,cfg,source_name,source_sha,manifest,source,scope,bank,slot,mapping,mode,journal_token,progress):
    selected=backup.addresses(scope,bank,slot)
    if any(not valid_user(b,s) for b,s in selected):
        t5.fail("Factory preset writes are blocked.")
    validate_mapping(mapping,source,set(selected))
    with device_for(cfg,selected) as (drv,pre):
        if pre.os_version!=manifest["firmware"]:
            t5.fail("Backup firmware differs from the connected Take 5. Restore is blocked in this preview.")
        before=read_records(drv,selected,progress)
        if not edit_matches(drv.read_edit_buffer(),pre.original_edit):
            t5.fail("The edit buffer changed during the preview. Leave the Take 5 idle and retry.")
    return save_preview(dest,cfg,source_name,source_sha,source,scope,bank,slot,mapping,mode,journal_token,progress,selected,before,pre.os_version)


def save_preview(dest,cfg,source_name,source_sha,source,scope,bank,slot,mapping,mode,journal_token,progress,selected,before,firmware,arrange=None):
    progress(len(selected),len(selected),"Saving verified rollback backup")
    path,_=backup.save_archive(dest,scope,bank,slot,[(b,s,before[b,s]) for b,s in selected],firmware)
    # A failed Drive copy blocks the destructive operation. The local ZIP is
    # safe and will appear in the existing backup catalog.
    try:
        backup.drive.copy_verified(dest,path,backup.verify_archive,backup.MAX_ARCHIVE)
    except (OSError,lib.LibraryError) as e:
        t5.fail("Rollback saved locally, but the Drive-folder copy could not verify. No presets were written. "+str(e))
    _,digest=backup.drive.digest(path,backup.MAX_ARCHIVE)
    p={"schema":1,"token":uuid.uuid4().hex,"mode":mode,"source":{"name":source_name,"sha256":source_sha},
       "before":{"name":path.name,"sha256":digest},"scope":scope,"bank":bank,"slot":slot,"mapping":mapping,
       "ports":cfg,"firmware":firmware,"expires":time.time()+PLAN_TTL,"journalToken":journal_token}
    if arrange is not None:
        p["arrange"]=arrange
        p["source"]=p["before"]
        source=before
    result=describe(p,source,before)
    t5.atomic_json(plan_path(dest),p)
    return result


def preview(dest,body,progress):
    t5.guard(body,("name","scope","sourceBank","sourceSlot","targetBank","targetSlot"))
    if journal_path(dest).exists():
        t5.fail("Resolve the interrupted stored-preset restore before starting another restore.")
    plan_path(dest).unlink(missing_ok=True)
    _,digest,m,source=archive(dest,body["name"])
    scope=body["scope"];bank=body["targetBank"];slot=body["targetSlot"]
    mapping=mapping_for(scope,body["sourceBank"],body["sourceSlot"],bank,slot,source)
    # Fresh Drive preflight before opening MIDI; the rollback copy is still
    # verified and rechecked before any write. Never rely on cached UI status.
    backup.drive.target(dest)
    cfg=configured(dest,discover=True)
    return make_preview(dest,cfg,body["name"],digest,m,source,scope,bank,slot,mapping,"restore",None,progress)


def arrange_preview(dest,body,progress):
    t5.guard(body,("action","source","target"))
    if journal_path(dest).exists():
        t5.fail("Resolve the interrupted stored-preset restore before arranging presets.")
    spec={k:body[k] for k in ("action","source","target")}
    scope,bank,slot,mapping=arrangement(spec)
    plan_path(dest).unlink(missing_ok=True)
    selected=backup.addresses(scope,bank,slot)
    # Check stock init and Drive availability before opening hardware.
    if spec["action"] in ("move","delete"):
        basic_program(*spec["source"])
    backup.drive.target(dest)
    cfg=configured(dest,discover=True)
    with device_for(cfg,selected) as (drv,pre):
        before=read_records(drv,selected,progress)
        if not edit_matches(drv.read_edit_buffer(),pre.original_edit):
            t5.fail("The edit buffer changed during the preview. Leave the Take 5 idle and retry.")
    return save_preview(dest,cfg,None,None,before,scope,bank,slot,mapping,"restore",None,progress,selected,before,pre.os_version,arrange=spec)


def recovery_preview(dest,body,progress):
    t5.guard(body,())
    backup.drive.target(dest)
    cfg=configured(dest)
    j=read_journal(dest)
    if j is None:
        t5.fail("No interrupted stored-preset restore to recover.")
    p=j["plan"]
    if cfg!=p["ports"]:
        t5.fail("Reconnect the original Take 5 MIDI ports before recovery.")
    plan_path(dest).unlink(missing_ok=True)
    path,digest,m,source=snapshot_ref(dest,p["before"])
    mapping=[[b,s,b,s] for b,s in j["attempted"]]
    return make_preview(dest,cfg,path.name,digest,m,source,p["scope"],p["bank"],p["slot"],mapping,"recovery",p["token"],progress)


def store_original_edit(dest,pre,cfg,drv):
    data=pre.original_edit
    t5.atomic_json(edit_path(dest),{"schema":1,**cfg,"channel":drv.channel,"sha256":sha(data),
        "original":base64.b64encode(data).decode("ascii"),"notes":[],"savedAt":time.time()})


def apply(dest,body,progress):
    t5.guard(body,("token","confirm"))
    p=t5.read_json(plan_path(dest))
    if body["confirm"] is not True or not p or p.get("schema")!=1 or not isinstance(body["token"],str) or p.get("token")!=body["token"]:
        t5.fail("Create a restore preview and explicitly confirm the named destinations.")
    if not isinstance(p.get("expires"),(int,float)) or time.time()>p["expires"]:
        t5.fail("The restore preview expired. Preview again; no presets were written.")
    cfg=configured(dest)
    if p.get("ports")!=cfg or p.get("mode") not in ("restore","recovery"):
        t5.fail("Restore preview does not match the saved device. Preview again.")
    j=read_journal(dest)
    if p["mode"]=="restore" and j is not None or p["mode"]=="recovery" and (j is None or j["plan"]["token"]!=p["journalToken"]):
        t5.fail("Stored-preset recovery state changed. Preview again.")
    _,_,m,source=snapshot_ref(dest,p["source"])
    path,before_digest,bm,before=snapshot_ref(dest,p["before"])
    selected=backup.addresses(p["scope"],p["bank"],p["slot"])
    if bm["firmware"]!=m["firmware"] or p["firmware"]!=m["firmware"] or list(before)!=selected or any(not valid_user(b,s) for b,s in selected):
        t5.fail("Restore preview archives do not match the selected user destination.")
    mapping=validate_mapping(p["mapping"],source,before)
    if p["mode"]=="recovery" and (p["source"]!=j["plan"]["before"] or mapping!=[[b,s,b,s] for b,s in j["attempted"]]):
        t5.fail("Recovery plan does not match the original attempted destinations.")
    if backup.drive.digest(backup.drive.target(dest)/path.name,backup.MAX_ARCHIVE)[1]!=before_digest:
        t5.fail("The rollback copy on the Drive folder no longer matches. Preview again.")
    desired=desired_for(p,source,before)
    writes=[(b,s,before[b,s],desired[b,s]) for _,_,b,s in mapping if not program_matches(before[b,s],desired[b,s],b,s)]
    # Re-read the entire target before any MIDI write. A stale preview never
    # overwrites a newer sound, even in a slot not yet reached by the loop.
    with device_for(cfg,selected) as (drv,pre):
        if pre.os_version!=p["firmware"]:
            t5.fail("Take 5 firmware changed. Create a new preview.")
        live=read_records(drv,selected,progress)
        if not records_match(live,before) or not edit_matches(drv.read_edit_buffer(),pre.original_edit):
            t5.fail("The destination changed after preview or the edit buffer changed during recheck. No presets were written; preview again.")
        # Consume the single-use confirmation before any stored-program send.
        # Interrupted operations must get a fresh recovery preview.
        plan_path(dest).unlink()
        expected = dict(live)
        verified = dict(live)
        if writes:
            if j is None:
                j={"schema":1,"plan":p,"attempted":[]}
                t5.atomic_json(journal_path(dest),j)
            store_original_edit(dest,pre,cfg,drv)
            completed=0
            try:
                for b,s,old,new in writes:
                    where=formats.place("take5",b,s)
                    progress(completed,len(writes),"Writing and verifying "+where)
                    # Mark intent before the send: a power loss leaves a record
                    # even if the write reached the synth without an ACK.
                    if p["mode"]=="restore":
                        j["attempted"].append([b,s])
                        t5.atomic_json(journal_path(dest),j)
                    drv.dev.arm(b,s,old,new)
                    if (b,s)==(16,16):
                        # V1 helper refuses U16-16; use the same guarded
                        # pre-read and exact send, with the same settle time.
                        if not program_matches(drv.read_program(b,s),old,b,s):
                            t5.fail("Destination changed during restore.")
                        drv.dev.send(new)
                        time.sleep(STORE_SETTLE)
                        after=drv.read_program(b,s)
                    else:
                        result=take5send.send_program(drv,b,s,new,settle=STORE_SETTLE)
                        after=result["read"]
                    after=readback(drv,b,s,new,after,already_read=True)
                    if not program_matches(after,new,b,s):
                        t5.fail(stored_failure(after,old,new,b,s))
                    # Stored bytes are verified. A known panel reload can be
                    # safely undone using the saved edit; never ignore edits.
                    ensure_original_edit(drv,pre,b,s,new)
                    expected[b,s]=new
                    completed+=1
                # Independent read-only pass of every selected destination.
                verified={}
                for b,s in selected:
                    progress(len(verified),len(selected),"Final readback "+formats.place("take5",b,s))
                    actual=readback(drv,b,s,expected[b,s])
                    if not program_matches(actual,expected[b,s],b,s):
                        t5.fail("Final destination readback did not match at "+formats.place("take5",b,s)+".")
                    verified[b,s]=actual
                if not edit_matches(drv.read_edit_buffer(),pre.original_edit):
                    t5.fail("Final original edit-buffer verification failed. Recover original sound first.")
            except Exception as e:
                message="Restore stopped after "+str(completed)+" of "+str(len(writes))+" writes verified. Do not retry blindly; use Recover interrupted restore. "+str(e)
                # The original journal stays authoritative even on a recovery
                # attempt. Persist the specific failure for the next launch.
                if j is not None:
                    j["lastFailure"]=message[:1500]
                    try:
                        t5.atomic_json(journal_path(dest),j)
                    except OSError:
                        pass
                raise lib.LibraryError(message) from e
            finally:
                try:
                    if edit_matches(drv.read_edit_buffer(),pre.original_edit):
                        edit_path(dest).unlink(missing_ok=True)
                except Exception:
                    pass
            if edit_path(dest).exists():
                t5.fail("The original edit buffer could not be confirmed. Recover it, then recover the interrupted stored-preset restore.")
        # Save a durable successful receipt before retiring the journal. If
        # persistence fails, retain the recovery journal rather than implying
        # completion. For no-write recovery the initial live reread verified
        # every attempted slot already matched the original backup.
        message = ("Recovery verified." if p["mode"]=="recovery" else "Preset arrangement verified." if "arrange" in p else "Restore verified.")+" "+str(len(writes))+" written; "+str(len(mapping)-len(writes))+" already identical."
        operation="recovery" if p["mode"]=="recovery" else p.get("arrange",{}).get("action","restore")
        receipt={"schema":1,"operation":operation,"verifiedAt":time.time(),"changed":len(writes),
                 "unchanged":len(mapping)-len(writes),"rollbackName":j["plan"]["before"]["name"] if operation=="recovery" and j is not None else p["before"]["name"],
                 "message":message,"rows":[{"place":formats.place("take5",b,s),"name":backup.parse_program(verified[b,s],b,s).name} for _,_,b,s in mapping]}
        t5.atomic_json(t5.location(dest)/"take5-slot-result.json",receipt)
        journal_path(dest).unlink(missing_ok=True)
        plan_path(dest).unlink(missing_ok=True)
    # Only after the original transaction has fully verified and cleared its
    # recovery journal. A display-history error must not turn a verified
    # hardware write into a failed or retryable restore.
    try:
        from bank_workspace import record_restore
        record_restore(dest, verified)
    except (OSError, ValueError, lib.LibraryError) as e:
        message += " Bank display history could not be saved; read the destination again."
    return {"changed":len(writes),"unchanged":len(mapping)-len(writes),"rollbackName":p["before"]["name"],"message":message}


def handle(dest,op,body=None,progress=lambda *_:None):
    if op=="presets_midi_slot_restore_status":
        return status(dest)
    if op=="presets_midi_slot_arrange_preview":
        return arrange_preview(dest,body,progress)
    if op=="presets_midi_slot_restore_preview":
        return preview(dest,body,progress)
    if op=="presets_midi_slot_recovery_preview":
        return recovery_preview(dest,body,progress)
    if op=="presets_midi_slot_restore_apply":
        return apply(dest,body,progress)
    t5.fail("Unsupported Take 5 stored-preset restore operation.")
