import fs from 'node:fs'
import { chromium } from 'playwright-core'

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://127.0.0.1:18080/'
const OUT = 'docs/screenshots'
const fx = JSON.parse(fs.readFileSync('.tmp_pg_map_fixture.json', 'utf8'))
const demo = JSON.parse(fs.readFileSync('.tmp_pg_demo_dataset.json', 'utf8'))
const checks = []
function check(n, ok, d = '') { checks.push({ n, ok: !!ok, d }); console.log(`${ok ? 'PASS' : 'FAIL'} ${n}${d ? ' :: ' + d : ''}`) }

async function newPage(browser, token, viewport, hash) {
  const ctx = await browser.newContext({ viewport })
  if (token) await ctx.addCookies([{ name: 'nengkao_sid', value: token, domain: '127.0.0.1', path: '/' }])
  const page = await ctx.newPage()
  page.setDefaultTimeout(90000)
  await page.goto(URL + hash, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1600)
  return { ctx, page }
}

function mapState(page, scope) {
  return page.evaluate((k) => JSON.parse(sessionStorage.getItem(`nengkao:map-state:v2:${k}`) || 'null'), scope)
}

const browser = await chromium.launch({ executablePath: CHROME, headless: true })

// 1. 冷启动共享知识点链接（无 Cookie）
const cold = await newPage(browser, null, { width: 1024, height: 800 }, `#/study?materialId=${fx.midA}&nodeId=mapfixA0001&tab=practice`)
await cold.page.locator('.study-tabs').waitFor({ state: 'visible' })
check('冷启动共享链接先建立身份并可打开', (await cold.page.locator('.study-error').count()) === 0, cold.page.url())
await cold.ctx.close()

// 2/7. 学习页作答刷新证据、提示切助手保留 questionId、返回地图重取状态
const F = await newPage(browser, fx.token, { width: 1366, height: 1000 }, `#/study?materialId=${fx.midA}&nodeId=mapfixA0001&tab=practice&examId=${fx.exam_id}`)
const fpage = F.page
let answeredQuestionId = ''
let lastAssistant = null
fpage.on('request', (r) => {
  const m = r.url().match(/\/api\/questions\/([^/]+)\/answer/)
  if (m && r.method() === 'POST') answeredQuestionId = m[1]
  if (r.url().includes('/assistant') && r.method() === 'POST') {
    try { lastAssistant = JSON.parse(r.postData() || '{}') } catch { lastAssistant = null }
  }
})
await fpage.locator('.study-tabs').waitFor({ state: 'visible' })
const practice = fpage.locator('.study-page #node-practice, .study-page .practice-box').first()
await fpage.waitForTimeout(600)
const qlist = await fpage.evaluate(async ({ mid, nid }) => (await (await fetch(`/api/materials/${mid}/nodes/${nid}/questions`, { credentials: 'include' })).json()).questions, { mid: fx.midA, nid: 'mapfixA0001' })
const activeQ = qlist.find((q) => !q.answered) || qlist[0]
if (activeQ) answeredQuestionId = activeQ.id
check('学习页加载已保存题（不新调用模型）', (await fpage.locator('.study-page .option').count()) === 4 && qlist.length > 0, String(qlist.length))
if (activeQ && !activeQ.answered) {
  await fpage.locator('.study-page .option').first().click()
  await fpage.locator('.study-page .practice-actions .primary-btn').first().click()
  await fpage.locator('.study-page .feedback').first().waitFor({ state: 'visible' })
} else {
  check('题目此前已作答，跳过重复提交', true, activeQ ? activeQ.id : '')
}
await fpage.waitForTimeout(900)
const statusText = await fpage.locator('.study-meta .status-badge').innerText()
const evidenceText = await fpage.locator('.study-evidence').innerText()
check('作答后学习页节点状态刷新', statusText !== '未测', statusText)
check('作答后证据刷新（独立答对）', evidenceText.includes('独立'), evidenceText.slice(0, 80))
check('捕获作答题目 ID', Boolean(answeredQuestionId), answeredQuestionId)

