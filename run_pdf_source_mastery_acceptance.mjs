import fs from 'node:fs'
import { chromium } from 'playwright-core'

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://localhost:5173/'
const OUT = 'docs/screenshots'
const FORMULA = 'C:/Users/jkl/Documents/deepseek-harness/default-workspace/harmony/DshPhone/nengkao-differentiation-formulas.pdf'
const CALC = 'C:/Users/jkl/Documents/deepseek-harness/default-workspace/harmony/DshPhone/nengkao-calculus-review.pdf'
fs.mkdirSync(OUT, { recursive: true })

const browser = await chromium.launch({ executablePath: CHROME, headless: true })
const results = { startedAt: new Date().toISOString(), checks: [] }
const suffix = Date.now().toString(36)
const account = { username: `pdf_mastery_${suffix}`, password: `Passw0rd!${suffix}` }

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
async function freshPage(viewport = { width: 1280, height: 900 }) {
  const ctx = await browser.newContext({ viewport })
  const page = await ctx.newPage()
  page.setDefaultTimeout(120000)
  await page.goto(URL, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1400)
  return { ctx, page }
}
async function pageWithToken(token, viewport = { width: 1280, height: 900 }) {
  const ctx = await browser.newContext({ viewport })
  await ctx.addCookies([{ name: 'nengkao_sid', value: token, domain: 'localhost', path: '/' }])
  const page = await ctx.newPage()
  page.setDefaultTimeout(120000)
  await page.goto(URL, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1200)
  return { ctx, page }
}
async function waitMaterial(page, prefix) {
  for (let i = 0; i < 150; i += 1) {
    const mats = (await api(page, '/api/materials')).body.materials || []
    const found = mats.find((m) => m.filename.startsWith(prefix))
    if (found) return found
    await page.waitForTimeout(1000)
  }
  throw new Error(`material ${prefix} not found`)
}
async function uploadWithRetry(page, file, mode, start, end, prefix, attempts = 3) {
  for (let a = 0; a < attempts; a += 1) {
    await uploadViaUi(page, file, mode, start, end)
    for (let i = 0; i < 90; i += 1) {
      const mats = (await api(page, '/api/materials')).body.materials || []
      const found = mats.find((m) => m.filename.startsWith(prefix))
      if (found) return found
      await page.waitForTimeout(1000)
    }
    const errs = await page.locator('.feedback.err').allInnerTexts().catch(() => [])
    console.log(`UPLOAD_ATTEMPT_FAILED ${a + 1} ${prefix} :: ${errs.join(' | ')}`)
    await page.waitForTimeout(2000)
  }
  throw new Error(`material ${prefix} not found after retries`)
}
async function uploadViaUi(page, file, mode, start = null, end = null) {
  const panel = page.locator('section.card').filter({ hasText: '导入考试材料' }).first()
  await panel.locator('select.mode-select').first().selectOption(mode)
  if (start) await panel.locator('input.page-input').nth(0).fill(String(start))
  if (end) await panel.locator('input.page-input').nth(1).fill(String(end))
  await panel.locator('input.file-input').setInputFiles(file)
}
async function selectNodeByIndexAndOpen(page, index) {
  await page.locator('.knode').nth(index).click()
  await page.locator('#node-detail').waitFor({ state: 'visible' })
  await page.locator('#node-detail > .kv .pdf-open').click()
  await page.locator('.pdf-mask').waitFor({ state: 'visible' })
}
async function imgWidth(page) {
  await page
    .waitForFunction(() => {
      const im = document.querySelector('.pdf-img')
      return !!(im && im.complete && im.naturalWidth > 0)
    }, null, { timeout: 30000 })
    .catch(() => {})
  return page.locator('.pdf-img').evaluate((el) => el.naturalWidth).catch(() => 0)
}

const A = await freshPage()
const reg = await api(A.page, '/api/auth/register', {
  method: 'POST',
  body: { username: account.username, password: account.password, migrate_guest: false }
})
check('注册全新账号', reg.status === 200, `status=${reg.status}`)
await A.page.reload({ waitUntil: 'networkidle' })
await A.page.waitForTimeout(1200)

