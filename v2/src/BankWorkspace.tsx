import {useEffect,useMemo,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {Archive,Grid2X2,Library,LockKeyhole,RefreshCw,Search,LoaderCircle,RotateCcw,CircleAlert} from "lucide-react";

export type Address={bank:number;slot:number};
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
    setGroup(next);const b=inventory?.banks.find(b=>b.group===next);if(b)onSelect({bank:b.number,slot:1});
  }
  return <section className="bank-workspace" aria-label="Bank and program manager">
    <div className="bank-head">
      <div className="bank-tabs" role="group" aria-label="Bank group">
        {(["user","factory"] as const).filter(g=>inventory?.banks.some(b=>b.group===g)).map(g=><button key={g} className={groups===g?"active":""} aria-pressed={groups===g} onClick={()=>changeGroup(g)}>{g==="user"?"User banks":"Factory banks"}<span>{inventory?.banks.filter(b=>b.group===g).length}</span></button>)}
      </div>
      <div className="bank-tools">
        <label className="search bank-search"><Search size={15}/><input id="search" aria-label="Find in bank map" placeholder="Find preset or slot…" value={search} onChange={e=>setSearch(e.target.value)}/></label>
        <button className="icon-button" title="Refresh recorded bank map" aria-label="Refresh recorded bank map" disabled={loading} onClick={()=>setRetry(x=>x+1)}><RefreshCw size={16}/></button>
      </div>
    </div>
    <div className="bank-info"><span>{loading?<><LoaderCircle size={13} className="spin"/> Loading recorded slots…</>:<>{captured.length} of {total} slots recorded{inventory?.libraryLoaded===false?" · Library not loaded":""}</>}</span><span>{synth==="sub37"?"Recorded V1 inventory · MIDI integration pending":"Last recorded sounds · not a live MIDI scan"}</span></div>
    {error&&<div className="bank-warning" role="alert"><CircleAlert size={15}/>{error}<button onClick={()=>setRetry(x=>x+1)}>Retry</button></div>}
    {inventory?.warnings.map(w=><div className="bank-warning" role="status" key={w}><CircleAlert size={15}/>{w}</div>)}
    <div className="bank-legend"><span><i className="library"/> In library</span><span><i className="outside"/> Not in library</span><span><i className="init"/> Init program</span><span><i className="unread"/> Not read</span><span><i className="recorded"/> Not compared</span>{groups==="factory"&&<span>{banks.every(b=>b.writeProtected)&&<LockKeyhole size={12}/>} {banks.every(b=>b.writeProtected)?"Read-only factory":"Factory collection · hardware-editable"}</span>}</div>
    <div className="bank-scroll">
      {inventory&&banks.length>0?<table className="bank-grid" aria-label={inventory.label+" "+groups+" bank map"} style={{minWidth:Math.max(720,columns*56+60)}}>
        <thead><tr><th scope="col">Bank</th>{Array.from({length:columns},(_,i)=><th scope="col" key={i}>{String(i+1).padStart(2,"0")}</th>)}</tr></thead>
        <tbody>{banks.map(b=><tr key={b.number}><th scope="row" title={b.writeProtected?"Read-only factory bank":undefined}>{b.writeProtected&&<LockKeyhole size={10}/>} {b.label}</th>
          {Array.from({length:columns},(_,i)=>{const s=i+1;if(s>b.programs)return <td key={s}/>;
            const r=rows.get(addressKey(b.number,s)),label=fmt(b,s),chosen=bank?.number===b.number&&slot===s;
            const matches=!term||label.toLocaleLowerCase().includes(term)||r?.name.toLocaleLowerCase().includes(term);
            return <td key={s}><button aria-label={label+" · "+(r?.name||"Not read")} title={label+" · "+(r?.name||"Not read")+" · "+stateLabel(r)+(r?" · "+r.source+" · "+stamp(r.at):"")} aria-pressed={chosen}
                        className={"bank-slot "+state(r)+(chosen?" selected":"")+(!matches?" dimmed":"")} onClick={()=>onSelect({bank:b.number,slot:s})}>
                <span>{r?.name||"—"}</span><i aria-hidden="true"/>
              </button></td>
          })}
        </tr>)}</tbody>
      </table>:<div className="empty"><Grid2X2 size={28}/><b>{loading?"Loading bank map…":"Bank map unavailable"}</b></div>}
    </div>
    {bank&&inventory&&<div className="bank-selection">
      <div className="bank-selected-info"><div className="bank-address">{fmt(bank,slot)} {bank.writeProtected&&<LockKeyhole size={13}/>}</div><b title={observation?.name}>{observation?.name||"Not read yet"}</b><small>{observation?stateLabel(observation)+" · "+observation.source+" · "+stamp(observation.at):"No recorded sound at this address."}</small></div>
      <div className="bank-selected-actions">
        {observation?.key&&<button className="midi-secondary" onClick={()=>onLibrary(observation.key!)}><Library size={14}/> Library preset</button>}
        {inventory.canRead&&<button className="midi-secondary" onClick={()=>onRead({bank:bank.number,slot})}><Archive size={14}/> Read / backup</button>}
        {inventory.canRestore&&!bank.writeProtected&&<button className="action-primary" onClick={()=>onRestore({bank:bank.number,slot})}><RotateCcw size={14}/> Restore here</button>}
        {!inventory.canRead&&<span className="small-note">Live reads and writes will arrive with device integration.</span>}
      </div>
    </div>}
  </section>
}
