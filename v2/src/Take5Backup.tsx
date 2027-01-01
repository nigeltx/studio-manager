import {useEffect,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {listen} from "@tauri-apps/api/event";
import type {Address} from "./BankWorkspace";
import {Take5Restore} from "./Take5Restore";
import {AlertTriangle,Archive,Database,FolderOpen,HardDriveDownload,RefreshCw,ShieldCheck} from "lucide-react";

type Scope="slot"|"bank"|"user";
type Capture={name:string;count:number;capturedAt:string;firmware:string}&({scope:Scope;bank:number|null;slot:number|null}|{scope:"pair";bank:number[];slot:number[]});
type Slot={bank:number;slot:number;place:string;name:string;hash:string;sha256:string;file:string;inLibrary:boolean|null};
type Delivery={state:string;message:string;path:string|null};
type Drive={available:boolean;folder:string|null;exists:boolean;message:string};
type Detail={capture:Capture;rows:Slot[];path:string;folder:string;delivery:Delivery};
type Catalog={captures:Capture[];invalid:string[];folder:string;drive:Drive;localCount:number};
type SyncResult={copied:number;already:number;failed:{name:string;error:string}[]};
type Progress={done:number;total:number;place:string};
type Request=<T>(op:string,body?:object)=>Promise<T>;
type Perform=(op:string,work:()=>Promise<void>,onError?:(message:string)=>void)=>Promise<void>;
const seq=(n:number)=>Array.from({length:n},(_,i)=>i+1);
const bankName=(b:number)=>b<=16?"U"+b:"F"+(b-16);
const title=(c:Capture)=>c.scope==="pair"?"Two-slot rollback":c.scope==="user"?"All user banks":c.scope==="bank"?bankName(c.bank!)+" bank":bankName(c.bank!)+"-"+String(c.slot).padStart(2,"0");
const stamp=(s:string)=>new Date(s).toLocaleString();

export function Take5Backup({initialAddress,restoreTarget,request,perform,busy,onRead,slotPending,editPending,onRestoreChanged,onSetup,onRecovery}:{initialAddress?:Address;restoreTarget?:Address;request:Request;perform:Perform;busy:string;onRead:()=>Promise<void>;slotPending:boolean;editPending:boolean;onRestoreChanged:()=>Promise<void>;onSetup:()=>void;onRecovery:()=>void}){
  const [bank,setBank]=useState(initialAddress?.bank??1);
  const [slot,setSlot]=useState(initialAddress?.slot??1);
  const [catalog,setCatalog]=useState<Catalog|null>(null);
  const [detail,setDetail]=useState<Detail|null>(null);
  const [viewBank,setViewBank]=useState<number>(1);
  const [progress,setProgress]=useState<Progress|null>(null);
  const [saved,setSaved]=useState(false);
  const [readError,setReadError]=useState("");
  const [syncResult,setSyncResult]=useState<SyncResult|null>(null);
  async function show(name:string){
    const next=await request<Detail>("backup_detail",{name});
    setDetail(next);setViewBank(next.rows[0]?.bank??1);
  }
  async function refresh(latest=false) {
    const result=await request<Catalog>("catalog");
    setCatalog(result);
    if(latest&&result.captures[0])await show(result.captures[0].name);
  }
  useEffect(()=>{void perform("Checking saved backups…",()=>refresh(true))},[]);
  const sync=()=>{setSyncResult(null);setSaved(false);void perform("Copying local backups to Drive…",async()=>{
    const result=await request<SyncResult>("backup_sync");
    setSyncResult(result);await refresh(!detail);
    if(detail)await show(detail.capture.name);
  })};
  const read=(scope:Scope)=>{
    if(busy)return;
    // The adjacent consent text makes each explicit read its own studio-closed
    // acknowledgement; the engine still checks V1 and verifies the device.
    const total=scope==="user"?256:scope==="bank"?16:1;
    setReadError("");setSaved(false);setSyncResult(null);setProgress({done:0,total,place:"Checking connection"});
    void perform(scope==="user"?"Backing up all 256 user slots…":scope==="bank"?"Reading bank "+bankName(bank)+"…":"Reading "+bankName(bank)+"-"+String(slot).padStart(2,"0")+"…",async()=>{
      let unlisten:(()=>void|Promise<void>)|undefined;
      // Native events carry actual completed counts, not estimated progress.
      try{unlisten=await listen<Progress>("take5-read-progress",event=>setProgress(event.payload))}catch{/* Progress event unavailable; result still verified. */}
      try{
        const next=await request<Detail>("capture",{closed:true,scope,bank:scope==="user"?null:bank,slot:scope==="slot"?slot:null});
        setDetail(next);setViewBank(scope==="user"?1:bank);setSaved(true);
        await onRead();
        await refresh();
      }finally{try{await unlisten?.()}catch{}setProgress(null)}
    },setReadError);
  };
  const rows=detail?.rows.filter(r=>r.bank===viewBank)??[];
  const banks=[...new Set(detail?.rows.map(r=>r.bank)??[])];
  const countLibrary=detail?.rows.filter(r=>r.inLibrary===true).length??0;
  const comparisonAvailable=detail?.rows.some(r=>r.inLibrary!==null);
  return <div className="take5-capture">
    <section className="capture-card">
      <div className="capture-head"><div><h3>Read from Take 5</h3><p className="small-note">Read any user or factory slot without changing the synth. Every successful read saves a verified backup and copies it to Studio Drive when available.</p></div><ShieldCheck size={23}/></div>
      <p className="small-note" id="capture-ack">Close V1 and other MIDI apps, and leave the Take 5 idle. Clicking a read or backup button confirms this. The connection is checked automatically.</p>
      <div className="capture-selectors">
        <label>Bank<select aria-label="Take 5 read bank" disabled={!!busy} value={bank} onChange={e=>setBank(Number(e.target.value))}><optgroup label="User banks">{seq(16).map(b=><option key={b} value={b}>{bankName(b)}</option>)}</optgroup><optgroup label="Factory banks (read only)">{seq(16).map(b=><option key={b+16} value={b+16}>{bankName(b+16)}</option>)}</optgroup></select></label>
        <label>Slot<select aria-label="Take 5 read slot" disabled={!!busy} value={slot} onChange={e=>setSlot(Number(e.target.value))}>{seq(16).map(s=><option key={s} value={s}>{String(s).padStart(2,"0")}</option>)}</select></label>
        <button className="midi-secondary" aria-describedby="capture-ack" disabled={!!busy} onClick={()=>read("slot")}>Read slot</button>
        <button className="midi-secondary" aria-describedby="capture-ack" disabled={!!busy} onClick={()=>read("bank")}>Read bank</button>
      </div>
      <div className="capture-full"><div><b>Full user backup</b><small>U1–U16 · 256 slots · may take several minutes</small></div><button className="action-primary" aria-describedby="capture-ack" disabled={!!busy} onClick={()=>read("user")}><HardDriveDownload size={16}/> Back up all user banks</button></div>
      {editPending&&<div className="midi-warning"><AlertTriangle size={17}/><div>Recover the saved original sound before reading. <button className="midi-secondary" disabled={!!busy} onClick={onRecovery}>Review recovery</button></div></div>}
      {readError&&<div className="midi-warning" role="alert"><AlertTriangle size={17}/><div>{readError}{/MIDI (?:input|output|port|pair)|connection|USB MIDI/i.test(readError)&&<div><button className="midi-secondary" disabled={!!busy} onClick={onSetup}>Open MIDI setup</button></div>}</div></div>}
      {saved&&detail&&<div className={detail.delivery.state==="copied"?"midi-result":"midi-warning"} role="status"><Archive size={17}/><div><b>{detail.capture.count===1?detail.rows[0].place+" · "+detail.rows[0].name:detail.capture.count+" presets captured"}</b><p>{detail.delivery.message}</p></div></div>}
      {progress&&<div className="capture-progress" role="status"><b>{progress.done} of {progress.total} slots read</b><progress value={progress.done} max={progress.total}/><small>{progress.place} · Keep the Take 5 connected and idle.</small></div>}
    </section>
    <section className="capture-card">
      <div className="capture-head"><div><h3>Saved captures</h3><p className="small-note">Verified SysEx ZIPs are copied to your Studio Drive folder. Local safety copies are kept.</p></div><button className="midi-secondary" aria-label="Refresh saved backups" disabled={!!busy} onClick={()=>void perform("Checking saved backups…",async()=>{await refresh(!detail);if(detail)await show(detail.capture.name)})}><RefreshCw size={14}/></button></div>
      <div className="capture-drive">
        <div><b>Google Drive backup destination</b><small>{catalog?.drive.folder??"Studio / Patches / Take 5 / Backups / Studio Manager V2"}</small>
        {catalog?.drive.available===false?<small className="capture-drive-error">{catalog.drive.message}</small>:<small>Drive for desktop handles cloud sync. Keep it running.</small>}</div>
        <div className="capture-drive-actions"><button className="midi-secondary" disabled={!!busy||!catalog?.drive.exists||!catalog.drive.available} onClick={()=>void perform("Opening Drive backup folder…",()=>invoke("open_take5_drive_folder"))}><FolderOpen size={15}/> Open Drive folder</button>
        <button className="midi-secondary" disabled={!!busy||!catalog?.drive.available||!catalog.localCount} onClick={sync}><RefreshCw size={14}/> Sync local backups</button></div>
        {syncResult&&<div role="status"><small>{syncResult.copied} copied · {syncResult.already} already verified · {syncResult.failed.length} failed</small>{syncResult.failed.map(f=><small className="capture-drive-error" key={f.name}>{f.name}: {f.error}</small>)}</div>}
      </div>
      <div className="capture-history">
        <label>Backup<select aria-label="Saved Take 5 backup" disabled={!!busy||!catalog?.captures.length} value={detail?.capture.name??""} onChange={e=>{setSaved(false);setDetail(null);const name=e.target.value;if(name)void perform("Verifying saved backup…",()=>show(name))}}><option value="">Choose backup</option>{catalog?.captures.map(c=><option key={c.name} value={c.name}>{title(c)} · {c.count} slots · {stamp(c.capturedAt)}</option>)}</select></label>
        <button className="midi-secondary" disabled={!!busy||!catalog?.localCount} onClick={()=>void perform("Opening backup folder…",()=>invoke("open_take5_backup_folder"))}><FolderOpen size={15}/> Open local folder</button>
      </div>
      {catalog?.invalid.length?<div className="midi-warning">Some backup manifests could not be read. No files were deleted.</div>:null}
      {detail?<><div className="capture-summary"><Archive size={21}/><div><b>{saved?"Backup verified and saved":title(detail.capture)+" · verified backup"}</b><small>{detail.capture.count} slots · {stamp(detail.capture.capturedAt)} · OS {detail.capture.firmware}</small><small>{comparisonAvailable?countLibrary+" of "+detail.rows.length+" exact sound matches in the V2 library":"Load V1 presets to compare library membership."}</small></div></div>
      {!saved&&<div className={detail.delivery.state==="copied"?"capture-delivered":"midi-warning"} role="status">{detail.delivery.message}</div>}
      <div className="capture-head"><h3>Captured slots</h3><label className="capture-bank-filter">Bank<select aria-label="Captured bank filter" value={viewBank} onChange={e=>setViewBank(Number(e.target.value))}>{banks.map(b=><option key={b} value={b}>{bankName(b)}</option>)}</select></label></div>
      <div className="capture-table-wrap"><table className="capture-table"><thead><tr><th>Slot</th><th>Preset</th><th>V2 library</th></tr></thead><tbody>{rows.map(r=><tr key={r.place}><td>{r.place}</td><td>{r.name}</td><td><span className={r.inLibrary===true?"capture-match":""}>{r.inLibrary===true?"Exact match":r.inLibrary===false?"Not in library":"Not compared"}</span></td></tr>)}</tbody></table></div>
      <small className="capture-path" title={detail.delivery.path??detail.path}>{detail.delivery.path??detail.path}</small>
      </>:<div className="capture-empty"><Database size={26}/><span>{catalog?.captures.length?"Select a backup to verify and view its slots.":"No Take 5 backups yet. Start with a slot or bank."}</span></div>}
    </section>
    <Take5Restore key={detail?.capture.name??"no-backup"} initialTarget={restoreTarget} backup={detail} request={request} perform={perform} busy={busy} driveAvailable={!!catalog?.drive.available} slotPending={slotPending} editPending={editPending} onSetup={onSetup} onChanged={async()=>{await onRestoreChanged();await refresh()}}/>
    <div className="midi-safety"><ShieldCheck size={16}/> Capture and preview only read the synth. Only an explicitly confirmed restore can write the listed user slots; V1 and the local Presets index are never modified.</div>
  </div>;
}
