"use strict";
(() => {
  const byId = id => document.getElementById(id);
  const browserView = typeof document !== "undefined";
  const saved = browserView ? byId("record") : null;
  const names = {exchange:"Confirmation exchange", arx:"AutoResearch-X", fixed:"Fixed allocation", memory:"Memory only", schedule:"Scheduler only", greedy:"Greedy control", tpe:"Tuned Parzen search", openevolve:"OpenEvolve archive"};
  const escapeHTML = val => String(val ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;", "<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const fmt = (n,d=4) => Number.isFinite(n) ? n.toFixed(d) : "—";
  const signed = n => Number.isFinite(n) ? (n > 0 ? "+" : "") + fmt(n) : "—";
  const count = n => n.toLocaleString("en-US");
  const mean = xs => xs.length ? xs.reduce((a,b)=>a+b,0)/xs.length : null;
  const seconds = n => !Number.isFinite(n) ? "—" : n>=3600 ? `${Math.floor(n/3600)}h ${Math.floor(n%3600/60)}m` : n>=60 ? `${Math.floor(n/60)}m ${Math.floor(n%60)}s` : n<1 ? `${Math.round(n*1000)} ms` : `${fmt(n,1)} s`;
  const arrow = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M2 8h11m-5-5 5 5-5 5" stroke="currentColor" fill="none" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  const cap = s => !s ? "—" : s[0].toUpperCase()+s.slice(1);
  const link = (action, id, text) => `<button class="inline" data-${action}="${escapeHTML(id)}">${escapeHTML(text)}</button>`;
  const url = new URL(browserView ? location.href : "https://example.invalid/");
  const views = ["decision","methods","ledger"];
  let view, key, selected, setting, etag;
  function restore(params) {
    view=views.includes(params.get("view")) ? params.get("view") : "decision";
    key=params.get("run");
    selected=params.get("trial");
    setting=params.get("setting")==="transfer" ? "transfer" : "final";
  }
  restore(url.searchParams);
  let data, plan, current, trials, pairs, focus, report, prior, mode, unit;
  let studies=[], studyIndex=0, missingPanel=false;
  function loadSnapshot(record,n=0){
    studies=Array.isArray(record.studies)?record.studies:[];
    studyIndex=Number.isInteger(n)&&n>=0&&n<studies.length?n:0;
    data=studies[studyIndex]||record;
  }
  function duplicateLabel(s, i) {
    const count=studies.filter(t=>t.plan.name===s.plan.name).length;
    const blocks=count>1 ? " · "+s.repeats+(s.repeats===1?" block":" blocks") : "";
    return [i, (i+1)+" · "+s.plan.name+blocks];
  }
  function openLink(snapshot, params) {
    restore(params);
    const pin=params.get("panel");
    const list=snapshot.studies || [snapshot];
    const n=pin ? list.findIndex(s=>s.freeze===pin) : Number(params.get("study"));
    missingPanel=!!pin && n<0;
    if(missingPanel) restore(new URLSearchParams());
    loadSnapshot(snapshot,n);
    chartMode=["search","transfer","final"].includes(params.get("plot")) && key ? params.get("plot") : "auto";
    if(selected) {
      const trial=data.campaigns.find(c=>c.name===key)?.rows.find(r=>r.id===selected);
      if(!trial) selected=null;
      else if(trial.phase==="confirm") {
        setting=trial.split;
        chartMode=setting;
      }
    }
  }
  function address() {
    const params=new URLSearchParams({run:key, view, setting});
    if(studies.length) params.set("panel",data.freeze);
    if(selected) params.set("trial",selected);
    if(chartMode!=="auto") params.set("plot",chartMode);
    return params.toString();
  }
  let chartMode = "auto", pending = false;
  let follow = !key;
  let deadlineRatio=1, hourly=null, callPrice=null;
  const dollars = n=>n===0?"$0":n<.0001?"< $0.0001":"$"+n.toFixed(n<1?4:2);
  const gain = (a,b) => (plan.objective.direction==="min"?1:-1)*(a-b);
  function selectRun() {
    plan = data.plan;
    const available = data.campaigns.filter(c => c.rows.length);
    const running = available.filter(c=>!c.decision && !c.rows.some(r=>r.error_type));
    const expected = plan.budget.search+2+(data.freeze?4*plan.protocol.seeds:0);
    const latest = running.find(c=>c.rows.length<expected) || running.at(-1);
    current = (browserView && follow ? latest : null) || data.campaigns.find(c=>c.name===key) ||
              available.find(c=>c.policy==="arx" && c.decision?.verdict==="promote") ||
              available.find(c=>c.policy==="arx") || available.at(-1) || data.campaigns[0];
    key = current.name;
    trials = current.rows.filter(r=>r.phase==="search");
    if(current.nominees?.length){
      const inspected=current.rows.find(r=>r.id===selected)?.trial;
      const choice=current.nominees.includes(inspected)?inspected:current.primary;
      const job=trials.findLast(r=>r.trial===choice) || current.rows.find(r=>r.trial===choice);
      current={...current,choice,candidate:job?.id,decision:current.outcomes[choice]};
    }
    focus = current.rows.find(r=>r.id===selected) || trials.find(r=>r.id===current.candidate) || trials.at(-1);
    pairs = pairList(current,setting);
    report = current.decision;
    prior = data.prior.wall_s/data.repeats;
    mode = current.rows.some(r=>r.error_type) ? "Failed" : report ? (report.verdict==="promote"?"Promote edit":"Keep baseline") :
      current.rows.some(r=>r.phase==="confirm") ? "Confirming" : current.seal ? "Frozen" :
      trials.length ? "Searching" : data.history.length<plan.protocol.history*2 ? "Calibrating" : "Queued";
    unit = ({"nanochat":"steps","trace-rtl":"steps","routing":"tours","compression":"chunks","simulator":"steps"})[plan.evaluator] || "units";
    if(browserView) document.title = `${plan.name} · ${current.name} · AutoResearch-X`;
  }
  function pairList(c,split) {
    const rows = c.rows.filter(r=>r.split===split && Number.isFinite(r.score));
    return rows.filter(r=>r.role==="baseline").map(a=>[a,rows.find(b=>b.role==="candidate"&&b.seed===a.seed&&(c.choice==null||b.trial===c.choice))]).filter(p=>p[1]);
  }
  function picker(label,id,items,active) {
    return `<label>${label}<select id="${id}">${items.map(([v,t])=>`<option value="${escapeHTML(v)}" ${v===active?"selected":""}>${escapeHTML(t)}</option>`).join("")}</select></label>`;
  }
  function controls(){
    const policies = Object.keys(names).filter(v=>data.campaigns.some(c=>c.policy===v));
    const notice=missingPanel?'<p role="alert" class="bad">Bookmark unavailable in this export. Showing the first study.</p>':"";
    const meta = [plan.evaluator==="simulator"?"Simulation":plan.evaluator==="trace-rtl"?"Generated RTL":"",plan.hardware.device.toUpperCase(),data.model,plan.objective.direction==="min"?"Lower is better":"Higher is better"].filter(Boolean).join(" · ");
    return `${notice}<div class="controls"><div><h1>${escapeHTML(plan.name)}</h1><div class="minor">${escapeHTML(meta)}</div></div>
      <div class="pickers">${studies.length?picker("Study","study",studies.map(duplicateLabel),studyIndex):""}${!data.verified && (!saved || saved.dataset.watch)?`<button data-follow="active" class="codebtn" aria-pressed="${follow}">${follow?"Following active run":"Follow active run"}</button>`:""}${view==="methods"?"":picker("Method","method",policies.map(v=>[v,names[v]]),current.policy)}
      ${picker("Block","block",Array.from({length:data.repeats},(_,i)=>[i,`${i+1} of ${data.repeats}`]),current.block)}</div></div>`;
  }
  const stat = (name,value,hint,cl="") => `<div class="stat"><span>${name}</span><strong class="${cl}">${value}</strong><small>${hint}</small></div>`;
  const recovered = c=>c.rows.filter(r=>r.cost.attempts>1).reduce((s,r)=>s+r.cost.overhead_s,0);
  function band() {
    const obj = plan.objective, done = report?.settings;
    const n = ["final","transfer"].map(s=>pairList(current,s).length).reduce((a,b)=>a+b,0);
    const base = trials[0]?.score;
    const decision = stat("Decision",mode,!current.candidate && current.seal ? "No nomination" : done ? `${n} paired comparisons` : current.seal?
                `${n} of ${2*plan.protocol.seeds} pairs logged` : current.nominees?`${current.paid} search units`:`${Math.max(0,trials.length-2)} of ${plan.budget.search} proposals`,mode==="Promote edit"?"good":mode==="Failed"?"bad":"");
    let evidence;
    if (report?.failure) {
      evidence=stat("Selected quality",fmt(report.selected_mean),"Baseline retained") +
        stat("Failed comparison",signed(report.failure.gain),
          `${report.failure.split==="final"?"Original":"Shifted"} · seed ${Number(report.failure.seed)}`,"bad");
    } else if (done) {
      const quality = report.selected_mean;
      evidence = stat("Selected quality",fmt(quality),escapeHTML(obj.metric)+" · both settings") +
      stat("Weakest paired gain",signed(Math.min(...Object.values(done).map(x=>x.lower_median))),
        `Required &gt; ${fmt(obj.margin)}`,report.verdict==="promote"?"good":"bad");
    } else {
      const first = trials.filter(r=>r.end===plan.protocol.quantum && Number.isFinite(r.score));
      const best = first.sort((a,b)=>gain(a.score,b.score))[0]?.score;
      evidence = stat("Baseline",fmt(base),`${plan.protocol.quantum} ${unit} · development`) +
                 stat("Best short score",fmt(best),escapeHTML(obj.metric),gain(base,best)>0?"good":"");
    }
    const cost = current.cost.wall_s+prior;
    return `<section class="band" aria-label="Run summary">${decision}${evidence}${stat(recovered(current)?"Ledger time":"Active time",seconds(cost),recovered(current)?"Includes a recovery interval":report?.target_met?`Target ${fmt(obj.target)} met`:report?`Target ${fmt(obj.target)} missed`:`${seconds(plan.budget.reserve_seconds)} reserved for tests`)}</section>`;
  }
  function costPanel(){
    const c=current.cost;
    const gap=recovered(current);
    const buckets = [["Training",c.training_s,"#00776a"],["Evaluation",c.evaluation_s,"#57787b"],
      ["Proposal inference",c.inference_s,"#92a8aa"],["Selection & recall",c.memory_s,"#c89167"],
      ["Worker overhead",Math.max(0,c.overhead_s-gap),"#b6bec0"],["Shared calibration",prior,"#d9ddde"]];
    if(gap) buckets.push(["Recovered job overhead",gap,"#ac5537"]);
    const sum = c.wall_s+prior;
    const money = c.usd+data.prior.usd/data.repeats;
    return `<section class="panel cost"><div class="row"><h2>Time &amp; cost</h2><span class="hint">${money?escapeHTML(dollars(money)):"No external charge recorded"}</span></div>
      <div class="stack" aria-hidden="true">${buckets.filter(([,v])=>v>0).map(([k,v,color])=>`<span title="${k}" style="background:${color};flex:${v/sum}"></span>`).join("")}</div>
      ${buckets.map(([k,v,color])=>`<div class="money"><span class="label"><i style="background:${color}"></i>${k}</span><strong>${seconds(v)}</strong></div>`).join("")}
      ${gap?'<p class="minor">The ledger includes an unobserved interval after interruption. Actual compute during that interval is unknown.</p>':""}
      <small>${current.nominees?`${new Set(trials.filter(r=>r.trial>=0).map(r=>r.trial)).size} trials started`:`${count(c.calls)} proposals · ${count(c.model_tokens)} model tokens`}<br>${c.peak_worker_bytes?fmt(c.peak_worker_bytes/(1024*1024),1)+" MiB peak worker RSS":"No worker memory reading"}</small></section>`;
  }

  function chartPanel(){
    const hasCurve = pairs.length && pairs[0][0].curve.length>1;
    const choice = (k,t) => `<button ${k!=="search"&&!current.seal?'disabled title="Available after the study freeze"':""} data-plot="${k}" aria-pressed="${chartMode===k || (chartMode==="auto" && (k==="search"?!pairs.length:k===setting))}">${t}</button>`;
    const isPost = chartMode!=="search" && (pairs.length || current.seal);
    const title = isPost ? (hasCurve?"Learning curves":"Held-out pairs") : "Development scores";
    const desc = isPost ? (hasCurve?"Mean development loss during fresh confirmation runs":"One baseline and candidate per seed") :
        `${escapeHTML(plan.objective.metric)} · development only`;
    return `<section class="panel chart"><div class="row"><h2>${title}</h2><div class="key" aria-label="Plot">
      ${choice("search","Search")}${choice("final","Original")}${choice("transfer","Shifted")}</div></div><p class="minor">${desc}</p>
      <div class="chartSpace" id="plot"></div><div class="row"><div class="legend">
      <span><i class="swatch"></i>${isPost?"Candidate":"Experiment"}</span><span><i class="swatch ref"></i>Baseline</span></div>
      <small>${isPost?`${pairs.length} of ${plan.protocol.seeds} pairs`:"Select a point for its diff"}</small></div></section>`;
  }

  function plotMarkup(availableWidth) {
    const post = chartMode!=="search" && (pairs.length || current.seal);
    const curves = post && pairs.length && pairs[0][0].curve.length>1;
    let series=[], labels=[];
    if (curves) {
      const steps=pairs[0][0].curve.map(p=>p[0]);
      labels = steps.map(String);
      for (const i of [0,1]){
        series.push(steps.map((_,j)=>({val:mean(pairs.map(p=>p[i].curve[j][1])),id:pairs[0][i].id})));
      }
    } else if (post) {
      labels=pairs.map((_,i)=>`Pair ${i+1}`);
      series=[0,1].map(j=>pairs.map(p=>({val:p[j].score,id:p[j].id})));
    } else {
      const complete=trials.filter(r=>Number.isFinite(r.score));
      labels=complete.map((_,i)=>String(i+1));
      series = [complete.map(()=>({val:complete[0].score,id:complete[0].id})),
                complete.map(r=>({val:r.score,id:r.id,ext:r.action==="extend"}))];
    }
    if(!labels.length) {
      return `<div class="empty">${post?"No completed pairs in this setting":data.history.length < plan.protocol.history*2?`Calibrating from development records · ${data.history.length} of ${2*plan.protocol.history}`:"Waiting for the first scored baseline"}</div>`;
    }
    const width=Math.max(250,availableWidth),height=width<480?216:268;
    const l=width<380?46:58,r=width-18,t=20,b=height-34;
    const vals=series.flat().map(p=>p.val);
    const min=Math.min(...vals),max=Math.max(...vals),gap=Math.max(max-min,Math.abs(max)*.0001,.00001);
    const lo=min-.14*gap,hi=max+.14*gap;
    const x=i=>labels.length===1?(l+r)/2:l+(r-l)*i/(labels.length-1);
    const y=v=>b-(b-t)*(v-lo)/(hi-lo);
    const svg = [`<svg role="img" aria-label="${escapeHTML(plan.objective.metric)} from ${fmt(min)} to ${fmt(max)}" viewBox="0 0 ${width} ${height}">`];
    const segment=(x0,y0,x1,y1,color="#e4e8e8",stroke=1,extra="")=>svg.push(`<line x1="${x0}" y1="${y0}" x2="${x1}" y2="${y1}" stroke="${color}" stroke-width="${stroke}" ${extra}/>`);
    const text=(a,z,label,anchor="middle",cl="")=>svg.push(`<text x="${a}" y="${z}" text-anchor="${anchor}" font-size="${width<380?10:11}" class="${cl}">${escapeHTML(label)}</text>`);
    for(let i=0;i<=4;i++){
      const val=lo+(hi-lo)*i/4;
      segment(l,y(val),r,y(val));
      text(l-8,y(val)+4,fmt(val,Math.min(5,Math.max(1,2-Math.floor(Math.log10(gap))))),"end");
    }
    if(!post) segment(l,y(series[0][0].val),r,y(series[0][0].val),"#76878a",1.6,'stroke-dasharray="6 4"');
    const stride=Math.max(1,Math.ceil(labels.length/Math.floor((r-l)/(post&&!curves?54:35))));
    labels.forEach((label,i)=>{
      if(i%stride===0 || i===labels.length-1) text(x(i),b+20,label);
      if(post&&!curves) segment(x(i),y(series[0][i].val),x(i),y(series[1][i].val),"#b4bfbe",3);
    });
    if(curves){
      segment(l,t,l,b,"#92a4a3",1,'stroke-dasharray="3 4"');
      text(l,t-7,"Screen","start","ink");
      text(r,t-7,"Long run","end","ink");
    }
    for(const [s,points] of series.entries()){
      if(!s&&!post) continue;
      const color=s?"#00796b":"#829194";
      if(curves || !post) {
        const path=points.map((p,i)=>`${i?"L":"M"}${x(i)} ${y(p.val)}`).join(" ");
        svg.push(`<path d="${path}" fill="none" stroke="${color}" stroke-width="${s?2.6:2.1}" stroke-linejoin="round"/>`);
      }
      points.forEach((p,i)=>{
        const picked=p.id===focus?.id&&!curves;
        const aria=`${p.id} · ${labels[i]} · ${fmt(p.val)}${p.ext?" · extended":""}`;
        const attr=curves?"":`class="point" role="button" tabindex="0" data-trial="${escapeHTML(p.id)}" aria-label="${escapeHTML(aria)}"`;
        svg.push(`<g ${attr}><title>${escapeHTML(aria)}</title>`);
        if(picked) svg.push(`<circle cx="${x(i)}" cy="${y(p.val)}" r="9" fill="none" stroke="${color}" opacity=".4" stroke-width="2"/>`);
        svg.push(`<circle cx="${x(i)}" cy="${y(p.val)}" r="${post&&!curves?5:4}" fill="${p.ext?"white":color}" stroke="${p.ext?color:"white"}" stroke-width="1.8"/></g>`);
      });
    }
    svg.push("</svg>");
    return svg.join("");
  }
  function draw(){
    const el=byId("plot");
    if(el) el.innerHTML=plotMarkup(el.clientWidth);
  }


  function patchHtml(trial){
    const body = trial?.patch?.split("\n").slice(2).filter(Boolean).map(line=>
      `<span class="${line[0]==="+"?"add":line[0]==="-"?"del":line[0]==="@"?"muted":""}">${escapeHTML(line)}</span>`).join("");
    const confirmed=data.verified && report?.verdict==="promote" && trial?.id===current.candidate && trial?.patch;
    const download=confirmed?`<a class="savePatch" download="${escapeHTML(current.name)}.patch"
      href="data:text/x-diff;charset=utf-8,${escapeHTML(encodeURIComponent(trial.patch).replace(/'/g, "%27"))}">Save patch</a>`:"";
    return `<section class="patch"><div class="filename"><span>${escapeHTML(plan.scope.file)}</span>${download}</div>${body?`<pre aria-label="Recipe diff">${body}</pre>`:'<p class="code-empty">Unchanged baseline</p>'}</section>`;
  }
  function pairsTable(){
    if(!current.seal) return "";
    if(!current.candidate) return '<section class="panel more"><h2>Paired confirmation</h2><p class="minor">Search closed without a nomination. No test was run. Baseline retained.</p></section>';
    const title=setting==="final"?"Original setting":"Shifted setting";
    const empty=report?.failure?"Stopped after a failed pair. No score was imputed.":"Waiting for a complete pair";
    const cutoff = plan.objective.margin;
    return `<section class="panel more"><div class="row"><h2>Paired confirmation</h2><div class="key">
      ${["final","transfer"].map(s=>`<button aria-pressed="${s===setting}" data-setting="${s}">${s==="final"?"Original":"Shifted"}</button>`).join("")}</div></div>
      <p class="minor">${title} · every gain must exceed ${fmt(cutoff)} in both settings</p>
      <div class="table-wrap"><table><thead><tr><th>Seed</th><th>Baseline</th><th>Candidate</th><th>Gain</th><th>${cap(unit)}</th><th>Pair time</th><th>Receipt</th></tr></thead><tbody>
      ${pairs.map(([a,b])=>`<tr class="rowLink ${[a.id,b.id].includes(focus?.id)?"selected":""}" data-trial="${b.id}"><td class="monospace">${a.seed}</td>
      <td>${link("trial",a.id,fmt(a.score))}</td><td>${link("trial",b.id,fmt(b.score))}</td>
      <td class="${gain(a.score,b.score)>cutoff?"win":"loss"}">${signed(gain(a.score,b.score))}</td>
      <td>${b.end}</td><td>${seconds(a.cost.wall_s+b.cost.wall_s)}</td><td class="monospace">${b.checkpoint?.slice(0,10) || b.id}</td></tr>`).join("")}
      </tbody></table></div>${pairs.length?"":`<div class="empty">${empty}</div>`}</section>`;
  }
  function details(){
    if(!focus) return "";
    const r = focus;
    const f = r.phase==="search" ? r : current.nominees ?
      (trials.findLast(x=>x.trial===r.trial) || r) :
      trials.find(x=>x.id===(r.role==="candidate"?current.candidate:"s000"));
    const parent = f?.parent && trials.find(x=>x.id===f.parent);
    const trail = [`<b>${data.commit.slice(0,8)}</b>`];
    if(parent) trail.push(link("trial",parent.id,parent.id));
    if(f) trail.push(link("trial",f.id,f.id));
    if(f?.id===current.candidate) trail.push(`Frozen · <b>${data.freeze.slice(0,8)}</b>`);
    if(r.phase==="confirm") trail.push(`<b>${escapeHTML(r.id)}</b>`);
    const history = data.history.filter(x=>f?.retrieved?.includes(x.id));
    const lead = f?.hypothesis || "No proposal recorded";
    const items = [
      ["Score",fmt(r.score)], [r.cost.attempts>1?"Ledger time":"Active time",seconds(r.cost.wall_s)],
      ["Seed",r.seed??"—"], [cap(unit),r.end??"—"]
    ];
    const references = [["Git commit",data.commit],["Search digest",current.seal],["Study freeze",data.freeze],
                        ["Record digest",current.head],["Checkpoint",r.checkpoint]].filter(([,v])=>v);
    return `<section class="panel" id="evidence"><div class="row"><h2>${r.phase==="confirm"?"Confirmation receipt":"Hypothesis &amp; diff"}</h2>
      ${picker("","trial",current.rows.map(t=>[t.id,`${t.id} · ${cap(t.action||t.role)}`]),r.id)}
      </div><div class="detail"><div>
      <div class="trail">${trail.join(arrow)}</div>
      <p class="explain">${escapeHTML(lead)}</p>
      ${r.error_type?`<p class="bad">${escapeHTML(r.error_type)} · baseline retained</p>`:""}
      <div class="compact">${items.map(([k,v])=>`<div class="money"><span class="label">${k}</span><strong class="number">${v}</strong></div>`).join("")}</div>
      ${history.length?`<details><summary>Prior experiments · ${history.length}</summary>${history.map(a=>`<p><b class="monospace">${a.id} · ${fmt(a.score)}</b></p><div class="path">${escapeHTML(JSON.stringify(a.recipe))}</div>`).join("")}</details>`:""}
      <details><summary>Trial costs</summary>${["training","evaluation","inference","memory","overhead"].map(k=>`<div class="money"><span>${cap(k)}</span>${seconds(r.cost[k+"_s"])}</div>`).join("")}</details>
      </div>${patchHtml(f)}</div>
      <details class="audit"><summary>Provenance &amp; replay</summary><div>
      ${references.map(([k,v])=>`<span>${k}</span><code>${escapeHTML(v)}</code>`).join("")}
      <span>Verify</span><code>python3 -m arx replay STUDY --trace ${current.choice??current.name}</code></div></details>
      </section>`;
  }
  function booking(){
    const b=plan.budget;
    return {
      limit:deadlineRatio*b.seconds,
      price:deadlineRatio*b.seconds*(hourly??b.hourly_usd)/3600+b.search*(callPrice??b.proposal_usd)
    };
  }
  function timeGrid() {
    const {limit,price}=booking();
    const grouping=new Map();
    for(const c of data.campaigns){
      if(!grouping.has(c.policy)) grouping.set(c.policy,[]);
      grouping.get(c.policy).push(c);
    }
    const latest=Math.max(.001,...data.campaigns.map(c=>c.cost.wall_s+prior));
    const pos=n=>Math.max(0,Math.min(100,n/latest*100));
    const rows=Array.from(grouping.entries()).map(([policy,cells])=>{
      const usable=cells.filter(c=>c.decision?.settings && c.cost.wall_s+prior<=limit);
      const hits=usable.filter(c=>c.decision.target_met);
      const selected=usable.filter(c=>c.decision.verdict==="promote").map(c=>
        (c.decision.settings.final.mean_gain+c.decision.settings.transfer.mean_gain)/2);
      const advantage=selected.reduce((sum,n)=>sum+n,0)/cells.length;
      const delay=mean(hits.map(c=>c.cost.wall_s+prior));
      const dots=cells.filter(c=>c.decision?.settings).map(c=>{
        const t=c.cost.wall_s+prior,hit=c.decision.target_met;
        const label=`Block ${c.block+1} · ${names[policy]} · ${seconds(t)} · target ${hit?"met":"missed"}${t>limit?" · late":""}`;
        return `<button type="button" class="decisionDot ${hit?"hit":""} ${t>limit?"late":""}"
          style="left:${pos(t)}%" data-run="${escapeHTML(c.name)}" title="${escapeHTML(label)}"
          aria-label="${escapeHTML(label)}"></button>`;
      }).join("");
      return {policy,advantage,html:`<tr><td>${names[policy]}</td>
        <td><div class="timeTrack"><span style="width:${pos(limit)}%"></span>${dots}</div></td>
        <td>${usable.length} / ${cells.length}</td><td>${hits.length} / ${cells.length}</td>
        <td>${seconds(delay)}</td><td>${signed(advantage)}</td>
        <td>${price?signed(advantage/price):"—"}</td></tr>`};
    });
    rows.sort((a,b)=>b.advantage-a.advantage || a.policy.localeCompare(b.policy));
    return `<p class="minor" aria-live="polite">Each campaign reserves <b>${fmt(limit,2)} s</b> and
      ${plan.budget.search} proposals for <b>${escapeHTML(dollars(price))}</b>. Unused time and slots are included.</p>
      <div class="table-wrap"><table><thead><tr><th>Method</th><th class="left">Decision time · 0 to ${seconds(latest)}</th>
      <th>Verified</th><th>Target hits</th><th>Mean if hit</th><th>Mean gain</th><th>Gain / $</th></tr></thead>
      <tbody>${rows.map(r=>r.html).join("")}</tbody></table></div>
      <div class="below"><p>Each point opens one recorded decision. Green marks a target hit. Faded decisions arrived after the deadline.</p>
      <p class="minor">Gains are averaged across all blocks. Late, failed and rejected edits contribute zero. No new runs are inferred.</p></div>`;
  }
  function reservations() {
    if (!data.campaigns.every(c=>c.decision)) return "";
    const b=plan.budget;
    return `<section class="panel more"><div class="row"><h2>Equal budget · all blocks</h2><span class="hint">Reservation simulation</span></div>
      <div class="priceControls">
        <label>Decision deadline<input id="capRange" type="range" min="1" max="1000" value="${Math.round(Math.sqrt(deadlineRatio)*1000)}"
          aria-valuetext="${fmt(deadlineRatio*b.seconds,2)} seconds"></label>
        <label>USD per hour<input type="number" id="hourPrice" min="0" max="10000000" value="${hourly??b.hourly_usd}" step="any"></label>
        <label>USD per proposal<input type="number" id="callPrice" min="0" max="10000000" value="${callPrice??b.proposal_usd}" step="any"></label>
        <button type="button" class="codebtn" data-reset-prices="true">Reset</button>
      </div><div id="bookings">${timeGrid()}</div></section>`;
  }
  function nominations(){
    const planned=current.nominees;
    const formatted=planned.map(i=>{
      const run=trials.findLast(r=>r.trial===i) || current.rows.find(r=>r.trial===i);
      const result=current.outcomes[i];
      const extra=current.original && !current.original.includes(i);
      const title=`T${i}${current.audit===i?" · audit":extra?" · backup":""}`;
      return `<tr><td>${run?link("trial",run.id,title):title}</td>
        <td>${result?.failure?`Stopped · ${result.pairs}/${2*plan.protocol.seeds}`:result?cap(result.verdict):"Pending"}</td><td>${signed(result?.settings?.final.mean_gain)}</td>
        <td>${signed(result?.settings?.transfer.mean_gain)}</td><td>${fmt(result?.selected_mean)}</td></tr>`;
    }).join("");
    return `<section class="panel"><div class="row"><h2>Frozen nominations</h2>
      <span class="hint">${current.original?.length??planned.length} finalists${current.original && planned.length>current.original.length?` + ${planned.length-current.original.length} backups`:""} · ${seconds(current.cost.wall_s)} total</span></div>
      <p class="minor">${planned.length?"Choose a trial to inspect its evidence. The first passing recipe in this order is selected.":"The search is still in progress. Confirmation starts after every nomination is frozen."}</p>
      <div class="table-wrap"><table><thead><tr><th>Trial</th><th>Decision</th><th>Original gain</th><th>Shifted gain</th><th>Selected score</th></tr></thead>
      <tbody>${formatted}</tbody></table></div>
      <p class="minor">The total includes all finalists and their shared baseline. Scores for rejected recipes retain the baseline.${current.queue?.diagnostics?` ${current.queue.diagnostics} leftover comparisons were spent on diagnostics.`:""}</p></section>`;
  }
  function methods(){
    if(current.nominees) return nominations();
    const rows=data.campaigns.filter(c=>c.block===current.block);
    const get=c=>c.decision?.selected_mean;
    rows.sort((a,b)=>Number.isFinite(get(a))&&Number.isFinite(get(b))?gain(get(a),get(b)):a.policy.localeCompare(b.policy));
    const tt = plan.objective.target;
    const anyRecovery=rows.some(c=>recovered(c)>0);
    return `<section class="panel"><div class="row"><h2>Methods · block ${current.block+1}</h2><span class="hint">Target ${fmt(tt)} ${escapeHTML(plan.objective.metric)}</span></div>
      <p class="minor">Select a method to see the decision. Gains refer to the nominated edit before the gate.</p>
      <div class="table-wrap"><table><thead><tr><th>Method</th><th>Decision</th><th>Selected score</th><th>Original gain</th><th>Shifted gain</th><th>Proposals</th><th>${anyRecovery?"Ledger time":"Active time"}</th><th>Target</th></tr></thead><tbody>
      ${rows.map(c=>{
        const r=c.decision, a=r?.settings?.final?.mean_gain, b=r?.settings?.transfer?.mean_gain;
        return `<tr class="rowLink ${c.name===key?"selected":""}" data-run="${c.name}"><td>${link("run",c.name,names[c.policy])}</td>
          <td>${r?cap(r.verdict):c.seal?"Frozen":c.rows.length?"Running":"Queued"}</td>
          <td>${fmt(get(c))}</td><td class="${a>0?"win":a<0?"loss":""}">${signed(a)}</td>
          <td class="${b>0?"win":b<0?"loss":""}">${signed(b)}</td>
          <td>${c.cost.calls} / ${plan.budget.search}</td><td>${c.rows.length?seconds(c.cost.wall_s+prior):"—"}</td>
          <td>${r?.settings?(r.target_met?"Met":"Missed"):"—"}</td></tr>`;
        }).join("")}</tbody></table></div>
      <div class="below"><p>Scores are averaged across both settings after the gate. A rejected edit contributes the baseline score.</p>
      <p class="minor">Each method is charged ${seconds(prior)} for its share of prior experiments. Observed wall times can differ.${anyRecovery?" Charges include an unobserved recovery interval.":""}</p></div></section>
      ${reservations()}
      <section class="panel more"><h2>What changed between methods?</h2><div class="table-wrap"><table>
      <thead><tr><th>Method</th><th>Prior trajectories</th><th>Adaptive allocation</th><th>Model tokens</th><th>Training tokens</th><th>Final pairs</th></tr></thead><tbody>
      ${rows.map(c=>`<tr><td>${names[c.policy]}</td><td>${["arx","memory"].includes(c.policy)?"Recall":c.policy==="tpe"?"Tune prior":"Hidden"}</td><td>${["arx","schedule"].includes(c.policy)?"Yes":"No"}</td>
          <td>${count(c.cost.model_tokens)}</td><td>${count(c.cost.train_tokens)}</td><td>${pairList(c,"final").length+pairList(c,"transfer").length}</td></tr>`).join("")}
      </tbody></table></div></section>`;
  }
  function ledger(){
    return `<section class="panel"><div class="row"><h2>Run ledger · ${current.name}</h2><span class="hint">${current.rows.length} recorded jobs</span></div>
      <p class="minor">Select a job to trace its inputs, measured costs and checkpoint.</p>
      <div class="table-wrap"><table><thead><tr><th>Job</th><th>Stage</th><th>Action</th><th>Parent</th><th>Seed</th><th>${cap(unit)}</th><th>Score</th><th>${recovered(current)?"Ledger time":"Active time"}</th><th>Stopped</th></tr></thead>
      <tbody>${current.rows.map(r=>`<tr class="rowLink ${r.id===focus?.id?"selected":""}" data-trial="${r.id}">
      <td>${link("trial",r.id,r.id)}</td><td>${cap(r.split)}</td><td>${cap(r.action||r.role)}</td>
      <td>${r.parent?link("trial",r.parent,r.parent):"—"}</td><td class="monospace">${r.seed??"—"}</td><td>${r.end??"—"}</td>
      <td>${fmt(r.score)}</td><td>${seconds(r.cost.wall_s)}</td><td>${r.stopped?.length||"—"}</td></tr>`).join("")}</tbody></table></div></section>`;
  }
  if(!browserView){
    // Pure projections for offline markup and record-contract tests. No browser or server.
    module.exports=function project(snapshot,options={}){
      missingPanel=false;
      loadSnapshot(snapshot,options.study);
      deadlineRatio=options.deadlineRatio??1;
      hourly=options.hourly??null;
      callPrice=options.proposal??null;
      key=options.run;
      selected=options.trial;
      view=options.view||"decision";
      setting=options.setting||"final";
      chartMode=options.plot||"auto";
      if(options.fragment) openLink(snapshot,new URLSearchParams(options.fragment));
      selectRun();
      return {key,mode,fragment:address(),controls:controls(),band:band(),chart:chartPanel(),costs:costPanel(),
              plot:plotMarkup(options.width||640),details:details(),pairs:pairsTable(),
              methods:methods(),ledger:ledger()};
    };
    return;
  }
  function render(updateUrl=true) {
    const opened=Array.from(document.querySelectorAll("details[open] summary"),s=>s.textContent);
    const active=document.activeElement?.id;
    selectRun();
    document.querySelectorAll("nav button").forEach(b=>{
      if (b.dataset.view===view) b.setAttribute("aria-current","page");
      else b.removeAttribute("aria-current");
    });
    byId("controls").innerHTML=controls();
    byId("view").innerHTML=view==="methods"?methods():view==="ledger"?ledger():
      band()+`<div class="split">${chartPanel()}${costPanel()}</div>`+(current.nominees?.length?nominations():"")+details()+pairsTable();
    if(byId("trial")) byId("trial").setAttribute("aria-label","Inspect trial");
    document.querySelectorAll("details").forEach(d=>d.open=opened.includes(d.querySelector("summary").textContent));
    if(active) byId(active)?.focus({preventScroll:true});
    byId("footer").innerHTML=`<span>${data.verified?"Decision replay verified":"Latest committed records"} · ${data.campaigns.filter(c=>c.decision).length} of ${data.campaigns.length} decisions</span>
      <code>${escapeHTML(plan.scope.file)} @ ${data.commit.slice(0,10)}</code>`;
    if(updateUrl) {
      // Exported pages can be opened on file://. Browsers can restrict
      // history updates there, so never couple the plot to bookmarking.
      try { history.replaceState(null,"",(saved?"#":"?")+address()); } catch {}
    }
    draw();
  }
  function inspect(id){
    selected=id;
    const row=current.rows.find(r=>r.id===id);
    if(row?.phase==="confirm") {
      setting=row.split;
      chartMode=setting;
    } else if(row?.phase==="search") chartMode="search";
    follow=false;
    view="decision";
    render();
    const e=byId("evidence");
    if(e && (e.getBoundingClientRect().top>innerHeight-160 || e.getBoundingClientRect().top<0)) e.scrollIntoView({block:"start"});
  }
  document.addEventListener("input",e=>{
    if(!["capRange","hourPrice","callPrice"].includes(e.target.id)) return;
    const x=e.target.valueAsNumber;
    if(!Number.isFinite(x)||!e.target.validity.valid) return;
    if(e.target.id==="capRange"){
      deadlineRatio=(x/1000)**2;
      e.target.setAttribute("aria-valuetext",fmt(booking().limit,2)+" seconds");
    }
    if(e.target.id==="hourPrice") hourly=x;
    if(e.target.id==="callPrice") callPrice=x;
    byId("bookings").innerHTML=timeGrid();
  });
  document.addEventListener("click",e=>{
    if(e.target.closest("[data-reset-prices]")){
      deadlineRatio=1;hourly=null;callPrice=null;render();return;
    }
    const el=e.target.closest("[data-view],[data-run],[data-trial],[data-plot],[data-setting],[data-follow]");
    if(!el||!data) return;
    const d=el.dataset;
    if(d.follow){ follow=!follow;selected=null; }
    if(d.trial){ inspect(d.trial);return; }
    if(d.view) view=d.view;
    if(d.run){ follow=false;key=d.run;view="decision";selected=null;chartMode="auto"; }
    if(d.plot){chartMode=d.plot;if(chartMode!=="search") setting=chartMode;}
    if(d.setting){setting=d.setting;chartMode=setting;}
    if((d.plot||d.setting) && focus?.phase==="confirm" &&
       (focus.split!==setting || chartMode==="search")) selected=null;
    render();
    if(d.run || d.view) window.scrollTo(0,0);
    if(d.plot || d.setting){
      const attr=d.plot?"plot":"setting";
      document.querySelector(`[data-${attr}="${d[attr]}"]`)?.focus({preventScroll:true});
    }
  });
  document.addEventListener("keydown",e=>{
    if(e.target.tagName==="g" && e.target.dataset.trial && ["Enter"," "].includes(e.key)){
      e.preventDefault();inspect(e.target.dataset.trial);
    }
  });
  document.addEventListener("change",e=>{
    if(e.target.id==="study"){
      missingPanel=false;
      studyIndex=Number(e.target.value);
      data=studies[studyIndex];
      key=null;selected=null;follow=false;setting="final";chartMode="auto";
      deadlineRatio=1;hourly=null;callPrice=null;render();return;
    }
    if(e.target.id==="trial"){inspect(e.target.value);return;}
    if(!["block","method"].includes(e.target.id)) return;
    follow=false;
    key=data.campaigns.find(c=>c.block===Number(byId("block").value) && c.policy===(byId("method")?.value||current.policy))?.name;
    selected=null; chartMode="auto";render();
  });
  function status(text,type){
    byId("sync").textContent=text;
    byId("sync").dataset.type=type;
  }
  async function refresh(){
    if(pending) return;
    pending=true;
    try{
      const res=await fetch("api/study",{headers:etag?{"If-None-Match":etag}:{}});
      if(res.status!==304){
        if(!res.ok) throw new Error("Could not verify the study");
        data=await res.json();
        render(false);
        etag=res.headers.get("etag");
      }
      byId("error").hidden=true;
      status(data.verified?"Verified":"Watching","live");
    } catch {
      status("Disconnected","error");
      byId("error").hidden=false;
      byId("error").textContent="No verified update. Check the local study server and its records.";
    } finally {
      pending=false;
    }
  }
  window.addEventListener("resize",draw);
  if(saved){
    const snapshot=JSON.parse(saved.textContent);
    openLink(snapshot,url.hash.startsWith("#run=")?new URLSearchParams(url.hash.slice(1)):url.searchParams);
    if(!saved.dataset.watch) window.addEventListener("hashchange",()=>{
      openLink(snapshot,new URLSearchParams(location.hash.slice(1)));
      deadlineRatio=1;hourly=null;callPrice=null;render(false);
    });
    follow=!!saved.dataset.watch && !key;
    render(false);status(data.verified?"Verified snapshot":"Snapshot","static");
    if(saved.dataset.watch) {
      const fingerprint=payload=>[payload.verified,payload.freeze,payload.history.length,...payload.campaigns.map(c=>c.head)].join("|");
      window.addEventListener("arx-snapshot",event=>{
        if(fingerprint(event.detail)!==fingerprint(data)) {
          data=event.detail;
          render(false);
        }
        status(data.verified?"Verified":"Watching","live");
      });
      function pull() {
        if(document.hidden || data.verified) return;
        const script=document.createElement("script");
        script.src="updates.js?v="+Date.now();
        script.onload=()=>script.remove();
        script.onerror=()=>{script.remove();status("Disconnected","error");};
        document.body.appendChild(script);
      }
      status(data.verified?"Verified":"Watching","live");
      pull();
      setInterval(pull,4000);
    }
  } else {
    refresh();setInterval(()=>{if(!document.hidden) refresh();},4000);
  }
})();
