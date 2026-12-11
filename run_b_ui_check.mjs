import fs from 'node:fs'
import { chromium } from 'playwright-core'
const CHROME='C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL='http://127.0.0.1:18080/'
const OUT='docs/screenshots'
const g=JSON.parse(fs.readFileSync('.tmp_b_guest.json','utf8'))
const checks=[];const check=(n,ok,d='')=>{checks.push({n,ok:!!ok,d});console.log(`${ok?'PASS':'FAIL'} ${n}${d?' :: '+d:''}`)}
const b=await chromium.launch({executablePath:CHROME,headless:true})
const ctx=await b.newContext({viewport:{width:1366,height:1000}});await ctx.addCookies([{name:'nengkao_sid',value:g.token,domain:'127.0.0.1',path:'/'}])
const p=await ctx.newPage();p.setDefaultTimeout(60000)
// study notes tab
await p.goto(URL+`#/study?materialId=${g.materialId}&nodeId=${g.nodeId}&tab=notes&source=b-ui`,{waitUntil:'networkidle'});await p.waitForTimeout(1200)
check('学习页有笔记页签',(await p.locator('.study-tabs button',{hasText:'笔记'}).count())>0)
await p.locator('.notes-form textarea').fill('B复核笔记-唯一');await p.locator('.notes-form .primary-btn').click();await p.waitForTimeout(900)
check('保存笔记后出现在列表',(await p.locator('.note-row').count())>=1)
await p.locator('.notes-head .chip-btn').click();await p.waitForTimeout(700)
check('收藏本知识点成功',(await p.locator('.note-row').count())>=2)
await p.screenshot({path:`${OUT}/b-notes-desktop.png`,fullPage:true})
// records learning tab
await p.goto(URL+'#/records',{waitUntil:'networkidle'});await p.waitForTimeout(1500)
check('记录页拆分为三个子页签',(await p.locator('.records-tabs button').count())===3)
const card1=await p.locator('.records-card').first().innerText()
check('默认记录页聚焦今日统计与口径',card1.includes('独立答对')&&card1.includes('提示辅助')&&card1.includes('原题重做')&&card1.includes('历史未区分'),card1.replace(/\n/g,' / ').slice(0,140))
await p.locator('.records-head .primary-btn').click();await p.waitForTimeout(1200)
check('结束本次学习显示本次窗口小结',(await p.locator('.summary-card').innerText()).includes('本次窗口'))
await p.screenshot({path:`${OUT}/b-records-desktop.png`,fullPage:true})
// notes subpage search
await p.locator('.records-tabs button',{hasText:'笔记与收藏'}).click();await p.waitForTimeout(400)
await p.locator('.notes-search input').fill('B复核笔记');await p.locator('.notes-search button').click();await p.waitForTimeout(700)
check('记录页子页签可搜索本人笔记',(await p.locator('.note-item').count())>=1)
// companion subpage settings
await p.locator('.records-tabs button',{hasText:'小考设置'}).click();await p.waitForTimeout(400)
await p.locator('.companion-form input').first().fill('复核小考')
await p.locator('.companion-form select').first().selectOption('lively')
await p.locator('.companion-form select').nth(1).selectOption('reduce')
await p.locator('.companion-form .primary-btn').click();await p.waitForTimeout(900)
check('陪伴设置保存提示',(await p.locator('.records-ok').count())>=1)
await p.reload({waitUntil:'networkidle'});await p.waitForTimeout(1500)
await p.locator('.records-tabs button',{hasText:'小考设置'}).click();await p.waitForTimeout(400)
check('刷新后昵称/偏好持久化',(await p.locator('.companion-form input').first().inputValue())==='复核小考' && (await p.locator('.companion-form select').first().inputValue())==='lively')
check('陪伴外观偏好实际生效（原创语气类）',(await p.locator('.companion-dock.tone-lively').count())>=1)
check('减少动态偏好实际生效',(await p.locator('.companion-dock.reduce-motion').count())>=1)
await p.screenshot({path:`${OUT}/b-records-companion.png`,fullPage:true})
// mobile nav + records
const mctx=await b.newContext({viewport:{width:390,height:844}});await mctx.addCookies([{name:'nengkao_sid',value:g.token,domain:'127.0.0.1',path:'/'}])
const mp=await mctx.newPage();mp.setDefaultTimeout(60000);await mp.goto(URL+'#/records',{waitUntil:'networkidle'});await mp.waitForTimeout(1500)
check('手机记录页加载',(await mp.locator('.records-page').count())===1)
check('手机记录页无横向溢出',await mp.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))
const navs=mp.locator('.mobile-nav button');const navCount=await navs.count();let minH=99
for(let i=0;i<navCount;i++){const bb=await navs.nth(i).boundingBox();if(bb)minH=Math.min(minH,bb.height)}
check('手机主导航7项且点击高度≥44',navCount===7&&minH>=44,`count=${navCount}, minH=${minH}`)
await mp.screenshot({path:`${OUT}/b-records-mobile.png`,fullPage:true})
await b.close();const out={checks,passed:checks.filter(x=>x.ok).length,failed:checks.filter(x=>!x.ok).length};fs.writeFileSync(`${OUT}/b-ui-results.json`,JSON.stringify(out,null,2));console.log('RESULT',out.passed,out.failed);if(out.failed)process.exit(1)