import fs from 'node:fs'
import { chromium } from 'playwright-core'

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://127.0.0.1:18080/'
const OUT = 'docs/screenshots'
const demo = JSON.parse(fs.readFileSync('.tmp_pg_demo_dataset.json', 'utf8'))
const link = `#/study?materialId=${demo.midA}&nodeId=${demo.nidA}&tab=practice&source=coldtest`
const results = []
const browser = await chromium.launch({ executablePath: CHROME, headless: true })

async function trial(round, index) {
  const ctx = await browser.newContext({ viewport: { width: 1024, height: 800 } })
  const page = await ctx.newPage()
  page.setDefaultTimeout(45000)
  let s401 = 0
  page.on('response', (r) => { if (r.status() === 401) s401 += 1 })
  const item = { round, index, success: false, status401: 0, url: '', error: '' }
  try {
    await page.goto(URL + link, { waitUntil: 'networkidle' })
    await page.waitForFunction(
      () => document.querySelector('.study-tabs') || document.querySelector('.study-error'),
      null,
      { timeout: 30000 }
    )
    const tabs = await page.locator('.study-tabs').count()
    const err = await page.locator('.study-error').count()
    item.success = tabs > 0 && err === 0
    item.url = page.url()
    if (err) item.error = (await page.locator('.study-error').innerText()).slice(0, 120)
  } catch (e) {
    item.error = String(e).slice(0, 160)
  }
  item.status401 = s401
  await ctx.close()
  results.push(item)
  return item
}

const rounds = 2
const parallel = 3
for (let r = 1; r <= rounds; r += 1) {
  await Promise.all(Array.from({ length: parallel }, (_, i) => trial(r, i + 1)))
}
await browser.close()
const passed = results.filter((x) => x.success).length
const out = {
  startedAt: new Date().toISOString(),
  link,
  rounds,
  contextsPerRound: parallel,
  results,
  passed,
  failed: results.length - passed,
  note: '三个全新浏览器上下文（无 Cookie）直开真实共享节点链接；每次带 401 会话恢复重试。',
}
fs.writeFileSync(`${OUT}/cold-start-session-results.json`, JSON.stringify(out, null, 2))
console.log(`RESULT ${passed}/${results.length} passed`)
console.log(JSON.stringify(results))
if (passed !== results.length) process.exit(1)