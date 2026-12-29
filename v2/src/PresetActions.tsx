import {useEffect,useRef,useState} from "react";
import {X,Play,LoaderCircle} from "lucide-react";
import type {PresetDetail,PresetRow,Crate} from "./presetModel";

export type EditRequest =
  | {op:"metadata";keys:string[];changes:{rating?:number;notes?:string;types?:string[];addTags?:string[];removeTags?:string[]}}
  | {op:"crate_create";name:string;query:string}
  | {op:"crate_rename";name:string;newName:string}
  | {op:"crate_delete";name:string}
  | {op:"crate_rule";name:string;query:string}
  | {op:"crate_members";name:string;keys:string[];add:boolean};
export type Action = {kind:"metadata";rows:PresetRow[];detail?:PresetDetail|null}
  | {kind:"create";query:string}
  | {kind:"rename"|"delete"|"rule";crate:Crate}
  | {kind:"members";rows:PresetRow[]};

const tags=(s:string)=>Array.from(new Set(s.split(",").map(x=>x.trim()).filter(Boolean)));

export function PresetActionDialog({action,crates,types,onClose,onSave}:{action:Action;crates:Crate[];types:string[];onClose:()=>void;onSave:(edit:EditRequest)=>Promise<void>}){
  const dialog=useRef<HTMLDialogElement>(null);
  const rows="rows" in action?action.rows:[];
  const detail=action.kind==="metadata"?action.detail:null;
  const single=rows.length===1;
  const [rating,setRating]=useState(single?String(rows[0]?.rating??0):"");
  const [ratingChanged,setRatingChanged]=useState(false);
  const [notes,setNotes]=useState(detail?.notes??"");
  const [notesChanged,setNotesChanged]=useState(false);
  const [chosenTypes,setChosenTypes]=useState<string[]>(single&&rows[0]?.typeUser?rows[0].types:[]);
  const [typesChanged,setTypesChanged]=useState(false);
  const [addTags,setAddTags]=useState("");
  const [removeTags,setRemoveTags]=useState("");
  const [name,setName]=useState(action.kind==="rename"?action.crate.name:"");
  const [smart,setSmart]=useState(false);
  const [query,setQuery]=useState(action.kind==="create"?action.query:action.kind==="rule"?action.crate.query??"":"");
  const [membership,setMembership]=useState(crates.find(c=>c.query===null)?.name??"");
  const [add,setAdd]=useState(true);
  const [saving,setSaving]=useState(false);
  const [error,setError]=useState("");
  useEffect(()=>{dialog.current?.showModal()},[]);
  let title=action.kind==="metadata"?(single?"Edit preset metadata":"Edit "+rows.length+" presets"):action.kind==="create"?"New crate":action.kind==="rename"?"Rename crate":action.kind==="delete"?"Delete crate":action.kind==="rule"?"Edit smart crate":"Manage crate membership";
  async function submit(e:React.FormEvent){
    e.preventDefault();setError("");let edit:EditRequest;
    if(action.kind==="metadata"){
      const changes:Extract<EditRequest,{op:"metadata"}>["changes"]={};
      if(ratingChanged)changes.rating=Number(rating);
      if(notesChanged)changes.notes=notes;
      if(typesChanged)changes.types=chosenTypes;
      if(tags(addTags).length)changes.addTags=tags(addTags);
      if(tags(removeTags).length)changes.removeTags=tags(removeTags);
      if(!Object.keys(changes).length){setError("Make at least one change.");return}
      edit={op:"metadata",keys:rows.map(r=>r.key),changes};
    }else if(action.kind==="create"){
      if(smart&&!query.trim()){setError("Enter a search for the smart crate.");return}
      edit={op:"crate_create",name,query:smart?query:""};
    }else if(action.kind==="rename")edit={op:"crate_rename",name:action.crate.name,newName:name};
    else if(action.kind==="rule")edit={op:"crate_rule",name:action.crate.name,query};
    else if(action.kind==="delete")edit={op:"crate_delete",name:action.crate.name};
    else edit={op:"crate_members",name:membership,keys:rows.map(r=>r.key),add};
    setSaving(true);
    try{await onSave(edit);onClose()}catch(e){setError(String(e));setSaving(false)}
  }
  return <dialog ref={dialog} className="preset-dialog" aria-label={title} onCancel={e=>{e.preventDefault();if(!saving)onClose()}}>
    <form onSubmit={submit}>
      <header><h2>{title}</h2><button type="button" className="icon-button" aria-label="Cancel edit" disabled={saving} onClick={onClose}><X size={18}/></button></header>
      <div className="edit-content">
        <p className="small-note">{single?rows[0]?.name+" · ":rows.length?rows.length+" selected presets · ":""}Changes apply only to your V2 library.</p>
        {action.kind==="metadata"&&<>
          <label>Rating<select aria-label="Edit rating" value={rating} onChange={e=>{setRating(e.target.value);setRatingChanged(e.target.value!=="")}}>{!single&&<option value="">Keep existing ratings</option>}<option value="0">Unrated</option>{[1,2,3,4,5].map(x=><option key={x} value={x}>{x} stars</option>)}</select></label>
          {rows.every(r=>r.kind==="sound")&&<fieldset><legend>Types</legend><div className="type-options">{types.filter(t=>t!=="Drums").map(t=><label key={t}><input type="checkbox" checked={chosenTypes.includes(t)} onChange={e=>{setTypesChanged(true);setChosenTypes(v=>e.target.checked?t==="Unknown"?[t]:[...v.filter(x=>x!=="Unknown"),t]:v.filter(x=>x!==t))}}/>{t}</label>)}</div><button type="button" className="text-action" onClick={()=>{setChosenTypes([]);setTypesChanged(true)}}>Use guessed types</button><small>{typesChanged?"Type selection will be saved.":"Existing types will be kept unless changed."} Imported IDs stay unchanged.</small></fieldset>}
          {detail&&<div className="tag-list">{detail.tags.map(t=><button key={t.name} type="button" className="preset-tag" title={t.confirmed?"Queue removal":"Queue confirmation"} onClick={()=>t.confirmed?setRemoveTags(v=>tags(v+","+t.name).join(", ")):setAddTags(v=>tags(v+","+t.name).join(", "))}>{t.name} {t.confirmed?"−":"+"}</button>)}</div>}
          <label>Add / confirm tags<input aria-label="Add tags" placeholder="warm, evolving" value={addTags} maxLength={500} onChange={e=>setAddTags(e.target.value)}/></label>
          <label>Remove tags<input aria-label="Remove tags" placeholder="Comma-separated tags" value={removeTags} maxLength={500} onChange={e=>setRemoveTags(e.target.value)}/></label>
          <label>{single?"Notes":"Replace notes on selected presets (leave untouched to keep)"}<textarea aria-label="Edit notes" rows={4} maxLength={4000} value={notes} onChange={e=>{setNotes(e.target.value);setNotesChanged(true)}}/></label>
        </>}
        {(action.kind==="create"||action.kind==="rename")&&<label>Crate name<input required maxLength={120} aria-label="Crate name" value={name} onChange={e=>setName(e.target.value)}/></label>}
        {action.kind==="create"&&<><label className="check-line"><input type="checkbox" checked={smart} onChange={e=>setSmart(e.target.checked)}/> Smart crate (saved search)</label>{smart&&<label>Search rule<input aria-label="Smart crate query" required maxLength={512} value={query} onChange={e=>setQuery(e.target.value)} placeholder="type:bass rating:>=4"/></label>}</>}
        {action.kind==="rule"&&<label>Search rule<input aria-label="Smart crate query" required maxLength={512} value={query} onChange={e=>setQuery(e.target.value)}/></label>}
        {action.kind==="delete"&&<p>Delete “{action.crate.name}” and its local membership? Presets and original V1 crates will not be deleted.</p>}
        {action.kind==="members"&&<><label>Manual crate<select aria-label="Membership crate" value={membership} onChange={e=>setMembership(e.target.value)} required>{crates.filter(c=>c.query===null).map(c=><option key={c.name}>{c.name}</option>)}</select></label><label>Action<select aria-label="Membership action" value={add?"add":"remove"} onChange={e=>setAdd(e.target.value==="add")}><option value="add">Add presets</option><option value="remove">Remove presets</option></select></label></>}
        {error&&<p className="preset-error-text" role="alert">{error}</p>}
      </div>
      <footer><button type="button" disabled={saving} onClick={onClose}>Cancel</button><button className="action-primary" type="submit" disabled={saving||(action.kind==="members"&&!membership)}>{saving?"Saving…":action.kind==="delete"?"Delete crate":"Save changes"}</button></footer>
    </form>
  </dialog>
}

