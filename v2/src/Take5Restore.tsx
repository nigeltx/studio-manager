import {useEffect,useState} from "react";
import {listen} from "@tauri-apps/api/event";
import {AlertTriangle,CheckCircle2,RotateCcw,ShieldCheck} from "lucide-react";

type Backup={capture:{name:string};rows:{bank:number;slot:number;name:string}[]};
type Request=<T>(op:string,body?:object)=>Promise<T>;
type Perform=(op:string,work:()=>Promise<void>)=>Promise<void>;
type Plan={token:string;mode:"restore"|"recovery";rows:{source:string;destination:string;current:string;incoming:string;changed:boolean}[];changed:number;rollbackName:string;expires:number;firmware:string};
type Result={changed:number;unchanged:number;rollbackName:string;message:string};
type Recovery={pending:boolean;rollbackName:string|null;attempted:number};
type Progress={done:number;total:number;place:string};
const seq=(n:number)=>Array.from({length:n},(_,i)=>i+1);
const bankLabel=(b:number)=>b<=16?"U"+b:"F"+(b-16);

export function Take5Restore({backup,request,perform,busy,allowed,driveAvailable,slotPending,editPending,onChanged}:{backup:Backup|null;request:Request;perform:Perform;busy:string;allowed:boolean;driveAvailable:boolean;slotPending:boolean;editPending:boolean;onChanged:()=>Promise<void>}){
  const [scope,setScope]=useState<"slot"|"bank">("slot");
  const [sourceBank,setSourceBank]=useState(backup?.rows[0]?.bank??1);
  const [sourceSlot,setSourceSlot]=useState(backup?.rows[0]?.slot??1);
  const [targetBank,setTargetBank]=useState((backup?.rows[0]?.bank??1)<=16?(backup?.rows[0]?.bank??1):1);
  const [targetSlot,setTargetSlot]=useState(backup?.rows[0]?.slot??1);
  const [plan,setPlan]=useState<Plan|null>(null);
  const [confirmed,setConfirmed]=useState(false);
  const [result,setResult]=useState<Result|null>(null);
  const [recovery,setRecovery]=useState<Recovery|null>(null);
  const [progress,setProgress]=useState<Progress|null>(null);
  const banks=[...new Set(backup?.rows.map(r=>r.bank)??[])];
  const slots=backup?.rows.filter(r=>r.bank===sourceBank)??[];
  const complete=slots.length===16;
  const ready=allowed&&driveAvailable&&!busy;
  useEffect(()=>{
    if(slotPending)void request<Recovery>("slot_restore_status").then(setRecovery).catch(()=>setRecovery(null));
    else setRecovery(null);
  },[slotPending]);
  function clearPlan(){setPlan(null);setConfirmed(false);setResult(null)}
  async function withProgress<T>(work:()=>Promise<T>):Promise<T>{
    let unlisten:(()=>void|Promise<void>)|undefined;
    try{unlisten=await listen<Progress>("take5-read-progress",e=>setProgress(e.payload))}catch{/* Native progress unavailable. */}
    try{return await work()}finally{try{await unlisten?.()}catch{}setProgress(null)}
  }
  function preview(){
    if(!ready||(!slotPending&&!backup))return;
    clearPlan();
    void perform(slotPending?"Reading interrupted restore destinations…":"Reading destinations and saving rollback backup…",async()=>{
      const next=await withProgress(()=>slotPending
        ?request<Plan>("slot_recovery_preview",{closed:true})
        :request<Plan>("slot_restore_preview",{closed:true,name:backup!.capture.name,scope,sourceBank,sourceSlot:scope==="slot"?sourceSlot:null,targetBank,targetSlot:scope==="slot"?targetSlot:null}));
      setPlan(next);await onChanged();
    });
  }
  function apply(){
    if(!ready||!plan||!confirmed)return;
    const token=plan.token;
    setPlan(null);setConfirmed(false);
    void perform(plan.mode==="recovery"?"Recovering stored presets and verifying readback…":"Restoring stored presets and verifying readback…",async()=>{
      const next=await withProgress(()=>request<Result>("slot_restore_apply",{closed:true,token,confirm:true}));
      setResult(next);await onChanged();
    });
  }
  if(!backup&&!slotPending&&!result)return null;
  return <section className="capture-card restore-card">
    <div className="capture-head"><div><h3>{slotPending?"Recover interrupted restore":"Restore from selected backup"}</h3><p className="small-note">{slotPending?"Review the current and original sounds before restoring only the attempted destinations.":"Restore one preset or a complete saved bank to user memory. Every destination is read first."}</p></div><RotateCcw size={21}/></div>
    {slotPending?<div className="midi-warning"><AlertTriangle size={17}/><div><b>Stored-preset recovery needed</b><p>{recovery?recovery.attempted+" slot(s) may have been written. The rollback archive is retained.":"A previous restore did not complete."}</p>{recovery?.rollbackName&&<small className="capture-path">{recovery.rollbackName}</small>}{editPending&&<p>Recover the original edit buffer above first.</p>}</div></div>:<>
      <div className="restore-choice">
        <label>Restore<select aria-label="Take 5 restore scope" value={scope} disabled={!!busy} onChange={e=>{setScope(e.target.value as "slot"|"bank");clearPlan()}}><option value="slot">One preset</option><option value="bank" disabled={!complete}>Complete bank (16 slots)</option></select></label>
        <label>Source bank<select aria-label="Take 5 restore source bank" value={sourceBank} disabled={!!busy} onChange={e=>{const b=Number(e.target.value);setSourceBank(b);setSourceSlot(backup!.rows.find(r=>r.bank===b)?.slot??1);if(backup!.rows.filter(r=>r.bank===b).length!==16)setScope("slot");clearPlan()}}>{banks.map(b=><option key={b} value={b}>{bankLabel(b)}</option>)}</select></label>
        {scope==="slot"&&<label>Source preset<select aria-label="Take 5 restore source preset" value={sourceSlot} disabled={!!busy} onChange={e=>{setSourceSlot(Number(e.target.value));clearPlan()}}>{slots.map(s=><option key={s.slot} value={s.slot}>{String(s.slot).padStart(2,"0")} · {s.name}</option>)}</select></label>}
      </div>
      <div className="restore-choice">
        <label>Destination user bank<select aria-label="Take 5 restore destination bank" value={targetBank} disabled={!!busy} onChange={e=>{setTargetBank(Number(e.target.value));clearPlan()}}>{seq(16).map(b=><option key={b} value={b}>{bankLabel(b)}</option>)}</select></label>
        {scope==="slot"&&<label>Destination slot<select aria-label="Take 5 restore destination slot" value={targetSlot} disabled={!!busy} onChange={e=>{setTargetSlot(Number(e.target.value));clearPlan()}}>{seq(16).map(s=><option key={s} value={s}>{String(s).padStart(2,"0")}</option>)}</select></label>}
      </div>
    </>}
    {!driveAvailable&&<div className="midi-warning">Drive backup folder unavailable. No stored-preset writes are permitted.</div>}
    {!allowed&&!editPending&&<p className="small-note">Confirm the studio is ready and verify your saved MIDI ports first.</p>}
    <button className="midi-secondary" disabled={!ready||(!slotPending&&(scope==="bank"?!complete:!slots.some(r=>r.slot===sourceSlot)))} onClick={preview}>{slotPending?"Preview recovery":"Preview restore & save rollback"}</button>
    {progress&&<div className="capture-progress" role="status"><b>{progress.done} / {progress.total}</b><progress max={progress.total||1} value={progress.done}/><small>{progress.place} · Keep the Take 5 connected and idle.</small></div>}
    {plan&&<div className="restore-review">
      <div className="capture-head"><div><h3>Review {plan.mode==="recovery"?"recovery":"restore"}</h3><p className="small-note">{plan.changed} to write · {plan.rows.length-plan.changed} already identical</p></div><ShieldCheck size={20}/></div>
      <div className="capture-delivered"><b>Rollback verified locally and in the Drive folder.</b><small className="capture-path" title={plan.rollbackName}>{plan.rollbackName}</small></div>
      <div className="capture-table-wrap"><table className="capture-table"><thead><tr><th>Destination</th><th>Current preset</th><th>Incoming preset</th><th>Action</th></tr></thead><tbody>{plan.rows.map(r=><tr key={r.destination}><td>{r.destination}</td><td>{r.current}</td><td>{r.incoming}</td><td>{r.changed?<span className="restore-write">Overwrite</span>:<span className="capture-match">Keep</span>}</td></tr>)}</tbody></table>{!plan.rows.length&&<p className="small-note">No stored writes were attempted.</p>}</div>
      <label className="check-line midi-ack"><input type="checkbox" disabled={!!busy} checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/> I approve the listed user-slot changes.</label>
      <div className="capture-drive-actions"><button className="midi-secondary" disabled={!!busy} onClick={clearPlan}>Cancel</button><button className="action-primary" disabled={!ready||!confirmed} onClick={apply}>{plan.mode==="recovery"?"Confirm recovery":"Confirm restore"}</button></div>
      <small className="small-note">The preview expires after 15 minutes. V2 re-reads destinations before writing and verifies each stored preset. Factory banks are never written.</small>
    </div>}
    {result&&<div className="midi-result" role="status"><CheckCircle2 size={18}/><div><b>{result.message}</b><small className="capture-path">Pre-write backup: {result.rollbackName}</small></div></div>}
  </section>;
}
