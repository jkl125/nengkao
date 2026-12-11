import fs from 'node:fs'
import { chromium } from 'playwright-core'
const CHROME='C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL='http://127.0.0.1:18080/'
const demo=JSON.parse(fs.readFileSync('.tmp_pg_demo_dataset.json','utf8'))
const b=await chromium.launch({executablePath:CHROME,headless:true})
const ctx=await b.newContext({viewport:{width:1366,height:1000}})
await ctx.addCookies([{name:'nengkao_sid',value:demo.token,domain:'127.0.0.1',path:'/'}])
const p=await ctx.newPage();p.setDefaultTimeout(60000)
const ex=await(await p.request.get(URL+'api/exams')).json();const current=ex.exams.find(x=>x.name.includes('最终演示考试'))?.id||ex.current_exam_id
console.log('current',current)
await p.goto(URL+'#/map?examId='+current+'&view=tree',{waitUntil:'networkidle'});await p.waitForTimeout(2000)
console.log('before count',await p.locator('.tree-node').count(),'url',p.url())
await p.locator('.tree-node').first().click();await p.waitForTimeout(1000);console.log('study url',p.url(),'title',await p.locator('.study-title h1').innerText().catch(()=>''))
await p.locator('.study-back').click();await p.waitForTimeout(1500);console.log('back count',await p.locator('.tree-node').count(),'url',p.url())
await p.reload({waitUntil:'networkidle'});await p.waitForTimeout(2000)
console.log('reload count',await p.locator('.tree-node').count(),'url',p.url(),'head',await p.locator('.explorer-head p').innerText().catch(()=>''),'source',await p.locator('.explorer-controls select').first().inputValue().catch(()=>''))
// tab debug
const list=await(await p.request.get(URL+'api/materials')).json();let m,st
for(const item of list.materials){const d=await(await p.request.get(URL+'api/materials/'+item.id+'/state')).json();if(d.nodes?.some(n=>!n.legacy_point_id)){m=item;st=d;break}}
const n=st.nodes.find(n=>!n.legacy_point_id)
await p.goto(URL+'#/study?materialId='+m.id+'&nodeId='+n.id+'&tab=source',{waitUntil:'networkidle'});await p.waitForTimeout(1000)
console.log('tab start',await p.locator('.study-tabs .active').innerText(),p.url())
await p.locator('.study-tabs button').filter({hasText:'学习助手'}).click();await p.waitForTimeout(300)
console.log('tab after click',await p.locator('.study-tabs .active').innerText(),p.url())
await p.reload({waitUntil:'networkidle'});await p.waitForTimeout(1500)
console.log('tab after reload',await p.locator('.study-tabs .active').innerText().catch(()=>''),p.url())
await b.close()