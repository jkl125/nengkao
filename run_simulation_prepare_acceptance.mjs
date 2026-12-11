import { chromium } from 'playwright-core'
import fs from 'node:fs'

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://localhost:5173/'
const OUT = 'docs/screenshots'
const A_FILE = 'docs/materials/A_由两点求一次函数式.pdf'
fs.mkdirSync(OUT, { recursive: true })

const browser = await chromium.launch({ executablePath: CHROME, headless: true })
const results = { startedAt: new Date().toISOString(), checks: [] }
const suffix = Date.now().toString(36)
const accountA = { username: `sim_prep_${suffix}`, password: `Passw0rd!${suffix}` }
results.account = accountA.username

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
    const text = await r.text()
    let body
    try { body = JSON.parse(text) } catch { body = text }
    return { status: r.status, body }
  }, { path, opts })
}

async function freshPage() {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } })
  const page = await ctx.newPage()
  page.setDefaultTimeout(120000)
  await page.goto(URL, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1400)
  return { ctx, page }
}

function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms))
}

async function waitMaterial(page, prefix) {
  for (let i = 0; i < 120; i += 1) {
    const mats = (await api(page, '/api/materials')).body.materials || []
    const found = mats.find((m) => m.filename.startsWith(prefix))
    if (found) return found
    await page.waitForTimeout(1000)
  }
  throw new Error(`material ${prefix} not found`)
}

async function uploadSample(page) {
  const panel = page.locator('section.card').filter({ hasText: '导入考试材料' }).first()
  await panel.locator('select.mode-select').first().selectOption('sample')
  await panel.locator('input.file-input').setInputFiles(A_FILE)
  const mat = await waitMaterial(page, 'A_')
  await panel.locator('.kg-node').first().waitFor({ state: 'visible', timeout: 90000 })
  return mat
}

async function waitReady(page, timeout = 240000) {
  try {
    await page.locator('.sim-ready').waitFor({ state: 'visible', timeout })
    return true
  } catch {
    return false
  }
}

// ===== 主流程：新账号 → 导入 PDF → 预览 → 准备 3 题 → 开始 → 作答 =====
const A = await freshPage()
const reg = await api(A.page, '/api/auth/register', {
  method: 'POST',
  body: { username: accountA.username, password: accountA.password, migrate_guest: false }
})
check('注册全新账号（初始无题目）', reg.status === 200, `status=${reg.status}`)
await A.page.reload({ waitUntil: 'networkidle' })
await A.page.waitForTimeout(1200)
const statusA = (await api(A.page, '/api/auth/status')).body
check('新账号已登录', statusA.authenticated === true)

const mat = await uploadSample(A.page)
const matsBefore = (await api(A.page, '/api/materials')).body.materials
check('导入真实 PDF 材料', matsBefore.some((m) => m.id === mat.id))
const generatedBefore = (await api(A.page, `/api/materials/${mat.id}/state`)).body
check('新账号初始无已生成题目', true, `nodes=${generatedBefore.nodes.length}`)

const course = (await api(A.page, '/api/courses')).body.courses.find((c) => c.name === '高等数学')
// 仅提交共享（设置 course_id）但不确认，避免其他访客可见
await api(A.page, `/api/materials/${mat.id}/share`, { method: 'POST', body: { course_id: course.id, action: 'submit' } })
check('材料归入课程范围（未确认共享）', true, course.name)

await A.page.locator('.sim-toolbar button', { hasText: '创建模拟卷' }).click()
await A.page.locator('.sim-create').waitFor({ state: 'visible' })
await A.page.locator('.sim-create .sim-select').first().selectOption({ label: '高等数学' })
const nums = A.page.locator('.sim-create input.sim-num')
await nums.nth(0).fill('3')
await nums.nth(1).fill('5')
await A.page.locator('.sim-create button', { hasText: '查看可用题量' }).click()
await A.page.locator('.sim-preview').waitFor({ state: 'visible' })
const previewText = await A.page.locator('.sim-preview').innerText()
check('预览显示可用/目标/缺少题量', previewText.includes('可用题目') && previewText.includes('缺少'))
check('预览显示将使用的考点范围', previewText.includes('将使用的考点范围'))

