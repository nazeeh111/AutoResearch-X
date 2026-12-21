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

test("standalone multi-study view offers only a verified winning patch",()=>{
  const a=structuredClone(sample), b=structuredClone(sample);
  a.verified=true;
  b.verified=true;
  b.plan.name="Another dataset";
  b.campaigns[0].decision.verdict="retain";
  const run="r000-arx", all={studies:[a,b]};
  const first=project(all,{run,study:0});
  assert.match(first.controls,/id="study"/);
  const href=first.details.match(/href="data:text\/x-diff;charset=utf-8,([^"]+)"/)[1];
  const study=a.campaigns[0];
  assert.equal(decodeURIComponent(href),study.rows.find(r=>r.id===study.candidate).patch);
  const second=project(all,{run,study:1});
  assert.match(second.controls,/<h1>Another dataset/);
  assert.doesNotMatch(second.details,/Save patch/);
  assert.doesNotMatch(project(sample,{run}).details,/Save patch/);
  assert.doesNotMatch(project(a,{run,trial:"s000"}).details,/Save patch/);
  assert.doesNotMatch(project(a,{run}).controls,/id="study"/);
});

test("unobserved recovery charges are distinguished from compute time",()=>{
  const snapshot=structuredClone(sample);
  const c=snapshot.campaigns[0];
  Object.assign(c.rows[2].cost,{attempts:2,overhead_s:7});
  c.cost.overhead_s+=7; c.cost.wall_s+=7;
  const ui=project(snapshot,{run:c.name, trial:c.rows[2].id});
  assert.match(ui.band,/Ledger time/);
  assert.match(ui.costs,/Recovered job overhead/);
  assert.match(ui.costs,/Actual compute during that interval is unknown/);
  assert.match(ui.methods,/Charges include an unobserved recovery interval/);
  assert.match(ui.ledger,/Ledger time/);
  assert.doesNotMatch(project(sample).costs,/Recovered/);
});

test("bookmarks select a stable freeze and the correct shifted trial across reordering",()=>{
  const a=structuredClone(sample), b=structuredClone(sample);
  b.freeze="b".repeat(64);
  b.repeats=1;
  const run="r000-arx", trial="transfer-00-candidate";
  const first=project({studies:[a,b]},{study:1,run,trial,setting:"transfer"});
  assert.match(first.controls,/Shop dispatch · 1 block/);
  assert.match(first.controls,/Shop dispatch · 3 blocks/);
  const link=new URLSearchParams(first.fragment);
  assert.equal(link.get("panel"),b.freeze);
  assert.equal(link.get("trial"),trial);
  const reopened=project({studies:[b,a]},{fragment:first.fragment});
  assert.equal(reopened.key,run);
  assert.match(reopened.controls,/value="0" selected>1 · Shop dispatch · 1 block/);
  assert.match(reopened.pairs,/Shifted setting/);
  assert.match(reopened.details,/transfer-00-candidate/);
  const unavailable=project({studies:[a]},{fragment:first.fragment});
  assert.doesNotMatch(unavailable.details,/value="transfer-00-candidate" selected/);
  assert.match(unavailable.controls,/Bookmark unavailable/);
  assert.equal(new URLSearchParams(unavailable.fragment).get("trial"),null);
  assert.doesNotMatch(unavailable.controls,/1 block/);
});

test("a closed attempt with no response has no invented seed or pending confirmation",()=>{
  const closed=structuredClone(sample);
  const arm=closed.campaigns[0];
  closed.verified=true;
  arm.rows=arm.rows.filter(r=>r.phase==="search");
  const last=arm.rows.at(-1);
  arm.rows[arm.rows.length-1]={id:last.id,phase:"search",error_type:"TimeoutError",cost:last.cost};
  arm.candidate=null;
  arm.decision={verdict:"retain",target_met:false,reason:"incomplete evidence"};
  const state=project(closed,{run:arm.name,trial:last.id});
  assert.match(state.band,/No nomination/);
  assert.match(state.details,/TimeoutError/);
  assert.match(state.pairs,/No test was run/);
  assert.doesNotMatch(JSON.stringify(state),/undefined|NaN|Infinity|Save patch|Waiting for a complete pair/);
});

test("portable patch URL contains the exact bytes of a quoted Python edit",()=>{
  const a=structuredClone(sample);
  const run=a.campaigns[0];
  const patch=require("node:fs").readFileSync("evidence/packing/patches/r002-schedule.patch","utf8");
  assert.match(patch,/'count'/);
  a.verified=true;
  run.rows.find(r=>r.id===run.candidate).patch=patch;
  const receipt=project(a,{run:run.name,trial:"transfer-00-candidate"});
  const raw=receipt.details.match(/href="data:text\/x-diff;charset=utf-8,([^"]+)"/)[1];
  assert.equal(decodeURIComponent(raw),patch);
  assert.doesNotMatch(raw,/[#&'<>]/);
});

test("the shipped exchange snapshot traces the selected trial and any conclusive early rejection",()=>{
  const html=require("node:fs").readFileSync("demo/campaign.html","utf8");
  const record=JSON.parse(html.match(/id="record" type="application\/json">(.+?)<\/script>/s)[1]);
  const campaign=record.campaigns[0];
  assert.ok(record.verified);
  assert.equal(campaign.rows.length,1188);
  const primary=project(record);
  assert.match(primary.details,/--trace 0<\/code>/);
  assert.match(primary.details,/Save patch/);
  assert.match(primary.methods,/9 leftover comparisons/);
  const id=campaign.rows.findLast(r=>r.trial===44 && r.phase==="search").id;
  const failed=project(record,{trial:id});
  assert.match(failed.details,/--trace 44<\/code>/);
  assert.doesNotMatch(failed.details,/Save patch/);
  assert.equal(failed.mode,"Keep baseline");
  const partial=structuredClone(record),c=partial.campaigns[0];
  c.original=c.original.slice(0,3);
  c.audit=null;
  c.outcomes[44]={verdict:"retain",failure:{gain:-1,split:"transfer",seed:50},pairs:2,
    selected_mean:c.outcomes[44].selected_mean,target_met:false};
  const state=project(partial,{trial:id});
  assert.match(state.band,/Failed comparison/);
  assert.match(state.methods,/T44 · backup/);
  assert.match(state.methods,/Stopped · 2\/10/);
  assert.doesNotMatch(state.methods,/undefined|NaN/);
});
