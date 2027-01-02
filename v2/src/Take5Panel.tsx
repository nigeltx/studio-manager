import {useEffect,useRef,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {Cable,CheckCircle2,CircleAlert,LoaderCircle,Play,RefreshCw,ShieldCheck,X} from "lucide-react";
import {Take5Backup} from "./Take5Backup";
import {Take5OperationStatus,type RecoveryState} from "./Take5OperationStatus";
import type {Address} from "./BankWorkspace";
import type {PresetRow} from "./presetModel";

type Config={input:string;output:string;channel:number;osVersion:string;checkedAt:number;currentSound:string;messages:string[]};
export type MidiStatus=RecoveryState&{settings:Config|null};
type Ports={inputs:string[];outputs:string[]};
type Result={restored:boolean;message:string;auditioned?:string};
export const midiRequest=<T,>(op:string,body?:object)=>invoke<T>("presets_request",{operation:"midi_"+op,request:body??null});
const err=(e:unknown)=>e instanceof Error?e.message:String(e);

export function Take5Panel({selected,onClose,initialTab="connection",initialAddress,restoreTarget}:{initialAddress?:Address;restoreTarget?:Address;selected:PresetRow|null;onClose:()=>void;initialTab?:"connection"|"backup"}){
  const [tab,setTab]=useState(initialTab);
  const dialog=useRef<HTMLDialogElement>(null);
  const recoveryNotice=useRef<HTMLDivElement>(null);
  const [status,setStatus]=useState<MidiStatus|null>(null);
  const [ports,setPorts]=useState<Ports|null>(null);
  const [input,setInput]=useState("");
  const [output,setOutput]=useState("");
  const [closed,setClosed]=useState(false);
  const [phrase,setPhrase]=useState("single");
  const [velocity,setVelocity]=useState(70);
  const [busy,setBusy]=useState("");
  const [error,setError]=useState("");
  const [result,setResult]=useState("");
  const [recover,setRecover]=useState(false);
  const [checking,setChecking]=useState(true);
  const [checkedNow,setCheckedNow]=useState(false);
  const eligible=selected?.instrumentKey==="take5"&&selected.kind==="sound";
  const config=status?.settings;
  const configured=!!config&&config.input===input&&config.output===output;
  const pending=!!status?.recoveryPending;
  const slotPending=!!status?.slotRecoveryPending;

  async function refreshStatus(initial=false){
    try{
      const next=await midiRequest<MidiStatus>("status");
      setStatus(next);
      if(initial){setInput(next.settings?.input??"");setOutput(next.settings?.output??"")}
    }catch(e){setError(err(e))}
    finally{setChecking(false)}
  }
  useEffect(()=>{dialog.current?.showModal();void refreshStatus(true)},[]);
  async function perform(op:string,work:()=>Promise<void>,onError?:(message:string)=>void){
    setBusy(op);setError("");setResult("");
    try{await work()}catch(e){if(onError)onError(err(e));else setError(err(e));setCheckedNow(false);await refreshStatus(!!onError)}
    finally{setBusy("")}
  }
  const scan=()=>{
    if(!closed){setResult("");setError("Confirm V1 and other MIDI applications are closed first.");return}
    void perform("Finding MIDI ports…",async()=>{
    const next=await midiRequest<Ports>("ports",{closed:true});
    setPorts(next);setCheckedNow(false);
    setInput(v=>next.inputs.includes(v)?v:next.inputs.length===1?next.inputs[0]:"");
    setOutput(v=>next.outputs.includes(v)?v:next.outputs.length===1?next.outputs[0]:"");
    if(next.inputs.length&&next.outputs.length)setResult(next.inputs.length+" input(s) and "+next.outputs.length+" output(s) found. Choose the Take 5 MIDI pair.");
    else setError("No complete Take 5 USB MIDI pair found. Check the USB cable and power.");
  });};
  const check=()=>perform("Checking device identity and edit buffer…",async()=>{
    const next=await midiRequest<MidiStatus>("check",{closed:true,input,output});
    setStatus(next);setCheckedNow(true);setResult("Take 5 answered the read-only connection check. MIDI ports saved.");
  });
  const audition=()=>perform("Auditioning, then restoring the original sound…",async()=>{
    if(!eligible||!selected)return;
    const next=await midiRequest<Result>("audition",{closed:true,key:selected.key,phrase,velocity});
    setResult(next.message);setCheckedNow(true);await refreshStatus();
  });
  const restore=()=>perform("Restoring saved edit buffer…",async()=>{
    const next=await midiRequest<Result>("restore",{closed:true,confirm:true});
    setResult(next.message);setRecover(false);setCheckedNow(false);await refreshStatus();
  });
  return <dialog className={"preset-dialog take5-dialog"+(tab==="backup"?" take5-backup-dialog":"")} ref={dialog} aria-label="Take 5 instrument connection" onCancel={e=>{e.preventDefault();if(!busy)onClose()}}>
    <header><div className="midi-title"><Cable size={22}/><div><h2>Sequential Take 5</h2><small>USB MIDI · Capture, audition &amp; restore</small></div></div><button className="icon-button" aria-label="Close Take 5" disabled={!!busy} onClick={onClose}><X size={19}/></button></header>
    <div className="edit-content">
      <div className="midi-status"><span className={"midi-dot "+(pending||slotPending?"alert":checkedNow?"connected":"")}/><div><b>{checking?"Checking local settings…":pending||slotPending?"Recovery required":checkedNow?"Take 5 verified":config?"Previously verified · ports saved":"Not checked"}</b><small>{checkedNow?"Ports are reopened and rechecked for every MIDI operation.":config?"Last verified "+new Date(config.checkedAt*1000).toLocaleString():"No MIDI is sent until you explicitly choose an instrument operation."}</small></div></div>
      <Take5OperationStatus status={status} busy={!!busy} showIdle onRecovery={tab==="connection"?()=>{if(pending)recoveryNotice.current?.scrollIntoView({block:"center"});else setTab("backup")}:undefined}/>
      {(tab==="connection"||pending)&&<label className="check-line midi-ack"><input type="checkbox" checked={closed} disabled={!!busy} onChange={e=>setClosed(e.target.checked)}/> V1 and other MIDI applications are closed; the Take 5 is idle.</label>}
      {!closed&&tab==="connection"&&<p className="small-note">Tick the confirmation above for MIDI setup and audition.</p>}
      {pending&&<div className="midi-warning" ref={recoveryNotice}><CircleAlert size={19}/><div><b>Original sound saved for recovery</b><p>Reconnect the same Take 5 using the same ports and MIDI channel. Recovering replaces its current unsaved edit buffer, not any stored preset.</p><label className="check-line"><input type="checkbox" disabled={!!busy} checked={recover} onChange={e=>setRecover(e.target.checked)}/> Restore the saved original edit buffer</label><button className="action-primary" disabled={!closed||!recover||!!busy} onClick={restore}>Recover original sound</button></div></div>}
      {slotPending&&tab==="connection"&&<div className="midi-warning"><CircleAlert size={19}/><div><b>Interrupted stored-preset restore</b><p>Open Read &amp; backup to review recovery before another audition or restore.</p><button className="midi-secondary" disabled={!!busy||checking} onClick={()=>setTab("backup")}>Review stored-preset recovery</button></div></div>}
      <div className="take5-tabs" role="group" aria-label="Take 5 workspace"><button className={tab==="connection"?"active":""} aria-pressed={tab==="connection"} disabled={!!busy} onClick={()=>setTab("connection")}>Connection &amp; audition</button><button className={tab==="backup"?"active":""} aria-pressed={tab==="backup"} disabled={!!busy||checking} onClick={()=>setTab("backup")}>Read &amp; backup</button></div>
      {busy&&<div className="midi-progress" role="status"><LoaderCircle size={16} className="spin"/>{busy} {tab==="connection"?"Keep the synth connected; wait before closing the app.":""}</div>}
      {error&&<div className="midi-warning" role="alert"><CircleAlert size={16}/><span>{error}</span></div>}
      {tab==="backup"?<Take5Backup initialAddress={initialAddress} restoreTarget={restoreTarget} request={midiRequest} perform={perform} busy={busy} onRead={async()=>{setCheckedNow(true);await refreshStatus(true)}} slotPending={slotPending} editPending={pending} onSetup={()=>setTab("connection")} onRecovery={()=>recoveryNotice.current?.scrollIntoView({block:"center"})} onRestoreChanged={async()=>{setCheckedNow(true);await refreshStatus(true)}}/>:<>
      <div className="midi-ports-head"><h3>MIDI ports</h3><button className="midi-secondary" disabled={!!busy||checking} onClick={scan}><RefreshCw size={14}/> Find MIDI ports</button></div>
      <label>Input<select aria-label="Take 5 MIDI input" value={input} disabled={!!busy||!ports} onChange={e=>{setInput(e.target.value);setCheckedNow(false)}}><option value="">Choose input</option>{[...new Set(ports?.inputs??(input?[input]:[]))].map(p=><option key={p}>{p}</option>)}</select></label>
      <label>Output<select aria-label="Take 5 MIDI output" value={output} disabled={!!busy||!ports} onChange={e=>{setOutput(e.target.value);setCheckedNow(false)}}><option value="">Choose output</option>{[...new Set(ports?.outputs??(output?[output]:[]))].map(p=><option key={p}>{p}</option>)}</select></label>
      <button className="midi-secondary" disabled={!input||!output||!closed||!!busy||checking} onClick={check}>Check connection &amp; save ports</button>
      {config&&<div className="midi-facts"><div><small>OS on last check</small><b>{config.osVersion}</b></div><div><small>Audition channel</small><b>{config.channel}</b></div><div><small>Sound on last check</small><b>{config.currentSound}</b></div></div>}
      {config?.messages.filter(m=>m.includes("older than")||m.includes("channel is All")).map(m=><p className="small-note" key={m}>{m}</p>)}
      <div className="midi-section">
        <h3>Audition a preset</h3>
        {eligible?<><p className="midi-preset"><b>{selected?.name}</b><small>{selected?.id||"Take 5 preset"}</small></p><div className="midi-options"><label>Test phrase<select aria-label="Take 5 test phrase" disabled={!!busy} value={phrase} onChange={e=>setPhrase(e.target.value)}><option value="single">Single note</option><option value="pulse">Low pulse</option><option value="rolling">Rolling bass</option><option value="pad">Pad chord</option><option value="stab">Two-note stab</option></select></label><label>Velocity<input type="number" aria-label="Take 5 audition velocity" min={1} max={100} value={velocity} disabled={!!busy} onChange={e=>setVelocity(Number(e.target.value))}/></label></div><button className="action-primary" disabled={!closed||!configured||pending||slotPending||!!busy||!Number.isInteger(velocity)||velocity<1||velocity>100||checking} onClick={audition}><Play size={15}/> Audition on Take 5</button><p className="small-note">Turn monitor volume down first. A short phrase plays on the synth, then V2 verifies that the original edit buffer has been restored.</p></>:<p>Select a Take 5 sound from the real Presets library to audition it here.</p>}
      </div>
      {result&&<div className="midi-result" role="status"><CheckCircle2 size={16}/>{result}</div>}
      <div className="midi-safety"><ShieldCheck size={16}/> Audition only sends temporary edit-buffer data and test notes. Stored-preset restores require a separate preview and confirmation in Read & backup.</div>
      </>}
    </div>
    <footer><button disabled={!!busy} onClick={onClose}>Close</button></footer>
  </dialog>;
}
