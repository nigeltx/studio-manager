import {useEffect,useMemo,useRef,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {Take5OperationStatus,type RecoveryState} from "./Take5OperationStatus";
import {Archive,Grid2X2,Library,LockKeyhole,RefreshCw,Search,LoaderCircle,RotateCcw,CircleAlert,Play,ArrowLeftRight,ArrowRight,Trash2,Music2,ListMusic} from "lucide-react";

export type Address={bank:number;slot:number};
type Arrangement="swap"|"move"|"delete";
type Plan={token:string;changed:number;rows:{destination:string;current:string;incoming:string;changed:boolean}[];rollbackName:string};
type MidiState=RecoveryState;
type Result={message:string;auditioned?:string};
const midi=<T,>(operation:string,request:object|null=null)=>invoke<T>("presets_request",{operation:"midi_"+operation,request});
const labelAddress=(a:Address)=>"U"+a.bank+"-"+String(a.slot).padStart(2,"0");
const same=(a:Address,b:Address)=>a.bank===b.bank&&a.slot===b.slot;
const actionLabel=(a:Arrangement)=>a==="swap"?"Swap":a==="move"?"Move":"Delete";
type Bank={number:number;label:string;group:"user"|"factory";writeProtected:boolean;programs:number};
type Observation=Address&{name:string;key:string|null;init:boolean;inLibrary:boolean|null;at:number;source:string};
type Inventory={synth:string;label:string;banks:Bank[];rows:Observation[];canRead:boolean;canRestore:boolean;warnings:string[];libraryLoaded:boolean};
export const supportsBanks=(synth:string)=>["take5","sub37"].includes(synth);
const addressKey=(b:number,s:number)=>b+":"+s;
const fmt=(bank:Bank,slot:number)=>bank.label+"-"+String(slot).padStart(2,"0");
const stamp=(seconds:number)=>new Date(seconds*1000).toLocaleString();
const state=(r:Observation|undefined)=>!r?"unread":r.init?"init":r.inLibrary===true?"library":r.inLibrary===false?"outside":"recorded";
const stateLabel=(r:Observation|undefined)=>!r?"Not read":r.init?"Init program":r.inLibrary===true?"In library":r.inLibrary===false?"Not in library":"Not compared";

function validate(value:unknown,synth:string):Inventory{
  const v=value as Inventory;
  if(!v||v.synth!==synth||typeof v.label!=="string"||!Array.isArray(v.banks)||!v.banks.length||v.banks.length>128||!Array.isArray(v.rows)||!Array.isArray(v.warnings)||typeof v.canRead!=="boolean"||typeof v.canRestore!=="boolean")throw Error("Invalid bank inventory response.");
  const seenBanks=new Set<number>(),seenSlots=new Set<string>();
  for(const b of v.banks){if(!Number.isInteger(b.number)||b.number<1||seenBanks.has(b.number)||typeof b.label!=="string"||!["user","factory"].includes(b.group)||typeof b.writeProtected!=="boolean"||!Number.isInteger(b.programs)||b.programs<1||b.programs>128)throw Error("Invalid bank layout.");seenBanks.add(b.number)}
  for(const r of v.rows){const b=v.banks.find(b=>b.number===r.bank),key=addressKey(r.bank,r.slot);if(!b||!Number.isInteger(r.slot)||r.slot<1||r.slot>b.programs||seenSlots.has(key)||typeof r.name!=="string"||typeof r.source!=="string"||!Number.isFinite(r.at)||typeof r.init!=="boolean"||![true,false,null].includes(r.inLibrary)||(r.key!==null&&typeof r.key!=="string"))throw Error("Invalid preset slot record.");seenSlots.add(key)}
  return v;
}

export function BankWorkspace({synth,refresh,selected,onSelect,onRead,onRestore,onLibrary}:{synth:string;refresh:number;selected:Address|null;onSelect:(a:Address)=>void;onRead:(a:Address)=>void;onRestore:(a:Address)=>void;onLibrary:(key:string)=>void}){
  const [inventory,setInventory]=useState<Inventory|null>(null);
  const [error,setError]=useState("");
  const [loading,setLoading]=useState(true);
  const [retry,setRetry]=useState(0);
  const [group,setGroup]=useState<"user"|"factory">("user");
  const [search,setSearch]=useState("");
  const [enabled,setEnabled]=useState(false);
  const [auditionMode,setAuditionMode]=useState<"sound"|"sequence">("sound");
  const [sequenceReady,setSequenceReady]=useState(false);
  const [status,setStatus]=useState<MidiState|null>(null);
  const [busy,setBusy]=useState("");
  const active=useRef(false);
  const [message,setMessage]=useState("");
  const [midiError,setMidiError]=useState("");
  const [target,setTarget]=useState<{action:"swap"|"move";source:Address}|null>(null);
  const [menu,setMenu]=useState<{address:Address;x:number;y:number}|null>(null);
  const [review,setReview]=useState<{action:Arrangement;plan:Plan}|null>(null);
  const dialog=useRef<HTMLDialogElement>(null);
  const live=synth==="take5";
  const pending=!!(status?.recoveryPending||status?.slotRecoveryPending);
  const ready=live&&enabled&&!!status&&!pending&&!busy&&!loading;
  const auditionReady=ready&&(auditionMode==="sound"||sequenceReady);
  async function refreshStatus(){
    if(!live)return;
    try{setStatus(await midi<MidiState>("status"))}catch(e){setStatus(null);setMidiError(String(e))}
  }
  useEffect(()=>{void refreshStatus()},[synth,refresh,retry]);
  useEffect(()=>{if(review)dialog.current?.showModal()},[review]);
  useEffect(()=>{
    if(!menu)return;
    function close(){setMenu(null)}
    function escape(e:KeyboardEvent){if(e.key==="Escape")close()}
    window.addEventListener("pointerdown",close);window.addEventListener("keydown",escape);
    return()=>{window.removeEventListener("pointerdown",close);window.removeEventListener("keydown",escape)};
  },[menu]);
  async function perform(label:string,work:()=>Promise<void>){
    if(active.current)return;
    active.current=true;setBusy(label);setMidiError("");setMessage("");
    try{await work()}catch(e){setMidiError(String(e));setReview(null)}
    finally{await refreshStatus();active.current=false;setBusy("")}
  }
  function audition(a:Address){
    if(!auditionReady||target||review)return;
    void perform(auditionMode==="sequence"?"Auditioning sequence…":"Auditioning stored preset…",async()=>{
      const result=await midi<Result>("slot_audition",{closed:true,...a,mode:auditionMode,sequenceReady:auditionMode==="sequence"&&sequenceReady});
      setMessage((result.auditioned?result.auditioned+" · ":"")+result.message);
    });
  }
  function preview(action:Arrangement,source:Address,dest:Address|null){
    if(!ready||source.bank>16||dest&&(dest.bank>16||same(source,dest)))return;
    setTarget(null);setMenu(null);
    void perform("Reading slots and securing rollback…",async()=>{
      const plan=await midi<Plan>("slot_arrange_preview",{closed:true,action,source:[source.bank,source.slot],target:dest?[dest.bank,dest.slot]:null});
      setReview({action,plan});
    });
  }
  function arrange(action:Arrangement,source:Address){
    if(!ready||source.bank>16||review)return;
    setMenu(null);
    if(action==="delete")preview(action,source,null);
    else{setTarget({action,source});setMessage("");setMidiError("");setGroup("user")}
  }
  function clickSlot(a:Address){
    setMenu(null);
    if(busy||review)return;
    if(target){if(a.bank<=16&&!same(a,target.source))preview(target.action,target.source,a);return}
    onSelect(a);if(auditionReady)audition(a);
  }
  function apply(){
    if(!review||!ready)return;
    const {action,plan}=review;
    setReview(null);
    void perform(actionLabel(action)+" · writing and verifying…",async()=>{
      const result=await midi<Result>("slot_restore_apply",{closed:true,token:plan.token,confirm:true});
      setMessage(result.message);setRetry(x=>x+1);
    });
  }
  useEffect(()=>{
    let active=true;setLoading(true);setError("");
    invoke<unknown>("presets_request",{operation:"banks",request:{synth}}).then(v=>validate(v,synth)).then(v=>{if(active){setInventory(v);if(selected){const b=v.banks.find(b=>b.number===selected.bank);if(b)setGroup(b.group)}setLoading(false)}}).catch(e=>{if(active){setInventory(null);setError(String(e));setLoading(false)}});
    return()=>{active=false};
  },[synth,refresh,retry]);
  const rows=useMemo(()=>new Map(inventory?.rows.map(r=>[addressKey(r.bank,r.slot),r])??[]),[inventory]);
  const groups=inventory?.banks.some(b=>b.group===group)?group:inventory?.banks[0]?.group??"user";
  const banks=inventory?.banks.filter(b=>b.group===groups)??[];
  const bank=banks.find(b=>b.number===selected?.bank)??banks[0];
  const slot=bank&&bank.number===selected?.bank&&selected.slot<=bank.programs?selected.slot:1;
  const observation=bank?rows.get(addressKey(bank.number,slot)):undefined;
  const total=banks.reduce((n,b)=>n+b.programs,0);
  const captured=inventory?.rows.filter(r=>banks.some(b=>b.number===r.bank))??[];
  const columns=Math.max(1,...banks.map(b=>b.programs));
  const term=search.trim().toLocaleLowerCase();
  function changeGroup(next:"user"|"factory"){
    setTarget(null);setMenu(null);setGroup(next);const b=inventory?.banks.find(b=>b.group===next);if(b)onSelect({bank:b.number,slot:1});
  }
  return <section className="bank-workspace" aria-label="Bank and program manager">
    <div className="bank-head">
      <div className="bank-tabs" role="group" aria-label="Bank group">
        {(["user","factory"] as const).filter(g=>inventory?.banks.some(b=>b.group===g)).map(g=><button key={g} className={groups===g?"active":""} aria-pressed={groups===g} disabled={!!busy||!!review} onClick={()=>changeGroup(g)}>{g==="user"?"User banks":"Factory banks"}<span>{inventory?.banks.filter(b=>b.group===g).length}</span></button>)}
      </div>
      <div className="bank-tools">
        <label className="search bank-search"><Search size={15}/><input id="search" aria-label="Find in bank map" placeholder="Find preset or slot…" value={search} onChange={e=>setSearch(e.target.value)}/></label>
        <button className="icon-button" title="Refresh recorded bank map" aria-label="Refresh recorded bank map" disabled={loading||!!busy||!!review} onClick={()=>setRetry(x=>x+1)}><RefreshCw size={16}/></button>
      </div>
    </div>
    <div className="bank-info"><span>{loading?<><LoaderCircle size={13} className="spin"/> Loading recorded slots…</>:<>{captured.length} of {total} slots recorded{inventory?.libraryLoaded===false?" · Library not loaded":""}</>}</span><span>{synth==="sub37"?"Recorded V1 inventory · MIDI integration pending":"Last recorded sounds · not a live MIDI scan"}</span></div>
    {error&&<div className="bank-warning" role="alert"><CircleAlert size={15}/>{error}<button onClick={()=>setRetry(x=>x+1)}>Retry</button></div>}
    {inventory?.warnings.map(w=><div className="bank-warning" role="status" key={w}><CircleAlert size={15}/>{w}</div>)}
    {live&&<div className="bank-live">
      <label className="check-line"><input type="checkbox" checked={enabled} disabled={!!busy||!!review||pending||!status} onChange={e=>{setEnabled(e.target.checked);setSequenceReady(false);setAuditionMode("sound");setTarget(null);setMenu(null)}}/> Enable MIDI: V1 and other MIDI apps closed; Take 5 idle</label>
      <div className="bank-audition-modes" role="group" aria-label="Audition mode">
        <button className={auditionMode==="sound"?"active":""} aria-pressed={auditionMode==="sound"} disabled={!!busy||!!review||!!target} onClick={()=>setAuditionMode("sound")}><Music2 size={14}/> Sound</button>
        <button className={auditionMode==="sequence"?"active":""} aria-pressed={auditionMode==="sequence"} disabled={!!busy||!!review||!!target} onClick={()=>setAuditionMode("sequence")}><ListMusic size={14}/> Sequence</button>
      </div>
      <small>{pending?"Recover in Instrument connection / Read & backup.":enabled?"Click a preset to audition · Right-click to organize · Save unsaved panel edits first.":"Enable once to audition by clicking and manage user presets."}</small>
      {auditionMode==="sequence"&&!pending&&<label className="check-line bank-sequence-check"><input type="checkbox" checked={sequenceReady} disabled={!enabled||!!busy||!!review} onChange={e=>setSequenceReady(e.target.checked)}/> Take 5 clock is IN via USB (not IN THRU); other transports stopped. <small>3 sec · 120 BPM audition clock · no global changes</small></label>}
    </div>}
    {live&&<Take5OperationStatus status={status} busy={!!busy} onRecovery={()=>onRead(selected??{bank:1,slot:1})}/>}
    {target&&<div className="bank-arrange-status"><b>{actionLabel(target.action)} {labelAddress(target.source)}:</b> Click another user slot. <button className="midi-secondary" onClick={()=>setTarget(null)}>Cancel</button></div>}
    {busy&&<div className="bank-arrange-status" role="status"><LoaderCircle size={15} className="spin"/>{busy} Keep the Take 5 connected.</div>}
    {midiError&&midiError!==status?.slotFailure&&<div className="bank-warning" role="alert"><CircleAlert size={15}/>{midiError}<button onClick={()=>setMidiError("")}>Dismiss</button></div>}
    {message&&<div className="bank-arrange-status" role="status">{message}</div>}
    <div className="bank-legend"><span><i className="library"/> In library</span><span><i className="outside"/> Not in library</span><span><i className="init"/> Init program</span><span><i className="unread"/> Not read</span><span><i className="recorded"/> Not compared</span>{groups==="factory"&&<span>{banks.every(b=>b.writeProtected)&&<LockKeyhole size={12}/>} {banks.every(b=>b.writeProtected)?"Read-only factory":"Factory collection · hardware-editable"}</span>}</div>
    <div className="bank-scroll">
      {inventory&&banks.length>0?<table className="bank-grid" aria-label={inventory.label+" "+groups+" bank map"} style={{minWidth:Math.max(720,columns*56+60)}}>
        <thead><tr><th scope="col">Bank</th>{Array.from({length:columns},(_,i)=><th scope="col" key={i}>{String(i+1).padStart(2,"0")}</th>)}</tr></thead>
        <tbody>{banks.map(b=><tr key={b.number}><th scope="row" title={b.writeProtected?"Read-only factory bank":undefined}>{b.writeProtected&&<LockKeyhole size={10}/>} {b.label}</th>
          {Array.from({length:columns},(_,i)=>{const s=i+1;if(s>b.programs)return <td key={s}/>;
            const r=rows.get(addressKey(b.number,s)),label=fmt(b,s),chosen=bank?.number===b.number&&slot===s;
            const matches=!term||label.toLocaleLowerCase().includes(term)||r?.name.toLocaleLowerCase().includes(term);
            return <td key={s}><button aria-label={label+" · "+(r?.name||"Not read")} title={label+" · "+(r?.name||"Not read")+" · "+stateLabel(r)+(r?" · "+r.source+" · "+stamp(r.at):"")} aria-pressed={chosen}
                        className={"bank-slot "+state(r)+(chosen?" selected":"")+(!matches?" dimmed":"")} disabled={!!busy||!!review||!!target&&(b.writeProtected||same({bank:b.number,slot:s},target.source))}
                        onClick={()=>clickSlot({bank:b.number,slot:s})} onContextMenu={e=>{if(!live||busy||review||target)return;e.preventDefault();onSelect({bank:b.number,slot:s});setMenu({address:{bank:b.number,slot:s},x:Math.max(6,Math.min(e.clientX,window.innerWidth-210)),y:Math.max(6,Math.min(e.clientY,window.innerHeight-185))})}}>
                <span>{r?.name||"—"}</span><i aria-hidden="true"/>
              </button></td>
          })}
        </tr>)}</tbody>
      </table>:<div className="empty"><Grid2X2 size={28}/><b>{loading?"Loading bank map…":"Bank map unavailable"}</b></div>}
    </div>
    {bank&&inventory&&<div className="bank-selection">
      <div className="bank-selected-info"><div className="bank-address">{fmt(bank,slot)} {bank.writeProtected&&<LockKeyhole size={13}/>}</div><b title={observation?.name}>{observation?.name||"Not read yet"}</b><small>{observation?stateLabel(observation)+" · "+observation.source+" · "+stamp(observation.at):"No recorded sound at this address."}</small></div>
      <div className="bank-selected-actions">
        {observation?.key&&<button className="midi-secondary" disabled={!!busy||!!target||!!review} onClick={()=>onLibrary(observation.key!)}><Library size={14}/> Library preset</button>}
        {live&&<button className="midi-secondary" disabled={!auditionReady||!!target||!!review} onClick={()=>audition({bank:bank.number,slot})}><Play size={14}/> Audition</button>}
        {live&&!bank.writeProtected&&<><button className="midi-secondary" disabled={!ready||!!target||!!review} onClick={()=>arrange("swap",{bank:bank.number,slot})}><ArrowLeftRight size={14}/> Swap</button><button className="midi-secondary" disabled={!ready||!!target||!!review} onClick={()=>arrange("move",{bank:bank.number,slot})}><ArrowRight size={14}/> Move</button><button className="midi-secondary bank-delete" disabled={!ready||!!target||!!review} onClick={()=>arrange("delete",{bank:bank.number,slot})}><Trash2 size={14}/> Delete</button></>}
        {inventory.canRead&&<button className="midi-secondary" disabled={!!busy||!!target||!!review} onClick={()=>onRead({bank:bank.number,slot})}><Archive size={14}/> Read / backup</button>}
        {inventory.canRestore&&!bank.writeProtected&&<button className="action-primary" disabled={!!busy||!!target||!!review} onClick={()=>onRestore({bank:bank.number,slot})}><RotateCcw size={14}/> Restore here</button>}
        {!inventory.canRead&&<span className="small-note">Live reads and writes will arrive with device integration.</span>}
      </div>
    </div>}
    {menu&&<div className="bank-context" style={{left:menu.x,top:menu.y}} aria-label="Preset actions" onPointerDown={e=>e.stopPropagation()}>
      <small>{menu.address.bank<=16?labelAddress(menu.address):"F"+(menu.address.bank-16)+"-"+String(menu.address.slot).padStart(2,"0")}</small>
      <button disabled={!auditionReady} onClick={()=>{setMenu(null);audition(menu.address)}}><Play size={15}/> Audition</button>
      {menu.address.bank<=16&&<><button disabled={!ready} onClick={()=>arrange("swap",menu.address)}><ArrowLeftRight size={15}/> Swap with…</button>
      <button disabled={!ready} onClick={()=>arrange("move",menu.address)}><ArrowRight size={15}/> Move to…</button>
      <button className="bank-delete" disabled={!ready} onClick={()=>arrange("delete",menu.address)}><Trash2 size={15}/> Delete (Basic Program)</button></>}
    </div>}
    {review&&<dialog ref={dialog} className="preset-dialog" aria-label={actionLabel(review.action)+" presets"} onCancel={e=>{e.preventDefault();setReview(null)}}>
      <header><h2>{actionLabel(review.action)} presets</h2></header>
      <div className="edit-content">
        <p>Rollback verified locally and in the Drive folder. Review the actual sounds read from the Take 5.</p>
        {review.action==="move"&&<p className="midi-warning">The destination sound will be replaced; the original slot becomes Basic Program. Use Swap to keep both sounds on the synth.</p>}
        <table className="capture-table"><thead><tr><th>Slot</th><th>Current</th><th>After</th></tr></thead><tbody>{review.plan.rows.map(r=><tr key={r.destination}><td>{r.destination}</td><td>{r.current}</td><td>{r.incoming}</td></tr>)}</tbody></table>
        <small className="small-note">{review.plan.changed} slot(s) to write. No stored preset has been changed yet.</small>
      </div>
      <footer><button onClick={()=>setReview(null)}>Cancel</button><button className="action-primary" disabled={!ready} onClick={apply}>Confirm {actionLabel(review.action).toLowerCase()}</button></footer>
    </dialog>}
  </section>
}