export function PreviewPlayer({detail,load}:{detail:PresetDetail;load:(index:number)=>Promise<{mime:string;data:string}>}){
  const [index,setIndex]=useState(0);
  const [url,setUrl]=useState("");
  const [error,setError]=useState("");
  const [loading,setLoading]=useState(false);
  const current=useRef(0);
  const player=useRef<HTMLAudioElement>(null);
  useEffect(()=>()=>{current.current++},[]);
  useEffect(()=>()=>{if(url)URL.revokeObjectURL(url)},[url]);
  function stop(){current.current++;setLoading(false);setUrl("");setError("")}
  async function play(){
    const request=++current.current;setLoading(true);setError("");setUrl("");
    try{
      const result=await load(index);
      if(current.current!==request)return;
      const bytes=Uint8Array.from(atob(result.data),c=>c.charCodeAt(0));
      setUrl(URL.createObjectURL(new Blob([bytes],{type:result.mime})));
    }catch(e){if(current.current===request)setError(String(e))}
    finally{if(current.current===request)setLoading(false)}
  }
  useEffect(()=>{if(url)player.current?.play().catch(()=>{/* controls remain available */})},[url]);
  if(!detail.previews.length)return <p>No preview recordings on record.</p>;
  return <div className="preview-player"><select aria-label="Preview recording" value={index} onChange={e=>{stop();setIndex(Number(e.target.value))}}>{detail.previews.map((p,i)=><option key={p.path} value={i}>{p.kind} · {p.path.split(/[\\/]/).at(-1)}</option>)}</select>
    <div className="preview-controls"><button className="action-primary" onClick={play} disabled={loading}>{loading?<LoaderCircle className="spin" size={14}/>:<Play size={14}/>} {loading?"Loading…":"Play recording"}</button>{(url||loading)&&<button onClick={stop}>Stop</button>}</div>
    {url&&<audio ref={player} src={url} controls onError={()=>setError("The recording could not be decoded by Windows WebView.")}/>}
    {error&&<p role="alert" className="preset-error-text">{error}</p>}
    <small>Existing local recordings only. No instrument connection.</small>
  </div>;
}
