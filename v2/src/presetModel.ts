export type Option = {key: string; label: string};
export type Crate = {name:string;query:string|null};
export type PresetStatus = {available: boolean; total: number; capturedAt: number | null;
  instruments: Option[]; types: string[]; sources: Option[]; packs: string[]; crates:Crate[]; edits:number; byInstrument?:Record<string,{count:number;packs:string[];sources:Option[]}>};
export type PresetRow = {key: string; id: string; name: string; instrument: string; instrumentKey: string;
  types: string[]; kind: string; format: string; typeUser: boolean; typeWhy: string;
  pack: string; matchedPack?: string; source: string[]; rating: number; hasRating: boolean; factory: boolean; blank: boolean;
  copies: number; slots: string; hasPreview: boolean; onRecord: boolean; confirmedTags: string[]};
export type PresetPage = {total:number; page:number; pageSize:number; rows:PresetRow[]};
export type PresetDetail = {row:PresetRow; notes:string;
  tags:{name:string;grp:string|null;origin:string;confirmed:number}[];
  origins:{rel:string;type:string;pack:string|null;idx:number;bank:number|null;slot:number|null;name:string|null}[];
  files:{path:string;folder:string|null}[];
  crates:string[]; slots:{instrument:string;bank:number;slot:number;place:string|null;name:string|null;read_at:number|null;how:string|null}[];
  previews:{path:string;kind:string}[]; lastHeard:number|null; timesHeard:number};
export type Query = {text:string;synth:string;ptype:string;source:string;pack:string;rating:number;crate:string;state:string;sort:"name"|"instrument"|"rating"|"id"|"recent";page:number};
export const emptyQuery: Query = {text:"",synth:"",ptype:"",source:"",pack:"",crate:"",state:"",rating:0,sort:"name",page:0};
export const visiblePack = (r:PresetRow) => r.matchedPack || r.pack;
export const formatPresetType = (r:PresetRow) => r.kind === "sound" ? (r.types.join(", ") || "Unknown") : r.kind === "backup" ? "Whole-synth backup" : r.kind;
export const dateTime = (seconds:number|null) => seconds && Number.isFinite(seconds) ? new Date(seconds*1000).toLocaleString() : "Not recorded";
export const basename = (path:string) => path.split(/[\\/]/).at(-1) || path;
export function pageRange(r:PresetPage) {
  return r.total ? {first:r.page*r.pageSize+1,last:Math.min(r.total,(r.page+1)*r.pageSize),pages:Math.ceil(r.total/r.pageSize)}
    : {first:0,last:0,pages:0};
}
// Prevent racing page responses from being interpreted as a different schema.
export function validatePage(value:unknown): PresetPage {
  const r=value as PresetPage;
  if (!r || !Number.isInteger(r.total) || r.total<0 || !Number.isInteger(r.page) || r.page<0 ||
    !Number.isInteger(r.pageSize) || r.pageSize<1 || r.pageSize>100 || !Array.isArray(r.rows) || r.rows.length>r.pageSize ||
    new Set(r.rows.map(x=>x.key)).size!==r.rows.length ||
    r.rows.some(x=>!x || typeof x.key!=="string" || typeof x.name!=="string" || !Array.isArray(x.types) ||
      !Array.isArray(x.source) || !Number.isInteger(x.rating) || x.rating<0 || x.rating>5)) {
    throw new Error("Invalid Presets response");
  }
  return r;
}

export function readPresetPrefs(): {filter:Query;view:"table"|"cards"} {
  try {
    const saved=JSON.parse(localStorage.getItem("sm2-presets-prefs")||"null");
    if(!saved || !saved.filter)throw Error();
    const filter={...emptyQuery};
    for(const k of ["text","synth","ptype","source","pack","crate","state"] as const) {
      if(typeof saved.filter[k]==="string")filter[k]=saved.filter[k].slice(0,k==="pack"?1024:k==="text"?512:120);
    }
    if([0,1,2,3,4,5].includes(saved.filter.rating))filter.rating=saved.filter.rating;
    if(["name","instrument","rating","id","recent"].includes(saved.filter.sort))filter.sort=saved.filter.sort;
    return {filter,view:saved.view==="cards"?"cards":"table"};
  }catch{return {filter:{...emptyQuery},view:"table"}}
}