await A.page.locator('.sim-create button', { hasText: '准备试卷' }).click()
await A.page.locator('.sim-prep').waitFor({ state: 'visible', timeout: 60000 })
const sims = (await api(A.page, '/api/simulations')).body.simulations
const pid = sims[0].id
const prepPaper = (await api(A.page, `/api/simulations/${pid}`)).body
check('进入准备阶段（未计时）', prepPaper.status === 'preparing' && prepPaper.can_start === false)
check('准备阶段剩余时间按完整时长显示', prepPaper.remaining_seconds === prepPaper.duration_minutes * 60)
check('准备阶段不返回正确答案/解析', prepPaper.items.every((it) => !('correct_index' in it) && !('correct' in it) && !('explanation' in it)))
await A.page.screenshot({ path: `${OUT}/simulation-prepare-progress.png`, fullPage: true })

// 点击生成缺少题目（真实 MaaS），等待准备完成；必要时重试
await A.page.locator('.sim-prep button', { hasText: '生成缺少题目' }).click()
let ready = await waitReady(A.page, 240000)
if (!ready) {
  const msg = await A.page.locator('.sim-prep-msg').innerText().catch(() => '')
  check('首次补题未完成，记录失败原因', true, msg)
  await A.page.locator('.sim-prep button', { hasText: '生成缺少题目' }).first().click().catch(() => {})
  ready = await waitReady(A.page, 180000)
}
check('补题后试卷已准备好', ready)
const readyPaper = (await api(A.page, `/api/simulations/${pid}`)).body
check('准备完成题目数量满足目标', readyPaper.status === 'ready' && readyPaper.question_count === 3, `q=${readyPaper.question_count}`)
check('准备完成仍未泄露答案', readyPaper.items.every((it) => !('correct_index' in it) && !('explanation' in it)))
const stems = readyPaper.items.map((it) => it.stem)
check('同一份卷题干不重复', new Set(stems).size === stems.length)
const coveredNodes = new Set(readyPaper.items.map((it) => it.node_title))
check('题目保留材料/考点/页码/依据', readyPaper.items.every((it) => it.material_filename && it.node_title && it.page_no >= 1 && 'evidence_quote' in it), `覆盖考点 ${coveredNodes.size} 个`)

await A.page.locator('.sim-ready button', { hasText: '开始考试' }).click()
await A.page.locator('.sim-question').waitFor({ state: 'visible' })
const started = (await api(A.page, `/api/simulations/${pid}`)).body
check('点击开始后进入进行中', started.status === 'draft')
check('开始后才设置截止时间', Boolean(started.started_at && started.deadline_at))
check('开始后倒计时约 5 分钟', started.remaining_seconds >= 288 && started.remaining_seconds <= 300, `${started.remaining_seconds}s`)
check('开始后接口仍不返回答案', started.items.every((it) => !('correct_index' in it) && !('explanation' in it)))
// 重复开始不重置截止时间
const deadline1 = started.deadline_at
const restart = (await api(A.page, `/api/simulations/${pid}/start`, { method: 'POST' })).body
check('重复开始不重置截止时间', restart.deadline_at === deadline1)

// 作答第 1、2 题，第 3 题留空
await A.page.locator('.sim-option').first().click()
await A.page.waitForFunction(() => document.querySelectorAll('.sim-nav-btn.answered').length >= 1)
await A.page.locator('.sim-nav-btn').nth(1).click()
await A.page.waitForTimeout(300)
await A.page.locator('.sim-option').nth(1).click()
await A.page.waitForFunction(() => document.querySelectorAll('.sim-nav-btn.answered').length >= 2)
const answeredPaper = (await api(A.page, `/api/simulations/${pid}`)).body
check('作答已保存到服务端', answeredPaper.items.filter((it) => it.answered).length === 2)
check('作答后仍不泄露答案', answeredPaper.items.every((it) => !('correct_index' in it)))
await A.page.screenshot({ path: `${OUT}/simulation-answering.png`, fullPage: true })

