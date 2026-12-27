import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {allEntries, filtered, validateSnapshot} from "./model.ts";
const fixture = () => JSON.parse(readFileSync(new URL("./fixtures.json", import.meta.url), "utf8"));
test("fixture is valid, globally unique and linked", () => {
  const s = validateSnapshot(fixture());
  assert.equal(allEntries(s).length, 20);
  assert.equal(allEntries(s).filter(x => x.id === "TM07-PR01")[0].section, "Presets");
});
test("filter and sort never mutate input", () => {
  const s = validateSnapshot(fixture()); const before = JSON.stringify(s);
  assert.deepEqual(filtered(s.sections.Songs, "  GLASS ", "", "", "name").map(x=>x.id), ["TM07"]);
  assert.deepEqual(filtered(s.sections.Presets, "", "Subsequent 37", "Ready", "rating").map(x=>x.id), ["TM07-PR01"]);
  assert.equal(filtered(s.sections.Songs,"","","","rating")[0].id,"TC02");
  assert.equal(JSON.stringify(s),before);
});
test("invalid schemas, duplicate IDs, broken references are rejected", () => {
  const one=fixture(); one.schemaVersion=2; assert.throws(()=>validateSnapshot(one));
  const two=fixture(); two.sections.Kits[0].id="TM07"; assert.throws(()=>validateSnapshot(two));
  const three=fixture(); three.sections.Songs[0].links=["missing"]; assert.throws(()=>validateSnapshot(three));
});
