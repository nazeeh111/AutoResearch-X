const test = require('node:test')
const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { execFileSync } = require('node:child_process')
const { resolve } = require('node:path')
const audit = require('../demo/audit.js')
const root = resolve(__dirname, '..')
const html = readFileSync(resolve(root,'demo/rescue.html'),'utf8')
const data = JSON.parse(html.match(/<script id="records" type="application\/json">(.*?)<\/script>/s)[1])

test('the offline artifact uses the tested code and no live data calls',()=>{
  assert.ok(html.includes(readFileSync(resolve(root,'demo/audit.js'),'utf8')))
  assert.ok(html.includes(readFileSync(resolve(root,'demo/audit.css'),'utf8')))
  assert.doesNotMatch(html, /<script[^<>]* src=|fetch\(|XMLHttpRequest|sendBeacon|localStorage/)
  assert.equal(Object.keys(data.cases).length, 136)
})

test('exact calculator agrees with independent Python probability inversion',()=>{
  const points=[[20,6,1,5],[20,6,5,5],[102,6,1,5],[102,6,25,5],[150,12,1,1]]
  for(let n=1;n<=8;n++)for(let m=1;m<=n;m++)for(const k of [1,2,4])for(const a of [1,5,10,20])
    points.push([n,k,m,a])
  const code=`
from fractions import Fraction
from arx import RescueDesign,SequentialAudit
import json,sys
out=[]
for n,k,m,a in json.load(sys.stdin):
 risk=Fraction(a,100)
 batch=RescueDesign(n,n,m,risk)
 q=SequentialAudit(n,k,m,risk=risk)
 w=q.lower_tail(m,0)
 out.append([batch.minimum*k,q.minimum,q.protected,-(-w.numerator*1000000//w.denominator)/10000])
print(json.dumps(out))
`
  const results=JSON.parse(execFileSync(process.env.PYTHON||'python3',['-B','-c',code],{cwd:root,input:JSON.stringify(points)}))
  for(const [i,p] of points.entries()){
    const {fixed,budget,h,percent}=audit.quote(...p)
    assert.deepEqual([fixed,budget,h,percent],results[i],p.join(','))
  }
  for(const p of [[0,6,1,5],[20,6,21,5],[151,6,5,1],[20,6,1,NaN]])
    assert.throws(()=>audit.quote(...p))
})

test('all archived matrices, tickets, labels and visualization ranks agree',()=>{
  let wins=0,rejected=0,paid=0
  const ranks=[...Array(24).keys()]
  for(const c of Object.values(data.cases)){
    assert.deepEqual(c.early, [...ranks].sort((i,j)=>c.curves[i][7]-c.curves[j][7]))
    const sum=i=>c.losses[i].reduce((x,y)=>x+y,0)
    assert.deepEqual(c.late, [...ranks].sort((i,j)=>sum(i)-sum(j)))
    assert.deepEqual([...c.ranks].sort(), c.early.slice(4).sort())
    assert.equal(c.sample.length,10)
    assert.ok(c.used<=60)
    let checks=0
    for(const i of ranks){
      const t=audit.story(c,i)
      assert.equal(t.a,c.early.indexOf(i)+1)
      assert.equal(t.b,c.late.indexOf(i)+1)
      const y=c.losses[i].map((v,j)=>v<.99*c.losses[24][j])
      assert.deepEqual(y,c.signals[i])
      assert.equal(t.winner,y.every(Boolean))
      if(t.winner){wins++;if(t.a>4)rejected++}
      if(c.sample.includes(i))assert.ok(t.tested>0)
      if(t.tested){
        checks+=t.tested
        assert.equal(t.tested,t.winner?6:y.indexOf(false)+1)
        assert.equal(c.hits.includes(i),t.winner)
      }
    }
    assert.equal(checks,c.used)
    paid+=checks
  }
  assert.equal(wins,487)
  assert.equal(rejected,380)
  assert.ok(paid>0)
})

test('the blind view does not disclose unseen outcomes or priority',()=>{
  const key='mux6/7', c=data.cases[key]
  const alternate=structuredClone(c)
  alternate.signals[5]=[false,false,false,false,false,false]
  alternate.late.reverse()
  alternate.paid[5]=[]
  alternate.losses[5]=[5,5,5,5,5,5]
  const render=row=>audit.review({cases:{[key]:row}},key,5,true)+audit.chart(row,5,true,480)
  assert.equal(render(c),render(alternate))
  assert.match(audit.review(data,key,5,false),/rank 24 to 3/)
  assert.match(audit.review(data,'appendicitis/1',19,false),/rank 1 to 24/)
  assert.match(audit.study(data),/0\.069/)
  assert.match(audit.price({n:20,k:6,m:1,alpha:5}),/73/)
})

test('wired controls switch groups, hide the answer, reveal it and reprice',()=>{
  // Exercise the embedded event handlers with minimal field and navigation stubs.
  const events={}, location={hash:'#replay'}, fields={
    records:{textContent:JSON.stringify(data)}, chart:{clientWidth:420}, notice:{},
    dataset:{value:'appendicitis'},group:{value:'1'},trial:{value:'19'},price:{},alpha:{value:'5'}
  }
  const listen=(name,callback)=>{events[name]=callback}
  fields.screen={
    addEventListener:listen,
    querySelector:selector=>selector==='h1'?{textContent:fields.screen.innerHTML.match(/<h1>(.*?)<\/h1>/)[1]}:null,
    scrollIntoView(){},
    set innerHTML(text){
      this.body=text
      for(const [,id,value] of text.matchAll(/<input id="(\w+)" [^>]*value="(\d+)"/g)) fields[id]={value}
    },
    get innerHTML(){return this.body}
  }
  const click=dataset=>events.click({target:{closest:()=>({dataset})}})
  const page=name=>{location.hash='#'+name;events.hashchange()}
  const document={getElementById:id=>fields[id],querySelectorAll:()=>[]}
  const window={addEventListener:listen,scrollTo(){}}
  const script=html.match(/<script>([\s\S]*?)<\/script>/)[1]
  require('node:vm').runInNewContext(script,{document,window,location})
  assert.match(fields.notice.textContent,/rank 24 to 3/)
  events.change({target:{id:'group'}})
  events.change({target:{id:'trial',value:'19'}})
  assert.match(fields.notice.textContent,/rank 1 to 24/)
  click({do:'try'})
  click({trial:'3'})
  assert.match(fields.notice.textContent,/would you retest/)
  assert.doesNotMatch(fields.screen.innerHTML,/model fingerprints/)
  click({do:'show'})
  assert.match(fields.notice.textContent,/Trial 3 /)
  assert.match(fields.screen.innerHTML,/model fingerprints/)
  click({do:'rise'})
  events.resize()
  assert.match(fields.chart.innerHTML,/<svg/)
  page('budget')
  assert.equal(fields.price.innerHTML,audit.price({n:20,k:6,m:1,alpha:5}))
  click({preset:'log'})
  assert.match(fields.price.innerHTML,/345/)
  fields.m.value='103'
  events.input({target:{id:'m'}})
  assert.match(fields.price.textContent,/pool size/)
  fields.m.value='25'
  events.input({target:{id:'m'}})
  assert.equal(fields.price.innerHTML,audit.price({n:102,k:6,m:25,alpha:5}))
  page('study')
  assert.match(fields.screen.innerHTML,/0\.069/)
  page('replay')
  assert.match(fields.notice.textContent,/rank 24 to 3/)
})