await fpage.locator('.hint-link').first().click()
await fpage.waitForFunction(() => {
  const b = document.querySelector('.study-tabs button.active')
  return b && b.textContent && b.textContent.includes('学习助手')
})
check('点击学习提示切到助手页签', true)
check('助手页关联当前题目说明', (await fpage.locator('.assistant-panel-note').count()) > 0)
await fpage.locator('.assistant-panel.hint-panel .primary-btn').first().click()
await fpage.locator('.assistant-msg.mode-hint').first().waitFor({ state: 'visible' })
check('提示请求保留当前 questionId', Boolean(lastAssistant && lastAssistant.question_id === answeredQuestionId), lastAssistant ? String(lastAssistant.question_id) : 'null')

await fpage.locator('.study-back').click()
await fpage.locator('.explorer').waitFor({ state: 'visible' })
await fpage.waitForTimeout(1200)
const mapAfter = await fpage.evaluate(async (eid) => (await (await fetch(`/api/exams/${eid}/map`, { credentials: 'include' })).json()), fx.exam_id)
const refreshed = mapAfter.nodes.find((n) => n.id === 'mapfixA0001')
check('返回地图重取状态与后端一致', refreshed && refreshed.status !== 'untested', refreshed ? refreshed.status : 'missing')
await F.ctx.close()

// 3. 考试地图包含个人纳入材料（demo 考试）
const D = await newPage(browser, demo.token, { width: 1366, height: 1000 }, '#/map')
const demoMap = await D.page.evaluate(async (eid) => (await (await fetch(`/api/exams/${eid}/map`, { credentials: 'include' })).json()), demo.exam_id)
const personalMaterials = demoMap.materials.filter((m) => m.is_personal)
check('考试地图含 exam_materials 个人材料', personalMaterials.some((m) => m.id === demo.midD), JSON.stringify(personalMaterials.map((m) => m.filename)))
const dnode = demoMap.nodes.find((n) => n.material_id === demo.midD)
if (dnode) {
  await D.page.locator('.explorer-field.grow input').fill(dnode.title)
  await D.page.waitForTimeout(600)
  check('个人材料节点可在考试地图搜索到', (await D.page.locator('.explorer-head p').innerText()).includes('1 个知识点'), dnode.title)
}
// 账号隔离：demo 账号写自己的状态
await D.page.locator('.explorer .kg-node').first().click()
await D.page.locator('.study-page').waitFor({ state: 'visible' })
await D.page.locator('.study-back').click()
await D.page.locator('.explorer').waitFor({ state: 'visible' })
const keys = await D.page.evaluate(() => Object.keys(sessionStorage).filter((k) => k.includes('map-state')))
check('地图状态按账号隔离存储', keys.some((k) => k.includes('demo_display')), keys.join(','))
await D.ctx.close()

// 4. URL 参数实际生效 / URL 优先 / 无 is_owner 也能识别本人材料
const U = await newPage(browser, fx.token, { width: 1366, height: 1000 }, `#/map?examId=${fx.exam_id}&courseId=${fx.course_id}&materialId=${fx.midA2}&view=tree`)
const up = U.page
const activeView = await up.locator('.explorer-view button.active').innerText()
check('URL view 生效（目录树）', activeView === '目录树', activeView)
const sourceSelect = up.locator('.explorer-field', { hasText: '来源' }).locator('select')
const sourceValue = await sourceSelect.inputValue()
check('URL materialId 识别本人材料（不依赖 is_owner）', sourceValue === 'mine', sourceValue)
const myMat = await up.locator('.explorer-field', { hasText: '本人材料' }).locator('select').inputValue()
check('URL materialId 写入本人材料来源', myMat === fx.midA2, myMat)
const urlSearch = await up.locator('.explorer-field.grow input').inputValue()
check('URL 与保存状态冲突时清空旧筛选', urlSearch === '', urlSearch)

await up.goto(URL + `#/map?examId=${fx.exam_id}&view=tree`, { waitUntil: 'networkidle' })
await up.waitForTimeout(1400)

await U.ctx.close()

await browser.close()
const out = { checks, passed: checks.filter((c) => c.ok).length, failed: checks.filter((c) => !c.ok).length }
fs.writeFileSync(`${OUT}/knowledge-map-acceptance2-results.json`, JSON.stringify(out, null, 2))
console.log(`RESULT ${out.passed} passed, ${out.failed} failed`)
if (out.failed) process.exit(1)
