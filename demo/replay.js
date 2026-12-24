/* Offline replay. Only the historical actions actually purchased are offered. */
(() => {
  "use strict"
  const dataset = JSON.parse(document.getElementById("records").textContent)
  const {cases, study} = dataset
  const root = document.getElementById("screen")
  const $ = q => document.querySelector(q)
  const txt = x => String(x).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]))
  const num = (n, d=3) => n.toFixed(d).replace(/^-/, "−")
  const sign = (n, d=3) => (n > 0 ? "+" : "") + num(n, d)
  const percent = n => Math.round(100*n) + "%"
  const id = n => "T" + String(n)
  const avg = a => a.reduce((x,y)=>x+y,0) / a.length
  const label = key => key.split("/")[1].replaceAll("_"," ").replace(/\b\w/g,c=>c.toUpperCase())
  const slate = c => `${txt(label(c.key))} · run ${1+Number(c.key.split("/")[2])}`
  const move = (s, n) => s.order.indexOf(n)
  const short = s => s.order.slice(0,s.slots)
  const cost = n => n.toLocaleString("en-US")
  const many = (n,word,plural=word+"s") => `${n} ${n===1?word:plural}`
  const winners = (c,k) => short(c.stages[k]).filter(i=>c.accepted.includes(i))
  const compare = (c,a,b) => {
    const from=winners(c,a), to=winners(c,b)
    return {found:to.filter(i=>!from.includes(i)), lost:from.filter(i=>!to.includes(i))}
  }
  const button=(action,label,style="",value="",attrs="") =>
    `<button data-act="${action}" data-value="${value}" class="${style}" ${attrs}>${label}</button>`
  const arrow = right => `<svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="${right?'m6 3 5 5-5 5':'m10 3-5 5 5 5'}"/></svg>`
  let index = dataset.recover ?? 0
  let step=1, selected, screen="play", panel="fresh", rankMode=false, expanded=false
  const current = () => cases[index]

  function choose(i,at=1) {
    index=(i+cases.length)%cases.length
    selected=null
    step=at
    if(screen!=="audit") screen="play"
    expanded=false
  }
  function picker(c) {
    return `<div class="picker">
      <select id="case" aria-label="Choose a dataset and run">
        ${cases.map((v,i)=>`<option value="${i}" ${i===index?"selected":""}>${slate(v)}</option>`).join("")}
      </select>
      ${button("case", arrow(false),"square",-1,'aria-label="Previous run"')}
      ${button("case", arrow(true),"square",1,'aria-label="Next run"')}
    </div>`
  }

  // Draw the actual training observations without smoothing or extrapolation.
  function graph(c,s,trial) {
    const highlight=trial, leader=s.order[0], t=s.at
    const shown=[...new Set([...s.order.slice(0,s.slots+3),trial])]
    const mobile=window.innerWidth<610
    const W=mobile?348:680,H=mobile?239:264,X=mobile?42:52,R=mobile?8:20
    const Y=18,B=H-28
    const rankAt = (n,k) => s.order.filter(i=>c.loss[i][k]<c.loss[n][k]).length+1
    const at = (n,k) => rankMode ? rankAt(n,k) : c.loss[n][k]
    const series=shown.flatMap(n=>c.loss[n].slice(0,t))
    const min=rankMode?1:Math.min(...series),max=rankMode?s.order.length:Math.max(...series)
    const stepSize=Math.pow(10,Math.floor(Math.log10(Math.max(1e-5,max-min)/4)))
    const tick=[1,2,2.5,5,10].map(k=>k*stepSize).find(z=>z*5>=max-min) || stepSize*10
    const lo=rankMode?1:Math.max(0,Math.floor(min/tick)*tick)
    const hi=rankMode?max:Math.max(lo+tick,Math.ceil(max/tick)*tick)
    const mx=k=>X+k*(W-X-R)/(t-1)
    const my=v=>rankMode?Y+(v-lo)*(B-Y)/(hi-lo):B-(v-lo)*(B-Y)/(hi-lo)
    const points = n => Array.from({length:t},(_,k)=>`${mx(k).toFixed(1)},${my(at(n,k)).toFixed(1)}`).join(" ")
    const ticks=rankMode?[1,...Array.from({length:4},(_,k)=>Math.round(max*(k+1)/4))]
      :Array.from({length:1+Math.round((hi-lo)/tick)},(_,k)=>lo+k*tick)
    const precision=rankMode?0:Math.min(6,Math.max(1,1-Math.floor(Math.log10(tick))))
    const ylabels=ticks.map(v=>`<line x1="${X}" x2="${W-R}" y1="${my(v)}" y2="${my(v)}"/>
        <text x="${X-9}" y="${my(v)+4}" text-anchor="end">${num(v,precision)}</text>`).join("")
    const xticks=[...new Set([1,...Array.from({length:Math.min(t-1,5)},(_,k)=>Math.round(1+(k+1)*(t-1)/Math.min(t-1,5)))])]
    const xlabels=xticks.map(k=>`<text x="${mx(k-1)}" y="${H-5}" text-anchor="middle">${k}</text>`).join("")
    const order=shown.filter(n=>n!==leader&&n!==highlight)
    if (leader!==highlight) order.push(leader)
    order.push(highlight)
    const lines=order.map(n=>{
      const kind=n===highlight?"focus-line":n===leader?"leader-line":"peer-line"
      return `<g class="${kind}"><polyline points="${points(n)}"/>
      <circle cx="${mx(t-1)}" cy="${my(at(n,t-1))}" r="${n===highlight?4.5:2.8}"/></g>`
    }).join("")
    const legend = n=>`<span class="key ${n===highlight?"accent":"ink"}">${id(n)} <b>${rankMode?"#"+at(n,t-1):num(at(n,t-1))}</b></span>`
    return `<section class="plot">
      <div class="subhead"><h2>${rankMode?"Rank by loss":"Validation loss"}</h2>
      <div class="toggle">${["Loss","Rank"].map((v,i)=>button("chart",v,"",i,`aria-pressed="${rankMode===Boolean(i)}"`)).join("")}</div></div>
      <p class="hint">${rankMode?`Rank among these ${s.order.length} active trials · 1 is best`:"Cross-entropy in nats · lower is better"}</p>
      <div class="legend">${legend(highlight)}${leader!==highlight?legend(leader):""}<span class="key others">${order.length-(leader===highlight?1:2)} others</span></div>
      <svg class="graph" viewBox="0 0 ${W} ${H}" role="img" aria-label="${id(highlight)} moved from ${num(at(highlight,0))} to ${num(at(highlight,t-1))} across ${t} training units"><g class="axis">${ylabels}${xlabels}</g>${lines}</svg>
      <div class="x-title">Training units</div>
    </section>`
  }

  function funding(c,s) {
    const next = c.stages[step+1]
    const paid=s.paid,remaining=s.reserve,total=paid+remaining
    const winner=s.options.reduce((best,x)=>x.net>best.net?x:best,s.options[0])
    const markup=next ? `<p>Spend one slot to train <strong>${next.order.length} trials</strong> for ${next.at-s.at} more units each. That gives ${next.order.length-s.slots} early rejects another chance.</p>`
      : "<p>Three slots are protected. The next step is to run those three finalists from scratch.</p>"
    const auto=winner.stage===step?`Test ${s.slots} now`:`Keep training`
    const chips=Array.from({length:s.slots},(_,i)=>`<span class="slot ${next&&i===0?'available':''}">${i+1}</span>`).join("")
    return `<aside class="funding">
      <h2>Your budget</h2>
      <div class="big">${s.slots} <span>final tests left</span></div>
      <div class="bill" aria-hidden="true" style="grid-template-columns:${paid}fr repeat(${s.slots}, 240fr)"><span class="applied"></span>${chips}</div>
      <div class="bill-text"><span>${cost(paid)} spent</span><span>${cost(remaining)} reserved</span></div>
      <div class="explain">${markup}</div>
      <div class="choices">
        ${next?button("continue",`Train to unit ${next.at} ${arrow(true)}`,"primary"):""}
        ${button("test",`Test ${s.slots} now`,next?"secondary":"primary")}
      </div>
      <details><summary>What would AutoResearch-X do?</summary>
        <strong>${auto}</strong>
        <p>${next?`Further search is estimated to change yield by ${sign(Math.max(...s.options.slice(1).map(x=>x.net)),2)} hits. This forecast comes from other tasks.`:"This is the latest funded checkpoint."}
        ${step>c.auto?" The recorded run stopped earlier.":" The scheduler reconsiders after every round."}</p>
      </details>
    </aside>`
  }


  function recipe(c,i) {
    const fields=["Learning rate","Momentum","Weight decay","Dropout","Negative slope","Warmup fraction"]
    const format=x=>String(Number(x.toPrecision(4)))
    return `<section class="recipe">
      <h2>${id(i)} recipe</h2>
      <table><thead><tr><th>Parameter</th><th>Baseline</th><th>Trial</th></tr></thead>
        <tbody>${fields.map((f,j)=>`<tr><td>${f}</td><td>${format(c.base[j])}</td><td>${format(c.params[i][j])}</td></tr>`).join("")}</tbody></table>
      <p class="hint">Same 16 hidden units and optimizer. Each training unit uses four batches of 32 examples.</p>
    </section>`
  }

  function slateTable(c,s) {
    const prior=step===0?c.opening:c.stages[step-1].order
    const visible=expanded?s.order:s.order.slice(0,s.slots+3)
    const table=visible.map((i,j)=>{
      const change=prior.indexOf(i)-j
      const label=j<s.slots?"Finalist":j<c.stages[step+1]?.order.length?"Challenger":"Stopped"
      const vals=c.loss[i].slice(0,s.at)
      const mi=Math.min(...vals),diff=Math.max(1e-8,Math.max(...vals)-mi)
      const spark=vals.map((n,k)=>`${1+66*k/(s.at-1)},${2+16*(n-mi)/diff}`).join(" ")
      return `<tr class="${j===s.slots?'cut ':''}${i===selected?'picked':''}" data-act="trial" data-value="${i}">
      <td>${j+1}</td><td>${button('trial',id(i),'trial',i,`aria-pressed="${selected===i}"`)}</td>
      <td>${num(vals.at(-1))}</td>
      <td class="wide"><svg width="68" height="20" aria-hidden="true"><polyline class="spark" points="${spark}"/></svg></td>
      <td>${change===0?"0":sign(change,0)}</td>
      <td>${label}</td></tr>`
    }).join("")
    return `<section class="cutline">
      <div class="subhead"><h2>Selection order</h2>${button("expand",expanded?"Show cutoff":`All ${s.order.length} trials`,"link")}</div>
      <p class="hint">Select a trial to inspect it. Change is movement since the previous round.</p>
      <table><thead><tr><th>Rank</th><th>Trial</th><th>Loss</th><th class="wide">Shape</th><th>Change</th><th>Decision</th></tr></thead>
      <tbody>${table}</tbody></table>
      <p class="hint">Ranks use the history of each curve. A lower current loss alone does not guarantee a place.</p>
    </section>`
  }

  function play(c,s) {
    const which=s.order[0]===selected?"The first choice":`Rank ${move(s,selected)+1}`
    return `<div class="headline">
      <div><h1>${step<3?"Would you keep training?":"Make the final call"}</h1>
      <p>Each test buys five fresh training runs. Your budget is 1,527 units.</p></div>${picker(c)}
    </div>
    <section class="board">
      <div class="timeline">
        <span>Checkpoint</span>
        ${c.stages.map((x,j)=>button("stage",x.at,`stage ${j===step?'current':''}`,j,`aria-label="Unit ${x.at}" aria-pressed="${j===step}" ${j>step?"disabled":""}`)).join("")}
        <span class="sta">${s.order.length} trials · ${Math.round(100*s.turnover)}% of top ${s.slots} changed</span>
        ${button("restart","Restart","link")}
      </div>
      <div class="split">${graph(c,s,selected)}${funding(c,s)}</div>
      <div class="callout"><strong>${id(selected)}</strong> ${which} at unit ${s.at}. ${move(s,selected)<s.slots?
      "Testing now would include this recipe.":c.stages[step+1]?.order.includes(selected)?
      "Testing now would drop this recipe. Further training keeps it in contention.":"This recipe is outside the funded shortlist."}</div>
    </section>
    <div class="below split">${slateTable(c,s)}${recipe(c,selected)}</div>
    <p class="fine">Interactive replay of measured CPU training. The first example is chosen to illustrate a recovery where available. Use the case picker to inspect every run. The paired baseline costs another 244 units on every path.</p>`
  }

  function pairRows(c) {
    const baseline=c.tests[-1]
    return c.tests[selected].map((v,j)=>`<tr><td>${j+1} · ${j<3?"Original":"More data"}</td>
      <td>${num(baseline[j],4)}</td><td>${num(v,4)}</td>
      <td class="${v<baseline[j]?"good":"bad"}">${sign(baseline[j]-v,4)}</td></tr>`).join("")
  }

  function result(c,s) {
    const top=short(s),passed=winners(c,step)
    const baseline=c.tests["-1"],values=c.tests[selected]
    const gain=1-avg(values)/avg(baseline)
    const ok=c.accepted.includes(selected)
    const wins=values.filter((v,j)=>v<baseline[j]).length
    const swap=step===0?null:compare(c,step-1,step)
    const line=swap?`Compared with testing at unit ${c.stages[step-1].at}, this recovered ${swap.found.length} and lost ${swap.lost.length} confirmed recipes.`:
      "This was the earliest possible decision. Compare the later options below."
    const controls=top.map(i=>button("trial",`${id(i)} <span>${c.accepted.includes(i)?"Pass":"Keep baseline"}</span>`,
      "result-tab",i,`aria-pressed="${i===selected}"`)).join("")
    const outcomes=c.stages.map((stage,k)=>{
      const names=winners(c,k)
      return `<tr class="${k===step?'picked':''}">
        <td>${button("result",`Unit ${stage.at}`,"trial",k)}</td><td>${stage.slots}</td>
        <td>${names.length}</td><td class="wide">${names.map(id).join(", ")||"None"}</td>
        <td>${[step===k?"You":"",c.auto===k?"Scheduler":""].filter(Boolean).join(" + ")||"—"}</td>
      </tr>`
    }).join("")
    return `<div class="headline">
      <div><h1>${passed.length} of ${s.slots} recipes passed</h1><p>${line}</p></div>${picker(c)}
    </div>
    <section class="board">
      <div class="timeline">${button("back","← Back to decision","link")}
      <span class="sta">Frozen at unit ${s.at} · ${s.slots*5} candidate runs</span>
      ${button("case","Next run →","link",1)}</div>
      <div class="tabs">${controls}</div>
      <div class="split">
        <section class="readout">
          <div class="subhead"><h2>${id(selected)} against baseline</h2><strong class="${ok?'good':'bad'}">${ok?'Promote':'Keep baseline'}</strong></div>
          <p class="hint">Test loss in nats · ${cost(c.testRows)} unseen examples · lower is better</p>
          <table><thead><tr><th>Seed pair</th><th>Baseline</th><th>${id(selected)}</th><th>Gain</th></tr></thead>
            <tbody>${pairRows(c)}</tbody></table>
          <p><strong>${wins}/5 wins · ${sign(gain*100,2)}% mean reduction</strong></p>
          <p class="hint">A pass requires all five wins and at least 1% lower mean loss. Two starts add the validation rows to training. Both settings use the reserved test examples.</p>
        </section>
        ${recipe(c,selected)}
      </div>
    </section>
    <section class="routes">
      <h2>Four ways to spend the same budget</h2>
      <p class="hint">Each option was funded and independently checked. Select a checkpoint to inspect it.</p>
      <table><thead><tr><th>Test after</th><th>Slots</th><th>Passed</th><th class="wide">Confirmed trials</th><th>Choice</th></tr></thead><tbody>${outcomes}</tbody></table>
      <div class="row-buttons">
        ${button("audit","Inspect all 48","secondary")}
        ${dataset.recover===null?"":button("example","See a recovery","secondary",dataset.recover)}
        ${dataset.harm===null?"":button("example","See a lost discovery","secondary",dataset.harm)}
      </div>
    </section>
    <details class="routes"><summary>Trace the confirmation</summary>
      <p>${num(c.seconds[selected],3)} recorded seconds for the five fits and independent scores of ${id(selected)}. Hashes identify each fitted state.</p>
      ${step===c.auto?`<code>./reproduce exchange --case ${txt(c.key)} --trial ${selected} --train</code>`:""}
      <p>${step===c.auto?"This matches the adaptive choice.":"For this fixed-depth alternative use the case data export. The command replays the adaptive choice only."}</p>
      ${c.seeds.map((seed,i)=>`<code>${seed}  ${c.states[selected][i]}</code>`).join("")}
    </details>`
  }


  function audit(c) {
    const s=c.stages[c.auto], kept=short(s), found=winners(c,c.auto)
    const missed=c.accepted.filter(i=>!kept.includes(i))
    const code=i=> (kept.includes(i)?"funded":"dropped") + (c.accepted.includes(i)?" success":"")
    const status=i=>kept.includes(i)?(c.accepted.includes(i)?"Found":"Tested and failed"):
      (c.accepted.includes(i)?"Missed":"Rejected and failed")
    const order=c.opening
    if(selected==null) selected=order.findLast(i=>c.missedByAll.includes(i))??order.findLast(i=>missed.includes(i))??kept[0]
    const level=c.stages.slice(0,c.auto+1).reverse().find(v=>v.order.includes(selected))?.at??1
    const cells=order.map((i,k)=>button("inspect",id(i),code(i),i,
      `aria-label="${id(i)}, starting rank ${k+1}, ${status(i)}" aria-pressed="${i===selected}"`)).join("")
    const spec=c.challenge, draw=spec.order[spec.index.constrained]
    const weight=spec.weights.constrained[spec.order.indexOf(selected)]
    const names=["Found","Missed","Tested and failed","Rejected and failed"]
    const legend=names.map((v,j)=>`<span><i class="${["funded success","dropped success","funded","dropped"][j]}"></i>${v}</span>`).join("")
    const link=button("inspect",id(draw),"trial inline",draw)
    const action=draw===spec.order[0]?`kept ${link}`:`replaced ${id(spec.order[0])} with ${link}`
    return `<div class="headline">
      <div><h1>What did the screen miss?</h1>
      <p>${c.accepted.length} of 48 passed. The scheduler found ${found.length} and missed ${missed.length}.</p></div>${picker(c)}
    </div>
    <section class="board">
      <div class="timeline"><span>Frozen at unit ${s.at}</span><span class="sta">${s.slots} nominees · 48 recipes checked afterward</span>
      ${button("recorded","Replay this choice →","link")}</div>
      <div class="split">
        <section class="readout"><h2>All 48 trials in their first ranking</h2>
          <p class="hint">Select a trial. Initial ranks run left to right, starting at the top.</p>
          <div class="mosaic">${cells}</div>
          <div class="mapkey">${legend}</div>
          <p>${c.missedByAll.length?
          `<strong>${c.missedByAll.map(id).join(", ")}</strong> passed despite being dropped by all 13 original policies.`:
          c.accepted.length?"Every passing trial was nominated by at least one original policy.":"No trial met the threshold, even after checking all the rejects."}</p>
        </section>
        <section class="readout">
          <div class="subhead"><h2>${id(selected)} · ${status(selected)}</h2></div>
          <p class="hint">Started at rank ${order.indexOf(selected)+1}. Trained through unit ${level} in search. Lower test loss is better.</p>
          <table><thead><tr><th>Seed pair</th><th>Baseline</th><th>${id(selected)}</th><th>Gain</th></tr></thead>
            <tbody>${pairRows(c)}</tbody></table>
          <p><strong>${sign((1-avg(c.tests[selected])/avg(c.tests[-1]))*100,2)}% mean reduction</strong></p>
          <p class="hint">The rule requires five wins and a mean reduction of at least 1%. This audit cannot change the release.</p>
        </section>
      </div>
    </section>
    <div class="below split"><section class="readout">
      <h2>What if only one audit were affordable?</h2>
      <p>Keep the first ${spec.core.length} finalists and draw the last slot. Every reject has a chance. The published draw ${action}. That trial ${c.accepted.includes(draw)?"passed":"failed"}.</p>
      <p>${weight===undefined?`${id(selected)} was already protected.`:`${id(selected)} had a ${num(100*weight,2)}% chance of taking the last slot.`}</p>
      <p class="hint">The odds favor promising trials while limiting the uncertainty of a missed-hit estimate across many searches. One draw is too noisy to judge an individual slate.</p>
      <p><a class="link" href="https://github.com/nazeeh111/AutoResearch-X/blob/main/study/census.md" target="_blank" rel="noreferrer">Read the sampling rule ↗</a></p>
    </section>${recipe(c,selected)}</div>
    <details class="routes"><summary>Inspect ${id(selected)} checkpoint hashes</summary>
      <p>${num(c.seconds[selected])} seconds for five fresh fits and independent scoring. ${c.funded.includes(selected)?"Recorded in the original comparison and reproduced in the audit.":"Recorded only in the full audit."}</p>
      ${c.seeds.map((seed,i)=>`<code>${seed}  ${c.states[selected][i]}</code>`).join("")}
    </details>
    <p class="fine">This separate check cost 245 fresh fits per slate, including the baseline. Across 100 slates that is 24,500 fits. No search policy saw these scores.</p>`
  }

  const policyNames = {
    exchange:"Confirmation exchange", "one-epoch":"One epoch", "three-epoch":"Three epochs",
    "random-audit":"Random challengers", "no-turnover":"Without rank turnover", halving:"Successive halving",
    tuned:"Tuned screen", "early-six":"Early six", slope:"Power-law forecast", "no-reentry":"No re-entry",
    wide:"Wide opening", curves:"Curves only", best:"Best-trial objective", priced:"Price-sensitive",
    narrow:"Narrow screen", mix:"Depth mix (diagnostic)"
  }
  function title(k) {
    const [method,n]=k.split("-")
    return policyNames[k] || `${({fixed:"Same forecast",point:"Current value",trees:"Extra trees"})[method]}, ${n} slots`
  }


  const backup=dataset.backups
  let reserveIndex=0, reservation="reclaim", method="exchange", inspected=null
  if(backup) {
    const first=backup.records.findIndex(c=>c.arms.exchange.reclaim.approved.length>
      c.arms.exchange.complete.approved.length)
    reserveIndex=Math.max(0,first)
  }
  function backupView() {
    const c=backup.records[reserveIndex], arm=c.arms[method], path=arm[reservation]
    const wins=path.approved, original=arm.complete.approved
    const used=arm.order.slice(0,path.count), more=used.slice(arm.slots)
    if(!used.includes(inspected)) inspected=wins.find(i=>more.includes(i))??more[0]??wins[0]??used[0]
    const rowName=x=>txt(x.key.split("/")[0].replaceAll("_"," "))+" · run "+(1+Number(x.key.split("/")[1]))
    const control=(label,attr,options)=>`<select aria-label="${label}" id="${attr}">${options.join("")}</select>`
    const opt=(key,label,on)=>`<option value="${txt(key)}" ${on?"selected":""}>${label}</option>`
    const baseline=c.scores[-1]
    const row=trial=>{
      const vals=c.scores[trial], keep=c.stage.includes(trial)
      const fail=vals.findIndex((x,j)=>j<10&&x>=baseline[j])
      const paid=reservation==="reclaim"&&fail>=0?fail+1:10
      const status=wins.includes(trial)?"Confirmed":keep?"Lost later":fail<0?"Margin":"Rejected"
      const cell=j=>{
        const scored=j>=10?keep:j<paid
        const good=vals[j]<baseline[j]
        return `<span class="pair ${scored?(good?"ok":"no"):""}">${scored?(good?"✓":"×"):""}</span>`
      }
      return button("review",`<span>${id(trial)}${more.includes(trial)?' <small>+</small>':""}</span>
          <span class="ten">${Array.from({length:10},(_,j)=>cell(j)).join("")}</span>
          <span class="three">${[10,11,12].map(cell).join("")}</span>
          <span class="${wins.includes(trial)?"good":""}">${status}</span>`,"checks",trial,
          `aria-pressed="${trial===inspected}" aria-label="${id(trial)}, ${paid} initial pairs, ${status}"`)
    }
    const diffs=c.scores[inspected].map((value,j)=>baseline[j]-value)
    const costs=10*arm.slots, work=3542-48*costs
    const a=backup.contrast
    return `<div class="headline">
       <div><h1>Can a failed test buy another chance?</h1>
       <p>Ten paired starts to qualify. Three more at twice the length to confirm.</p></div>
       <div class="picker">${control("Regression dataset and run","reserve-case",backup.records.map((v,i)=>opt(i,rowName(v),i===reserveIndex)))}
       ${button("swap",arrow(false),"square",-1,'aria-label="Previous backup case"')}
       ${button("swap",arrow(true),"square",1,'aria-label="Next backup case"')}</div></div>
     <section class="board"><div class="timeline refillbar">
        ${control("Search method","method",Object.keys(c.arms).map(k=>opt(k,title(k),method===k)))}
        <div class="toggle">${[["complete","Finish every test"],["reclaim","Reassign after failure"]].map(([k,v])=>
         button("mode",v,"",k,`aria-pressed="${reservation===k}"`)).join("")}</div></div>
       <div class="split"><section class="readout">
         <h2>${wins.length} confirmed from ${used.length} attempts</h2>
         <p class="hint">${arm.slots} original nominees · ${many(more.length,"backup")} · ${many(path.leftover,"comparison")} for diagnostics</p>
         <div class="checks checkhead"><span>Trial</span><span>48 units</span><span>96</span><span>Outcome</span></div>
         ${used.map(row).join("")}
         <p class="hint q-note">+ Backup &nbsp; ✓ Win &nbsp; × Loss or tie &nbsp; Empty = no decision evidence</p>
         <p class="hint">A single loss rules out a recipe. Every setting also requires at least 1% lower mean error. Select a row to check its scores.</p>
       </section>
       <section class="funding">
         <h2>Same budget on both paths</h2>
         <div class="big">5,558 <span>units</span></div>
         <table><tbody>
         <tr><td>Screen and baseline</td><td>${cost(work)}</td></tr>
         <tr><td>${costs} comparisons × 48</td><td>${cost(costs*48)}</td></tr>
         <tr><td>Long runs and baseline</td><td>2,016</td></tr></tbody></table>
         <p class="explain">${reservation==="complete"?"The original nominees use all ten tests each. Backups stay in their frozen order.":
         `${more.length?"Failures funded "+many(more.length,"new attempt")+".":"No extra complete attempt fit."} ${many(wins.length-original.length,"extra recipe")} survived the long run.`}</p>
         <p class="hint">Each backup needs ten available comparisons. Spare tests measure rejected recipes and cannot admit a winner. Six long tests are reserved, with unused slots spent on diagnostics.</p>
       </section></div>
       <div class="callout">Across 18 datasets and 13 schedulers, reassigning tests changed the average by <strong>${sign(a.delta)} discoveries</strong> per search. Family bootstrap interval ${num(a.ci[0])} to ${num(a.ci[1])}. ${a.ci[0]<=0?"The interval includes zero.":""}</div></section>
       <div class="below split"><section class="readout"><h2>${id(inspected)} · paired errors</h2>
       <p class="hint">Complete audit, including measurements outside the policy budget. Lower is better.</p>
       <table><thead><tr><th>Setting</th><th>Base</th><th>${id(inspected)}</th><th>Gain</th></tr></thead>
       <tbody>${diffs.map((d,j)=>`<tr><td>${j<10?(j%2?"Added data":"Original"):"Longer"} ${j<10?1+Math.floor(j/2):j-9}</td><td>${num(baseline[j],4)}</td><td>${num(c.scores[inspected][j],4)}</td><td class="${d>0?"good":"bad"}">${sign(d,4)}</td></tr>`).join("")}</tbody></table></section>
       <section class="readout"><h2>How to read this case</h2><p>The first ten tests alternate between two settings. The last three start from scratch and use a separate test split.</p>
       <p>Scores are mean absolute errors in training standard deviations. Decisions use full precision. Top to bottom is the order frozen before any final measurement.</p>
       <p>After decisions closed, separate training runs filled the remaining audit cells. The initial example is the first exchange recovery when one exists.</p>
       <p><a class="link" href="https://github.com/nazeeh111/AutoResearch-X/blob/main/study/refill.md" rel="noreferrer" target="_blank">Read the replication protocol ↗</a></p></section></div>`
  }

