import { chromium } from 'playwright-core'
const CHROME='C:/Program Files/Google/Chrome/Application/chrome.exe'
const b=await chromium.launch({executablePath:CHROME,headless:true})
const p=await (await b.newContext({viewport:{width:390,height:844},deviceScaleFactor:2})).newPage()
await p.goto('http://localhost:5173/',{waitUntil:'networkidle'})
await p.getByText('重新体验',{exact:true}).click(); await p.waitForTimeout(250)
await p.locator('.option',{hasText:'(3-7)/(3-1)'}).click()
await p.getByText('提交斜率',{exact:true}).click(); await p.waitForTimeout(250)
await p.locator('.map-node',{hasText:'求斜率'}).locator('button').click(); await p.waitForTimeout(300)
const detail = {
  materialShown: (await p.locator('.modal-sheet .material-box').first().innerText()).slice(0,40),
  hasRecordHead: (await p.getByText('我的作答记录',{exact:true}).count())>0,
  logTexts: await p.locator('.modal-sheet .log-row').allInnerTexts(),
  hasExercise: (await p.getByText('下一道练习',{exact:true}).count())>0
}
await p.screenshot({path:'docs/screenshots/after-node-detail.png',fullPage:true})
await p.locator('.modal-sheet input[placeholder="输入答案"]').fill('2')
await p.locator('.modal-sheet').getByText('提交',{exact:true}).click(); await p.waitForTimeout(350)
const fb = await p.locator('.modal-sheet .feedback').innerText()
await p.screenshot({path:'docs/screenshots/after-node-exercise-submitted.png',fullPage:true})
await p.locator('.close-x').click(); await p.waitForTimeout(250)
const badge = await p.$$eval('.map-node',ns=>{const o={};for(const n of ns){const nm=n.querySelector('.node-name')?.textContent?.trim();const bd=n.querySelector('.status-badge')?.textContent?.trim();if(nm)o[nm]=bd}return o})
console.log(JSON.stringify({detail, feedback:fb, badgeAfterExercise:badge},null,2))
await b.close()
