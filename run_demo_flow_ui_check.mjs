import fs from 'node:fs'
import { chromium } from 'playwright-core'
const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://127.0.0.1:18080/'
const OUT = 'docs/screenshots'
const data = JSON.parse(fs.readFileSync('.tmp_pg_demo_dataset.json', 'utf8'))
const checks = []
function check(n, ok, d = '') { checks.push({ n, ok: !!ok, d }); console.log(`${ok ? 'PASS' : 'FAIL'} ${n}${d ? ' :: ' + d : ''}`) }
const browser = await chromium.launch({ executablePath: CHROME, headless: true })
const ctx = await browser.newContext({ viewport: { width: 1366, height: 1000 } })
await ctx.addCookies([{ name: 'nengkao_sid', value: data.token, domain: '127.0.0.1', path: '/' }])
const page = await ctx.newPage(); page.setDefaultTimeout(60000)
await page.goto(URL, { waitUntil: 'networkidle' }); await page.waitForTimeout(1500)
await page.locator('.exam-toolbar select').first().selectOption(data.exam_id); await page.waitForTimeout(1500)
const dash = await page.locator('.exam-dashboard').first().innerText()
check('统一计划计数（今日/范围内/顺延）', dash.includes('今日') && dash.includes('范围内') && dash.includes('顺延'), dash.split('\n').slice(-4).join(' / '))
const enroll = await page.locator('.enroll-row').first().innerText()
check('个人材料纳入当前考试状态', enroll.includes('当前考试') && enroll.includes('纳入'), enroll.split('\n').slice(0, 2).join(' / '))
// 共享页范围：后端断言
const share = await page.evaluate(async (mid) => {
  const st = await (await fetch(`/api/materials/${mid}/state`, { credentials: 'include' })).json()
  return st.share
}, data.midA)
check('A 材料共享页为 [2]（演示页码限制）', Array.isArray(share.shared_pages) && share.shared_pages.length === 1 && share.shared_pages[0] === 2, JSON.stringify({ pc: share.page_count, imp: share.imported_pages, sh: share.shared_pages }))
// 模拟卷入口
const sims = await page.evaluate(async () => (await (await fetch('/api/simulations', { credentials: 'include' })).json()))
const list = sims.papers || sims.simulations || []
check('存在预生成演示模拟卷', list.some((p) => (p.title || '').includes('演示模拟卷')), String(list.length))
await page.screenshot({ path: `${OUT}/demo-flow-ui.png`, fullPage: true })
await browser.close()
const out = { checks, passed: checks.filter((c) => c.ok).length, failed: checks.filter((c) => !c.ok).length }
fs.writeFileSync(`${OUT}/demo-flow-ui-results.json`, JSON.stringify(out, null, 2))
console.log(`RESULT ${out.passed} passed, ${out.failed} failed`)
if (out.failed) process.exit(1)