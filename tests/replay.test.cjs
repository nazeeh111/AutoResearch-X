// Exercise the shipped inline script and every observed alternative, with no browser state.
const assert = require("node:assert/strict")
const { readFileSync } = require("node:fs")
const { resolve } = require("node:path")
const { test } = require("node:test")
const vm = require("node:vm")

const file = process.env.ARX_TEST_REPLAY || resolve(__dirname, "../demo/index.html")
const html = readFileSync(file, "utf8")
const input = html.match(/id="records">(.+?)<\/script>/s)[1]
const data = JSON.parse(input)
const code = html.match(/<script>([\s\S]+?)<\/script>/)[1]

function replay(hash="") {
  const api = {}
  const listeners = {}
  const screen = { innerHTML: "" }
  const node = { dataset: {}, setAttribute() {}, removeAttribute() {}, focus() {}, textContent: "" }
  const document = {
    getElementById: k => k === "records" ? { textContent: input } : screen,
    querySelectorAll: () => [node, node],
    querySelector: () => node,
    addEventListener: (k, f) => { listeners[k] = f },
  }
  const window = {
    innerWidth: 1200, scrollTo() {}, location: {hash},
    addEventListener: (k, f) => { listeners[k] = f },
  }
  api.link = ()=>window.location.hash
  api.follow = h => { window.location.hash=h; listeners.hashchange() }
  const context = vm.createContext({document, window})
  vm.runInContext(code, context)
  api.click = (act, value) => {
    listeners.click({target:{closest:()=>({dataset:{act,value}})}})
    assert.doesNotMatch(screen.innerHTML, /undefined|NaN|Infinity/)
    return screen.innerHTML
  }
  api.pick = i => listeners.change({target:{id:"case",value:i}})
  api.narrow = () => { window.innerWidth = 375 }
  api.state = () => screen.innerHTML
  return api
}

