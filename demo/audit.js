'use strict'

// Work with integers throughout the decision, including at a boundary of exactly 5%.
const choose = (n, j) => {
  if (j < 0 || j > n) return 0n
  let c = 1n
  for (let i = 1; i <= Math.min(j, n - j); i++)
    c = c * BigInt(n - i + 1) / BigInt(i)
  return c
}
const ways = (losers, k, room, powers) => {
  if (room < losers) return 0n
  if (room >= losers * k) return powers[losers]
  let total = 0n
  for (let i = 0; i * k <= room - losers; i++) {
    total += (i % 2 ? -1n : 1n) * choose(losers, i) * choose(room - k * i, losers)
  }
  return total
}
function quote(n, k, m, percent) {
  if (![n,k,m,percent].every(Number.isInteger) || n < 1 || n > 150 ||
      m < 1 || m > n || k < 1 || k > 12 || percent < 1 || percent > 99)
    throw new Error('Check the pool size, required checks and risk limit.')
  const max = n-m, powers = [1n]
  for (let i=1; i<=max; i++) powers.push(powers[i-1]*BigInt(k))
  const good = (num,den) => num*100n <= BigInt(percent)*den
  const placements = choose(n,m)
  let fixed = 1
  while (!good(choose(n-fixed,m),placements)) fixed++
  // Sum over the number of losers before the first winner.
  const weights = Array.from({length:max+1}, (_,l)=>choose(n-l-1,m-1)*powers[max-l])
  const miss = budget => weights.reduce((sum,w,l) =>
    sum + w*(powers[l]-ways(l,k,budget-k,powers)), 0n)
  let lo=k, hi=fixed*k
  while(lo<hi) {
    const mid=Math.floor((lo+hi)/2)
    if (good(miss(mid),placements*powers[max])) hi=mid
    else lo=mid+1
  }
  const tail = miss(lo)
  let h = 0
  while ((h+1)*k<=lo && good(tail,choose(n-h-1,m)*powers[max])) h++
  const den = choose(n-h,m)*powers[max]
  return {fixed:fixed*k, budget:lo, h, percent:den ? Number((tail*1000000n+den-1n)/den)/10000 : 0}
}

const options = (values, active) => values.map(([id,label]) =>
  `<option value="${id}"${id===active?' selected':''}>${label}</option>`).join('')