let group="all"
  function panelPicker() {
    const options={fresh:"Fresh CPU",lc:"LCBench",nas:"Architecture"}
    if(dataset.proxy)options.proxy="Proxy test"
    return `<div class="toggle studies">${Object.entries(options).map(([k,v])=>
      button("panel",v,"",k,`aria-pressed="${k===panel}"`)).join("")}</div>`
  }

  function proxyView() {
    const {tasks,budget,band}=dataset.proxy
    const options=[["all","All workloads"],["tables","Tables only"],["series","Time series only"],
      ...tasks.map(t=>[t.name,t.name.replaceAll("_"," ")])]
    const cohort=tasks.filter(t=>group==="all"||t.name===group||group===(t.series?"series":"tables"))
    const total=k=>cohort.reduce((s,t)=>s+t.counts[k],0)
    const hits=total("late"), seen=total("both"), missed=hits-seen
    const labels={
      value:"Optional proxy",veto:"Mandatory proxy","no-preview":"Never buy a proxy",
      ranked:"Learned queue",complete:"Complete every test",probability:"Rank by success chance",
      current:"Current loss",halving:"Halving",random:"Random order",
      early:"Early audit","early-reuse":"Early audit + reuse",uniform:"Uniform delayed audit",
      unpriced:"Ignore return value",deferred:"Delayed audit"
    }
    for(const [k,name] of Object.entries({tpe:"Tuned Parzen",openevolve:"OpenEvolve",greedy:"Greedy",sample:"Sample"})){
      labels[k+"-current"]=name+" · current loss"
      labels[k+"-learned"]=name+" · learned"
    }
    const mean=(k,v)=>avg(cohort.map(t=>t.methods[k][v]))
    const entries=Object.keys(labels).map(k=>({k,h:mean(k,"hits")})).sort((a,b)=>b.h-a.h)
    const delta=mean("value","hits")-mean("veto","hits")
    const display=(label,count,style)=>`<div class="summary-${style}">${label}<strong>${count}</strong></div>`
    return `<div class="headline"><div><h1>Would a short run miss the winner?</h1>
      <p>${cost(total("tested"))} recipes · ${many(cohort.length*6,"search","searches")} · ${cost(budget)} units per policy</p></div>${panelPicker()}</div>
      <section class="board split proxy">
        <div class="plot">
          <div class="subhead"><h2>Long-run winners</h2>
            <select id="cohort" aria-label="Workload">${options.map(([k,v])=>
              `<option value="${txt(k)}" ${group===k?"selected":""}>${txt(v)}</option>`).join("")}</select></div>
          <div class="big">${hits?`${missed} of ${hits} <span>failed the short run</span>`:"No long-run winners"}</div>
          <div class="proxy-strip" aria-hidden="true">${hits?`<div style="width:${100*missed/hits}%"></div>`:""}</div>
          <div class="proxy-totals">${display("Missed at 24 units",missed,"bad")}${display("Passed at 24 units",seen,"good")}</div>
          <p class="hint">We checked every recipe at 96 units. Each winner beat its baseline on six fresh starts and reduced mean loss by at least 1% in both settings.</p>
          ${total("recovered")?'<p>Among the winners the optional rule recovered from mandatory screening, <strong>'+total("weak")+' of '+total("recovered")+'</strong> failed the short run.</p>':""}
        </div>
        <div class="readout">
          <h2>Discoveries per search</h2>
          <div class="proxy-count"><span>Mandatory proxy</span><strong>${num(mean("veto","hits"))}</strong></div>
          <div class="proxy-count good"><span>Optional proxy</span><strong>${num(mean("value","hits"))}</strong></div>
          <div class="proxy-count"><span>Never buy a proxy</span><strong>${num(mean("no-preview","hits"))}</strong></div>
          <p>The optional rule can skip a recipe, test directly or buy a signal. Against mandatory screening it gained <strong>${total("recovered")}</strong> and lost <strong>${total("displaced")}</strong> (${sign(delta)} per search).</p>
          <p class="hint">${group==="all"?`95% simultaneous interval [${sign(band[0])}, ${sign(band[1])}] across two primary comparisons.`:"This subset is descriptive. Select all workloads for the primary interval."}</p>
        </div>
      </section>
      <section class="routes report">
        <h2>All 22 policies at the same budget</h2>
        <p>What did the option to buy a signal add? Compared with the same planner without that option, it found ${many(total("added"),"new winner","new winners")} and missed ${total("lost")}. Each signal costs 24 units plus a one-time baseline.</p>
        <table><thead><tr><th>Policy</th><th class="wide"></th><th>Hits</th><th>First hit</th><th class="wide">Loss reduction</th></tr></thead><tbody>
        ${entries.map(({k,h})=>`<tr class="${k==="value"?"picked":""}"><td>${labels[k]}</td>
          <td class="wide"><div class="bar" style="width:${100*h/(entries[0].h||1)}%"></div></td>
          <td>${num(h)}</td><td>${cost(Math.round(mean(k,"time")))}</td>
          <td class="wide">${num(100*mean(k,"gain"),1)}%</td></tr>`).join("")}</tbody></table>
        <p class="hint">Hits average over possible audit draws. First hit shows training units to the first success, charged the full budget on failure. Loss reduction uses the first confirmed recipe or zero for a retained baseline. Both use the recorded draw. The highest sample mean alone does not establish superiority.</p>
      </section>`
  }

  function studyView() {
    if (panel==="proxy" && dataset.proxy) return proxyView()
    if (!study[panel]) return '<p>Development fixture. Final outcomes remain sealed.</p>'
    const data=study[panel], main=data.means.exchange
    const entries=Object.entries(data.means).sort(([,a],[,b])=>b.hits-a.hits)
    const text=panel==="fresh"?"Five fresh starts per recipe on 25 held-out tasks":
      panel==="lc"?"Archived epoch-50 test scores on 27 tasks":"Archived validation endpoints from eight collections"
    const cols=entries.map(([key,row])=>{
      const diff=data.comparisons[key]
      const interval=diff?.simultaneous
      const style=key==="exchange"?"picked":""
      const range=interval?`${sign(interval[0])} to ${sign(interval[1])}`:"Reference"
      return `<tr class="${style}"><td>${title(key)}</td>
        <td class="wide"><div class="bar" style="width:${100*row.hits/Math.max(entries[0][1].hits,0.001)}%"></div></td>
        <td>${num(row.hits)}</td><td class="wide">${row.any==null?"—":percent(row.any)}</td>
        <td>${diff?sign(diff.delta):"—"}</td><td class="wide">${range}</td></tr>`
    }).join("")
    return `<div class="headline"><div><h1>Compare methods</h1><p>${text}</p></div>
      ${panelPicker()}</div>
      <section class="routes report">
        <h2>${num(main.hits)} ${panel==="fresh"?"confirmed recipes":"reference clears"} per search</h2>
        <p>${panel==="fresh"?"Each recipe had to win all five pairs and reduce mean test loss by 1%.":
        "A clear beats at least 72 of 80 withheld references. Archived curves cannot establish fresh-seed confirmation."}
        ${panel==="nas"?"Shared tasks make this comparison descriptive.":data.dominates?"All registered contrasts cleared the simultaneous decision boundary.":"The adaptive method did not establish superiority over every control."}</p>
        <table><thead><tr><th>Policy</th><th class="wide"></th><th>Hits</th><th class="wide">Any hit</th><th>Gap</th><th class="wide">Simultaneous band</th></tr></thead>
        <tbody>${cols}</tbody></table>
        <p class="hint">Hits are averages per search, giving each task the same weight. A positive gap favors confirmation exchange. Bands use 20,000 paired task resamples with 97.5% coverage per family. The depth mix matches the scheduler’s observed stop frequencies in hindsight.</p>
      </section>`
  }

  function render(focus) {
    const c=current(), s=c.stages[step]
    if(screen==="play"&&!s.order.includes(selected)) selected=s.order[s.slots]??s.order[0]
    if(screen==="result"&&!short(s).includes(selected)) selected=winners(c,step)[0]??s.order[0]
    root.innerHTML=screen==="backups"?backupView():screen==="study"?studyView():screen==="audit"?audit(c):screen==="result"?result(c,s):play(c,s)
    for (const tab of document.querySelectorAll("nav button")) {
      if (tab.dataset.act===(screen==="result"?"play":screen)) tab.setAttribute("aria-current","page")
      else tab.removeAttribute("aria-current")
    }
    const isProxy=screen==="study" && panel==="proxy"
    const seal=isProxy?dataset.proxy.seal:screen==="backups"?backup?.seal:dataset.freeze
    const protocol=isProxy?"boundary":screen==="backups"?"refill":"protocol"
    $("footer a").href=`https://github.com/nazeeh111/AutoResearch-X/blob/main/study/${protocol}.md`
    $("#proof").textContent=seal?`Offline replay · freeze ${seal.slice(0,12)}`:"Development fixture · no study results"
    $("footer button").hidden=screen==="study"
    if(focus) $(focus)?.focus({preventScroll:true})
  }

  function act(what,value) {
    const v=Number(value)
    let focus, scroll=false
    switch(what) {
      case "backups":screen="backups";scroll=true;break
      case "review":inspected=v;focus='[data-act="review"][data-value="'+v+'"]';break
      case "reserve":reserveIndex=v;inspected=null;focus="#reserve-case";break
      case "swap":
        reserveIndex=(reserveIndex+v+backup.records.length)%backup.records.length
        inspected=null;scroll=true;break
      case "method":method=value;inspected=null;focus="#method";break
      case "mode":reservation=value;inspected=null;focus='[data-act="mode"][data-value="'+value+'"]';break
      case "audit":screen="audit";selected=null;scroll=true;break
      case "recorded":screen="play";step=current().auto;selected=null;scroll=true;break
      case "inspect":
        selected=v
        focus=`.mosaic [data-act="inspect"][data-value="${v}"]`
        break
      case "trial":
        selected=v
        focus=`button[data-act="trial"][data-value="${v}"]`
        break
      case "chart":
        rankMode=!!v
        focus=`[data-act="chart"][data-value="${v}"]`
        break
      case "stage": step=v;selected=null;focus=`[data-act="stage"][data-value="${v}"]`;break
      case "restart":choose(index,0);break
      case "continue":
        if(step>=3) return
        step+=1
        expanded=false
        focus=step===3?'[data-act="test"]':'[data-act="continue"]'
        break
      case "test":screen="result";selected=null;scroll=true;break
      case "back":screen="play";scroll=true;break
      case "result":step=v;selected=null;scroll=true;break
      case "case":choose(index+v);scroll=true;break
      case "choose":choose(v);focus="#case";break
      case "example":choose(v);scroll=true;break
      case "expand":expanded=!expanded;focus='[data-act="expand"]';break
      case "study":screen="study";scroll=true;break
      case "panel":panel=value;focus=`[data-act="panel"][data-value="${panel}"]`;break
      case "cohort":group=value;focus="#cohort";break
      case "play":screen="play";scroll=true;break
      case "export":{
        const record=screen==="backups"?backup.records[reserveIndex]:current()
        const anchor=document.createElement("a")
        anchor.href=URL.createObjectURL(new Blob([JSON.stringify(record,null,2)],{type:"application/json"}))
        anchor.download=record.key.replaceAll("/","-")+".json"
        anchor.click()
        setTimeout(()=>URL.revokeObjectURL(anchor.href),1000)
        return
      }
      default:return
    }
    render(focus)
    const view=screen==="study"&&panel==="proxy"?"proxy":screen
    if(["study","panel","audit","play","backups"].includes(what) && window.location.hash!=="#"+view) {
      window.location.hash="#"+view
    }
    if(scroll)window.scrollTo(0,0)
    $("#notice").textContent=screen==="play"?`Unit ${current().stages[step].at}, ${id(selected)} selected`:$("h1").textContent
  }

  document.addEventListener("click",event=>{
    const target=event.target.closest("[data-act]")
    if(target&&!target.disabled) {
      if(target.tagName==="A") event.preventDefault()
      act(target.dataset.act,target.dataset.value)
    }
  })
  document.addEventListener("change",event=>{
    if(event.target.id==="reserve-case") act("reserve",event.target.value)
    if(event.target.id==="cohort") act("cohort",event.target.value)
    if(event.target.id==="method") act("method",event.target.value)
    if(event.target.id==="case") act("choose",event.target.value)
  })
  window.matchMedia?.("(max-width: 609px)").addEventListener("change",()=>render())
  function openSection() {
    let name=window.location.hash.slice(1)
    if(name==="proxy"&&dataset.proxy){name="study";panel="proxy"}
    else if(name==="study"&&panel==="proxy")panel="fresh"
    screen=["study","audit","play"].includes(name)||(name==="backups"&&backup)?name:"play"
    render()
    window.scrollTo(0,0)
  }
  window.addEventListener("hashchange",openSection)
  openSection()
})()
