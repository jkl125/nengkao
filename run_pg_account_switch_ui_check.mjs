import fs from 'node:fs'
import { chromium } from 'playwright-core'

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://127.0.0.1:18080/'
const OUT = 'docs/screenshots'
const ids = JSON.parse(fs.readFileSync('.tmp_pg_newuser.json', 'utf8'))
const results = { startedAt: new Date().toISOString(), checks: [] }
function check(name, ok, detail = '') {
  results.checks.push({ name, ok: Boolean(ok), detail })
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ' :: ' + detail : ''}`)
}
async function api(page, path) {
  return page.evaluate(async (path) => (await fetch(path, { credentials: 'include' })).json(), path)
}
async function waitBadge(page, text) {
  await page.waitForFunction(
    (t) => (document.querySelector('.account-badge')?.textContent || '').includes(t),
    text,
    { timeout: 30000 }
  )
  await page.waitForTimeout(1200)
  await page.waitForLoadState('networkidle').catch(() => {})
}
async function login(page) {
  const card = page.locator('.account-card')
  await card.locator('.account-tabs button', { hasText: '登录' }).click()
  await page.waitForTimeout(300)
  await card.locator('input[autocomplete="username"]').fill(ids.username)
  await card.locator('input[type="password"]').fill(ids.password)
  await card.locator('button.account-submit').click()
  await waitBadge(page, '已登录')
}

const browser = await chromium.launch({ executablePath: CHROME, headless: true })
const ctx = await browser.newContext({ viewport: { width: 1366, height: 900 } })
const page = await ctx.newPage()
page.setDefaultTimeout(90000)
await page.goto(URL, { waitUntil: 'networkidle' })
await page.waitForTimeout(1200)
check('初始为访客', (await page.locator('.account-badge').innerText()).includes('访客'))

await login(page)
const exams = (await api(page, '/api/exams')).exams
const personal = exams.find((e) => e.id === ids.exam_id)
check('登录后恢复个人考试', Boolean(personal), personal?.name || '')
check('登录后恢复个人材料', (await page.locator('.mat-tab').allInnerTexts()).some((t) => t.includes('nengkao-differentiation-formulas')))
const simText = await page.locator('section.card').filter({ hasText: '模拟考试' }).first().innerText()
check('登录后恢复模拟卷', simText.includes('新用户演示模拟卷'))
await page.screenshot({ path: `${OUT}/account-relogin-restored.png`, fullPage: true })

const examSelect = page.locator('.exam-toolbar select.mode-select').first()
const publicExam = exams.find((e) => e.is_public && e.name === '演示·高等数学')
await examSelect.selectOption(publicExam.id)
await page.waitForTimeout(1200)
await page.waitForFunction(() => (document.querySelector('.context-bar')?.innerText || '').includes('演示·高等数学'), null, { timeout: 20000 }).catch(() => {})
check('切换公共考试后上下文同步', (await page.locator('.context-bar').innerText()).includes('演示·高等数学'))
await examSelect.selectOption(ids.exam_id)
await page.waitForTimeout(1200)
await page.waitForFunction((name) => (document.querySelector('.context-bar')?.innerText || '').includes(name), personal.name, { timeout: 20000 }).catch(() => {})
check('切换回个人考试后上下文同步', (await page.locator('.context-bar').innerText()).includes(personal.name))

await page.locator('.account-card button', { hasText: '退出登录' }).click()
await waitBadge(page, '访客')
const matText = await page.locator('.material-tabs').innerText().catch(() => '')
const simGuest = await page.locator('section.card').filter({ hasText: '模拟考试' }).first().innerText()
const bodyText = await page.locator('body').innerText()
check('退出后材料面板清空', matText.trim() === '')
check('退出后模拟卷列表清空', !simGuest.includes('新用户演示模拟卷'))
check('退出后不再显示上一用户个人考试', !bodyText.includes(personal.name))
check('退出后上下文回到未选择/公共状态', !(await page.locator('.context-bar').innerText()).includes(personal.name))
await page.screenshot({ path: `${OUT}/account-guest-cleared.png`, fullPage: true })

await login(page)
check('重新登录后材料恢复', (await page.locator('.mat-tab').allInnerTexts()).some((t) => t.includes('nengkao-differentiation-formulas')))

await ctx.close()
await browser.close()
results.finishedAt = new Date().toISOString()
results.passed = results.checks.filter((c) => c.ok).length
results.failed = results.checks.filter((c) => !c.ok).length
fs.writeFileSync(`${OUT}/pg-account-switch-ui-results.json`, JSON.stringify(results, null, 2), 'utf8')
console.log(`RESULT ${results.passed} passed, ${results.failed} failed`)
if (results.failed) process.exitCode = 1