const keyName = key => key.split('/')[0].replaceAll('_',' ')
const mean = v => v.reduce((a,b)=>a+b,0)/v.length
const sign = x => x > 0 ? '+' : x < 0 ? '−' : ''
const signed = (x, digits=3) => sign(x)+Math.abs(x).toFixed(digits)
const pct = p => (100*p).toFixed(1)+'%'
const num = v => Math.round(v).toLocaleString('en-US')
const names = {
  ranked:'Ranked audit',uniform:'Uniform sample',fixed:'Protect three',either:'All or none',
  current:'Early loss',slope:'Early slope',retest:'Fresh screen',greedy:'Greedy history',
  'greedy-slope':'Greedy slope','greedy-current':'Greedy loss','greedy-retest':'Greedy rescreen'
}
function story(c,i) {
  const a=c.early.indexOf(i)+1, b=c.late.indexOf(i)+1, winner=c.signals[i].every(Boolean)
  const tested=c.paid[i].length
  const phase=a<=4?'Kept by the screen':c.sample.includes(i)?'Drawn for audit':
    tested?'Added with savings':'Outside the audit'
  const verdict=winner?'Passed all six':`Passed ${c.signals[i].filter(Boolean).length} of six`
  return {a,b,winner,phase,verdict,tested}
}
function chart(c,id,blind,width) {
  const w=Math.max(240,width), height=w<385?344:396, pad=w<385?36:44
  const x1=pad, x2=w-pad, span=x2-x1
  const y=rank=>36+rank*(height-44)/23
  function line(i,selected) {
    const a=c.early.indexOf(i), b=blind?a:c.late.indexOf(i)
    const d=`M ${x1} ${y(a)} C ${x1+span*.42} ${y(a)} ${x2-span*.42} ${y(b)} ${x2} ${y(b)}`
    const size=selected?5:2.5
    return `<g class="${selected?'highlight':'track'}">
      <path class="thread" d="${d}"/>
      <circle class="tip" cx="${x1}" cy="${y(a)}" r="${size}"/>
      <circle class="tip" cx="${x2}" cy="${y(b)}" r="${size}"/>
      ${selected?'':`<path class="zone" d="${d}" data-trial="${i}"><title>Trial ${i} · rank ${a+1}${blind?'':` → ${b+1}`}</title></path>`}
    </g>`
  }
  const text=(x,rank,anchor,label,selected) => `<g class="${selected?'highlight':''}"><text x="${x}" y="${y(rank)+4}" text-anchor="${anchor}">${label}</text></g>`
  const left=c.early.indexOf(id), right=c.late.indexOf(id)
  if (blind) {
    const range=Math.max(...c.curves.map(a=>a[7])) || 1
    return `<svg class="trajectory" role="img" aria-label="Validation loss at unit eight for 24 trials. Lower is better." viewBox="0 0 ${w} ${height}">
      <text x="0" y="14">Trial</text><text x="${w}" y="14" text-anchor="end">Early loss</text>
      ${c.early.map((i,r)=>`<g data-trial="${i}" style="cursor:pointer">
        ${text(4,r,'start',i,i===id)}
        <rect x="32" y="${y(r)-4}" width="${(w-88)*(c.curves[i][7]/range)}" height="8" rx="2" fill="${i===id?'#006859':'#c6d5ce'}"/>
        ${text(w-1,r,'end',c.curves[i][7].toFixed(3),i===id)}</g>`).join('')}
      </svg>`
  }
  return `<svg class="trajectory" role="img" aria-label="Trial ${id} was rank ${left+1} at the screen and ${right+1} on the long runs." viewBox="0 0 ${w} ${height}">
    <text x="0" y="14">8 units</text><text x="${w}" y="14" text-anchor="end">96 units</text>
    <rect x="0" y="${y(0)-9}" width="${w}" height="${y(3)-y(0)+16}" fill="#edf5f1" rx="4"/>
    <path d="M0 ${y(3.5)} H${w}" stroke="#79978c" stroke-dasharray="3 5"/>
    ${c.early.filter(i=>i!==id).map(i=>line(i,false)).join('')}
    ${line(id,true)}
    ${c.early.map((_,r)=> text(x1-10,r,'end',r+1,r===left)+text(x2+10,r,'start',r+1,r===right)).join('')}
  </svg>`
}
function inspect(c,id,blind) {
  const t=story(c,id)
  if (blind) {
    const values=c.curves[id], set=c.curves.flat()
    const low=Math.min(...set), range=Math.max(...set)-low||1
    const path=v=>v.map((x,i)=>`${i?'L':'M'} ${12+52*i} ${12+156*(x-low)/range}`).join(' ')
    return `<h2>Would you retest trial ${id}?</h2>
      <p>Pick any of the twenty rejects. Only the first eight validation observations are visible.</p>
      <svg viewBox="0 0 388 180" class="curve" role="img" aria-label="Early loss, lower is better">
        ${c.curves.map(v=>`<path d="${path(v)}" fill="none" stroke="#cad5cf"/>`).join('')}
        <path d="${path(values)}" fill="none" stroke="#006859" stroke-width="3"/>
      </svg>
      <div class="row caption"><span>Unit 1</span><span>Unit 8</span></div>
      <hr><p>Trial ${id} ranks ${t.a} out of 24. Its loss changed from ${values[0].toFixed(3)} to ${values[7].toFixed(3)}.</p>
      <button class="action" data-do="show" ${t.a<=4?'disabled':''}>${t.a<=4?'Select a rejected trial':'Reveal six fresh checks'}</button>`
  }
  const pairs=c.losses[id].map((v,j)=>{
    const base=c.losses[24][j], ok=c.signals[id][j], diff=base?1-v/base:0
    const setting=j%2?'Transfer':'Original'
    return `<tr><td>${setting} ${1+Math.floor(j/2)}</td>
      <td>${base.toFixed(3)}</td><td>${v.toFixed(3)}</td>
      <td class="changes ${ok?'pass':'fail'}" aria-label="${ok?'Pass':'Fail'}, ${signed(diff*100,1)} percent loss reduction">
        ${ok?'✓':'×'} ${base?signed(diff*100,1)+'%':'—'}</td>
      </tr>`
  }).join('')
  const provenance = t.tested===6 ? 'The audit paid for all six checks.' :
    t.tested ? `The audit stopped after check ${t.tested}. The census supplies the rest.` :
    'The audit spent nothing on this trial. These checks come from the full census.'
  return `<div class="row"><h2>Trial ${id}</h2><div class="gain">${t.verdict}</div></div>
    <dl class="inline tags">
      <div><dt>Early rank</dt><dd>${t.a} / 24</dd></div>
      <div><dt>Long rank</dt><dd>${t.b} / 24</dd></div>
      <div><dt>Mean loss</dt><dd>${mean(c.losses[id]).toFixed(3)}</dd></div>
    </dl>
    <p>${t.phase}. ${provenance}</p>
    <table aria-label="Paired loss on six fresh starts">
      <thead><tr><th>Setting</th><th>Baseline</th><th>Trial ${id}</th><th>Reduction</th></tr></thead>
      <tbody>${pairs}</tbody></table>
    <p class="caption">Every loss must fall by more than 1%. Transfer uses additional training rows and a different test group.</p>
    <div class="notice"><b>${c.hits.length?`${c.hits.length} recovered`:'Baseline retained'}</b> · ${c.used} of 60 checks spent
      <p>${c.hits.length?'Qualified trials '+c.hits.join(', '):'No audited reject passed every check.'}</p>
    </div>
    <details><summary>Seeds and model fingerprints</summary>
      ${c.states[id].map((sha,j)=>`<code>${c.seeds[j]} · ${sha}</code>`).join('')}</details>`
}
function review(data,key,id,blind) {
  const c=data.cases[key], t=story(c,id)
  const [name, index]=key.split('/')
  const title=blind?'Which reject would you retest?':
    t.a===t.b?`Trial ${id} held rank ${t.a}`:`Trial ${id} moved from rank ${t.a} to ${t.b}`
  const list=[...new Set(Object.keys(data.cases).map(k=>k.split('/')[0]))]
  return `<div class="line"><div class="title"><h1>${title}</h1>
    <p>${blind?'Choose from the short runs, then see what happened at twelve times the training length.':
       'The screen kept four of 24 trials. Follow a line to see how a recipe fared over six fresh starts.'}</p></div>
    <button class="action" data-do="try">${blind?'Another group':'Try a blind pick'}</button></div>
    <div class="tools">
      <div class="controls"><select id="dataset" aria-label="Dataset">${options(list.map(n=>[n,keyName(n)]),name)}</select>
      <select id="group" aria-label="Group">${options(Array.from({length:8},(_,i)=>[String(i),'Group '+i]),index)}</select></div>
      <div class="chips">
        <button data-do="rise" aria-pressed="${key==='mux6/7'&&id===5&&!blind}">Last to third</button>
        <button data-do="fall" aria-pressed="${key==='appendicitis/1'&&id===19&&!blind}">First to last</button>
      </div>
    </div>
    <section class="book" style="--tone:${t.winner&&!blind?'var(--teal)':blind?'var(--teal)':'var(--rust)'}">
      <figure class="figure">
        <div class="row"><h2>${blind?'Validation loss':'Rank by loss'}</h2>
          <label>Inspect <select id="trial">${options(c.early.map(i=>[i,'Trial '+i]),id)}</select></label></div>
        <div id="chart"></div>
        <figcaption class="caption">${blind?'Shorter bars mean lower loss. The four leaders are outside the rescue pool.':'Higher is better. The shaded area marks the top four. Each line joins the same trial’s two ranks.'}</figcaption>
      </figure>
      <aside class="inspect${blind?' blind':''}">${inspect(c,id,blind)}</aside>
    </section>
    <div class="note"><p>${blind?'This is a local exercise with published data. No choice is sent anywhere.':'Examples selected after scoring. All 24 recipes were measured for the study. Only checks funded by the recorded draw count toward its decisions.'}</p>
      <code>./reproduce rescue --slate ${key}</code></div>`
}

