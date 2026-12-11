import fs from 'node:fs'
import { chromium } from 'playwright-core'

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://127.0.0.1:18080/'
const OUT = 'docs/screenshots'
const ids = JSON.parse(fs.readFileSync('.tmp_pg_assistant.json', 'utf8'))
const math = ids.math
const token = fs.readFileSync('.tmp_pg_newuser_token.txt', 'utf8').trim()
const results = { startedAt: new Date().toISOString(), checks: [] }
const forbidden = ['正确答案', '答案是', '正确选项', '选A', '选B', '选C', '选D']

function check(name, ok, detail = '') {
  results.checks.push({ name, ok: Boolean(ok), detail })
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ' :: ' + detail : ''}`)
}
async function api(page, path, opts = {}) {
  return page.evaluate(async ({ path, opts }) => {
    const init = { credentials: 'include', ...opts }
    if (opts.body && typeof opts.body === 'object') {
      init.headers = { 'Content-Type': 'application/json' }
      init.body = JSON.stringify(opts.body)
    }
    const r = await fetch(path, init)
    return { status: r.status, body: await r.json().catch(() => ({})) }
  }, { path, opts })
}
async function contextPage(viewport) {
  const ctx = await browser.newContext({ viewport })
  await ctx.addCookies([{ name: 'nengkao_sid', value: token, domain: '127.0.0.1', path: '/' }])
  const page = await ctx.newPage()
  page.setDefaultTimeout(180000)
  await page.goto(URL, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1500)
  return { ctx, page }
}
async function openMathNode(page) {
  await api(page, `/api/materials/${math.mid}/activate`, { method: 'POST' })
  await page.reload({ waitUntil: 'networkidle' })
  await page.waitForTimeout(1200)
  const state = (await api(page, `/api/materials/${math.mid}/state`)).body
  const index = state.nodes.findIndex((n) => n.id === math.nid)
  await page.locator('.knode').nth(Math.max(0, index)).click()
  await page.locator('#node-detail').waitFor({ state: 'visible' })
  const assistant = page.locator('#node-assistant .assistant-box').first()
  await assistant.waitFor({ state: 'visible' })
  return assistant
}
async function assistantStatus(page) {
  const st = (await api(page, `/api/materials/${math.mid}/state`)).body
  const node = st.nodes.find((n) => n.id === math.nid)
  const mistakes = (await api(page, '/api/mistakes')).body.total
  return { status: node.status, distinct: node.distinct_questions, mistakes }
}

const browser = await chromium.launch({ executablePath: CHROME, headless: true })

// 桌面：三分支完整操作
const D = await contextPage({ width: 1366, height: 900 })
const before = await assistantStatus(D.page)
const assistant = await openMathNode(D.page)
check('助手面板只有一个（复用既有面板）', (await D.page.locator('#node-assistant .assistant-box').count()) === 1)
check('清楚区分自由提问/学习提示/我来讲一遍', (await assistant.locator('.assistant-tabs button').allInnerTexts()).join('|') === '自由提问|学习提示|我来讲一遍')

await assistant.locator('.assistant-tabs button', { hasText: '自由提问' }).click()
await D.page.locator('#node-practice .hint-link').click()
check('练习入口“学习提示”切换到提示模式', (await assistant.locator('.assistant-mode-tag').innerText()).includes('学习提示'))
await assistant.locator('.assistant-panel.hint-panel .primary-btn').click()
await assistant.locator('.assistant-msg.mode-hint').first().waitFor({ state: 'visible' })
const hintBadge = await assistant.locator('.assistant-badge.hint').first().innerText()
check('首级提示标明非正式解析', hintBadge.includes('非解析') && hintBadge.includes('学习提示'))
const hintText = await assistant.locator('.assistant-msg.mode-hint .assistant-text').last().innerText()
check('学习提示非空且不泄露答案', hintText.trim().length > 0 && !forbidden.some((t) => hintText.includes(t)), hintText.slice(0, 80))
check('学习提示带原文引用与原页入口', (await assistant.locator('.assistant-msg.mode-hint .assistant-cite .pdf-open').count()) > 0)
await D.page.screenshot({ path: `${OUT}/assistant-hint-desktop.png`, fullPage: true })

await assistant.locator('.assistant-panel.hint-panel .chip-btn', { hasText: '更具体一点' }).click()
await D.page.waitForFunction(() => document.querySelectorAll('#node-assistant .assistant-msg.mode-hint').length >= 2, null, { timeout: 180000 })
const hint2 = await assistant.locator('.assistant-msg.mode-hint .assistant-text').last().innerText()
check('逐级提示更具体且不等于首级', hint2 !== hintText, hint2.slice(0, 80))
await D.page.screenshot({ path: `${OUT}/assistant-hint-level2-desktop.png`, fullPage: true })

await assistant.locator('.assistant-tabs button', { hasText: '我来讲一遍' }).click()
await assistant.locator('.assistant-panel.explain-panel .assistant-input').fill('复合函数求导只需要对外层函数求导。')
await assistant.locator('.assistant-panel.explain-panel .primary-btn').click()
await assistant.locator('.assistant-msg.mode-explain').first().waitFor({ state: 'visible' })
const explainBadge = await assistant.locator('.assistant-badge.explain').first().innerText()
check('讲述反馈标明学习建议且不计入掌握度', explainBadge.includes('学习建议') && explainBadge.includes('不计入掌握度'))
check('讲述反馈含结构化要点', (await assistant.locator('.assistant-msg.mode-explain .assistant-points').count()) > 0)
check('讲述反馈引用可打开原页', (await assistant.locator('.assistant-msg.mode-explain .assistant-cite .pdf-open').count()) > 0)
await D.page.screenshot({ path: `${OUT}/assistant-explain-desktop.png`, fullPage: true })

await assistant.locator('.assistant-msg.mode-explain .assistant-cite .pdf-open').first().click()
await D.page.locator('.pdf-mask').waitFor({ state: 'visible' })
await D.page.waitForFunction(() => {
  const im = document.querySelector('.pdf-img')
  return !!(im && im.complete && im.naturalWidth > 0)
}, null, { timeout: 30000 }).catch(() => {})
check('讲述引用可打开 PDF 原页', (await D.page.locator('.pdf-img').evaluate((el) => el.naturalWidth).catch(() => 0)) > 0)
await D.page.locator('.pdf-modal-head .link-btn').click()

const after = await assistantStatus(D.page)
check('提示/讲述不改变掌握度状态', after.status === before.status && after.distinct === before.distinct, `${before.status}->${after.status}`)
check('提示/讲述不改变错题解决状态', after.mistakes === before.mistakes, `${before.mistakes}->${after.mistakes}`)

// 手机：三分支与历史可操作
const M = await contextPage({ width: 390, height: 844 })
const massistant = await openMathNode(M.page)
check('手机助手三分支可见', (await massistant.locator('.assistant-tabs button').allInnerTexts()).join('|') === '自由提问|学习提示|我来讲一遍')
await massistant.locator('.assistant-tabs button', { hasText: '学习提示' }).click()
check('手机提示历史可恢复显示', (await massistant.locator('.assistant-msg.mode-hint').count()) >= 2)
await massistant.locator('.assistant-tabs button', { hasText: '我来讲一遍' }).click()
check('手机讲述结构化反馈可见', (await massistant.locator('.assistant-msg.mode-explain .assistant-points').count()) > 0)
const scrollWidth = await M.page.evaluate(() => document.documentElement.scrollWidth)
check('手机页面无横向溢出', scrollWidth <= 400, `scrollWidth=${scrollWidth}`)
await M.page.screenshot({ path: `${OUT}/assistant-mobile.png`, fullPage: true })

await D.ctx.close()
await M.ctx.close()
await browser.close()
results.finishedAt = new Date().toISOString()
results.passed = results.checks.filter((c) => c.ok).length
results.failed = results.checks.filter((c) => !c.ok).length
fs.writeFileSync(`${OUT}/pg-assistant-ui-results.json`, JSON.stringify(results, null, 2), 'utf8')
console.log(`RESULT ${results.passed} passed, ${results.failed} failed`)
if (results.failed) process.exitCode = 1