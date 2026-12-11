import fs from 'node:fs'
import { chromium } from 'playwright-core'
const CHROME='C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL='http://127.0.0.1:18080/'
const fx=JSON.parse(fs.readFileSync('.tmp_pg_map_fixture.json','utf8'))
const b=await chromium.launch({executablePath:CHROME,headless:true})
async function pageAt(hash){const ctx=await b.newContext({viewport:{width:1366,height:1000}});await ctx.addCookies([{name:'nengkao_sid',value:fx.token,domain:'127.0.0.1',path:'/'}]);const p=await ctx.newPage();p.setDefaultTimeout(60000);await p.goto(URL+hash,{waitUntil:'networkidle'});await p.waitForTimeout(2500);return {ctx,p}}
// empty new context
const E=await pageAt(`#/map?examId=${fx.empty_exam_id}`)
console.log('EMPTY emptycount',await E.p.locator('.explorer-empty').count(),'head',await E.p.locator('.explorer-head p').innerText().catch(()=>''),'url',E.p.url())
const map=E.p.evaluate(async(eid)=>{const r=await fetch(`/api/exams/${eid}/map`,{credentials:'include'});const j=await r.json();return {status:r.status,nodes:(j.nodes||[]).length}},fx.empty_exam_id)
console.log('EMPTY api',await map)
await E.ctx.close()
// restore in fresh context
const R=await pageAt(`#/map?examId=${fx.exam_id}`)
const tr=async()=>R.p.locator('.explorer .kg-world').first().getAttribute('style').catch(()=>null)
console.log('R before style',await tr())
await R.p.locator('.explorer .kg-zoom-btn[title="放大"]').click();await R.p.waitForTimeout(500)
console.log('R zoom style',await tr())
console.log('R storage1',await R.p.evaluate(()=>JSON.parse(sessionStorage.getItem('nengkao:map-state:v2:guest')||'null')?.graph))
await R.p.locator('.explorer .kg-node').first().click();await R.p.locator('.study-page').waitFor({state:'visible'});await R.p.locator('.study-back').click();await R.p.locator('.explorer').waitFor({state:'visible'});await R.p.waitForTimeout(1200)
console.log('R afterback style',await tr())
console.log('R storage2',await R.p.evaluate(()=>JSON.parse(sessionStorage.getItem('nengkao:map-state:v2:guest')||'null')?.graph))
await b.close()