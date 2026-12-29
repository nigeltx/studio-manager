import {test} from "node:test";
import assert from "node:assert/strict";
import {pageRange,validatePage,formatPresetType,basename,visiblePack,emptyQuery,type PresetRow} from "./presetModel.ts";
const row:PresetRow={key:"hash1",id:"BA001",name:"Example",instrument:"Take 5",instrumentKey:"take5",types:["Bass","Pad"],kind:"sound",format:"syx",typeUser:true,typeWhy:"set by you",pack:"Example Pack",source:["Factory"],rating:4,hasRating:true,factory:true,blank:false,copies:1,slots:"U1-01",hasPreview:false,onRecord:true,confirmedTags:["warm"]};
test("page boundaries and preserved V1 type / ID",()=>{
  assert.deepEqual(pageRange({total:205,page:2,pageSize:100,rows:[row]}),{first:201,last:205,pages:3});
  assert.deepEqual(pageRange({total:0,page:0,pageSize:100,rows:[]}),{first:0,last:0,pages:0});
  assert.equal(formatPresetType(row),"Bass, Pad");
  assert.equal(formatPresetType({...row,kind:"backup"}),"Whole-synth backup");
  assert.equal(basename("G:\\My Drive\\Studio\\Patches\\Example.syx"),"Example.syx");
  assert.equal(validatePage({total:1,page:0,pageSize:100,rows:[row]}).rows[0].id,"BA001");
});
test("malformed response is rejected",()=>{
  assert.throws(()=>validatePage({total:2,page:0,pageSize:100,rows:[row,row]}));
  assert.throws(()=>validatePage({total:1,page:0,pageSize:100,rows:[{...row,rating:8}]}));
  assert.throws(()=>validatePage({total:-1,page:0,pageSize:100,rows:[]}));
});

test("selected pack is shown even if another pack is primary",()=>{
  assert.equal(visiblePack(row),"Example Pack");
  assert.equal(visiblePack({...row,matchedPack:"Secondary Pack"}),"Secondary Pack");
  assert.equal(emptyQuery.pack,"");
});
