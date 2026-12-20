"use strict";

// Validate a self-contained export using the same pure projections as the UI.
// Do not execute or evaluate arbitrary code from the supplied file.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const project = require("../arx/site/app.js");
const source = process.argv[2];
if (!source) throw Error("usage: node scripts/check_dashboard.cjs dashboard.html [--each]");
const page = fs.readFileSync(source, "utf8");
for (const file of ["app.js", "app.css"]) {
  assert.ok(page.includes(fs.readFileSync(path.join(__dirname, "../arx/site", file), "utf8")), "outdated " + file);
}
const match = page.match(/<script id="record" type="application\/json">([\s\S]+?)<\/script>/);
assert.ok(match, "missing static snapshot");
const snapshot = JSON.parse(match[1]);
const list = snapshot.studies || [snapshot];
assert.equal(list.length, new Set(list.map(v=>v.freeze)).size, "duplicate freezes");
let jobs = 0, links = 0, arms = 0, errors = 0;
for (const [study, data] of list.entries()) {
  assert.equal(data.verified, true);
  for (const campaign of data.campaigns) {
    arms++;
    const passed = campaign.decision.verdict === "promote";
    const run = campaign.name;
    if (!campaign.decision.settings) errors++;
    const small = campaign.rows.filter(r => r.id === campaign.candidate || r.error_type ||
      r.id === "s000" || r.id === "final-00-baseline" || r.id === "transfer-00-candidate");
    const rows = process.argv.includes("--each") ? campaign.rows : small;
    for (const r of rows) {
      const state = project(snapshot, {
        study, run, trial:r.id, setting:r.split==="transfer"?"transfer":"final",
        width:jobs%2? 290 : 800
      });
      jobs++;
      assert.equal(state.key,run);
      assert.doesNotMatch(JSON.stringify(state),/NaN|undefined|Infinity/,run+" "+r.id);
      assert.ok(state.details.includes('value="'+r.id+'" selected'), "missing receipt "+run+" "+r.id);
      const isCandidate = r.id===campaign.candidate ||
         (r.phase==="confirm" && r.role==="candidate");
      const download = state.details.match(/href="data:text\/x-diff;charset=utf-8,([^"]+)"/);
      assert.equal(Boolean(download), passed && isCandidate, "wrong patch permission "+run);
      if (download) {
        const nomination=campaign.rows.find(t=>t.id===campaign.candidate);
        assert.equal(decodeURIComponent(download[1]),nomination.patch);
        links++;
      }
      if (r.id===campaign.candidate && list.length>1) {
        const swapped={studies:[...list].reverse()};
        const target=project(swapped,{fragment:state.fragment});
        assert.equal(target.key,run);
        assert.equal(target.details,state.details,"bookmark landed in another panel");
      }
      if (r.error_type) assert.ok(state.details.includes(r.error_type));
    }
  }
  console.log(data.plan.name, data.repeats, data.repeats===1?"block checked":"blocks checked");
}
console.log(JSON.stringify({studies:list.length, campaigns:arms, incomplete:errors, receipts:jobs, verifiedPatchLinks:links}));
