import { chromium } from 'playwright-core'
import fs from 'node:fs'

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://localhost:5173/'
const OUT = 'docs/screenshots'
fs.mkdirSync(OUT, { recursive: true })

const browser = await chromium.launch({ executablePath: CHROME, headless: true })
const results = { startedAt: new Date().toISOString(), checks: [], materials: {}, screenshots: [], ids: {} }

function check(name, ok, detail = '') {
  results.checks.push({ name, ok: Boolean(ok), detail })
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ' :: ' + detail : ''}`)
}
function shot(name) {
  results.screenshots.push(`${OUT}/${name}`)
  return `${OUT}/${name}`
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

async function freshPage(width = 1280, height = 900) {
  const ctx = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: 2 })
  const page = await ctx.newPage()
  page.setDefaultTimeout(120000)
  await page.goto(URL, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1200)
  await page.evaluate(() => fetch('/api/session', { method: 'POST', credentials: 'include' }))
  return { ctx, page }
}

async function waitMaterial(page, prefix, minCount) {
  for (let i = 0; i < 180; i += 1) {
    const data = await api(page, '/api/materials')
    const mats = data.body.materials || []
    const found = mats.find((m) => m.filename.startsWith(prefix))
    if (found && mats.length >= minCount) return found
    await page.waitForTimeout(1200)
  }
  throw new Error(`material ${prefix} not found`)
}

async function uploadReal(page, panel, file, prefix) {
  await panel.locator('select.mode-select').first().selectOption('maas')
  await panel.locator('input.file-input').setInputFiles(file)
  const mat = await waitMaterial(page, prefix, 1)
  await page.waitForTimeout(1200)
  await panel.locator('.kg-node').first().waitFor({ state: 'visible', timeout: 180000 })
  return mat
}

async function createExam(page, examPanel, name, courseName, minutes = 45, scope = '') {
  await examPanel.getByText('新建考试', { exact: true }).click()
  const block = examPanel.locator('.create-exam').last()
  const inputs = block.locator('.create-grid input')
  await inputs.nth(0).fill(name)
  await inputs.nth(1).fill('2027-06-30')
  await inputs.nth(2).fill(String(minutes))
  const labels = block.locator('label.check-label')
  const count = await labels.count()
  for (let i = 0; i < count; i += 1) {
    const input = labels.nth(i).locator('input')
    if (await input.isChecked()) await input.uncheck()
  }
  await block.locator('label.check-label', { hasText: courseName }).locator('input').check()
  if (scope) await block.locator('.scope-input').fill(scope)
  await examPanel.getByText('创建并使用', { exact: true }).click()
  await page.waitForTimeout(1800)
  const exams = (await api(page, '/api/exams')).body.exams
  return exams.find((e) => e.name === name)
}

async function setExamScope(page, examPanel, scope, minutes = 45) {
  await examPanel.getByText('编辑我的考试', { exact: true }).click()
  const block = examPanel.locator('.create-exam').last()
  await block.locator('.scope-input').fill(scope)
  await examPanel.getByText('保存考试信息', { exact: true }).click()
  await page.waitForTimeout(1500)
  return (await api(page, '/api/exams')).body.exams.find((e) => e.scope_titles?.includes(scope))
}

async function selectPublicExam(page, examName, minutes = 30) {
  const exam = (await api(page, '/api/exams')).body.exams.find((e) => e.name === examName && e.is_public)
  await api(page, `/api/exams/${exam.id}/select`, { method: 'POST', body: { exam_date: '2027-06-30', daily_minutes: minutes } })
  await page.reload({ waitUntil: 'networkidle' })
  await page.waitForTimeout(1800)
  return exam
}

const A = await freshPage(1280, 900)
const page = A.page
const matPanel = page.locator('section.card').filter({ hasText: '导入考试材料' }).first()
const examPanel = page.locator('section.card').filter({ hasText: '课程 · 考试 · 共享' }).first()
const mistakes = page.locator('#mistakes')

// A1: 创建个人考试（日期/时间/课程/范围随后补全）
const mathExam = await createExam(page, examPanel, '参赛演示·高数个人考试', '演示·高等数学', 45)
check('浏览器创建个人高数考试', Boolean(mathExam?.id) && mathExam.is_public === false)
check('考试日期与每日时间已保存', mathExam?.settings?.exam_date === '2027-06-30' && mathExam?.settings?.daily_minutes === 45)
await page.screenshot({ path: shot('demo-exam-created.png'), fullPage: true })

// A2: 真实 MaaS 提取高数材料
const mathMat = await uploadReal(page, matPanel, 'docs/materials/F_高等数学_导数与极限_自编示例.pdf', 'F_')
const stateF0 = (await api(page, `/api/materials/${mathMat.id}/state`)).body
check('高数材料真实 MaaS 提取成功', stateF0.material.extraction_method === 'maas' && stateF0.material.is_real_ai === true)

check('高数考点数量 >= 3', stateF0.nodes.length >= 3, String(stateF0.nodes.length))
check('高数关系与原文核验存在', stateF0.edges.length > 0 && stateF0.nodes.every((n) => n.evidence_verified))

// A3: 用实际考点设置考试范围
const practiceNode = stateF0.nodes.find((n) => !n.legacy_point_id && /导数的几何意义/.test(n.title)) || stateF0.nodes.find((n) => !n.legacy_point_id)
const scoped = await setExamScope(page, examPanel, practiceNode.title)
check('考试范围使用真实考点', Boolean(scoped) && scoped.scope_titles.includes(practiceNode.title))
await page.waitForTimeout(800)
await matPanel.locator('.mat-tab', { hasText: 'F_高等数学' }).first().click()
await page.waitForTimeout(1200)
await matPanel.locator('button', { hasText: '适应' }).click()
await page.waitForTimeout(500)

await matPanel.locator('.kg').screenshot({ path: shot('demo-map-desktop.png') })
const mapText = await matPanel.locator('.kg').innerText()
check('地图显示真实考点/关系/原文入口', mapText.includes(practiceNode.title) && mapText.includes('已确认关系') && mapText.includes('AI 建议关系'))

// A4: 从地图进入练习并答错
await matPanel.locator('.kg-node', { hasText: practiceNode.title }).first().click()
await matPanel.locator('.kg-actions').getByText('进入练习', { exact: true }).click()
await page.locator('#node-practice .practice-box').waitFor({ state: 'visible' })
let wrongText = ''
for (let attempt = 0; attempt < 4; attempt += 1) {
  if ((await page.locator('#node-practice .practice-stem').count()) === 0) {
    await page.locator('#node-practice').getByText('AI 出题', { exact: true }).click()
  }
  await page.locator('#node-practice .practice-stem').waitFor({ state: 'visible', timeout: 180000 })
  const options = page.locator('#node-practice .option')
  const optionCount = await options.count()
  if (!optionCount) break
  await options.nth(attempt % optionCount).click()
  await page.locator('#node-practice').getByText('提交答案', { exact: true }).click()
  await page.locator('#node-practice .feedback').waitFor({ state: 'visible', timeout: 120000 })
  wrongText = await page.locator('#node-practice .feedback').innerText()
  if (wrongText.includes('回答错误')) break
  if (attempt < 3) {
    const beforeCount = (await api(page, `/api/materials/${mathMat.id}/nodes/${practiceNode.id}/questions`)).body.questions.length
    await page.locator('#node-practice').getByText('换一题', { exact: true }).click()
    await page.waitForTimeout(700)
    await page.waitForFunction(
      () => !document.querySelector('#node-practice')?.textContent.includes('生成中…'),
      null,
      { timeout: 180000 }
    )
    for (let waitCount = 0; waitCount < 60; waitCount += 1) {
      const now = (await api(page, `/api/materials/${mathMat.id}/nodes/${practiceNode.id}/questions`)).body.questions.length
      if (now > beforeCount) break
      await page.waitForTimeout(1000)
    }
    await page.waitForTimeout(500)
  }
}
check('从地图进入练习并答错', wrongText.includes('回答错误'), wrongText.slice(0, 80))
check('练习展示解析与材料出处', wrongText.includes('解析') && wrongText.includes('出处'))
await page.screenshot({ path: shot('demo-practice-wrong.png'), fullPage: true })

const openMistakes = (await api(page, '/api/mistakes')).body
check('错题记录出现', openMistakes.total >= 1, String(openMistakes.total))
await mistakes.getByText('刷新', { exact: true }).click()
await page.waitForTimeout(1000)
await mistakes.locator('.mistake-item').first().waitFor({ state: 'visible' })
await mistakes.screenshot({ path: shot('demo-mistake-open.png') })

// A5: 原题重做答对，检查状态/计划变化
const mistake = (await api(page, '/api/mistakes')).body.mistakes[0]
const planBefore = (await api(page, `/api/materials/${mathMat.id}/state`)).body.plan
const nodeBefore = stateF0.nodes.find((n) => n.id === practiceNode.id)
await mistakes.getByText('原题重做', { exact: true }).first().click()
await page.locator('#mistake-redo .option').nth(mistake.correct_index).click()
await page.getByText('提交原题答案', { exact: true }).click()
await page.locator('#mistake-redo .feedback.ok').waitFor({ state: 'visible', timeout: 60000 })
const redoText = await page.locator('#mistake-redo').innerText()
check('原题重做答对并进入已解决', redoText.includes('已解决'))
await page.waitForTimeout(1000)
const afterRedo = (await api(page, '/api/mistakes')).body
check('错题解决状态更新', afterRedo.total === 0 && afterRedo.resolved_total >= 1, `${afterRedo.total}/${afterRedo.resolved_total}`)
const stateAfterRedo = (await api(page, `/api/materials/${mathMat.id}/state`)).body
const nodeAfterRedo = stateAfterRedo.nodes.find((n) => n.id === practiceNode.id)
const planAfter = stateAfterRedo.plan
const taskAfter = [...planAfter.fitted, ...planAfter.deferred, ...(planAfter.review_scheduled || [])].find((t) => t.nodeId === practiceNode.id)
check('考点状态随重做更新', nodeBefore.status === 'untested' && nodeAfterRedo.status === 'mastering',
  `${nodeBefore.status} -> ${nodeAfterRedo.status}`)
check('计划随状态更新', Boolean(taskAfter) && taskAfter.status === 'mastering', taskAfter?.status || 'no task')
await page.screenshot({ path: shot('demo-mistake-resolved.png'), fullPage: true })
await page.reload({ waitUntil: 'networkidle' })
await page.waitForTimeout(1600)
await matPanel.locator('.mat-tab', { hasText: 'F_高等数学' }).first().click()
await page.waitForTimeout(1200)
const mapNodeAfter = matPanel.locator('.kg-node', { hasText: practiceNode.title }).first()
check('地图同步显示正在掌握', (await mapNodeAfter.locator('.status-badge').innerText()) === '正在掌握')
await matPanel.locator('.kg').screenshot({ path: shot('demo-map-updated.png') })

// A6: 学习助手真实回答与引用
await mapNodeAfter.click()
await matPanel.locator('.kg-actions').getByText('学习助手', { exact: true }).click()
await page.locator('#node-assistant .assistant-box').waitFor({ state: 'visible' })
const assistant = page.locator('#node-assistant .assistant-box')
await assistant.locator('textarea').fill('导数的几何意义是什么？请给出材料原文依据。')
await assistant.getByText('提问', { exact: true }).click()
await assistant.locator('.assistant-msg.from-ai').first().waitFor({ state: 'visible', timeout: 180000 })
const assistantText = await assistant.innerText()
check('学习助手回答成功', assistantText.includes('原文依据'))
check('学习助手引用页码与原文', (await assistant.locator('.assistant-cite').count()) >= 1)
results.materials.mathAssistant = assistantText
await assistant.screenshot({ path: shot('demo-assistant.png') })

// A7: UI 提交共享并确认演示审核
await matPanel.locator('.share-box select').selectOption({ label: '演示·高等数学' })
await matPanel.getByText('提交共享', { exact: true }).click()
await page.waitForTimeout(1000)
await matPanel.getByText('确认共享（演示审核）', { exact: true }).click()
await page.waitForTimeout(1500)
const shareState = (await api(page, `/api/materials/${mathMat.id}/state`)).body.share
check('材料提交共享并确认', shareState.status === 'confirmed', shareState.status)
await matPanel.locator('.share-box').screenshot({ path: shot('demo-share-confirmed.png') })

// A7b: 为 AI 质量核对补一道不同考点的真实题
const secondMathNode = stateF0.nodes.find((n) => !n.legacy_point_id && n.id !== practiceNode.id)
let secondMathQuestion = null
if (secondMathNode) {
  secondMathQuestion = (await api(page, `/api/materials/${mathMat.id}/nodes/${secondMathNode.id}/questions`, { method: 'POST' })).body.question
  if (secondMathQuestion) {
    await api(page, `/api/questions/${secondMathQuestion.id}/answer`, {
      method: 'POST', body: { selectedIndex: 0, submissionId: 'demo-math-second' }
    })
  }
}
results.materials.mathSecondQuestion = secondMathQuestion
results.ids.mathSecondQuestion = secondMathQuestion?.id || null

// A8: 手机截图
await page.setViewportSize({ width: 430, height: 900 })
await page.reload({ waitUntil: 'networkidle' })
await page.waitForTimeout(1600)
await matPanel.locator('.mat-tab', { hasText: 'F_高等数学' }).first().click()
await page.waitForTimeout(1200)
await matPanel.locator('.kg').screenshot({ path: shot('demo-map-mobile.png') })
const mobileScaleStyle = await matPanel.locator('.kg-world').getAttribute('style')
const mobileScale = Number((mobileScaleStyle.match(/scale\(([\d.]+)\)/) || [])[1] || 0)
const mobileBox = await matPanel.locator('.kg-node').first().boundingBox()
check('手机地图默认可读缩放', mobileScale >= 0.78, String(mobileScale))
check('手机地图节点点击区域足够', Boolean(mobileBox) && mobileBox.width >= 130, String(mobileBox?.width))

// B1: 第二门学科演示（生物），独立考试与材料
const B = await freshPage(1280, 900)
const pageB = B.page
const matPanelB = pageB.locator('section.card').filter({ hasText: '导入考试材料' }).first()
const examPanelB = pageB.locator('section.card').filter({ hasText: '课程 · 考试 · 共享' }).first()
const bioExam = await createExam(pageB, examPanelB, '参赛演示·生物个人考试', '演示·生物', 30)
check('浏览器创建个人生物考试', Boolean(bioExam?.id))
const bioMat = await uploadReal(pageB, matPanelB, 'docs/materials/D_蒸腾作用_自编示例.pdf', 'D_')
const stateD = (await api(pageB, `/api/materials/${bioMat.id}/state`)).body
const bioNode = stateD.nodes.find((n) => !n.legacy_point_id)
const bioScoped = await setExamScope(pageB, examPanelB, bioNode.title, 30)
check('生物考试范围使用真实考点', Boolean(bioScoped))
check('生物材料真实 MaaS 提取', stateD.material.is_real_ai === true && stateD.nodes.length >= 3)
await pageB.waitForTimeout(800)
await matPanelB.locator('button', { hasText: '适应' }).click()
await pageB.waitForTimeout(500)
await matPanelB.locator('.kg').screenshot({ path: shot('demo-bio-map.png') })

// B2: 生物两题与助手，用于 AI 质量核对
const bioQuestions = []
const bioQualityNodes = [bioNode, stateD.nodes.find((n) => !n.legacy_point_id && n.id !== bioNode.id)].filter(Boolean)
for (let i = 0; i < 2; i += 1) {
  const qNode = bioQualityNodes[i % bioQualityNodes.length]
  const q = (await api(pageB, `/api/materials/${bioMat.id}/nodes/${qNode.id}/questions`, { method: 'POST' })).body.question
  bioQuestions.push(q)
  await api(pageB, `/api/questions/${q.id}/answer`, {
    method: 'POST', body: { selectedIndex: i % 4, submissionId: `demo-bio-${i}` }
  })
}
const bioAssistant = (await api(pageB, `/api/materials/${bioMat.id}/nodes/${bioNode.id}/assistant`, {
  method: 'POST', body: { question: '蒸腾作用的意义是什么？请给出材料原文依据。' }
})).body
check('生物题与助手真实生成', bioQuestions.length === 2 && Boolean(bioAssistant.answer?.answer))

// B3: 生物材料共享到演示·生物课程
await matPanelB.locator('.share-box select').selectOption({ label: '演示·生物' })
await matPanelB.getByText('提交共享', { exact: true }).click()
await pageB.waitForTimeout(1000)
await matPanelB.getByText('确认共享（演示审核）', { exact: true }).click()
await pageB.waitForTimeout(1200)
const bioShare = (await api(pageB, `/api/materials/${bioMat.id}/state`)).body.share
check('生物材料共享确认', bioShare.status === 'confirmed', bioShare.status)

// C: 第二访客查看两门共享课程，共享内容一致、个人状态隔离
const C = await freshPage(1280, 900)
const pageC = C.page
const examPanelC = pageC.locator('section.card').filter({ hasText: '课程 · 考试 · 共享' }).first()
const demoMath = (await api(pageC, '/api/courses')).body.courses.find((c) => c.name === '演示·高等数学')
const demoBio = (await api(pageC, '/api/courses')).body.courses.find((c) => c.name === '演示·生物')
const mathCourseA = (await api(page, `/api/courses/${demoMath.id}`)).body
const bioCourseA = (await api(pageB, `/api/courses/${demoBio.id}`)).body
const mathCourseC = (await api(pageC, `/api/courses/${demoMath.id}`)).body
const bioCourseC = (await api(pageC, `/api/courses/${demoBio.id}`)).body
check('演示·高数课程只展示高数材料', mathCourseA.materials.every((m) => m.id === mathMat.id) && mathCourseA.nodes.every((n) => n.material_id === mathMat.id))
check('演示·生物课程只展示生物材料', bioCourseA.materials.every((m) => m.id === bioMat.id) && bioCourseA.nodes.every((n) => n.material_id === bioMat.id))
check('第二访客共享高数内容一致', JSON.stringify(mathCourseC.nodes.map((n) => n.title)) === JSON.stringify(mathCourseA.nodes.map((n) => n.title)))
check('第二访客共享生物内容一致', JSON.stringify(bioCourseC.nodes.map((n) => n.title)) === JSON.stringify(bioCourseA.nodes.map((n) => n.title)))
const cMathNode = mathCourseC.nodes.find((n) => n.title === practiceNode.title)
const cBioNode = bioCourseC.nodes.find((n) => n.title === bioNode.title)
check('第二访客个人状态独立（高数未测）', cMathNode?.status === 'untested', cMathNode?.status)
check('第二访客个人状态独立（生物未测）', cBioNode?.status === 'untested', cBioNode?.status)
await selectPublicExam(pageC, '演示·高等数学', 30)
await examPanelC.locator('#course-map .kg-node').first().waitFor({ state: 'visible', timeout: 60000 })
await examPanelC.locator('#course-map .kg').screenshot({ path: shot('demo-guest-math.png') })
await selectPublicExam(pageC, '演示·生物', 30)
await examPanelC.locator('#course-map .kg-node').first().waitFor({ state: 'visible', timeout: 60000 })
await examPanelC.locator('#course-map .kg').screenshot({ path: shot('demo-guest-bio.png') })

// 保存证据与状态
results.materials.math = {
  id: mathMat.id, filename: mathMat.filename, course: '演示·高等数学',
  nodes: stateAfterRedo.nodes.map((n) => ({ id: n.id, title: n.title, page_no: n.page_no, evidence_quote: n.evidence_quote, evidence_verified: n.evidence_verified, status: n.status })),
  edges: stateAfterRedo.edges.map((e) => ({ from: e.fromTitle, to: e.toTitle, confirmed: e.confirmed })),
  node: practiceNode.title,
  plan: taskAfter || null,
  assistant: assistantText
}
results.materials.bio = {
  id: bioMat.id, filename: bioMat.filename, course: '演示·生物',
  nodes: stateD.nodes.map((n) => ({ id: n.id, title: n.title, page_no: n.page_no, evidence_quote: n.evidence_quote, evidence_verified: n.evidence_verified, status: n.status })),
  edges: stateD.edges.map((e) => ({ from: e.fromTitle, to: e.toTitle, confirmed: e.confirmed })),
  node: bioNode.title,
  questions: bioQuestions.map((q) => ({ id: q.id, stem: q.stem, options: q.options, page_no: q.page_no, evidence_quote: q.evidence_quote })),
  assistant: bioAssistant.answer
}
results.ids = {
  ...results.ids,
  mathMaterial: mathMat.id, bioMaterial: bioMat.id,
  mathNode: practiceNode.id, bioNode: bioNode.id,
  mathExam: mathExam.id, bioExam: bioExam.id,
  demoMathCourse: demoMath.id, demoBioCourse: demoBio.id,
  mathQuestion: mistake.question_id
}
fs.writeFileSync(`${OUT}/demo-evidence.json`, JSON.stringify(results, null, 2), 'utf8')

await A.ctx.storageState({ path: '.tmp_demo_A_state.json' })
await B.ctx.storageState({ path: '.tmp_demo_B_state.json' })
await C.ctx.storageState({ path: '.tmp_demo_C_state.json' })
await A.ctx.close()
await B.ctx.close()
await C.ctx.close()
await browser.close()
results.finishedAt = new Date().toISOString()
results.passed = results.checks.filter((c) => c.ok).length
results.failed = results.checks.filter((c) => !c.ok).length
fs.writeFileSync(`${OUT}/demo-results.json`, JSON.stringify({ ...results, evidence: undefined }, null, 2), 'utf8')
console.log(`RESULT ${results.passed} passed, ${results.failed} failed`)
if (results.failed) process.exitCode = 1