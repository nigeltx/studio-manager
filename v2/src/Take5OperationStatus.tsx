import {CheckCircle2,AlertTriangle,ShieldCheck} from "lucide-react";

export type SlotReceipt={schema:1;operation:"recovery"|"restore"|"swap"|"move"|"delete";verifiedAt:number;changed:number;unchanged:number;rollbackName:string;message:string;rows:{place:string;name:string}[]};
export type RecoveryState={recoveryPending:boolean;slotRecoveryPending:boolean;slotResult?:SlotReceipt|null;slotFailure?:string|null};
const titles={recovery:"Recovery completed and verified",restore:"Restore completed and verified",swap:"Swap completed and verified",move:"Move completed and verified",delete:"Delete completed and verified"};

export function Take5OperationStatus({status,onRecovery,busy=false,showIdle=false}:{status:RecoveryState|null;onRecovery?:()=>void;busy?:boolean;showIdle?:boolean}){
  if(!status)return null;
  if(status.recoveryPending||status.slotRecoveryPending)return <div className="take5-op-status pending" role="status">
    <AlertTriangle size={17}/><div><b>{status.recoveryPending?"Original sound recovery required":"Stored-preset recovery required"}</b>
    <small>{status.slotFailure||"The previous operation did not finish verification. Original preset backups are retained."}</small></div>
    {onRecovery&&<button className="midi-secondary" disabled={busy} onClick={onRecovery}>Open recovery</button>}
  </div>;
  if(busy)return null;
  const r=status.slotResult;
  if(!r)return showIdle?<div className="take5-op-status idle" role="status"><ShieldCheck size={17}/><div><b>No recovery pending</b><small>No stored-preset result has been recorded by this version.</small></div></div>:null;
  const count=r.rows.length;
  return <div className="take5-op-status verified" role="status">
    <CheckCircle2 size={19}/><div><b>{titles[r.operation]??"Stored presets verified"}</b><small>{new Date(r.verifiedAt*1000).toLocaleString()} · {count===0?"No stored writes were attempted":count+" slot"+(count===1?"":"s")+" verified · "+(r.changed?r.changed+" written; "+r.unchanged+" already identical":"No writes needed — already identical")}</small>
      {r.rows.length>0&&<small title={r.rows.map(row=>row.place+" · "+row.name).join("  |  ")}>{r.rows.slice(0,3).map(row=>row.place+" · "+row.name).join("  |  ")}{count>3?"  |  +"+(count-3)+" more":""}</small>}
      <small title={r.rollbackName}>Rollback saved: {r.rollbackName}</small>
    </div>
  </div>;
}
