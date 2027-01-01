import React, {useEffect, useMemo, useState} from "react";
import { createRoot } from "react-dom/client";
import { AudioLines, Disc3, Drum, SlidersHorizontal, Waves, ListMusic, Search, Star, PanelRightClose, PanelRightOpen, ArrowUpRight, CircleAlert, ChevronDown, ChevronRight, CircleCheck, RotateCcw, ListFilter, Maximize2, Minus, ScanLine, LayoutGrid, Rows3 } from "lucide-react";
import { invoke } from "@tauri-apps/api/core";
import fixtures from "./fixtures.json";
import pkg from "../package.json";
import { allEntries, filtered, sections, validateSnapshot, type Entry, type Section, type Snapshot } from "./model";
import { PresetsWorkspace } from "./PresetsWorkspace";
import { Updates } from "./Updates";
import "./styles.css";

const icons = {Songs: ListMusic, Patterns: AudioLines, Presets: SlidersHorizontal, Kits: Drum, Samples: Disc3, Effects: Waves};
const native = typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
const fallback = validateSnapshot(fixtures);
function Stars({rating}: {rating:number}) {return <span className="stars" aria-label={rating+" out of 5 stars"}>{Array.from({length:5},(_,i)=><Star key={i} size={13} className={i<rating?"filled":""}/>)}</span>}
function Status({value}: {value:string}) {return <span className={"status "+(value==="Ready"?"ready":value==="In progress"?"progress":"")}><i/>{value}</span>}
function Logo(){return <div className="logo"><AudioLines size={22} strokeWidth={2.3}/></div>}
function App(){
  const [snapshot,setSnapshot]=useState<Snapshot>(fallback);
  const [engine,setEngine]=useState<"browser"|"connecting"|"ready"|"error">(native?"connecting":"browser");
  const [engineError,setEngineError]=useState("");
  const [section,setSection]=useState<Section>("Songs");
  const [selected,setSelected]=useState<string>("TM07");
  const [query,setQuery]=useState(""); const [instrument,setInstrument]=useState(""); const [status,setStatus]=useState("");
  const [sort,setSort]=useState<"name"|"rating"|"id">("id");
  const [inspector,setInspector]=useState(()=>{try{return localStorage.getItem("sm2-inspector")!=="false"}catch{return true}});
  const [dense,setDense]=useState(()=>{try{return localStorage.getItem("sm2-dense")==="true"}catch{return false}});
  const [view,setView]=useState<"table"|"cards">("table");
  const [retry,setRetry]=useState(0);
  const [presetMode,setPresetMode]=useState<"demo"|"library">("library");
  const [presetCount,setPresetCount]=useState<number|null>(null);
  useEffect(()=>{try{localStorage.setItem("sm2-inspector",String(inspector));localStorage.setItem("sm2-dense",String(dense))}catch{}},[inspector,dense]);
  const realPresets=native&&section==="Presets"&&presetMode==="library";
  useEffect(()=>{
    if(!native)return;
    let active=true;setEngine("connecting");setEngineError("");
    invoke<unknown>("fixture_snapshot").then(data=>{if(active){setSnapshot(validateSnapshot(data));setEngine("ready")}}).catch(error=>{if(active){setEngineError(String(error));setEngine("error")}});
    return ()=>{active=false};
  },[retry]);
  useEffect(()=>{
    const key=(e:KeyboardEvent)=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="k"){e.preventDefault();document.getElementById("search")?.focus()}};
    window.addEventListener("keydown",key);return ()=>window.removeEventListener("keydown",key);
  },[]);
  const entries=snapshot.sections[section];
  const visible=useMemo(()=>filtered(entries,query,instrument,status,sort),[entries,query,instrument,status,sort]);
  const current=visible.find(e=>e.id===selected)??visible[0];
  const links=allEntries(snapshot).filter(e=>current?.links.includes(e.id));
  const changeSection=(s:Section,id?:string)=>{setSection(s);if(s==="Presets")setPresetMode(id?"demo":"library");setQuery("");setInstrument("");setStatus("");setSelected(id??snapshot.sections[s][0]?.id??"");};
  const pick=(e:Entry)=>{setSelected(e.id);setInspector(true)};
  const activeFilters=!!(query||instrument||status);
  return <main className={"app "+(dense?"dense ":"")+(realPresets?"real-presets":"")}>
    <aside className="sidebar">
      <div className="brand"><Logo/><div><b>STUDIO<span> / </span>MANAGER</b><small>Studio workspace</small></div></div>
      <div className="nav-head">LIBRARY</div>
      <nav aria-label="Library">{sections.map(s=>{const Icon=icons[s];return <button key={s} className={"nav "+(section===s?"active":"")} onClick={()=>changeSection(s)} aria-current={section===s?"page":undefined}><Icon size={19}/><span>{s}</span><small>{native?(s==="Presets"?(section==="Presets"&&presetMode==="demo"?"Demo":presetCount==null?"—":presetCount.toLocaleString()):"Demo"):snapshot.sections[s].length}</small></button>})}</nav>
      <div className="sidebar-bottom"><div className="offline-icon"><ScanLine size={20}/></div><div><b>Preview workspace</b><small>{realPresets?"Instrument presets · manual MIDI":"Demo data · no MIDI"}</small></div></div>
      <div className="version">V2 · {pkg.version} <span>DEVELOPMENT</span></div>
    </aside>
    <section className="workspace">
      <header className="topbar"><div className="breadcrumb"><span>Library</span><ChevronRight size={14}/><b>{section}</b></div><div className="top-right">{native&&<Updates ready={engine==="ready"}/>}<span className="demo"><i/> {realPresets?"V2 LOCAL LIBRARY":"DEMO DATA"}</span><button className="icon-button" title={inspector?"Hide inspector":"Show inspector"} aria-label={inspector?"Hide inspector":"Show inspector"} onClick={()=>setInspector(v=>!v)}>{inspector?<PanelRightClose size={19}/>:<PanelRightOpen size={19}/>}</button></div></header>
      {engine==="error"&&<div className="error" role="alert"><CircleAlert size={17}/><div>Native engine unavailable. Only the demo data is available. <small>{engineError}</small></div><button onClick={()=>setRetry(x=>x+1)}>Retry</button></div>}
      <div className="heading"><h1>{section}</h1>{native&&section==="Presets"&&<button className="mode-toggle" onClick={()=>setPresetMode(realPresets?"demo":"library")}>{realPresets?"View demo data":"Open V1 library"}</button>}</div>
      {realPresets?<PresetsWorkspace inspector={inspector} setInspector={setInspector} dense={dense} setDense={setDense} onCount={setPresetCount}/>:<>
      <div className="toolbar">
        <label className="search"><Search size={17}/><input id="search" aria-label={"Search "+section} placeholder={"Search "+section.toLowerCase()+"…"} value={query} onChange={e=>setQuery(e.target.value)}/><kbd>Ctrl K</kbd></label>
        <div className="select-wrap"><ListFilter size={15}/><select aria-label="Instrument filter" value={instrument} onChange={e=>setInstrument(e.target.value)}><option value="">All instruments</option>{[...new Set(entries.map(e=>e.instrument))].sort().map(v=><option key={v}>{v}</option>)}</select><ChevronDown size={13}/></div>
        <div className="select-wrap status-wrap"><select aria-label="Status filter" value={status} onChange={e=>setStatus(e.target.value)}><option value="">All statuses</option>{[...new Set(entries.map(e=>e.status))].sort().map(v=><option key={v}>{v}</option>)}</select><ChevronDown size={13}/></div>
        <div className="select-wrap sort-wrap"><select aria-label="Sort by" value={sort} onChange={e=>setSort(e.target.value as typeof sort)}><option value="id">ID</option><option value="name">Name</option><option value="rating">Rating</option></select><ChevronDown size={13}/></div>
        <div className="view-switch"><button className={view==="table"?"chosen":""} aria-label="Table view" title="Table view" onClick={()=>setView("table")}><Rows3 size={17}/></button><button className={view==="cards"?"chosen":""} aria-label="Card view" title="Card view" onClick={()=>setView("cards")}><LayoutGrid size={16}/></button></div>
        <button className="icon-button density" title={dense?"Comfortable rows":"Compact rows"} aria-label={dense?"Comfortable rows":"Compact rows"} onClick={()=>setDense(v=>!v)}>{dense?<Maximize2 size={16}/>:<Minus size={18}/>}</button>
      </div>
      <div className="content">
        <div className="list-pane">
          <div className="resultline"><span>{visible.length} of {entries.length} {section.toLowerCase()}</span>{activeFilters&&<button onClick={()=>{setQuery("");setInstrument("");setStatus("")}}><RotateCcw size={13}/> Clear filters</button>}</div>
          {view==="table"?<div className="table-scroll"><table><thead><tr><th>Name / ID</th><th>{section==="Songs"?"Genre":"Type"}</th><th>Instrument</th><th>Status</th><th>Rating</th></tr></thead><tbody>{visible.map(e=><tr key={e.id} className={current?.id===e.id?"selected":""} onClick={()=>pick(e)}><td><button className="entry-name" onClick={()=>pick(e)}><span className="entry-icon">{React.createElement(icons[section],{size:17})}</span><span><b>{e.name}</b><small>{e.id} · {e.detail}</small></span></button></td><td>{e.category}</td><td>{e.instrument}</td><td><Status value={e.status}/></td><td><Stars rating={e.rating}/></td></tr>)}</tbody></table></div>:<div className="cards">{visible.map(e=><button key={e.id} className={"entry-card "+(current?.id===e.id?"selected":"")} onClick={()=>pick(e)}><span className="entry-icon">{React.createElement(icons[section],{size:20})}</span><b>{e.name}</b><small>{e.id} · {e.detail}</small><span>{e.instrument} / {e.category}</span><span className="card-bottom"><Status value={e.status}/><Stars rating={e.rating}/></span></button>)}</div>}
          {!visible.length&&<div className="empty"><Search size={28}/><b>No matching {section.toLowerCase()}</b><p>Try another search or clear your filters.</p><button onClick={()=>{setQuery("");setInstrument("");setStatus("")}}>Clear filters</button></div>}
        </div>
        {inspector&&<aside className="inspector" aria-label="Selected item details"><div className="inspector-header"><span>DETAILS</span><button className="icon-button" aria-label="Close details" onClick={()=>setInspector(false)}><PanelRightClose size={17}/></button></div>{current?<><div className="detail-top"><div className="detail-icon">{React.createElement(icons[section],{size:26,strokeWidth:1.6})}</div><div className="detail-id">{current.id}</div><h2>{current.name}</h2><Status value={current.status}/></div><div className="properties"><div><small>{section==="Songs"?"Genre":"Type"}</small><b>{current.category}</b></div><div><small>Instrument</small><b>{current.instrument}</b></div><div><small>Details</small><b>{current.detail}</b></div><div><small>Rating</small><Stars rating={current.rating}/></div></div><div className="detail-block"><h3>Notes</h3><p>{current.notes}</p></div><div className="detail-block"><h3>Linked assets <span>{links.length}</span></h3>{links.length?links.map(e=><button className="link-row" key={e.id} onClick={()=>changeSection(e.section,e.id)}><span className="entry-icon">{React.createElement(icons[e.section],{size:15})}</span><span><b>{e.name}</b><small>{e.section} · {e.id}</small></span><ArrowUpRight size={15}/></button>):<p>No linked assets.</p>}</div></>:<div className="detail-block"><p>No item selected.</p></div>}</aside>}
      </div>
      </>}
      <footer><span><CircleCheck size={14}/> {engine==="ready"?"Native studio engine online":engine==="connecting"?"Connecting to fixture engine…":engine==="error"?"Fallback demo":"Offline demo"}</span><span>{realPresets?"V2 instrument library · explicit MIDI":"Read-only · Demo data only"}</span></footer>
    </section>
  </main>
}
createRoot(document.getElementById("root")!).render(<App />);