// 上传 GitHub 高数公式表（真实 MaaS，失败自动重试）
const formulaMat = await uploadWithRetry(A.page, FORMULA, 'maas', null, null, 'nengkao-differentiation-formulas')
await A.page.locator('.kg-node').first().waitFor({ state: 'visible', timeout: 120000 })
const formulaState = (await api(A.page, `/api/materials/${formulaMat.id}/state`)).body
check('公式表上传并解析', formulaState.material.page_count === 2, `pages=${formulaState.material.page_count}`)
const formulaNode = formulaState.nodes.find((n) => !n.legacy_point_id) || formulaState.nodes[0]
const formulaIndex = formulaState.nodes.findIndex((n) => n.id === formulaNode.id)
await selectNodeByIndexAndOpen(A.page, formulaIndex)
const formulaModalHead = await A.page.locator('.pdf-modal-head').innerText()
check('公式表打开 PDF 原页并标明物理页码', formulaModalHead.includes(`PDF 第 ${formulaNode.page_no} 页`), formulaModalHead)
check('公式表原页图片可渲染', (await imgWidth(A.page)) > 0, `width=${await imgWidth(A.page)}`)
await A.page.screenshot({ path: `${OUT}/pdf-source-formula-desktop.png`, fullPage: true })
await A.page.locator('.pdf-modal-head .link-btn').click()

// 共享到课程（submit 便于组卷；confirm 稍后做权限验证）
const course = (await api(A.page, '/api/courses')).body.courses.find((c) => c.name === '高等数学')
await api(A.page, `/api/materials/${formulaMat.id}/share`, { method: 'POST', body: { course_id: course.id, action: 'submit' } })

// 掌握度证据：同题多次答对、不同题答对
const nodeId = formulaNode.id
async function generateAndAnswer() {
  let q = null
  for (let attempt = 0; attempt < 3; attempt += 1) {
    q = await api(A.page, `/api/materials/${formulaMat.id}/nodes/${nodeId}/questions`, { method: 'POST' })
    if (q.status === 200 && q.body.question) break
    await A.page.waitForTimeout(2000)
  }
  if (!q || !q.body.question) throw new Error('generate question failed')
  const qid = q.body.question.id
  let correct = -1
  for (let i = 0; i < 4; i += 1) {
    const r = await api(A.page, `/api/questions/${qid}/answer`, { method: 'POST', body: { selectedIndex: i, submissionId: `m-${qid}-${i}` } })
    if (r.body.correct) { correct = i; break }
  }
  return { qid, correct }
}
const q1 = await generateAndAnswer()
for (let k = 0; k < 2; k += 1) {
  await api(A.page, `/api/questions/${q1.qid}/answer`, { method: 'POST', body: { selectedIndex: q1.correct, submissionId: `m-${q1.qid}-redo-${k}` } })
}
const q2 = await generateAndAnswer()
const q3 = await generateAndAnswer()
let ns = (await api(A.page, `/api/materials/${formulaMat.id}/state`)).body.nodes.find((n) => n.id === nodeId)
check('同题重复答对不增加不同题目数', ns.distinct_questions === 3, `distinct=${ns.distinct_questions}`)
check('不同题目答对累计为 3 道→较熟练', ns.distinct_correct === 3 && ns.status === 'proficient', `${ns.distinct_correct}/${ns.status}`)
check('状态依据区分原题重做与不同题目', ns.redo_correct >= 2 && String(ns.evidence).includes('原题重做'), ns.evidence)

await A.page.reload({ waitUntil: 'networkidle' })
await A.page.waitForTimeout(1200)
await A.page.locator('.knode').nth(formulaIndex).click()
await A.page.locator('#node-detail').waitFor({ state: 'visible' })
const evidenceText = await A.page.locator('#node-detail').innerText()
check('节点详情显示不同题目作答/答对/原题重做依据', evidenceText.includes('不同题目作答') && evidenceText.includes('原题重做'))
check('节点详情显示状态规则', evidenceText.includes('不同题目累计答对'))
await A.page.screenshot({ path: `${OUT}/mastery-evidence-desktop.png`, fullPage: true })

// 模拟考试复用已做过的题，不重复增加独立题目数
const beforeReuse = ns.distinct_questions
const sim = (await api(A.page, '/api/simulations', { method: 'POST', body: { course_id: course.id, question_count: 2, duration_minutes: 5, title: '复用题目掌握度卷' } })).body
check('模拟卷复用已生成题目直接准备好', sim.status === 'ready' && sim.question_count === 2, sim.status)
const started = (await api(A.page, `/api/simulations/${sim.id}/start`, { method: 'POST' })).body
await api(A.page, `/api/simulations/${sim.id}/answers`, { method: 'POST', body: { item_id: started.items[0].id, selected_index: 0 } })
const submitted = (await api(A.page, `/api/simulations/${sim.id}/submit`, { method: 'POST' })).body
check('模拟卷交卷成功', submitted.status === 'submitted')
ns = (await api(A.page, `/api/materials/${formulaMat.id}/state`)).body.nodes.find((n) => n.id === nodeId)
check('模拟复用同一题不重复增加独立题目数', ns.distinct_questions === beforeReuse, `${beforeReuse}→${ns.distinct_questions}`)

