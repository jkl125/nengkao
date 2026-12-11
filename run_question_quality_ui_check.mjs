import fs from 'node:fs'
import { chromium } from 'playwright-core'

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://127.0.0.1:18080/'
const OUT = 'docs/screenshots'
const data = JSON.parse(fs.readFileSync('.tmp_pg_personal_plan.json', 'utf8'))
const checks = []
function check(n, ok, d = '') { checks.push({ n, ok: !!ok, d }); console.log(`${ok ? 'PASS' : 'FAIL'} ${n}${d ? ' :: ' + d : ''}`) }

const browser = await chromium.launch({ executablePath: CHROME, headless: true })
const ctx = await browser.newContext({ viewport: { width: 1366, height: 1000 } })
await ctx.addCookies([{ name: 'nengkao_sid', value: data.token, domain: '127.0.0.1', path: '/' }])
const page = await ctx.newPage()
page.setDefaultTimeout(60000)
await page.goto(URL, { waitUntil: 'networkidle' })
await page.waitForTimeout(1500)
check('首页加载与上下文条', (await page.locator('.context-bar').count()) === 1)
await page.locator('.exam-toolbar select').first().selectOption(data.exam_id)
await page.waitForTimeout(1500)
const dash = await page.locator('.exam-dashboard').first().innerText()
check('考试总览显示今日/范围内/顺延', dash.includes('今日') && dash.includes('范围内') && dash.includes('顺延'), dash.split('\n').slice(-4).join(' / '))
const counts = await page.locator('.plan-counts').last().innerText()
check('课程计划计数口径存在', counts.includes('今日安排') && counts.includes('范围内') && counts.includes('顺延'), counts)
const enroll = await page.locator('.enroll-row').first().innerText()
check('材料面板个人材料纳入状态可用', enroll.includes('当前考试'), enroll.split('\n').slice(0, 2).join(' / '))
await page.screenshot({ path: `${OUT}/question-quality-ui.png`, fullPage: true })
await browser.close()
const out = { checks, passed: checks.filter((c) => c.ok).length, failed: checks.filter((c) => !c.ok).length }
fs.writeFileSync(`${OUT}/question-quality-ui-results.json`, JSON.stringify(out, null, 2))
console.log(`RESULT ${out.passed} passed, ${out.failed} failed`)
if (out.failed) process.exit(1)