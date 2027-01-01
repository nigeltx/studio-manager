import {useEffect, useState, useCallback} from "react";
import {invoke} from "@tauri-apps/api/core";
import {Search, Star, Database, X, CircleAlert, RefreshCw, ChevronDown, ChevronLeft, ChevronRight, Rows3, LayoutGrid, SlidersHorizontal, Minus, Maximize2, PanelRightClose, LoaderCircle, LockKeyhole, FileAudio, Folder, Layers, Check} from "lucide-react";
import {type PresetRow,type PresetStatus,type PresetPage,type PresetDetail,type Query,readPresetPrefs,emptyQuery,visiblePack,formatPresetType,pageRange,dateTime,basename,validatePage} from "./presetModel";

import {PresetActionDialog,PreviewPlayer,type Action,type EditRequest} from "./PresetActions";
import {Take5Panel,midiRequest,type MidiStatus} from "./Take5Panel";
import {Cable} from "lucide-react";
import {BankWorkspace,supportsBanks,type Address} from "./BankWorkspace";

async function api<T>(operation:"status"|"import"|"query"|"detail"|"edit"|"preview",request?:Query|{key:string;index?:number}|EditRequest):Promise<T> {
  return invoke<T>("presets_request",{operation,request:request??null});
}
const n = (x:number)=>x.toLocaleString();
const message = (e:unknown)=>e instanceof Error ? e.message : String(e);
function Stars({rating}: {rating:number}) {return <span className="stars" aria-label={rating?rating+" out of 5 stars":"Unrated"}>{Array.from({length:5},(_,i)=><Star key={i} size={13} className={i<rating?"filled":""}/>)}</span>}
function RecordMarks({row}:{row:PresetRow}){return <span className="record-marks">{row.factory&&<span className="record-mark factory">Factory</span>}{row.blank&&<span className="record-mark">Blank</span>}{row.onRecord&&<span className="record-mark" title="Last recorded slot, not a live device check">Slot on record</span>}{row.hasPreview&&<FileAudio size={14} aria-label="Preview on record" />}</span>}
function Select({label,children,value,onChange,wide=false}:{label:string;children:React.ReactNode;value:string;onChange:(v:string)=>void;wide?:boolean}){return <div className={"select-wrap"+(wide?" pack-select":"")}><select aria-label={label} title={wide?(value||"All packs"):undefined} value={value} onChange={e=>onChange(e.target.value)}>{children}</select><ChevronDown size={13}/></div>}
function PresetInspector({row,details,loading,error,onClose,onEdit,onCrate,onAudition}:{row:PresetRow|undefined;details:PresetDetail|null;loading:boolean;error:string;onClose:()=>void;onEdit:()=>void;onCrate:()=>void;onAudition:()=>void}){
  return <aside className="inspector preset-inspector" aria-label="Selected preset details">
    <div className="inspector-header"><span>DETAILS</span><button className="icon-button" aria-label="Close details" onClick={onClose}><PanelRightClose size={17}/></button></div>
    {!row?<div className="detail-block"><p>Select a preset.</p></div>:<>
      <div className="detail-top"><div className="detail-icon"><SlidersHorizontal size={26} strokeWidth={1.6}/></div>
        <div className="detail-id">{row.id||"No assigned ID"}</div><h2>{row.name}</h2><RecordMarks row={row}/></div>
      <div className="inspector-actions"><button className="action-primary" disabled={!details||details.row.key!==row.key||loading} onClick={onEdit}>Edit metadata</button><button disabled={!details||details.row.key!==row.key||loading} onClick={onCrate}>Add to crate</button>{row.instrumentKey==="take5"&&row.kind==="sound"&&<button onClick={onAudition}><Cable size={13}/> Take 5 audition</button>}</div>
      <div className="properties">
        <div><small>Instrument</small><b>{row.instrument}</b></div><div><small>Type</small><b>{formatPresetType(row)}</b></div>
        {row.kind==="sound"&&<div><small>Type origin</small><b>{row.typeUser?"Set by you":row.typeWhy||"Guessed"}</b></div>}
        <div><small>Format</small><b>{row.format||"Not recorded"}</b></div>
        <div><small>Pack</small><b>{row.pack||"Not recorded"}</b></div>
        {row.matchedPack&&row.matchedPack!==row.pack&&<div><small>Matching pack</small><b>{row.matchedPack}</b></div>}
        <div><small>Source</small><b>{row.source.join(", ")||"Not recorded"}</b></div>
        <div><small>Rating</small><Stars rating={row.rating}/></div>
        <div><small>Live copies</small><b>{n(row.copies)}</b></div>
        <div><small>Slot on record</small><b>{row.slots||"Not recorded"}</b></div>
      </div>
      {loading?<div className="detail-block"><p className="loading-inline"><LoaderCircle className="spin" size={14}/> Loading metadata…</p></div>:error?<div className="detail-block"><p role="alert" className="preset-error-text">{error}</p></div>:details&&<>
        <div className="detail-block"><h3>Preview recordings <span>{details.previews.length}</span></h3><PreviewPlayer key={details.row.key} detail={details} load={index=>api("preview",{key:details.row.key,index})}/></div>
        <div className="detail-block"><h3>Tags</h3>{details.tags.length?<div className="tag-list">{details.tags.map(t=><span key={t.name} className={"preset-tag "+(t.confirmed?"confirmed":"")} title={t.confirmed?"Confirmed":"Suggested / from file"}>{t.confirmed?<Check size={11}/>:null}{t.name}{!t.confirmed?" · suggested":""}</span>)}</div>:<p>No tags.</p>}</div>
        <div className="detail-block"><h3>Notes</h3><p className="preserve-notes">{details.notes||"No notes."}</p></div>
        <div className="detail-block"><h3>Crates <span>{details.crates.length}</span></h3>{details.crates.length?<ul className="metadata-list">{details.crates.map(c=><li key={c}><Layers size={13}/>{c}</li>)}</ul>:<p>Not in a saved crate.</p>}</div>
        <div className="detail-block"><h3>Recorded slots <span>{details.slots.length}</span></h3>{details.slots.length?<ul className="metadata-list">{details.slots.map((s,i)=><li key={i}><span><b>{s.instrument} · {s.place||[s.bank,s.slot].join("-")}</b><small>{s.how||"Recorded"} · {dateTime(s.read_at)}</small></span></li>)}</ul>:<p>No slots on record.</p>}<p className="small-note">These are historical records, not live instrument status.</p></div>
        <div className="detail-block"><h3>Source locations <span>{details.origins.length}</span></h3>{details.origins.length?<ul className="metadata-list">{details.origins.map((o,i)=><li key={i}><Folder size={13}/><span><b>{o.rel}</b><small>{o.type}{o.pack?" · "+o.pack:""}{o.bank!=null?" · bank "+o.bank+", slot "+String(o.slot??""):""}</small></span></li>)}</ul>:<p>No source file on record.</p>}
          {details.files.length>0&&<><h3 className="sub-meta">Patches folder</h3><ul className="metadata-list">{details.files.map(f=><li key={f.path}><Folder size={13}/><span title={f.path}>{f.folder?f.folder+" / ":""}{basename(f.path)}</span></li>)}</ul></>}</div>

        <div className="detail-block"><h3>Last heard (V1 record)</h3><p>{dateTime(details.lastHeard)} · {n(details.timesHeard)} times</p></div>
      </>}
    </>}
  </aside>
}

