import {useEffect,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {listen} from "@tauri-apps/api/event";
import {Archive,Database,FolderOpen,HardDriveDownload,RefreshCw,ShieldCheck} from "lucide-react";

type Scope="slot"|"bank"|"user";
type Capture={name:string;scope:Scope;bank:number|null;slot:number|null;count:number;capturedAt:string;firmware:string};
type Slot={bank:number;slot:number;place:string;name:string;hash:string;sha256:string;file:string;inLibrary:boolean|null};
type Detail={capture:Capture;rows:Slot[];path:string;folder:string};
type Catalog={captures:Capture[];invalid:string[];folder:string};
type Progress={done:number;total:number;place:string};
type Request=<T>(op:string,body?:object)=>Promise<T>;
type Perform=(op:string,work:()=>Promise<void>)=>Promise<void>;
const seq=(n:number)=>Array.from({length:n},(_,i)=>i+1);
const bankName=(b:number)=>b<=16?"U"+b:"F"+(b-16);
const title=(c:Capture)=>c.scope==="user"?"All user banks":c.scope==="bank"?bankName(c.bank!)+" bank":bankName(c.bank!)+"-"+String(c.slot).padStart(2,"0");
const stamp=(s:string)=>new Date(s).toLocaleString();

export function Take5Backup({request,perform,busy,canRead,blockedReason,onRead}:{request:Request;perform:Perform;busy:string;canRead:boolean;blockedReason:string;onRead:()=>void}){
  const [bank,setBank]=useState(1);
  const [slot,setSlot]=useState(1);
  const [catalog,setCatalog]=useState<Catalog|null>(null);
  const [detail,setDetail]=useState<Detail|null>(null);
  const [viewBank,setViewBank]=useState<number>(1);
  const [progress,setProgress]=useState<Progress|null>(null);
  const [saved,setSaved]=useState(false);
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
  const read=(scope:Scope)=>{
    if(!canRead||busy)return;
    const total=scope==="user"?256:scope==="bank"?16:1;
    setSaved(false);setProgress({done:0,total,place:"Checking connection"});
    void perform(scope==="user"?"Backing up all 256 user slots…":scope==="bank"?"Reading bank "+bankName(bank)+"…":"Reading "+bankName(bank)+"-"+String(slot).padStart(2,"0")+"…",async()=>{
      let unlisten:(()=>void|Promise<void>)|undefined;
      // Native events carry actual completed counts, not estimated progress.
      try{unlisten=await listen<Progress>("take5-read-progress",event=>setProgress(event.payload))}catch{/* Progress event unavailable; result still verified. */}
      try{
        const next=await request<Detail>("capture",{closed:true,scope,bank:scope==="user"?null:bank,slot:scope==="slot"?slot:null});
        setDetail(next);setViewBank(scope==="user"?1:bank);setSaved(true);
        setCatalog(old=>({captures:[next.capture,...(old?.captures??[]).filter(c=>c.name!==next.capture.name)].slice(0,50),invalid:old?.invalid??[],folder:next.folder}));
        onRead();
        await refresh();
      }finally{try{await unlisten?.()}catch{}setProgress(null)}
    });
  };
  const rows=detail?.rows.filter(r=>r.bank===viewBank)??[];
  const banks=[...new Set(detail?.rows.map(r=>r.bank)??[])];
  const countLibrary=detail?.rows.filter(r=>r.inLibrary===true).length??0;
  const comparisonAvailable=detail?.rows.some(r=>r.inLibrary!==null);
  return <div className="take5-capture">
    <section className="capture-card">
      <div className="capture-head"><div><h3>Read from Take 5</h3><p className="small-note">Read any user or factory slot without changing the synth. Every successful read creates a local backup.</p></div><ShieldCheck size={23}/></div>
      <div className="capture-selectors">
        <label>Bank<select aria-label="Take 5 read bank" disabled={!!busy} value={bank} onChange={e=>setBank(Number(e.target.value))}><optgroup label="User banks">{seq(16).map(b=><option key={b} value={b}>{bankName(b)}</option>)}</optgroup><optgroup label="Factory banks (read only)">{seq(16).map(b=><option key={b+16} value={b+16}>{bankName(b+16)}</option>)}</optgroup></select></label>
        <label>Slot<select aria-label="Take 5 read slot" disabled={!!busy} value={slot} onChange={e=>setSlot(Number(e.target.value))}>{seq(16).map(s=><option key={s} value={s}>{String(s).padStart(2,"0")}</option>)}</select></label>
        <button className="midi-secondary" disabled={!canRead||!!busy} onClick={()=>read("slot")}>Read slot</button>
        <button className="midi-secondary" disabled={!canRead||!!busy} onClick={()=>read("bank")}>Read bank</button>
      </div>
      <div className="capture-full"><div><b>Full user backup</b><small>U1–U16 · 256 slots · may take several minutes</small></div><button className="action-primary" disabled={!canRead||!!busy} onClick={()=>read("user")}><HardDriveDownload size={16}/> Back up all user banks</button></div>
      {!canRead&&<p className="small-note" role="status">{blockedReason}</p>}
      {progress&&<div className="capture-progress" role="status"><b>{progress.done} of {progress.total} slots read</b><progress value={progress.done} max={progress.total}/><small>{progress.place} · Keep the Take 5 connected and idle.</small></div>}
    </section>
    <section className="capture-card">
      <div className="capture-head"><div><h3>Saved captures</h3><p className="small-note">Verified SysEx ZIPs are stored locally in V2, separate from V1 and the preset library.</p></div><button className="midi-secondary" aria-label="Refresh saved backups" disabled={!!busy} onClick={()=>void perform("Checking saved backups…",()=>refresh())}><RefreshCw size={14}/></button></div>
      <div className="capture-history">
        <label>Backup<select aria-label="Saved Take 5 backup" disabled={!!busy||!catalog?.captures.length} value={detail?.capture.name??""} onChange={e=>{setSaved(false);setDetail(null);const name=e.target.value;if(name)void perform("Verifying saved backup…",()=>show(name))}}><option value="">Choose backup</option>{catalog?.captures.map(c=><option key={c.name} value={c.name}>{title(c)} · {c.count} slots · {stamp(c.capturedAt)}</option>)}</select></label>
        <button className="midi-secondary" disabled={!!busy||(!catalog?.captures.length&&!catalog?.invalid.length)} onClick={()=>void perform("Opening backup folder…",()=>invoke("open_take5_backup_folder"))}><FolderOpen size={15}/> Open folder</button>
      </div>
      {catalog?.invalid.length?<div className="midi-warning">Some backup manifests could not be read. No files were deleted.</div>:null}
      {detail?<><div className="capture-summary"><Archive size={21}/><div><b>{saved?"Backup verified and saved":title(detail.capture)+" · verified backup"}</b><small>{detail.capture.count} slots · {stamp(detail.capture.capturedAt)} · OS {detail.capture.firmware}</small><small>{comparisonAvailable?countLibrary+" of "+detail.rows.length+" exact sound matches in the V2 library":"Load V1 presets to compare library membership."}</small></div></div>
      <div className="capture-head"><h3>Captured slots</h3><label className="capture-bank-filter">Bank<select aria-label="Captured bank filter" value={viewBank} onChange={e=>setViewBank(Number(e.target.value))}>{banks.map(b=><option key={b} value={b}>{bankName(b)}</option>)}</select></label></div>
      <div className="capture-table-wrap"><table className="capture-table"><thead><tr><th>Slot</th><th>Preset</th><th>V2 library</th></tr></thead><tbody>{rows.map(r=><tr key={r.place}><td>{r.place}</td><td>{r.name}</td><td><span className={r.inLibrary===true?"capture-match":""}>{r.inLibrary===true?"Exact match":r.inLibrary===false?"Not in library":"Not compared"}</span></td></tr>)}</tbody></table></div>
      <small className="capture-path" title={detail.path}>{detail.path}</small>
      </>:<div className="capture-empty"><Database size={26}/><span>{catalog?.captures.length?"Select a backup to verify and view its slots.":"No Take 5 backups yet. Start with a slot or bank."}</span></div>}
    </section>
    <div className="midi-safety"><ShieldCheck size={16}/> Capture sends read requests only. Stored presets, the edit buffer, V1 and the local Presets index are not written by this operation.</div>
  </div>;
}
