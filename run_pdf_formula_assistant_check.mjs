import { chromium } from 'playwright-core'
import fs from 'node:fs'

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://localhost:5173/'
const OUT = 'docs/screenshots'
const lines = fs.readFileSync('.tmp_formula.ck', 'utf8').split(/\r?\n/)
let token = ''
for (const line of lines) {
  if (!line || (line.startsWith('#') && !line.startsWith('#HttpOnly_'))) continue
  const parts = line.split('\t')
  if (parts.length >= 7 && parts[5] === 'nengkao_sid') token = parts[6]
}
if (!token) throw new Error('cookie not found')
const results = { startedAt: new Date().toISOString(), checks: [] }
function check(name, ok, detail = '') {
  results.checks.push({ name, ok: Boolean(ok), detail })
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ' :: ' + detail : ''}`)
}
const browser = await chromium.launch({ executablePath: CHROME, headless: true })
const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 2 })
await ctx.addCookies([{ name: 'nengkao_sid', value: token, domain: 'localhost', path: '/' }])
const page = await ctx.newPage()
page.setDefaultTimeout(120000)
await page.goto(URL, { waitUntil: 'networkidle' })
await page.waitForTimeout(1600)
const panel = page.locator('section.card').filter({ hasText: '导入考试材料' }).first()

await panel.locator('.mat-tab', { hasText: 'nengkao-differentiation-formulas' }).first().click()
await page.waitForTimeout(1200)
await panel.locator('.kg-node').first().click()
await panel.locator('.kg-actions').getByText('学习助手', { exact: true }).click()
await page.locator('#node-assistant .assistant-box').waitFor({ state: 'visible' })
const assistant = page.locator('#node-assistant .assistant-box')
await assistant.locator('textarea').fill('链式法则的公式是什么？请给出材料原文依据。')
await assistant.getByText('提问', { exact: true }).click()
await assistant.locator('.assistant-msg.from-ai').first().waitFor({ state: 'visible', timeout: 180000 })
const text = await assistant.innerText()
check('浏览器内公式助手回答成功', text.includes('原文依据'))
check('浏览器内公式助手引用可查看', (await assistant.locator('.assistant-cite').count()) >= 1)
await assistant.screenshot({ path: `${OUT}/pdf-formula-assistant.png` })

await panel.locator('.mat-tab', { hasText: 'nengkao-linear-algebra-review' }).first().click()
await page.waitForTimeout(1400)
const pageBadges = await panel.locator('.kg-page').allInnerTexts()
check('线代范围地图仍保留原 PDF 页码', pageBadges.length > 0 && pageBadges.every((x) => {
  const n = Number((x.match(/(\d+)/) || [])[1] || 0)
  return n >= 15 && n <= 17
}), pageBadges.join(','))
await panel.locator('.kg').screenshot({ path: `${OUT}/pdf-linear-range.png` })

await ctx.close()
await browser.close()
results.finishedAt = new Date().toISOString()
results.passed = results.checks.filter((x) => x.ok).length
results.failed = results.checks.filter((x) => !x.ok).length
fs.writeFileSync(`${OUT}/pdf-browser-extra-results.json`, JSON.stringify(results, null, 2), 'utf8')
console.log(`RESULT ${results.passed} passed, ${results.failed} failed`)
if (results.failed) process.exitCode = 1