// 近期再次答错→待加强，计划依据含证据
const q4 = await (async () => {
  let r = null
  for (let attempt = 0; attempt < 3; attempt += 1) {
    r = await api(A.page, `/api/materials/${formulaMat.id}/nodes/${nodeId}/questions`, { method: 'POST' })
    if (r.status === 200 && r.body.question) return r
    await A.page.waitForTimeout(2000)
  }
  return r
})()
if (!q4 || !q4.body.question) throw new Error('generate q4 failed')
const q4id = q4.body.question.id
let wrongIndex = 0
for (let i = 0; i < 4; i += 1) {
  const r = await api(A.page, `/api/questions/${q4id}/answer`, { method: 'POST', body: { selectedIndex: i, submissionId: `m-${q4id}-w-${i}` } })
  if (!r.body.correct) { wrongIndex = i; break }
}
ns = (await api(A.page, `/api/materials/${formulaMat.id}/state`)).body.nodes.find((n) => n.id === nodeId)
check('近期再次答错后状态待加强并保留历史', ns.status === 'needs_improvement' && ns.distinct_correct >= 3, `${ns.status}/${ns.distinct_correct}`)
check('依据说明最近一次答错', String(ns.evidence).includes('最近一次答错'), ns.evidence)
const planState = (await api(A.page, `/api/materials/${formulaMat.id}/state`)).body
const planTask = [...(planState.plan.fitted || []), ...(planState.plan.deferred || [])].find((t) => t.nodeId === nodeId)
check('复习计划任务依据含不同题目证据', Boolean(planTask && String(planTask.reason).includes('不同题目答对')), planTask ? planTask.reason : 'no task')
await A.page.reload({ waitUntil: 'networkidle' })
await A.page.waitForTimeout(1200)
await A.page.locator('.knode').nth(formulaIndex).click()
await A.page.locator('#node-detail').waitFor({ state: 'visible' })
check('待加强状态依据可见', (await A.page.locator('#node-detail').innerText()).includes('最近一次答错'))
await A.page.screenshot({ path: `${OUT}/mastery-needs-improvement-desktop.png`, fullPage: true })

// 权限：他人不可读个人原件；确认共享后可读
const aToken = (await A.ctx.cookies()).find((c) => c.name === 'nengkao_sid')?.value || ''
const B = await freshPage()
check('他人不能读取个人原件', (await api(B.page, `/api/materials/${formulaMat.id}/source`)).status === 404)
check('他人不能读取个人原页', (await api(B.page, `/api/materials/${formulaMat.id}/pages/1/preview.png`)).status === 404)
await api(A.page, `/api/materials/${formulaMat.id}/share`, { method: 'POST', body: { course_id: course.id, action: 'confirm' } })
check('确认共享后他人可读整份原件', (await api(B.page, `/api/materials/${formulaMat.id}/source`)).status === 200)
check('确认共享后他人可读原页', (await api(B.page, `/api/materials/${formulaMat.id}/pages/1/preview.png`)).status === 200)

// 长讲义第 15–17 页：物理页码映射
await A.page.locator('.knode').nth(formulaIndex).click()
const calcMat = await uploadWithRetry(A.page, CALC, 'maas', 15, 17, 'nengkao-calculus-review')
await A.page.locator('.kg-node').first().waitFor({ state: 'visible', timeout: 180000 })
const calcState = (await api(A.page, `/api/materials/${calcMat.id}/state`)).body
check('长讲义保留原 PDF 总页数', calcState.material.page_count >= 17, `pages=${calcState.material.page_count}`)
check('本次处理第 15–17 页', calcState.material.page_start === 15 && calcState.material.page_end === 17, `${calcState.material.page_start}-${calcState.material.page_end}`)
const calcNode = calcState.nodes.find((n) => n.page_no === 16) || calcState.nodes.find((n) => n.page_no >= 15 && n.page_no <= 17)
const calcIndex = calcState.nodes.findIndex((n) => n.id === calcNode.id)
check('长讲义节点页码落在 15–17', Boolean(calcNode && calcNode.page_no >= 15 && calcNode.page_no <= 17), calcNode ? calcNode.page_no : 'none')
await selectNodeByIndexAndOpen(A.page, calcIndex)
const calcHead = await A.page.locator('.pdf-modal-head').innerText()
check('点击引用打开原文件物理第 16 页', calcHead.includes(`PDF 第 ${calcNode.page_no} 页`), calcHead)
check('长讲义原页图片可渲染', (await imgWidth(A.page)) > 0)
const sourceHref = await A.page.locator('.pdf-modal-foot a').getAttribute('href')
check('提供原始 PDF 页锚点', String(sourceHref).includes(`page=${calcNode.page_no}`), String(sourceHref))
await A.page.screenshot({ path: `${OUT}/pdf-source-calculus-page16.png`, fullPage: true })
await A.page.locator('.pdf-modal-head .link-btn').click()

