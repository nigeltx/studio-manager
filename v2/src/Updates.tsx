import React,{useCallback,useEffect,useRef,useState} from "react";
import { CircleCheck, Download, LoaderCircle, Settings, X } from "lucide-react";
import { invoke } from "@tauri-apps/api/core";
import pkg from "../package.json";

type Info={available:boolean; current:string; version?:string; notes?:string; size?:number; previous?:{status:"installed"|"failed";version:string}|null};

export function Updates({ready}:{ready:boolean}){
  const [open,setOpen]=useState(false),[info,setInfo]=useState<Info|null>(null);
  const [checking,setChecking]=useState(false),[installing,setInstalling]=useState(false),[error,setError]=useState("");
  const attempted=useRef(false),busy=useRef(false),dialog=useRef<HTMLDialogElement>(null);
  const check=useCallback(async(manual:boolean)=>{
    if(busy.current)return;
    busy.current=true;setChecking(true);setError("");
    if(manual)setOpen(true);
    try{
      const data=await invoke<Info>("update_check");
      setInfo(data);
      if(data.available||data.previous?.status==="failed")setOpen(true);
    }catch(e){if(manual)setError(String(e))}
    finally{busy.current=false;setChecking(false)}
  },[]);
  useEffect(()=>{if(ready&&!attempted.current){attempted.current=true;void check(false)}},[ready,check]);
  useEffect(()=>{
    const el=dialog.current;if(!el)return;
    if(open&&!el.open)el.showModal();else if(!open&&el.open)el.close();
  },[open]);
  async function install(){
    if(!info?.available||!info.version||busy.current)return;
    busy.current=true;setInstalling(true);setError("");
    try{await invoke("update_install",{version:info.version})}
    catch(e){setError(String(e));setInstalling(false);busy.current=false}
  }
  const previous=info?.previous,failed=previous?.status==="failed"||(previous?.status==="installed"&&previous.version!==info?.current);
  return <>
    <button className="icon-button" title="Settings and updates" aria-label="Settings and updates" onClick={()=>{setOpen(true);if(!info&&!checking)void check(true)}}><Settings size={18}/></button>
    <dialog ref={dialog} className="preset-dialog update-dialog" aria-label="Studio Manager updates" onCancel={e=>{e.preventDefault();if(!installing)setOpen(false)}} onClose={()=>setOpen(false)}>
      <header><div className="midi-title"><Settings size={21}/><div><h2>Software updates</h2><small>Studio Manager V2 · {info?.current??pkg.version}</small></div></div><button className="icon-button" aria-label="Close updates" disabled={installing} onClick={()=>setOpen(false)}><X size={17}/></button></header>
      <div className="edit-content">
        {checking?<div className="update-state" role="status"><LoaderCircle className="spin" size={22}/><div><b>Checking for updates…</b><p>Checking the V2 release channel.</p></div></div>
        :installing?<div className="update-state" role="status"><LoaderCircle className="spin" size={22}/><div><b>Preparing update {info?.version}…</b><p>Downloading and verifying the installer. Studio Manager will close and restart when ready.</p></div></div>
        :info?.available?<><div className="update-state"><Download size={24}/><div><b>Version {info.version} is available</b><p>Verified release · {Math.round((info.size??0)/1024/1024)} MB</p></div></div><div className="update-notes"><b>What's new</b><p>{info.notes||"Studio Manager V2 update."}</p></div><p>Update and restart automatically. Your settings and local preset data stay in place.</p></>
        :info?<div className="update-state"><CircleCheck size={24}/><div><b>You're up to date</b><p>Version {info.current} is installed.</p></div></div>
        :!error?<p>Check for a newer Studio Manager V2 release.</p>:null}
        {failed&&!checking&&!installing&&<div className="midi-warning" role="alert">The previous update did not finish successfully. Check for updates and try again.</div>}
        {error&&<div className="midi-warning" role="alert">{error}</div>}
      </div>
      <footer>
        {!installing&&<button onClick={()=>setOpen(false)}>{info?.available?"Later":"Close"}</button>}
        {info?.available&&!checking?<button className="action-primary" disabled={installing} onClick={()=>void install()}><Download size={15}/> {installing?"Preparing…":"Update now"}</button>:<button className="action-primary" disabled={checking||installing} onClick={()=>void check(true)}>Check for updates</button>}
        {info?.available&&error&&!installing&&<button onClick={()=>void check(true)}>Check again</button>}
      </footer>
    </dialog>
  </>;
}
