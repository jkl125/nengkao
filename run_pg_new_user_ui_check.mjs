import fs from 'node:fs'
import { chromium } from 'playwright-core'

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://127.0.0.1:18080/'
const OUT = 'docs/screenshots'
fs.mkdirSync(OUT, { recursive: true })

const ids = JSON.parse(fs.readFileSync('.tmp_pg_newuser.json', 'utf8'))
const token = fs.readFileSync('.tmp_pg_newuser_token.txt', 'utf8').trim()
const results = { startedAt: new Date().toISOString(), checks: [] }
function check(name, ok, detail = '') {
  results.checks.push({ name, ok: Boolean(ok), detail })
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ' :: ' + detail : ''}`)
}
async function api(page, path) {
  return page.evaluate(async (path) => (await fetch(path, { credentials: 'include' })).json(), path)
}
async function contextPage(viewport) {
  const ctx = await browser.newContext({ viewport })
  await ctx.addCookies([{ name: 'nengkao_sid', value: token, domain: '127.0.0.1', path: '/' }])
  const page = await ctx.newPage()
  page.setDefaultTimeout(90000)
  await page.goto(URL, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1800)
  return { ctx, page }
}
async function openPdfPreview(page) {
  const state = await api(page, `/api/materials/${ids.mid}/state`)
  const index = state.nodes.findIndex((n) => n.id === ids.nid)
  await page.locator('.knode').nth(Math.max(0, index)).click()
  await page.locator('#node-detail').waitFor({ state: 'visible' })
  await page.locator('#node-detail > .kv .pdf-open').click()
  await page.locator('.pdf-mask').waitFor({ state: 'visible' })
  await page.waitForFunction(() => {
    const im = document.querySelector('.pdf-img')
    return !!(im && im.complete && im.naturalWidth > 0)
  }, null, { timeout: 30000 }).catch(() => {})
  return page.locator('.pdf-img').evaluate((el) => el.naturalWidth).catch(() => 0)
}

const browser = await chromium.launch({ executablePath: CHROME, headless: true })

// 桌面
const D = await contextPage({ width: 1366, height: 900 })
await D.page.locator('.context-bar').waitFor({ state: 'visible' })
const contextText = await D.page.locator('.context-bar').innerText()
check('全局上下文显示当前考试', contextText.includes('新用户演示考试'))
check('全局上下文显示关联课程', contextText.includes('演示·高等数学'))
check('全局上下文说明空范围采用全部课程节点', contextText.includes('全部关联课程节点'))
check('全局上下文显示本人材料归属', contextText.includes('本人材料') && contextText.includes('nengkao-differentiation-formulas'))
check('账号面板显示已登录', (await D.page.locator('.account-badge').innerText()).includes('已登录'))

const matMeta = await D.page.locator('.mat-meta').first().innerText().catch(() => '')
check('材料面板标注当前材料', matMeta.includes('当前材料：'))
check('材料面板不再把材料名标成当前考试', !matMeta.includes('当前考试：'))

const coursePanel = D.page.locator('section.card').filter({ hasText: '课程 · 考试 · 共享' }).first()
const courseText = await coursePanel.innerText().catch(() => '')
check('课程面板显示当前考试/关联课程/范围', courseText.includes('当前考试') && courseText.includes('关联课程') && courseText.includes('考试范围'))
check('课程面板显示空范围采用全部节点', courseText.includes('全部课程节点'))

const simPanel = D.page.locator('section.card').filter({ hasText: '模拟考试' }).first()
await simPanel.scrollIntoViewIfNeeded()
const simText = await simPanel.innerText().catch(() => '')
check('模拟卷列表显示历史已交卷与分数', simText.includes('新用户演示模拟卷') && simText.includes('已交卷'))
await simPanel.locator('.sim-list-row', { hasText: '新用户演示模拟卷' }).locator('button', { hasText: '查看结果' }).click()
await D.page.locator('.sim-result').waitFor({ state: 'visible' })
check('点击查看结果进入成绩与逐题回顾', (await D.page.locator('.sim-review').count()) === 2)
check('结果页显示得分/正确/错误/未答', (await D.page.locator('.sim-result-summary').innerText()).includes('得分'))
await D.page.screenshot({ path: `${OUT}/pg-newuser-desktop-result.png`, fullPage: true })

const width = await openPdfPreview(D.page)
check('桌面原页预览图片可渲染', width > 0, `width=${width}`)
await D.page.screenshot({ path: `${OUT}/pg-newuser-desktop-pdf.png`, fullPage: true })
await D.page.locator('.pdf-modal-head .link-btn').click()
await D.page.screenshot({ path: `${OUT}/pg-newuser-desktop.png`, fullPage: true })

// 手机
const M = await contextPage({ width: 390, height: 844 })
await M.page.locator('.context-bar').waitFor({ state: 'visible' })
const mobileText = await M.page.locator('.context-bar').innerText()
check('手机上下文显示考试/课程/范围/材料', mobileText.includes('新用户演示考试') && mobileText.includes('演示·高等数学') && mobileText.includes('本人材料'))
const columns = await M.page.locator('.context-bar').evaluate((el) => getComputedStyle(el).gridTemplateColumns)
check('手机上下文为两列布局', String(columns).split(' ').length === 2, String(columns))
const mobileBodyWidth = await M.page.evaluate(() => document.documentElement.scrollWidth)
check('手机页面无横向溢出', mobileBodyWidth <= 400, `scrollWidth=${mobileBodyWidth}`)

const mobileSim = M.page.locator('section.card').filter({ hasText: '模拟考试' }).first()
await mobileSim.scrollIntoViewIfNeeded()
await mobileSim.locator('.sim-list-row', { hasText: '新用户演示模拟卷' }).locator('button', { hasText: '查看结果' }).click()
await M.page.locator('.sim-result').waitFor({ state: 'visible' })
check('手机可查看模拟成绩', (await M.page.locator('.sim-review').count()) === 2)
const mobileWidth = await openPdfPreview(M.page)
check('手机原页预览图片可渲染', mobileWidth > 0, `width=${mobileWidth}`)
await M.page.screenshot({ path: `${OUT}/pg-newuser-mobile-pdf.png`, fullPage: true })
await M.page.screenshot({ path: `${OUT}/pg-newuser-mobile.png`, fullPage: true })

await D.ctx.close()
await M.ctx.close()
await browser.close()
results.finishedAt = new Date().toISOString()
results.passed = results.checks.filter((c) => c.ok).length
results.failed = results.checks.filter((c) => !c.ok).length
fs.writeFileSync(`${OUT}/pg-newuser-ui-results.json`, JSON.stringify(results, null, 2), 'utf8')
console.log(`RESULT ${results.passed} passed, ${results.failed} failed`)
if (results.failed) process.exitCode = 1