// 手机视口：长讲义原页 + 状态依据
const M = await pageWithToken(aToken, { width: 390, height: 844 })
await M.page.locator('.knode').nth(calcIndex).click()
await M.page.locator('#node-detail').waitFor({ state: 'visible' })
await M.page.locator('#node-detail > .kv .pdf-open').click()
await M.page.locator('.pdf-mask').waitFor({ state: 'visible' })
check('手机端原页预览可渲染', (await imgWidth(M.page)) > 0)
check('手机端标明 PDF 物理页码', (await M.page.locator('.pdf-modal-head').innerText()).includes(`PDF 第 ${calcNode.page_no} 页`))
await M.page.screenshot({ path: `${OUT}/pdf-source-mobile.png`, fullPage: true })
await M.page.locator('.pdf-modal-head .link-btn').click()
await api(M.page, `/api/materials/${formulaMat.id}/activate`, { method: 'POST' })
await M.page.reload({ waitUntil: 'networkidle' })
await M.page.waitForTimeout(1200)
await M.page.locator('.knode').nth(formulaIndex).click()
await M.page.locator('#node-detail').waitFor({ state: 'visible' })
check('手机端显示掌握度依据', (await M.page.locator('#node-detail').innerText()).includes('不同题目作答'))
await M.page.screenshot({ path: `${OUT}/mastery-evidence-mobile.png`, fullPage: true })

// 旧材料缺原件提示与重传
const legacyToken = fs.readFileSync('.tmp_pdf_legacy_token.txt', 'utf8').trim()
const legacyIds = JSON.parse(fs.readFileSync('.tmp_pdf_legacy_ids.json', 'utf8'))
const L = await pageWithToken(legacyToken)
await L.page.locator('.knode').first().click()
await L.page.locator('#node-detail').waitFor({ state: 'visible' })
const legacyState = (await api(L.page, `/api/materials/${legacyIds.mid}/state`)).body
check('旧材料标记原件不可用', legacyState.material.source_available === false)
await L.page.locator('#node-detail > .kv .pdf-open').click()
await L.page.locator('.pdf-mask').waitFor({ state: 'visible' })
await L.page.locator('.pdf-fallback').waitFor({ state: 'visible' })
const fallbackText = await L.page.locator('.pdf-fallback').innerText()
check('旧材料明确提示原件不可用', fallbackText.includes('原件不可用'))
check('旧材料提供重新上传入口', (await L.page.locator('.pdf-reupload input[type=file]').count()) > 0)
await L.page.screenshot({ path: `${OUT}/pdf-source-legacy-missing.png`, fullPage: true })
await L.page.locator('.pdf-reupload input[type=file]').setInputFiles('docs/materials/A_由两点求一次函数式.pdf')
await L.page.locator('.pdf-img').waitFor({ state: 'visible', timeout: 30000 })
check('旧材料重传后原页可查看', (await imgWidth(L.page)) > 0)
await L.page.screenshot({ path: `${OUT}/pdf-source-legacy-restored.png`, fullPage: true })

// 回归：错题重做、模拟卷交卷、单题练习入口
const mistakeCount = await A.page.locator('.mistake-item').count()
check('错题重做入口存在', mistakeCount > 0, `items=${mistakeCount}`)
if (mistakeCount > 0) {
  await A.page.locator('.mistake-item .chip-btn', { hasText: '原题重做' }).first().click()
  await A.page.locator('#mistake-redo').waitFor({ state: 'visible' })
  await A.page.locator('#mistake-redo .option').first().click()
  await A.page.locator('#mistake-redo .primary-btn').click()
  await A.page.locator('#mistake-redo .feedback').waitFor({ state: 'visible', timeout: 60000 })
  check('原题重做提交并返回结果', (await A.page.locator('#mistake-redo .feedback').innerText()).length > 0)
}
const sims = (await api(A.page, '/api/simulations')).body.simulations
check('模拟卷历史保留且可查看结果', sims.some((s) => s.status === 'submitted' && s.score !== null))
const practiceState = (await api(A.page, `/api/materials/${formulaMat.id}/state`)).body
check('单题练习与状态接口仍可用', Array.isArray(practiceState.nodes) && practiceState.nodes.length >= 1)

await A.ctx.close()
await B.ctx.close()
await M.ctx.close()
await L.ctx.close()
await browser.close()
results.finishedAt = new Date().toISOString()
results.passed = results.checks.filter((c) => c.ok).length
results.failed = results.checks.filter((c) => !c.ok).length
fs.writeFileSync(`${OUT}/pdf-source-mastery-results.json`, JSON.stringify(results, null, 2), 'utf8')
console.log(`RESULT ${results.passed} passed, ${results.failed} failed`)
if (results.failed) process.exitCode = 1