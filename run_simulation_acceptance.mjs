import { chromium } from 'playwright-core'
import fs from 'node:fs'

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://localhost:5173/'
const OUT = 'docs/screenshots'
const A_FILE = 'docs/materials/A_由两点求一次函数式.pdf'
fs.mkdirSync(OUT, { recursive: true })

const browser = await chromium.launch({ executablePath: CHROME, headless: true })
const results = { startedAt: new Date().toISOString(), checks: [], source: '' }
const suffix = Date.now().toString(36)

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
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 1 })
  const page = await ctx.newPage()
  page.setDefaultTimeout(120000)
  await page.goto(URL, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1500)
  return { ctx, page }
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

// ===== 访客准备：上传材料 + 生成 3 道题 + 共享到课程 =====
const A = await freshPage()
const mat = await uploadSample(A.page)
const state = (await api(A.page, `/api/materials/${mat.id}/state`)).body
const nodes = state.nodes.filter((n) => !n.legacy_point_id)
check('上传材料并解析出可出题考点', nodes.length >= 1, `nodes=${nodes.length}`)
const node = nodes[0]
let generated = 0
for (let i = 0; i < 3; i += 1) {
  const r = await api(A.page, `/api/materials/${mat.id}/nodes/${node.id}/questions`, { method: 'POST' })
  if (r.status === 200 && r.body.question) generated += 1
}
check('生成 3 道题目（真实 AI 出题）', generated === 3, `generated=${generated}`)
results.source = `真实 MaaS 出题 ${generated} 道，模拟卷复用这些已生成题目`

const course = (await api(A.page, '/api/courses')).body.courses.find((c) => c.name === '高等数学')
await api(A.page, `/api/materials/${mat.id}/share`, { method: 'POST', body: { course_id: course.id, action: 'submit' } })
await api(A.page, `/api/materials/${mat.id}/share`, { method: 'POST', body: { course_id: course.id, action: 'confirm' } })
check('材料共享到课程以便组卷', Boolean(course))

// 题目不足必须报错
const shortage = await api(A.page, '/api/simulations', {
  method: 'POST', body: { course_id: course.id, question_count: 20, duration_minutes: 15 }
})
check('题目不足时明确报错不造假', shortage.status === 422 && String(shortage.body.detail || '').includes('题目不足'), `status=${shortage.status}`)

// ===== 通过真实浏览器 UI 创建模拟卷 =====
A.page.on('dialog', (d) => d.accept())
await A.page.locator('.sim-toolbar button', { hasText: '创建模拟卷' }).click()
await A.page.locator('.sim-create').waitFor({ state: 'visible' })
await A.page.locator('.sim-create .sim-select').first().selectOption({ label: '高等数学' })
const nums = A.page.locator('.sim-create input.sim-num')
await nums.nth(0).fill('3')
await nums.nth(1).fill('15')
await A.page.locator('.sim-create .primary-btn').click()
await A.page.locator('.sim-question').waitFor({ state: 'visible', timeout: 60000 })
check('浏览器 UI 创建 3 题模拟卷并进入作答', (await A.page.locator('.sim-nav-btn').count()) === 3)

const list = (await api(A.page, '/api/simulations')).body.simulations
const paperSummary = list[0]
const paper = (await api(A.page, `/api/simulations/${paperSummary.id}`)).body
check('模拟卷状态为进行中且 3 题', paper.status === 'draft' && paper.items.length === 3)
check('交卷前接口不返回正确答案', paper.items.every((it) => !('correct_index' in it) && !('correct' in it)))

// 作答第 1 题（点 A 选项）
await A.page.locator('.sim-option').first().click()
await A.page.waitForTimeout(800)
await A.page.waitForFunction(() => document.querySelectorAll('.sim-nav-btn.answered').length >= 1)
check('作答后题号导航显示已答', (await A.page.locator('.sim-nav-btn.answered').count()) >= 1)
const afterAns = (await api(A.page, `/api/simulations/${paper.id}`)).body
const savedQ1 = afterAns.items.find((it) => it.answered)
check('作答已保存到服务端', Boolean(savedQ1))

