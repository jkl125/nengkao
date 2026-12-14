import {createServer} from 'vite'
import {chromium} from 'playwright-core'
import assert from 'node:assert/strict'
const server=await createServer({server:{host:'127.0.0.1',port:5266,strictPort:true}})
await server.listen()
const b=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'})
try {
const page=await b.newPage({viewport:{width:375,height:810},reducedMotion:'reduce'})
page.setDefaultTimeout(4000)
const errors=[]
page.on('pageerror',e=>errors.push(e.message))
const day={date:'2026-12-14',questions:4,independent_correct:2,attempts:6,wrong:1,resolved:1,nodes:[]}
let release,posted=false
const gate=new Promise(r=>release=r)
await page.route('**/api/**',async r=>{
 const url=new URL(r.request().url()),id=url.searchParams.get('exam_id')
 let data={nickname:'小考',hidden:false,prefs:{motion:'standard'},notes:[],items:[]}
 if(url.pathname.endsWith('/knowledge')) data={exam_id:id,items:['极限','线性代数'].map((t,i)=>({title:t+id,node_id:id+i,material_filename:'课堂讲义.pdf',page_no:i+1,evidence_quote:i?'向量空间与基':'函数趋近某值',fed_today:false}))}
 if(url.pathname.endsWith('/feed')){posted=true;await gate; data={created:true,fed_today_count:1}}
 if(url.pathname.endsWith('/records')) data={today:day,period:day,days:[{...day,date:'2026-12-13',questions:0,independent_correct:0,attempts:0},day]}
 await r.fulfill({json:data})
})
await page.route('**/test14',r=>r.fulfill({contentType:'text/html',body:'<meta charset=utf-8><div id="app"></div>'}))
await page.goto('http://127.0.0.1:5266/test14')
await page.evaluate(async()=>{
 await import('/src/styles.css');await import('/src/experience.css')
 const src=await (await fetch('/src/main.ts')).text()
 const {createApp}=await import(src.match(/from "([^"]*vue.js[^"]*)"/)[1])
 window.exam=(await import('/src/composables/useCourses.ts')).useCourses().selectedExamId
 exam.value='A'
 window.mount=async name=>{window.instance?.unmount();window.instance=createApp((await import('/src/components/'+name+'.vue')).default);instance.mount('#app')}
 await mount('OceanCompanion')
})
const el=s=>page.locator(s)
await el('.knowledge-primary').click()
await el('.recall-search input').fill('向量')
assert.equal(await el('.knowledge-list li').count(),1)
assert.equal(await el('blockquote').count(),0)
await el('.recall-toggle').click()
assert.equal(await el('blockquote').textContent(),'向量空间与基')
await el('.recall-search input').fill('不存在')
await page.getByText('清空搜索').click()
assert.equal(await el('.knowledge-list li').count(),2)
await el('.knowledge-feed').first().click()
await page.waitForTimeout(250); assert(posted)
await page.evaluate(()=>exam.value='B')
await page.getByText('极限B',{exact:true}).waitFor()
release()
await page.waitForTimeout(250)
assert.equal(await el('.feed-result').count(),0)
await el('.knowledge-feed').first().click()
await el('[data-state="done"]').waitFor()
await el('.ocean-fish').scrollIntoViewIfNeeded()
const box=await el('.ocean-fish').boundingBox()
const before=await page.evaluate(()=>scrollY)
await page.mouse.move(box.x+box.width/2,box.y+box.height/2)
await page.mouse.down();await page.mouse.move(box.x+box.width/2+(box.x+box.width/2>187?-50:50),box.y+box.height/2+30,{steps:6});await page.mouse.up()
assert.equal(await page.evaluate(()=>scrollY),before)
assert(Math.abs((await el('.ocean-fish').boundingBox()).x-box.x)>10)
for(const width of [360,768,1280]){
 await page.setViewportSize({width,height:830})
 await page.waitForTimeout(350)
 console.log(await page.evaluate(()=>[document.documentElement.scrollWidth,innerWidth,...[...document.querySelectorAll('button')].filter(e=>e.getBoundingClientRect().right>innerWidth+1).map(e=>[e.innerText,e.parentElement.className,e.getBoundingClientRect().right])]))
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'ocean overflow '+width)
}
await page.evaluate(()=>mount('LearningRecords'))
await el('.day-col').last().click()
assert.equal(await el('.day-track .independent').last().evaluate(e=>e.style.height),'50%')
await el('.day-detail').waitFor()
await el('.day-col').last().click()
assert.equal(await el('.day-detail').count(),0)
assert.deepEqual(errors,[])
console.log('PASS recall, search, stale feed, fresh feed, drag, widths, bars, day details')
} finally{await b.close();await server.close()}