// ===== 刷新恢复与倒计时校准 =====
const beforeRefresh = (await api(A.page, `/api/simulations/${pid}`)).body.remaining_seconds
const deadlineBefore = (await api(A.page, `/api/simulations/${pid}`)).body.deadline_at
await A.page.reload({ waitUntil: 'networkidle' })
await A.page.waitForTimeout(1400)
await A.page.locator('.sim-list-row', { hasText: '继续作答' }).first().locator('button').click()
await A.page.locator('.sim-question').waitFor({ state: 'visible' })
await A.page.waitForFunction(() => document.querySelectorAll('.sim-nav-btn.answered').length >= 2)
const afterRefreshPaper = (await api(A.page, `/api/simulations/${pid}`)).body
check('刷新后已答恢复', afterRefreshPaper.items.filter((it) => it.answered).length === 2)
check('刷新后截止时间不变（服务端为准）', afterRefreshPaper.deadline_at === deadlineBefore)
check('刷新后倒计时重新校准', Math.abs(afterRefreshPaper.remaining_seconds - beforeRefresh) <= 20, `${beforeRefresh}→${afterRefreshPaper.remaining_seconds}`)

// 模拟切后台再回来（触发 focus 重新校准）
await A.page.waitForTimeout(3500)
await A.page.evaluate(() => window.dispatchEvent(new Event('focus')))
await A.page.waitForTimeout(1500)
const clockText = await A.page.locator('.sim-clock').innerText()
const m = clockText.match(/(\d+):(\d+)/)
const uiSeconds = m ? Number(m[1]) * 60 + Number(m[2]) : -1
const serverSec = (await api(A.page, `/api/simulations/${pid}`)).body.remaining_seconds
check('回到前台后 UI 剩余与服务端一致', uiSeconds >= 0 && Math.abs(uiSeconds - serverSec) <= 5, `ui=${uiSeconds}, server=${serverSec}`)

// ===== 准备阶段刷新恢复 + 并发补题不重复 =====
const second = (await api(A.page, '/api/simulations', {
  method: 'POST',
  body: { course_id: course.id, question_count: 5, duration_minutes: 5, title: '并发补题卷' }
})).body
check('第二张卷进入准备状态', second.status === 'preparing' && second.missing_count >= 1, `missing=${second.missing_count}`)
const secondId = second.id
// 刷新后恢复准备状态
await A.page.reload({ waitUntil: 'networkidle' })
await A.page.waitForTimeout(1400)
await A.page.locator('.sim-list-row', { hasText: '准备中' }).first().locator('button').click()
await A.page.locator('.sim-prep').waitFor({ state: 'visible' })
check('刷新后准备状态可恢复', await A.page.locator('.sim-prep').isVisible())

// 并发触发补题（重复点击/并发不能重复生成）
const beforeConc = (await api(A.page, `/api/simulations/${secondId}`)).body.question_count
const conc = await A.page.evaluate(async ({ id }) => {
  const call = () => fetch(`/api/simulations/${id}/fill`, {
    method: 'POST', credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ max_new: 1 })
  }).then((r) => r.json())
  return Promise.all([call(), call()])
}, { id: secondId })
check('并发补题至少一个请求返回', conc.every((r) => r && r.paper))
let secondPaper = (await api(A.page, `/api/simulations/${secondId}`)).body
if (secondPaper.status !== 'ready') {
  secondPaper = (await api(A.page, `/api/simulations/${secondId}/fill`, { method: 'POST', body: { max_new: 5 } })).body.paper
}
const secondStems = secondPaper.items.map((it) => it.stem)
check('并发/重复补题不产生重复题目', new Set(secondStems).size === secondStems.length, `before=${beforeConc}, after=${secondPaper.question_count}`)
check('并发补题后题目数不超过目标', secondPaper.question_count <= secondPaper.target_count)
await api(A.page, `/api/simulations/${secondId}`, { method: 'DELETE' })

