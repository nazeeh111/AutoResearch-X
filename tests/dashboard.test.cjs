const test = require("node:test");
const assert = require("node:assert/strict");
const {execFileSync} = require("node:child_process");
const project = require("../arx/site/app.js");
const sample=JSON.parse(execFileSync(process.env.PYTHON || "python3",["-B","-c",
  'from arx.dashboard import summary;from arx.common import encode;print(encode(summary("evidence/dispatch")))'
],{encoding:"utf8"}));

test("real scored campaign projects to all views",()=>{
  const first=project(sample,{run:"r000-arx",width:290});
  assert.equal(first.mode,"Promote edit");
  assert.match(first.details,/RATE = 100/);
  assert.match(first.details,/Trial costs/);
  assert.match(first.methods,/Selected score/);
  assert.match(first.plot,/viewBox="0 0 290 /);
  assert.match(first.pairs,/Original setting/);
  assert.doesNotMatch(first.plot,/NaN|Infinity|undefined/);
  const shifted=project(sample,{run:"r001-arx",setting:"transfer",trial:"transfer-00-baseline"});
  assert.match(shifted.details,/Confirmation receipt/);
  assert.match(shifted.pairs,/Shifted setting/);
  assert.match(shifted.ledger,/transfer-04-candidate/);
  assert.match(project(sample,{plot:"search"}).chart,/Development scores/);
});

test("escapes record text, keeps pending settings locked",()=>{
  const live=structuredClone(sample);
  const c=live.campaigns[0];
  live.freeze=null;c.decision=null;c.seal=null;c.candidate=null;
  c.rows=c.rows.filter(r=>r.phase==="search");
  c.rows[2].hypothesis='<img onerror="bad()">';
  const s=project(live,{trial:c.rows[2].id,run:c.name});
  assert.match(s.details,/&lt;img/);
  assert.doesNotMatch(s.details,/<img/);
  assert.match(s.chart,/disabled/);
  assert.match(s.band,/Searching/);
  assert.ok(!s.pairs);
  c.rows=[];
  assert.match(project(live,{run:c.name}).plot,/Waiting/);
});

test("reservation simulation uses every block and never modifies observed prices",()=>{
  const recorded = JSON.stringify(sample);
  const standard=project(sample);
  assert.match(standard.methods,/Reservation simulation/);
  assert.match(standard.methods,/3 \/ 3/);
  assert.match(standard.methods,/Gain \/ \$/);
  const early=project(sample,{hourly:2,proposal:0.005,deadlineRatio:0.0001});
  assert.match(early.methods,/0 \/ 3/);
  assert.match(early.methods,/\$0\.0450/);
  assert.match(early.methods,/decisionDot +late/);
  assert.equal(JSON.stringify(sample),recorded);
  assert.doesNotMatch(early.methods,/NaN|Infinity|undefined/);
  const ongoing=structuredClone(sample);
  ongoing.campaigns[0].decision=null;
  assert.doesNotMatch(project(ongoing).methods,/Reservation simulation/);
});