function planner(values){
  const {n,k,m,alpha}=values
  return `<div class="line"><div class="title"><h1>How many checks should you reserve?</h1>
    <p>Set a maximum chance of finding no winner, even if your ranking is completely wrong.</p></div></div>
    <div class="tools"><div class="chips">
      <button data-preset="single">One hidden winner</button>
      <button data-preset="group">Five hidden winners</button>
      <button data-preset="log">102 autoresearch discards</button>
    </div></div>
    <section class="book budget"><div>
      <h2>Audit conditions</h2>
      <label>Rejected trials<input id="n" type="number" min="1" max="150" value="${n}"></label>
      <label>Checks per trial<input id="k" type="number" min="1" max="12" value="${k}">
        <small>A winner must pass every required check</small></label>
      <label>Minimum hidden winners<input id="m" type="number" min="1" max="${n}" value="${m}">
        <small>Guarantee applies when at least this many exist</small></label>
      <label>Miss limit<select id="alpha">${options([1,5,10,20].map(a=>[a,a+'%']),alpha)}</select></label>
      <hr><p class="caption">Each check costs one unit. Freeze the trials, ranking, criteria and seeds before a single independent draw. Keep a separate reserve for the baseline.</p>
    </div><div id="price" aria-live="polite"></div></section>
    <div class="fine"><h2>What changes the price?</h2>
    <p>One failed check rules out a trial. Shuffle the required checks independently for each trial and move on at the first failure. One hidden failure is the hardest case because the audit can spend a long time finding it.</p>
    <p>The calculation gives the minimum worst-case budget under those assumptions. Actual compute saved depends on the results. A fixed sample can also give back unused checks after its members are guaranteed a decision.</p>
    <p>The 102-trial example uses the size of a public validation log. There are no new measurements of those commits here. <a href="https://github.com/nazeeh111/AutoResearch-X/blob/codex/reject-audit/docs/rescue.md">Check the assumptions and run your own audit ↗</a></p>
    </div>`
}
function price(v){
  const {n,k,m,alpha}=v
  const q=quote(n,k,m,alpha)
  const delta=q.fixed-q.budget
  return `<h2>Minimum check budget</h2>
    <div class="sub"><span class="big">${q.budget}</span><p>checks reserved</p></div>
    <div class="compare"><div class="row"><span>Sequential audit</span><b>${q.budget}</b></div>
      <div class="bar"><i style="width:${100*q.budget/q.fixed}%"></i></div></div>
    <div class="compare"><div class="row"><span>Fixed sample · ${q.fixed/k} full tests</span><b>${q.fixed}</b></div>
      <div class="bar neutral"><i style="width:100%"></i></div></div>
    <p>${delta?`Reserve <b>${delta} fewer checks</b> (${pct(delta/q.fixed)} less) at the same ${alpha}% limit.`:'Both designs need the same reserve.'}</p>
    <div class="notice"><b>${q.h?`Guarantee a decision on the first ${q.h} ${q.h===1?'trial':'trials'}`:'Start with a uniform draw'}</b>
      <p>${q.h<n?'Visit the remaining trials in random order. ':''}The worst-case probability of missing every winner is at most ${q.percent}%, assuming at least ${m} ${m===1?'winner':'winners'}.</p>
    </div>
    <details><summary>Get this quote in Python</summary><code>from arx import SequentialAudit<br>SequentialAudit(${n}, ${k}, ${m}, risk="${alpha}/100").describe()</code></details>`
}
function study(data){
  const {counts:c,primary:p,overall:o,comparisons:ci}=data.stats
  const val=(v,k)=>o[v][k].toFixed(3)
  const bar=(v,n)=>`<div class="bar"><i style="width:${100*v/n}%"></i></div>`
  const interval=a=>`[${signed(a[0])}, ${signed(a[1])}]`
  return `<div class="line"><div class="title"><h1>How many winners came back?</h1>
    <p>17 datasets · 136 searches · 3,264 recipes · 20,400 fresh long runs including baselines</p></div></div>
    <section class="book stats"><div>
      <h2>Expected recoveries per search</h2>
      <p>All methods received 6,544 training units. An early failure can free checks for another trial. Lower work to first hit is better.</p>
      <table aria-label="Matched training budgets"><thead><tr><th>Method</th><th>First sample</th><th>With refill</th><th>Units to first</th></tr></thead>
        <tbody>${Object.entries(names).map(([v,label])=>`<tr class="${v==='ranked'?'sel':''}"><td>${label}</td><td>${val(v,'sample')}</td><td>${val(v,'hits')}</td><td>${num(o[v].target_units)}</td></tr>`).join('')}</tbody></table>
      <p>Each estimate averages all possible draws. No hit costs the entire cap. Greedy policies have no worst-case miss limit. The fresh screen costs one full test.</p>
    </div><aside>
      <h2>Ranked audit versus uniform</h2>
      <p class="interval">${signed(p.delta)} initial recoveries</p>
      <p>95% interval ${interval(p.ci)} from 20,000 paired resamples of whole datasets.</p>
      <p>After refill the difference was ${signed(ci.hits.uniform.delta)} with a simultaneous 95% interval of ${interval(ci.hits.uniform.simultaneous)}. The greedy slope rule recovered the most on average. No overall advantage was established.</p>
      <hr><h3>Where the early signal failed</h3>
      <p>${c.missed} of ${c.qualified} winners were screened out (${pct(c.missed/c.qualified)}). The screen discarded 20 of 24 trials, or ${pct(20/24)} of all proposals.</p>
      ${bar(c.missed,c.qualified)}
      <p>${num(c.reversed)} of ${num(c.pairs)} trial pairs reversed order (${pct(c.reversed/c.pairs)}).</p>
      ${bar(c.reversed,c.pairs)}
      <p>Of ${num(c.ordinary)} original-setting winners, ${c.lost_transfer} failed the transfer criterion. Mean transfer loss was worse than baseline in ${c.worse_on_transfer_mean} cases.</p>
      <p><a href="#budget">Plan an audit for a single hidden winner →</a></p>
    </aside></section>
    <div class="note"><p>The comparison used a fixed sample with optional refill. The budget calculator covers a separate sequential rule.</p>
      <code>./reproduce rescue --verify</code></div>`
}