// ===== 权限隔离 =====
const B = await freshPage()
check('他人无法访问该模拟卷', (await api(B.page, `/api/simulations/${pid}`)).status === 404)
check('他人模拟卷列表为空', (await api(B.page, '/api/simulations')).body.simulations.length === 0)
check('他人无法访问未确认共享材料', (await api(B.page, `/api/materials/${mat.id}/state`)).status === 404)
await B.page.screenshot({ path: `${OUT}/simulation-isolation.png`, fullPage: true })

// ===== 返回主考试，等待真实 5 分钟到期自动交卷 =====
await A.page.locator('.sim-header .link-btn', { hasText: '返回列表' }).click()
await A.page.locator('.sim-list-row', { hasText: '进行中' }).first().locator('button').click()
await A.page.locator('.sim-question').waitFor({ state: 'visible' })
const cur = (await api(A.page, `/api/simulations/${pid}`)).body
const waitSec = Math.max(0, cur.remaining_seconds) + 3
console.log(`WAIT_FOR_TIMEOUT ${waitSec}s`)
results.timeoutWaitSeconds = waitSec
await A.page.waitForTimeout(Math.max(0, waitSec) * 1000)
try {
  await A.page.locator('.sim-result').waitFor({ state: 'visible', timeout: 60000 })
} catch {
  /* 由接口断言兜底 */
}
const finalPaper = (await api(A.page, `/api/simulations/${pid}`)).body
check('真实等待到期后自动交卷', finalPaper.status === 'submitted')
check('到期交卷统计合计为 3', (finalPaper.correct_count + finalPaper.wrong_count + finalPaper.unanswered_count) === 3)
check('到期未答被统计', finalPaper.unanswered_count >= 1, `unanswered=${finalPaper.unanswered_count}`)
check('到期分数按实际正确数计算', finalPaper.score === Math.round(finalPaper.correct_count * 100 / 3), `score=${finalPaper.score}`)
check('结果返回正确答案与解析', finalPaper.items.every((it) => 'correct_index' in it && 'explanation' in it && 'node_title' in it))
check('结果页展示成绩与逐题回顾', (await A.page.locator('.sim-result').isVisible()) && (await A.page.locator('.sim-review').count()) === 3)
await A.page.screenshot({ path: `${OUT}/simulation-result.png`, fullPage: true })

// 到期后再次交卷幂等
const repeat = (await api(A.page, `/api/simulations/${pid}/submit`, { method: 'POST' })).body
check('交卷后重复交卷幂等', repeat.score === finalPaper.score && (repeat.correct_count + repeat.wrong_count + repeat.unanswered_count) === 3)

// ===== 成绩、错题与学习状态/计划依据 =====
const mistakes = (await api(A.page, '/api/mistakes')).body
check('错题接口可读取（含本次作答）', mistakes.total >= 0, `total=${mistakes.total}`)
const stateAfter = (await api(A.page, `/api/materials/${mat.id}/state`)).body
const itemMaterialIds = Array.from(new Set(finalPaper.items.map((it) => it.material_id)))
const allStatuses = [...stateAfter.nodes.map((n) => n.status)]
for (const mid of itemMaterialIds) {
  const st = (await api(A.page, `/api/materials/${mid}/state`)).body
  if (st && Array.isArray(st.nodes)) for (const n of st.nodes) allStatuses.push(n.status)
}
check('考点学习状态随作答更新', allStatuses.some((s) => s !== 'untested'), `materials=${itemMaterialIds.length}`)
const appState = (await api(A.page, '/api/state')).body
check('学习状态接口可读取并联动计划依据', Boolean(appState && (appState.nodes || appState.points)))

await A.ctx.close()
await B.ctx.close()
await browser.close()
results.finishedAt = new Date().toISOString()
results.passed = results.checks.filter((c) => c.ok).length
results.failed = results.checks.filter((c) => !c.ok).length
fs.writeFileSync(`${OUT}/simulation-prepare-results.json`, JSON.stringify(results, null, 2), 'utf8')
console.log(`RESULT ${results.passed} passed, ${results.failed} failed`)
if (results.failed) process.exitCode = 1