export function PresetsWorkspace({inspector,setInspector,dense,setDense,onCount}:{inspector:boolean;setInspector:(v:boolean)=>void;dense:boolean;setDense:(v:boolean)=>void;onCount:(n:number)=>void}){
  const [info,setInfo]=useState<PresetStatus|null>(null);
  const [statusError,setStatusError]=useState("");
  const [importError,setImportError]=useState("");
  const [importing,setImporting]=useState(false);
  const [statusRetry,setStatusRetry]=useState(0);
  const [filter,setFilter]=useState<Query>(()=>{const f=readPresetPrefs().filter;return {...f,synth:f.synth||"take5"}});
  const [workspaceView,setWorkspaceView]=useState<"banks"|"library">(()=>{try{return localStorage.getItem("sm2-preset-workspace")==="library"?"library":"banks"}catch{return "banks"}});
  const [bankRefresh,setBankRefresh]=useState(0);
  const [addresses,setAddresses]=useState<Record<string,Address>>({});
  const [midiAddress,setMidiAddress]=useState<Address|undefined>();
  const [restoreTarget,setRestoreTarget]=useState<Address|undefined>();
  const [bankLookup,setBankLookup]=useState("");
  const [page,setPage]=useState<PresetPage|null>(null);
  const [loading,setLoading]=useState(false);
  const [queryError,setQueryError]=useState("");
  const [selected,setSelected]=useState("");
  const [detail,setDetail]=useState<PresetDetail|null>(null);
  const [detailError,setDetailError]=useState("");
  const [detailLoading,setDetailLoading]=useState(false);
  const [view,setView]=useState<"table"|"cards">(()=>readPresetPrefs().view);

  const [checked,setChecked]=useState<string[]>([]);
  const [action,setAction]=useState<Action|null>(null);
  const [notice,setNotice]=useState("");
  const [midiOpen,setMidiOpen]=useState(false);
  const [midiTab,setMidiTab]=useState<"connection"|"backup">("connection");
  const bankMode=workspaceView==="banks"&&supportsBanks(filter.synth);
  const [midiState,setMidiState]=useState<MidiStatus|null>(null);
  useEffect(()=>{
    if(midiOpen||filter.synth!=="take5")return;
    let active=true;
    midiRequest<MidiStatus>("status").then(v=>{if(active)setMidiState(v)}).catch(()=>{if(active)setMidiState(null)});
    return()=>{active=false};
  },[midiOpen,filter.synth]);
  useEffect(()=>{try{localStorage.setItem("sm2-presets-prefs",JSON.stringify({filter:{...filter,page:0,key:undefined},view}));localStorage.setItem("sm2-preset-workspace",workspaceView)}catch{}},[filter,view,workspaceView]);
  const updateInfo=useCallback((v:PresetStatus)=>{setInfo(v);onCount(v.available?v.total:0)},[onCount]);
  useEffect(()=>{
    let active=true;
    setStatusError("");api<PresetStatus>("status").then(v=>{if(active)updateInfo(v)}).catch(e=>{if(active)setStatusError(message(e))});
    return()=>{active=false};
  },[statusRetry,updateInfo]);
  useEffect(()=>{
    if(!info?.available||importing||bankMode)return;
    let active=true;
    setLoading(true);setQueryError("");
    const timer=setTimeout(()=>{
      api<unknown>("query",bankLookup?{...filter,key:bankLookup}:filter).then(validatePage).then(result=>{
        if(!active)return;
        setPage(result);setLoading(false);setChecked([]);
        setSelected(prev=>result.rows.some(r=>r.key===prev)?prev:result.rows[0]?.key||"");
      }).catch(e=>{if(active){setQueryError(message(e));setPage(null);setSelected("");setLoading(false)}});
    },filter.text?220:0);
    return()=>{active=false;clearTimeout(timer)};
  },[info,filter,importing,bankMode,bankLookup]);
  useEffect(()=>{
    if(bankMode||!selected||!info?.available||importing||!inspector){setDetail(null);setDetailLoading(false);return}
    let active=true;
    setDetail(null);setDetailError("");setDetailLoading(true);
    api<PresetDetail>("detail",{key:selected}).then(v=>{if(active&&v?.row?.key===selected){setDetail(v);setDetailLoading(false)}})
      .catch(e=>{if(active){setDetailError(message(e));setDetailLoading(false)}});
    return()=>{active=false};
  },[selected,info,importing,inspector,bankMode]);
  const clear=()=>{setBankLookup("");setFilter({...emptyQuery,synth:filter.synth});setChecked([])};
  const change=(patch:Partial<Query>)=>{setBankLookup("");setChecked([]);setFilter(v=>({...v,...patch,page:patch.page??0}))};
  const chooseInstrument=(synth:string)=>{setBankLookup("");setFilter({...emptyQuery,synth});setSelected("");setChecked([]);setPage(null);setWorkspaceView(supportsBanks(synth)?"banks":"library")};
  const showLibrary=(key:string)=>{setPage(null);setFilter({...emptyQuery,synth:filter.synth});setBankLookup(key);setSelected(key);setInspector(true);setWorkspaceView("library")};
  const openMidi=(tab:"connection"|"backup",address?:Address,target?:Address)=>{setMidiAddress(address);setRestoreTarget(target);setMidiTab(tab);setMidiOpen(true)};
  const current=page?.rows.find(r=>r.key===selected&&r.instrumentKey===filter.synth);
  const choose=(row:PresetRow)=>{setSelected(row.key);setInspector(true)};
  const range=page?pageRange(page):null;
  const selectedRows=page?.rows.filter(r=>checked.includes(r.key))??[];
  const activeCrate=info?.crates.find(c=>c.name===filter.crate);
  function toggle(key:string){setChecked(v=>v.includes(key)?v.filter(x=>x!==key):[...v,key])}
  async function save(edit:EditRequest){
    const result=await api<PresetStatus>("edit",edit);
    if(edit.op==="crate_rename"&&filter.crate===edit.name)change({crate:edit.newName.trim()});
    if(edit.op==="crate_delete"&&filter.crate===edit.name)change({crate:""});
    updateInfo(result);setNotice("Saved to V2.");setChecked([]);
  }
  useEffect(()=>{
    if(info?.available && filter.crate && !info.crates.some(c=>c.name===filter.crate))setFilter(v=>({...v,crate:"",page:0}));
  },[info,filter.crate]);
  async function loadV1(){
    setImportError("");setImporting(true);
    try{
      const result=await api<PresetStatus>("import");
      updateInfo(result);setPage(null);setSelected("");setFilter({...emptyQuery,synth:filter.synth});setBankLookup("");setChecked([]);setBankRefresh(x=>x+1);
    }catch(e){setImportError(message(e))}
    finally{setImporting(false)}
  }
  return <>
    <div className="instrument-workspace-bar">
      <div className="instrument-picker"><label>Instrument</label><Select label="Instrument filter" value={filter.synth} onChange={chooseInstrument}>{[...new Map([["take5",{key:"take5",label:"Sequential Take 5"}],["sub37",{key:"sub37",label:"Moog Subsequent 37"}],...(info?.instruments??[]).filter(o=>!supportsBanks(o.key)).map(o=>[o.key,o] as const),...(!supportsBanks(filter.synth)&&!info?.instruments.some(o=>o.key===filter.synth)?[[filter.synth,{key:filter.synth,label:filter.synth}] as const]:[])]).values()].map(o=><option key={o.key} value={o.key}>{o.label}</option>)}</Select></div>
      <div className="instrument-tabs" role="group" aria-label="Preset workspace view">{supportsBanks(filter.synth)&&<button className={bankMode?"active":""} aria-pressed={bankMode} onClick={()=>setWorkspaceView("banks")}><LayoutGrid size={15}/> Banks &amp; Programs</button>}<button className={!bankMode?"active":""} aria-pressed={!bankMode} onClick={()=>{setBankLookup("");setWorkspaceView("library")}}><Database size={15}/> Preset Library</button></div>
      {filter.synth==="take5"&&<div className="device-actions"><small>{midiState?.recoveryPending||midiState?.slotRecoveryPending?"Recovery required":midiState?.settings?"Ports saved":"USB MIDI"}</small><button className="midi-secondary" disabled={importing} onClick={()=>openMidi("connection")}>Instrument connection</button><button className="midi-secondary" disabled={importing} onClick={()=>openMidi("backup",bankMode?addresses[filter.synth]:undefined)}>Read &amp; backup</button></div>}
    </div>
    {midiOpen&&<Take5Panel initialTab={midiTab} initialAddress={midiAddress} restoreTarget={restoreTarget} selected={bankMode?null:current??null} onClose={()=>{setMidiOpen(false);setBankRefresh(x=>x+1)}}/>}
    <div className="snapshot-strip">
      <div className="snapshot-icon"><Database size={19}/></div>
      <div className="snapshot-copy"><b>{info?.available?"V2 preset library":"Read your V1 preset library"}</b><small>{info?.available?n(info.byInstrument?.[filter.synth]?.count??0)+" presets for this instrument · Loaded "+dateTime(info.capturedAt)+" · "+n(info.edits)+" local edits":"A separate local library preserves your presets and metadata."}</small></div>
      <button className="action-primary" disabled={importing||!info&&!statusError} onClick={loadV1}>{importing?<LoaderCircle className="spin" size={16}/>:<RefreshCw size={16}/>} {importing?"Loading…":info?.available?"Refresh from V1":"Load V1 presets"}</button>
    </div>
    <div className="snapshot-hint"><LockKeyhole size={14}/><span>Close Studio Manager 1.x before loading or refreshing. Edits remain in V2, including after refresh. V1 and stored instrument presets are unchanged.</span></div>
    {statusError&&<div className="preset-alert" role="alert"><CircleAlert size={17}/><span>{statusError}</span><button onClick={()=>setStatusRetry(x=>x+1)}>Retry</button></div>}
    {importError&&<div className="preset-alert" role="alert"><CircleAlert size={17}/><span>{importError}{info?.available?" The previous snapshot is still available.":""}</span><button aria-label="Dismiss warning" onClick={()=>setImportError("")}><X size={16}/></button></div>}
    {importing&&<div className="snapshot-progress" role="status"><LoaderCircle size={15} className="spin"/> Copying and checking the local V1 index. Larger libraries may take a little while.</div>}
    {bankMode?<BankWorkspace key={filter.synth} synth={filter.synth} refresh={bankRefresh} selected={addresses[filter.synth]??null} onSelect={a=>setAddresses(v=>({...v,[filter.synth]:a}))} onRead={a=>openMidi("backup",a)} onRestore={a=>openMidi("backup",a,a)} onLibrary={showLibrary}/>:!info?.available?<div className="content preset-empty"><div className="empty"><Database size={36}/><b>{info?"Your library hasn't been loaded yet":"Checking for a saved library…"}</b><p>{info?"Load a copy of the V1 preset index to explore your real presets. No source files will be scanned.":"The fixture preview remains available."}</p></div></div>:<>
      <div className="toolbar preset-toolbar">
        <label className="search"><Search size={17}/><input id="search" aria-label="Search presets" placeholder="Search name, ID, tag:warm, rating:>=4…" maxLength={512} value={filter.text} onChange={e=>change({text:e.target.value})} disabled={importing}/><kbd>Ctrl K</kbd></label>
        <Select label="Type filter" value={filter.ptype} onChange={ptype=>change({ptype})}><option value="">All types</option>{info.types.map(t=><option key={t}>{t}</option>)}</Select>
        <Select label="Source filter" value={filter.source} onChange={source=>change({source})}><option value="">All sources</option>{(info.byInstrument?.[filter.synth]?.sources??[]).map(o=><option key={o.key} value={o.key}>{o.label}</option>)}</Select>
        <Select label="Pack filter" wide value={filter.pack} onChange={pack=>change({pack})}><option value="">All packs</option>{(info.byInstrument?.[filter.synth]?.packs??[]).map(pack=><option key={pack} value={pack}>{pack}</option>)}</Select>
        <Select label="Rating filter" value={String(filter.rating)} onChange={rating=>change({rating:Number(rating)})}><option value="0">Any rating</option>{[1,2,3,4,5].map(x=><option key={x} value={x}>{x}+ stars</option>)}</Select>
        <Select label="Sort by" value={filter.sort} onChange={sort=>change({sort:sort as Query["sort"]})}><option value="name">Name</option><option value="rating">Rating</option><option value="id">ID</option><option value="recent">Last heard</option></Select>
        <div className="view-switch"><button className={view==="table"?"chosen":""} aria-label="Table view" onClick={()=>setView("table")}><Rows3 size={17}/></button><button className={view==="cards"?"chosen":""} aria-label="Card view" onClick={()=>setView("cards")}><LayoutGrid size={16}/></button></div>
        <button className="icon-button density" title={dense?"Comfortable rows":"Compact rows"} aria-label={dense?"Comfortable rows":"Compact rows"} onClick={()=>setDense(!dense)}>{dense?<Maximize2 size={16}/>:<Minus size={18}/>}</button>
      </div>
      <div className="crate-bar">
        <Select label="Crate filter" wide value={filter.crate} onChange={crate=>change({crate})}><option value="">All crates</option>{info.crates.map(c=><option key={c.name} value={c.name}>{c.query!==null?"Smart · ":""}{c.name}</option>)}</Select>
        <Select label="Preset status filter" value={filter.state} onChange={state=>change({state})}><option value="">Any status</option>{[["preview","Has recording"],["unrated","Unrated"],["heard","Heard"],["unheard","Unheard"],["onsynth","Recorded slot"],["dupe","Multiple copies"],["factory","Factory"],["blank","Blank"]].map(([k,v])=><option key={k} value={k}>{v}</option>)}</Select>
        <button disabled={importing} onClick={()=>setAction({kind:"create",query:filter.text})}>+ New crate</button>
        {activeCrate&&<><button disabled={importing} onClick={()=>setAction({kind:"rename",crate:activeCrate})}>Rename</button>{activeCrate.query!==null&&<button disabled={importing} onClick={()=>setAction({kind:"rule",crate:activeCrate})}>Edit rule</button>}<button disabled={importing} onClick={()=>setAction({kind:"delete",crate:activeCrate})}>Delete</button></>}
        {notice&&<span role="status" className="save-notice">{notice}</span>}
      </div>
      {queryError&&<div className="preset-alert" role="alert"><CircleAlert size={17}/><span>{queryError}</span><button onClick={clear}>Clear search</button></div>}
      <div className="content preset-content">
        <div className="list-pane">
          <div className="resultline"><span>{loading?<span className="loading-inline"><LoaderCircle size={14} className="spin"/> Searching…</span>:page&&range?range.first===0?"0 matching presets":n(range.first)+"–"+n(range.last)+" of "+n(page.total)+" matching presets":"No results"}</span>{(bankLookup||filter.text||filter.ptype||filter.source||filter.pack||filter.crate||filter.state||filter.rating!==0)&&<button onClick={clear}>Clear filters</button>}</div>
          {!!selectedRows.length&&<div className="bulkbar"><b>{selectedRows.length} selected</b><button disabled={loading||importing} onClick={()=>setAction({kind:"metadata",rows:selectedRows,detail:selectedRows.length===1&&detail?.row.key===selectedRows[0].key?detail:null})}>Edit selected</button><button disabled={loading||importing} onClick={()=>setAction({kind:"members",rows:selectedRows})}>Manage crates</button><button onClick={()=>setChecked([])}>Clear selection</button></div>}
          {page&&page.rows.length>0&&(view==="table"?<div className="table-scroll preset-table"><table><thead><tr><th>Name / ID <input type="checkbox" aria-label="Select page" disabled={loading||importing} checked={page.rows.length>0&&page.rows.every(r=>checked.includes(r.key))} onChange={e=>setChecked(e.target.checked?page.rows.map(r=>r.key):[])}/></th><th>Type</th><th>Pack / source</th><th>Rating</th></tr></thead><tbody>{page.rows.map(r=><tr key={r.key} className={selected===r.key?"selected":""} onClick={()=>choose(r)}><td><div className="row-select"><input type="checkbox" aria-label={"Select "+r.name} disabled={loading||importing} checked={checked.includes(r.key)} onClick={e=>e.stopPropagation()} onChange={()=>toggle(r.key)}/><button className="entry-name" onClick={()=>choose(r)}><span className="entry-icon"><SlidersHorizontal size={16}/></span><span><b title={r.name}>{r.name}</b><small>{r.id||"No assigned ID"}{r.slots?" · "+r.slots:""}</small></span></button></div><RecordMarks row={r}/></td><td title={formatPresetType(r)}>{formatPresetType(r)}</td><td title={[visiblePack(r),...(r.matchedPack&&r.matchedPack!==r.pack&&r.pack?["Primary pack: "+r.pack]:[]),...r.source].filter(Boolean).join(" · ")}>{visiblePack(r)||r.source.join(", ")||"—"}{visiblePack(r)&&r.source.length>0&&<small className="source-secondary">{r.source.join(", ")}</small>}</td><td><Stars rating={r.rating}/></td></tr>)}</tbody></table></div>:<div className="cards preset-cards">{page.rows.map(r=><div className={"card-select-wrap "+(selected===r.key?"selected":"")} key={r.key}><input type="checkbox" aria-label={"Select "+r.name} disabled={loading||importing} checked={checked.includes(r.key)} onChange={()=>toggle(r.key)}/><button className={"entry-card "+(selected===r.key?"selected":"")} onClick={()=>choose(r)}><span className="entry-icon"><SlidersHorizontal size={20}/></span><b>{r.name}</b><small>{r.id||"No assigned ID"}</small><span>{formatPresetType(r)} / {visiblePack(r)||r.source.join(", ")||"No pack"}</span><RecordMarks row={r}/><span className="card-bottom"><Stars rating={r.rating}/></span></button></div>)}</div>)}
          {!loading&&page?.rows.length===0&&<div className="empty"><Search size={28}/><b>No matching presets</b><p>Try another search or clear the filters.</p><button onClick={clear}>Clear filters</button></div>}
          {page&&range&&range.pages>0&&<div className="pagination"><button className="icon-button" aria-label="Previous page" disabled={page.page===0||loading||importing} onClick={()=>change({page:page.page-1})}><ChevronLeft size={17}/></button><span>Page {n(page.page+1)} of {n(range.pages)}</span><button className="icon-button" aria-label="Next page" disabled={page.page+1>=range.pages||loading||importing} onClick={()=>change({page:page.page+1})}><ChevronRight size={17}/></button></div>}
        </div>
        {inspector&&<PresetInspector row={current} details={detail} loading={detailLoading} error={detailError} onClose={()=>setInspector(false)} onEdit={()=>current&&setAction({kind:"metadata",rows:[current],detail})} onCrate={()=>current&&setAction({kind:"members",rows:[current]})} onAudition={()=>openMidi("connection")}/>}
      </div>
      {action&&<PresetActionDialog action={action} crates={info.crates} types={info.types} onClose={()=>setAction(null)} onSave={save}/>}
    </>}
  </>
}