// ===== 刷新恢复 =====
await A.page.reload({ waitUntil: 'networkidle' })
await A.page.waitForTimeout(1500)
await A.page.locator('.sim-list-row').first().waitFor({ state: 'visible', timeout: 30000 })
await A.page.locator('.sim-list-row', { hasText: '继续作答' }).first().locator('button').click()
await A.page.locator('.sim-question').waitFor({ state: 'visible' })
await A.page.waitForFunction(() => document.querySelectorAll('.sim-nav-btn.answered').length >= 1)
check('刷新后可恢复已保存作答', (await A.page.locator('.sim-nav-btn.answered').count()) >= 1)
const refreshPaper = (await api(A.page, `/api/simulations/${paper.id}`)).body
check('刷新后仍未泄露正确答案', refreshPaper.items.every((it) => !('correct_index' in it)))
check('刷新后已答项 selected_index 保持一致', refreshPaper.items.some((it) => it.selected_index === savedQ1.selected_index))

// 作答第 2 题，第 3 题留空
await A.page.locator('.sim-nav-btn').nth(1).click()
await A.page.waitForTimeout(400)
await A.page.locator('.sim-option').nth(1).click()
await A.page.waitForTimeout(700)
await A.page.screenshot({ path: `${OUT}/simulation-answering.png`, fullPage: true })

// ===== 交卷 =====
await A.page.locator('.sim-foot .primary-btn', { hasText: '交卷' }).click()
await A.page.locator('.sim-result').waitFor({ state: 'visible', timeout: 30000 })
const result = (await api(A.page, `/api/simulations/${paper.id}`)).body
check('交卷后状态为已交卷', result.status === 'submitted')
check('按实际题目统计：正确+错误+未答=3', (result.correct_count + result.wrong_count + result.unanswered_count) === 3, `${result.correct_count}/${result.wrong_count}/${result.unanswered_count}`)
check('存在未作答题目被统计', result.unanswered_count >= 1, `unanswered=${result.unanswered_count}`)
check('分数按实际正确数计算', result.score === Math.round(result.correct_count * 100 / 3), `score=${result.score}`)
check('交卷后返回解析与出处', result.items.every((it) => 'explanation' in it && 'correct_index' in it && 'node_title' in it && 'material_filename' in it))
check('结果页展示成绩与逐题回顾', (await A.page.locator('.sim-review').count()) === 3 && (await A.page.locator('.sim-result-summary').isVisible()))
await A.page.screenshot({ path: `${OUT}/simulation-result.png`, fullPage: true })

// ===== 重复交卷幂等 =====
const repeat = (await api(A.page, `/api/simulations/${paper.id}/submit`, { method: 'POST' })).body
check('重复交卷不重复计分', repeat.score === result.score && (repeat.correct_count + repeat.wrong_count + repeat.unanswered_count) === 3)

// ===== 并发交卷 =====
const concurrent = await A.page.evaluate(async ({ id }) => {
  const arr = await Promise.all([1, 2, 3].map(() =>
    fetch(`/api/simulations/${id}/submit`, { method: 'POST', credentials: 'include' }).then((r) => r.json())
  ))
  return arr
}, { id: paper.id })
check('并发交卷结果一致', concurrent.every((p) => p.score === result.score && (p.correct_count + p.wrong_count + p.unanswered_count) === 3))

// ===== 错题联动 =====
const mistakes = (await api(A.page, '/api/mistakes')).body
check('模拟考试错误题进入错题回顾', mistakes.total >= 1, `total=${mistakes.total}`)
// 单题练习回归
const stateAfter = (await api(A.page, `/api/materials/${mat.id}/state`)).body
check('单题练习/材料状态仍可用', Array.isArray(stateAfter.nodes) && stateAfter.nodes.length >= 1)

// ===== 账号/访客隔离 =====
const B = await freshPage()
const bPaper = await api(B.page, `/api/simulations/${paper.id}`)
check('他人无法访问该模拟卷', bPaper.status === 404, `status=${bPaper.status}`)
check('他人模拟卷列表为空', (await api(B.page, '/api/simulations')).body.simulations.length === 0)
await B.page.screenshot({ path: `${OUT}/simulation-isolation.png`, fullPage: true })

await A.ctx.close()
await B.ctx.close()
await browser.close()
results.finishedAt = new Date().toISOString()
results.passed = results.checks.filter((c) => c.ok).length
results.failed = results.checks.filter((c) => !c.ok).length
fs.writeFileSync(`${OUT}/simulation-results.json`, JSON.stringify(results, null, 2), 'utf8')
console.log(`RESULT ${results.passed} passed, ${results.failed} failed`)
if (results.failed) process.exitCode = 1