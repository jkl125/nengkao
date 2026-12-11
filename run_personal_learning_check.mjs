import { chromium } from 'playwright-core'
import fs from 'node:fs'

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://localhost:5173/'
const OUT = 'docs/screenshots'
fs.mkdirSync(OUT, { recursive: true })

const browser = await chromium.launch({ executablePath: CHROME, headless: true })
const results = { startedAt: new Date().toISOString(), checks: [] }

function check(name, ok, detail = '') {
  results.checks.push({ name, ok: Boolean(ok), detail })
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ' :: ' + detail : ''}`)
}


async function freshPage() {
  const ctx = await browser.newContext({ viewport: { width: 430, height: 940 }, deviceScaleFactor: 2 })
  const page = await ctx.newPage()
  page.setDefaultTimeout(60000)
  await page.goto(URL, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1200)
  await page.evaluate(() => fetch('/api/session', { method: 'POST', credentials: 'include' }))
  return { ctx, page }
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

const a = await freshPage()
const page = a.page
const matPanel = page.locator('section.card').filter({ hasText: '导入考试材料' }).first()
const examPanel = page.locator('section.card').filter({ hasText: '课程 · 考试 · 共享' }).first()
const mistakePanel = page.locator('section.card').filter({ hasText: '个人错题回顾' }).first()

// 1) A 新访客导入样例材料（浏览器选择文件）
await matPanel.locator('select.mode-select').first().selectOption('sample')
await matPanel.locator('input.file-input').setInputFiles('docs/materials/A_由两点求一次函数式.pdf')
await matPanel.locator('.material-tabs .mat-tab').first().waitFor({ state: 'visible', timeout: 60000 })
await page.waitForTimeout(800)
const matsA = (await api(page, '/api/materials')).body.materials
const stateA = matsA.find((m) => m.filename.startsWith('A_')) || matsA[0]
check('A 浏览器导入材料成功', Boolean(stateA?.id), stateA?.filename || '')
await page.screenshot({ path: `${OUT}/personal-material-overview.png`, fullPage: true })

// 2) 共享到高等数学，并创建个人考试（每日 60 分钟）
const courses = (await api(page, '/api/courses')).body.courses
const math = courses.find((c) => c.name === '高等数学')
const shared = await api(page, `/api/materials/${stateA.id}/share`, {
  method: 'POST', body: { course_id: math.id, action: 'submit' }
})
const confirmed = await api(page, `/api/materials/${stateA.id}/share`, {
  method: 'POST', body: { course_id: math.id, action: 'confirm' }
})
check('材料共享确认成功', shared.status === 200 && confirmed.status === 200)

const madeExam = await api(page, '/api/exams', {
  method: 'POST',
  body: {
    name: '浏览器个人考试',
    exam_date: '2027-06-30',
    daily_minutes: 60,
    course_ids: [math.id],
    scope_titles: ['由两点求斜率 k'],
    description: '浏览器验收创建'
  }
})
const examA = madeExam.body.exams?.find((e) => e.name === '浏览器个人考试')
check('创建个人考试并可编辑', Boolean(examA?.id) && examA.editable === true && examA.is_public === false)
check('个人考试每日 60 分钟生效', examA?.settings?.daily_minutes === 60)

await page.reload({ waitUntil: 'networkidle' })
await page.waitForTimeout(1400)
await examPanel.locator('.exam-kind.personal').waitFor({ state: 'visible' })
check('考试面板显示“我的考试（可编辑）”', (await examPanel.locator('.exam-kind.personal').innerText()).includes('我的考试'))
await page.screenshot({ path: `${OUT}/personal-exam-editable.png`, fullPage: true })

// 3) 通过 UI 编辑个人考试名称
await examPanel.getByText('编辑我的考试', { exact: true }).click()
const editBox = examPanel.locator('.create-exam').first()
await editBox.locator('input').first().fill('浏览器个人考试（已编辑）')
await examPanel.getByText('保存考试信息', { exact: true }).click()
await page.waitForTimeout(1600)
const examsAfterEdit = (await api(page, '/api/exams')).body.exams
const editedExam = examsAfterEdit.find((e) => e.name === '浏览器个人考试（已编辑）')
check('UI 编辑个人考试名称生效', Boolean(editedExam?.id))

// 4) 选中公共考试时不可编辑
const publicExam = examsAfterEdit.find((e) => e.is_public && e.name === '高等数学')
await examPanel.locator('select.mode-select').first().selectOption(publicExam.id)
await page.waitForTimeout(900)
check('公共考试显示只读', (await examPanel.getByText('编辑我的考试', { exact: true }).count()) === 0)
check('公共考试标记为公共', (await examPanel.locator('.exam-kind.public').count()) === 1)

// 重新选回个人考试
await examPanel.locator('select.mode-select').first().selectOption(editedExam.id)
await page.waitForTimeout(900)

// 5) 差异化计划：A 60 分钟
const detailA = (await api(page, `/api/courses/${math.id}`)).body
check('A 计划预算使用 60 分钟', detailA.plan?.budget === 60, String(detailA.plan?.budget))
check('A 计划带日期与范围提示', String(detailA.plan_note || '').includes('60 分钟'))

// 6) 生成题并答错 → 错题面板出现，状态为待加强
const stateNow = (await api(page, `/api/materials/${stateA.id}/state`)).body
const node = stateNow.nodes.find((n) => !n.legacy_point_id)
const q = (await api(page, `/api/materials/${stateA.id}/nodes/${node.id}/questions`, { method: 'POST' })).body.question
let wrongResp = null
for (let i = 0; i < 4; i += 1) {
  const r = await api(page, `/api/questions/${q.id}/answer`, {
    method: 'POST', body: { selectedIndex: i, submissionId: `browser-wrong-${i}` }
  })
  if (r.body.correct === false) { wrongResp = r; break }
}
check('生成了可作答的 AI 题', Boolean(q?.id), node.title)
check('产生一次答错记录', Boolean(wrongResp) && wrongResp.body.correct === false)

await page.reload({ waitUntil: 'networkidle' })
await page.waitForTimeout(1600)
await mistakePanel.getByText('原题重做', { exact: true }).first().waitFor({ state: 'visible' })
const mistakeText = await mistakePanel.innerText()
check('错题面板显示本人错题', mistakeText.includes(node.title) && mistakeText.includes('你的答案'))
check('错题状态显示待加强', mistakeText.includes('待加强'))
check('同时提供原题重做与相似题练习入口',
  (await mistakePanel.getByText('原题重做', { exact: true }).count()) >= 1 &&
  (await mistakePanel.getByText('相似题练习', { exact: true }).count()) >= 1)
await page.screenshot({ path: `${OUT}/personal-mistakes.png`, fullPage: true })

// 原题重做：答对后应解决该错题并出现“已解决”
const mistakeItem = (await api(page, '/api/mistakes')).body.mistakes[0]
await mistakePanel.getByText('原题重做', { exact: true }).first().click()
await page.locator('#mistake-redo').waitFor({ state: 'visible', timeout: 30000 })
await page.locator('#mistake-redo .option').nth(mistakeItem.correct_index).click()
await page.getByText('提交原题答案', { exact: true }).click()
await page.locator('#mistake-redo .feedback.ok').waitFor({ state: 'visible', timeout: 60000 })
const redoText = await page.locator('#mistake-redo').innerText()
check('原题重做答对后提示已解决', redoText.includes('已解决'))
await mistakePanel.locator('.resolved-item').first().waitFor({ state: 'visible', timeout: 30000 })
check('原题解决后出现已解决记录', (await mistakePanel.locator('.resolved-item').count()) >= 1)
await page.screenshot({ path: `${OUT}/personal-mistake-resolved.png`, fullPage: true })

// 刷新后解决状态仍保持
await page.reload({ waitUntil: 'networkidle' })
await page.waitForTimeout(1600)
await mistakePanel.locator('.resolved-item').first().waitFor({ state: 'visible', timeout: 30000 })
const persistedMistakes = (await api(page, '/api/mistakes')).body
check('刷新后错题解决状态保持', persistedMistakes.total === 0 && persistedMistakes.resolved_total === 1)
check('刷新后页面仍显示已解决区', (await mistakePanel.locator('.resolved-item').count()) >= 1)

// 同一题继续答对两次，累计连续 3 次 → 较熟练
const qid = mistakeItem.question_id
for (let i = 0; i < 2; i += 1) {
  await api(page, `/api/questions/${qid}/answer`, {
    method: 'POST',
    body: { selectedIndex: mistakeItem.correct_index, submissionId: `browser-streak-${i}` }
  })
}
const proficientState = (await api(page, `/api/materials/${stateA.id}/state`)).body
const proficientNode = proficientState.nodes.find((n) => n.id === node.id)
check('连续答对后达到较熟练', proficientNode.status === 'proficient', proficientNode.status)

// 同一考点、状态、每日时间，只改变考试日期，计划应发生变化
const dayString = (d) => {
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}
const nearDate = dayString(new Date(Date.now() + 2 * 86400000))
const farDate = dayString(new Date(Date.now() + 30 * 86400000))
await api(page, `/api/exams/${editedExam.id}`, { method: 'PUT', body: { exam_date: nearDate } })
const nearPlan = (await api(page, `/api/materials/${stateA.id}/state`)).body.plan
await api(page, `/api/exams/${editedExam.id}`, { method: 'PUT', body: { exam_date: farDate } })
const farPlan = (await api(page, `/api/materials/${stateA.id}/state`)).body.plan
const nearTask = nearPlan.fitted.find((t) => t.nodeId === node.id)
const farScheduled = (farPlan.review_scheduled || []).find((t) => t.nodeId === node.id)
check('临近考试把间隔复习提前到今日计划',
  Boolean(nearTask) && nearTask.review === true && nearTask.reviewEarly === true && String(nearTask.reason).includes('提前'))
check('日期较远时未到期复习不占今日预算',
  !farPlan.fitted.some((t) => t.nodeId === node.id) && Boolean(farScheduled) && farScheduled.reviewDue === false)
check('计划显示上次练习与建议复习时间',
  Boolean(nearTask?.lastPracticedAt) && Boolean(nearTask?.nextReviewAt) && String(nearTask?.basis).includes('建议复习'))
check('容量说明随考试日期变化',
  nearPlan.days !== farPlan.days &&
  nearPlan.capacityNote.includes(`距考试约 ${nearPlan.days} 天`) &&
  farPlan.capacityNote.includes(`距考试约 ${farPlan.days} 天`))

// 页面展示临近考试“提前复习”
await api(page, `/api/exams/${editedExam.id}`, { method: 'PUT', body: { exam_date: nearDate } })
await page.reload({ waitUntil: 'networkidle' })
await page.waitForTimeout(1600)
const nearPlanText = await matPanel.innerText()
check('页面展示提前复习与时间依据', nearPlanText.includes('建议复习') && nearPlanText.includes('提前'))
await page.screenshot({ path: `${OUT}/personal-plan-near.png`, fullPage: true })

// 页面展示日期较远“尚未到期、不占预算”
await api(page, `/api/exams/${editedExam.id}`, { method: 'PUT', body: { exam_date: farDate } })
await page.reload({ waitUntil: 'networkidle' })
await page.waitForTimeout(1600)
const farPlanText = await matPanel.innerText()
check('页面展示未到期复习不占预算', farPlanText.includes('尚未到期') && farPlanText.includes('不占用今日预算'))
await page.screenshot({ path: `${OUT}/personal-plan-far.png`, fullPage: true })
await a.ctx.close()

// 7) B 新访客：看不到 A 的个人考试，计划使用默认 15 分钟
const b = await freshPage()
const pageB = b.page
const examsB = (await api(pageB, '/api/exams')).body.exams
check('B 看不到 A 的个人考试', !examsB.some((e) => e.name.startsWith('浏览器个人考试')))
check('B 仍可见公共考试', examsB.some((e) => e.is_public === true))
const detailB = (await api(pageB, `/api/courses/${math.id}`)).body
check('B 计划预算与 A 不同（默认 15）', detailB.plan?.budget === 15, String(detailB.plan?.budget))
const putA = await api(pageB, `/api/exams/${examA.id}`, { method: 'PUT', body: { name: 'B 越权改名' } })
check('B 无法编辑 A 的个人考试', putA.status === 404, String(putA.status))
await b.ctx.close()

// 8) C 新访客：用真实 MaaS 导入生物材料，并在浏览器内完成有依据/无依据提问
const c = await freshPage()
const pageC = c.page
const matPanelC = pageC.locator('section.card').filter({ hasText: '导入考试材料' }).first()
await matPanelC.locator('select.mode-select').first().selectOption('maas')
await matPanelC.locator('input.file-input').setInputFiles('docs/materials/D_蒸腾作用_自编示例.pdf')
await matPanelC.locator('.material-tabs .mat-tab').first().waitFor({ state: 'visible', timeout: 180000 })
await pageC.waitForTimeout(1000)
const matsC = (await api(pageC, '/api/materials')).body.materials
const bioMat = matsC.find((m) => m.filename.startsWith('D_'))
check('C 真实 AI 导入生物材料成功', Boolean(bioMat?.id) && bioMat.is_real_ai === true, bioMat?.filename || '')
const bioState = (await api(pageC, `/api/materials/${bioMat.id}/state`)).body
const bioNode = bioState.nodes.find((n) => !n.legacy_point_id)
await matPanelC.locator('.knode', { hasText: bioNode.title }).first().click()
await pageC.waitForTimeout(900)
const abox = matPanelC.locator('.assistant-box')
await abox.waitFor({ state: 'visible', timeout: 30000 })
const ta = abox.locator('textarea')
await ta.fill('蒸腾作用对这个考点有什么意义？请给出材料原文依据。')
await abox.getByText('提问', { exact: true }).click()
await abox.locator('.assistant-msg.from-ai').first().waitFor({ state: 'visible', timeout: 150000 })
let assistantText = await abox.innerText()
check('浏览器内真实 MaaS 助手回答成功', assistantText.includes('原文依据'))
check('助手回答展示页码与原文引用', (await abox.locator('.assistant-cite').count()) >= 1)
await ta.fill('这篇材料的作者是谁？发表在哪一年？')
await abox.getByText('提问', { exact: true }).waitFor({ state: 'visible', timeout: 30000 })
await abox.getByText('提问', { exact: true }).click()
await abox.locator('.assistant-msg.from-ai').nth(1).waitFor({ state: 'visible', timeout: 150000 })
assistantText = await abox.innerText()
check('助手无依据回答有明确提示', assistantText.includes('材料中没有找到'))
check('助手历史按用户保留', assistantText.includes('助手') && assistantText.includes('我'))
await pageC.screenshot({ path: `${OUT}/personal-assistant-history.png`, fullPage: true })
await c.ctx.close()

await browser.close()
results.finishedAt = new Date().toISOString()
results.passed = results.checks.filter((c) => c.ok).length
results.failed = results.checks.filter((c) => !c.ok).length
fs.writeFileSync('docs/screenshots/personal-learning-results.json', JSON.stringify(results, null, 2), 'utf8')
console.log(`RESULT ${results.passed} passed, ${results.failed} failed`)
if (results.failed) process.exitCode = 1