test("the viewer boots offline and keeps outcomes off the decision screen", () => {
  assert.doesNotMatch(html,/<script[^>]+src=|fetch\(|localStorage|<iframe|XMLHttpRequest/)
  const ui=replay()
  assert.match(ui.state(),/Test 5 now/)
  assert.doesNotMatch(ui.state(),/Keep baseline|Promote|passed/)
  assert.match(ui.click("chart",1),/Rank by loss/)
  assert.match(ui.click("expand"),/Show cutoff/)
  assert.match(ui.click("continue"),/Test 4 now/)
  assert.match(ui.click("continue"),/Test 3 now/)
  assert.doesNotMatch(ui.state(),/data-act="continue"/)
  assert.match(ui.click("restart"),/Test 6 now/)
  ui.narrow()
  assert.match(ui.click("chart",0),/viewBox="0 0 348 239"/)
})

test("every path uses the observed seeds and a common work budget", () => {
  const ui=replay()
  for(const [index,c] of data.cases.entries()) {
    ui.pick(index)
    assert.equal(new Set(c.seeds).size,5)
    for(const [k,stage] of c.stages.entries()) {
      assert.equal(stage.paid+stage.reserve,1527)
      assert.equal(stage.reserve,stage.slots*5*48)
      assert.equal(new Set(stage.order).size,stage.order.length)
      const nominated=stage.order.slice(0,stage.slots)
      const passed=nominated.filter(i=>c.accepted.includes(i))
      ui.click("test")
      const result=ui.click("result",k)
      assert.ok(result.includes(passed.length+" of "+stage.slots+" recipes passed"))
      for(const i of nominated){
        const losses=c.tests[i], ctrl=c.tests[-1]
        assert.equal(losses.length,5)
        const qualifies=losses.every((v,j)=>v<ctrl[j])&&
          losses.reduce((a,b)=>a+b,0)<=.99*ctrl.reduce((a,b)=>a+b,0)
        assert.equal(qualifies,c.accepted.includes(i))
        assert.equal(c.states[i].length,5)
      }
      const show=ui.click("trial",nominated.at(-1))
      assert.ok(show.includes(c.states[nominated.at(-1)][4]))
      assert.equal(show.includes("./reproduce exchange"),c.auto===k)
      assert.ok(ui.click("back").includes("Test "+stage.slots+" now"))
    }
  }
})

test("all policy rows, warnings and uncertainty intervals are available", () => {
  const ui=replay()
  ui.click("study")
  for(const [panel,summary] of Object.entries(data.study)) {
    const html=ui.click("panel",panel)
    assert.equal((html.match(/class="bar"/g)||[]).length,Object.keys(summary.means).length)
    assert.ok(html.includes(summary.means.exchange.hits.toFixed(3)))
    assert.match(html,/Simultaneous band/)
  }
  assert.match(ui.click("play"),/Validation loss/)
})

test("the separate audit accounts for each missed discovery and all 48 trials", () => {
  const ui = replay()
  ui.narrow()
  for (const [index,c] of data.cases.entries()) {
    ui.pick(index)
    const html = ui.click("audit")
    assert.equal((html.match(/starting rank /g)||[]).length,48)
    const elected=c.stages[c.auto].order.slice(0,c.stages[c.auto].slots)
    const missed=c.accepted.filter(i=>!elected.includes(i))
    assert.ok(html.includes("and missed "+missed.length+"."))
    assert.deepEqual(c.missedByAll,c.accepted.filter(i=>!c.funded.includes(i)))
    assert.equal(Object.keys(c.states).length,49)
    assert.deepEqual(c.challenge.core,elected.slice(0,-1))
    assert.equal(c.challenge.order[0],elected.at(-1))
    const weights=c.challenge.weights.constrained
    assert.ok(Math.abs(weights.reduce((u,v)=>u+v,0)-1)<1e-10)
    assert.ok(weights.slice(1).every(x=>x>0))
    assert.equal(c.opening.length,48)
    for(const i of c.opening){
      const base=c.tests[-1], ys=c.tests[i]
      assert.equal(ys.length,5)
      assert.equal(c.accepted.includes(i),
        ys.every((y,j)=>y<base[j]) && ys.reduce((a,b)=>a+b,0)<=0.99*base.reduce((a,b)=>a+b,0))
      assert.equal(c.states[i].length,5)
    }
    for(const i of c.opening) {
      const detail=ui.click("inspect",i)
      assert.ok(detail.includes(c.states[i][4]))
      assert.ok(detail.includes("T"+i+" · "))
    }
    assert.ok(ui.click("recorded").includes("Test "+elected.length+" now"))
  }
})
test("the backup queue reconciles every credit with the 13 independently checked pairs",()=>{
  const ui=replay()
  const book=data.backups
  assert.ok(book)
  if(!process.env.ARX_TEST_REPLAY)assert.equal(book.records.length,72)
  assert.match(ui.click("backups"),/5,558/)
  for(const [index,c] of book.records.entries()){
    assert.equal(Object.keys(c.arms).length,13)
    ui.click("reserve",index)
    const ctrl=c.scores[-1]
    assert.equal(new Set(c.seeds).size,13)
    const byTrial=i=>{
      const y=c.scores[i]
      const qualifies=js=>js.every(k=>y[k]<ctrl[k]) &&
        js.reduce((s,j)=>s+y[j],0)<=.99*js.reduce((s,j)=>s+ctrl[j],0)
      const first=qualifies([0,2,4,6,8])&&qualifies([1,3,5,7,9])
      const confirmed=first&&qualifies([10,11,12])
      assert.equal(first,c.stage.includes(i))
      assert.equal(confirmed,c.both.includes(i))
      const loss=y.findIndex((v,j)=>j<10&&v>=ctrl[j])
      return {confirmed,paid:loss<0?10:loss+1}
    }
    const trials=Array.from({length:48},(_,i)=>byTrial(i))
    for(const [name,arm] of Object.entries(c.arms)){
      assert.deepEqual([...arm.order].sort((a,b)=>a-b),Array.from({length:48},(_,i)=>i))
      ui.click("method",name)
      for(const mode of ["complete","reclaim"]){
        const view=ui.click("mode",mode)
        let credits=arm.slots*10,n=0,admitted=[]
        for(const i of arm.order){
          if(credits<10)break
          n++
          credits-=mode==="complete"?10:trials[i].paid
          if(trials[i].confirmed)admitted.push(i)
        }
        assert.equal(credits,arm[mode].leftover)
        assert.equal(n,arm[mode].count)
        assert.deepEqual(admitted,arm[mode].approved)
        assert.ok(arm.complete.approved.every(t=>arm.reclaim.approved.includes(t)))
        assert.ok(view.includes(admitted.length+" confirmed from "+n+" attempts"))
        assert.equal((view.match(/data-act="review"/g)||[]).length,n)
      }
    }
    ui.click("method","exchange")
    const trial=c.arms.exchange.order[0]
    assert.ok(ui.click("review",trial).includes("T"+trial+" · paired errors"))
  }
  assert.match(ui.click("swap",1),/failed test buy/)
  assert.match(ui.click("play"),/Validation loss/)
})

test("direct links open the named view and ignore unrecognized addresses", () => {
  if(!data.backups)return
  const ui=replay("#backups")
  assert.match(ui.state(), /Can a failed test/)
  assert.doesNotMatch(ui.state(), /\b1 extra recipes/)
  ui.click("study")
  assert.equal(ui.link(),"#study")
  ui.follow("#backups")
  assert.match(ui.state(), /5,558/)
  ui.follow("#<injected>")
  assert.match(ui.state(), /Validation loss/)
  assert.doesNotMatch(ui.state(), /injected/)
})

test("the proxy comparison uses 120 measured slates, keeps empty groups and respects direct links",()=>{
  const ui=replay("#proxy")
  assert.equal(data.proxy.tasks.length,20)
  assert.equal(data.proxy.budget,2608)
  assert.match(ui.state(),/389 of 709/)
  assert.match(ui.state(),/1\.100/)
  assert.match(ui.state(),/0\.775/)
  assert.match(ui.state(),/Never buy a proxy.*1\.092/)
  assert.match(ui.state(),/38 of 44/)
  assert.match(ui.state(),/gained <strong>44.*lost <strong>5/)
  assert.match(ui.state(),/10 new winners and missed 9/)
  assert.match(ui.state(),/0\.083.*0\.567/)
  assert.equal((ui.state().match(/class="bar"/g)||[]).length,22)
  assert.match(ui.click("panel","fresh"),/25 held-out/)
  assert.equal(ui.link(),"#study")
  ui.click("panel","proxy")
  assert.equal(ui.link(),"#proxy")
  for(const key of ["tables","series",...data.proxy.tasks.map(t=>t.name),"all"]){
    const html=ui.click("cohort",key)
    const rows=data.proxy.tasks.filter(t=>key==="all"||key===t.name||(t.series?"series":"tables")===key)
    const count=k=>rows.reduce((s,t)=>s+t.counts[k],0)
    const missed=count("late")-count("both")
    assert.equal(count("tested"),144*rows.length)
    assert.ok(html.includes(count("late")?missed+" of "+count("late"):"No long-run winners"))
    assert.equal(html.includes("95% simultaneous interval"),key==="all")
    for(const row of rows){
      assert.equal(Object.keys(row.methods).length,22)
      const {recovered,displaced,weak,added,lost}=row.counts
      const net=m=>Math.round(6*(row.methods.value.hits-row.methods[m].hits))
      assert.equal(recovered-displaced,net("veto"))
      assert.equal(added-lost,net("no-preview"))
      assert.ok(0<=weak&&weak<=recovered)
      for(const m of Object.values(row.methods)){
        assert.ok(m.gain>=0&&m.hits>=0&&m.time>0&&m.time<=2608)
      }
    }
  }
  ui.follow("#study")
  assert.match(ui.state(),/25 held-out/)
})