if(typeof module !== 'undefined') module.exports={quote,story,chart,review,planner,price,study}
if(typeof document !== 'undefined') {
  const byId=id=>document.getElementById(id)
  const data=JSON.parse(byId('records').textContent)
  const root=byId('screen')
  let key='mux6/7', id=5, blind=false
  let config={n:20,k:6,m:1,alpha:5}
  const chartView=()=>{
    const el=byId('chart')
    if(el) el.innerHTML=chart(data.cases[key],id,blind,el.clientWidth)
  }
  const announce=message=>{byId('notice').textContent=message}
  function updatePrice() {
    const v=Object.fromEntries(Object.keys(config).map(k=>[k,Number(byId(k).value)]))
    byId('m').max=v.n
    try {
      byId('price').innerHTML=price(v)
      config=v
    } catch {
      byId('price').textContent='Choose 1–150 trials, 1–12 checks and a winner count between 1 and the pool size.'
    }
  }
  function render(focus) {
    const hash=location.hash.slice(1)
    const page=['budget','study'].includes(hash)?hash:'replay'
    for (const item of document.querySelectorAll('nav a')) {
      if (item.hash==='#'+page) item.setAttribute('aria-current','page')
      else item.removeAttribute('aria-current')
    }
    root.innerHTML=page==='study'?study(data):page==='budget'?planner(config):review(data,key,id,blind)
    if(page==='budget')updatePrice()
    if(page==='replay')chartView()
    if(focus) root.querySelector(focus)?.focus({preventScroll:true})
    announce(root.querySelector('h1').textContent)
  }
  root.addEventListener('change',e=>{
    const k=e.target.id
    if(k==='trial')id=Number(e.target.value)
    else if(k==='dataset'||k==='group') {
      key=byId('dataset').value+'/'+byId('group').value
      id=data.cases[key].early[4]
    }else return
    render('#'+k)
  })
  root.addEventListener('input',e=>{if(Object.hasOwn(config,e.target.id))updatePrice()})
  root.addEventListener('click',e=>{
    const el=e.target.closest('[data-trial],[data-do],[data-preset]')
    if(!el)return
    const action=el.dataset.do, preset=el.dataset.preset
    if (preset){
      config={n:preset==='log'?102:20,k:6,m:preset==='group'?5:1,alpha:5}
      render(`[data-preset="${preset}"]`)
      return
    }
    if(el.dataset.trial!==undefined)id=Number(el.dataset.trial)
    if(action==='rise'){key='mux6/7';id=5;blind=false}
    if(action==='fall'){key='appendicitis/1';id=19;blind=false}
    if(action==='try'){
      const keys=Object.keys(data.cases).filter(k=>k!==key)
      key=keys[Math.floor(Math.random()*keys.length)]
      id=data.cases[key].early[4]
      blind=true
    }
    if(action==='show')blind=false
    render(!action||action==='show'?'#trial':`[data-do="${action}"]`)
    if (action==='show'||action==='try')root.scrollIntoView({block:'start'})
  })
  window.addEventListener('hashchange',()=>{render();window.scrollTo(0,0)})
  window.addEventListener('resize',chartView)
  render()
}
