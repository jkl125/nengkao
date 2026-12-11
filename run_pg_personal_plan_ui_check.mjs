import fs from 'node:fs'
import { chromium } from 'playwright-core'

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://127.0.0.1:18080/'
const OUT = 'docs/screenshots'
const data = JSON.parse(fs.readFileSync('.tmp_pg_personal_plan.json', 'utf8'))
const results = { startedAt: new Date().toISOString(), steps: [], checks: [], timings: [] }

function check(name, ok, detail = '') {
  results.checks.push({ name, ok: Boolean(ok), detail })
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ' :: ' + detail : ''}`)
}
function timed(name, ms) {
  results.timings.push({ name, ms })
}

async function newPage(browser, viewport) {
  const ctx = await browser.newContext({ viewport })
  await ctx.addCookies([{ name: 'nengkao_sid', value: data.token, domain: '127.0.0.1', path: '/' }])
  const page = await ctx.newPage()
  page.setDefaultTimeout(180000)
  await page.goto(URL, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1500)
  return { ctx, page }
}

const browser = await chromium.launch({ executablePath: CHROME, headless: true })
const A = await newPage(browser, { width: 1366, height: 1000 })
await A.page.locator('.exam-toolbar select').first().selectOption(data.exam_id)
await A.page.waitForTimeout(1500)

const dash = await A.page.locator('.exam-dashboard').first().innerText()
check('考试总览显示今日/范围内/顺延计数', dash.includes('今日') && dash.includes('范围内') && dash.includes('顺延'), dash.split('\n').slice(-4).join(' / '))

await A.page.waitForTimeout(2500)
const firstTab = A.page.locator('.course-tab').first()
if (await firstTab.count()) {
  await firstTab.click()
  await A.page.waitForTimeout(1500)
}
await A.page.locator('#course-plan').waitFor({ state: 'visible', timeout: 60000 })
const planText = await A.page.locator('#course-plan').innerText()
check('课程面板显示考试统一复习计划', planText.includes('考试统一复习计划'), planText)
const counts = await A.page.locator('.plan-counts').last().innerText()
check('课程面板区分今日安排/范围内/顺延', counts.includes('今日安排') && counts.includes('范围内') && counts.includes('顺延'), counts)

await A.page.locator('.enroll-row').first().waitFor({ state: 'visible', timeout: 60000 })
const enrollRow = await A.page.locator('.enroll-row').first().innerText()
check('材料面板显示个人材料考试纳入状态', enrollRow.includes('当前考试') && (enrollRow.includes('纳入') || enrollRow.includes('移出')), enrollRow)

// 若当前材料未纳入则纳入
if (enrollRow.includes('未纳入')) {
  const t0 = Date.now()
  await A.page.locator('.enroll-row .chip-btn').first().click()
  await A.page.waitForTimeout(1500)
  timed('材料纳入考试', Date.now() - t0)
  const after = await A.page.locator('.enroll-row').first().innerText()
  check('纳入后显示已纳入当前考试', after.includes('已纳入'), after)
} else {
  check('当前材料已纳入当前考试', true, enrollRow)
}
const planAfter = await A.page.locator('.plan-counts').first().innerText()
check('材料面板显示统一计划计数口径', planAfter.includes('今日安排') && planAfter.includes('范围内') && planAfter.includes('顺延'), planAfter)

// 练习：选材料面板节点 -> AI 出题 -> 作答
await A.page.locator('.node-grid .knode').first().click()
const practice = A.page.locator('#node-practice')
await practice.waitFor({ state: 'visible' })
let genMs = 0
const genBtn = practice.locator('.primary-btn').first()
const tGen = Date.now()
await genBtn.click()
await practice.locator('.option').first().waitFor({ state: 'visible', timeout: 180000 })
genMs = Date.now() - tGen
timed('真实 AI 出题', genMs)
check('练习显示 AI 生成题目', (await practice.locator('.option').count()) === 4, `${genMs}ms`)
await practice.locator('.option').nth(0).click()
const tSubmit = Date.now()
await practice.locator('.practice-actions .primary-btn').first().click()
await practice.locator('.feedback').first().waitFor({ state: 'visible', timeout: 120000 })
timed('提交作答', Date.now() - tSubmit)
const feedback = await practice.locator('.feedback').first().innerText()
check('作答后显示判分与解析', feedback.includes('回答') || feedback.includes('✓') || feedback.includes('✗'), feedback.split('\n')[0])

// 学习提示（真实 AI）
const tHint = Date.now()
await practice.locator('.hint-link').click()
const assistant = A.page.locator('#node-assistant .assistant-box').first()
await assistant.waitFor({ state: 'visible' })
await assistant.locator('.assistant-panel.hint-panel .primary-btn').click()
await assistant.locator('.assistant-msg.mode-hint').first().waitFor({ state: 'visible', timeout: 180000 })
timed('真实 AI 学习提示', Date.now() - tHint)
const hintText = await assistant.locator('.assistant-msg.mode-hint .assistant-text').last().innerText()
const forbidden = ['正确答案', '答案是', '正确选项', '选A', '选B', '选C', '选D']
check('学习提示非空且不泄露答案', hintText.trim().length > 0 && !forbidden.some((t) => hintText.includes(t)), hintText.slice(0, 70))
check('学习提示带当前题目关联说明', (await assistant.locator('.assistant-panel-note').count()) > 0)

// 状态与计划刷新
const refresh = await A.page.evaluate(async (mid) => {
  const st = await (await fetch(`/api/materials/${mid}/state`, { credentials: 'include' })).json()
  const node = st.nodes[0]
  return { status: node.status, planScope: st.plan.scope, fitted: st.plan.fitted_count, scope: st.plan.scope_task_count }
}, data.mid1)
check('作答/提示后状态与计划可刷新', Boolean(refresh.status) && refresh.planScope === 'exam_material', JSON.stringify(refresh))
await A.page.screenshot({ path: `${OUT}/personal-plan-desktop.png`, fullPage: true })

// 手机视口
const M = await newPage(browser, { width: 390, height: 844 })
await M.page.locator('.exam-toolbar select').first().selectOption(data.exam_id)
await M.page.waitForTimeout(1500)
const mCounts = await M.page.locator('.plan-counts').last().innerText()
check('手机视口显示统一计划计数', mCounts.includes('今日安排') && mCounts.includes('范围内'), mCounts)
await M.page.screenshot({ path: `${OUT}/personal-plan-mobile.png`, fullPage: true })

await browser.close()
const out = {
  ...results,
  passed: results.checks.filter((c) => c.ok).length,
  failed: results.checks.filter((c) => !c.ok).length,
  note: '真实 Chrome；真实 MaaS 出题与提示；记录各步耗时。接口未返回 token 用量。',
}
fs.writeFileSync(`${OUT}/pg-personal-plan-ui-results.json`, JSON.stringify(out, null, 2))
console.log(`RESULT ${out.passed} passed, ${out.failed} failed`)
console.log('TIMINGS', JSON.stringify(out.timings))
if (out.failed) process.exit(1)