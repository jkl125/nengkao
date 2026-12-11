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
  page.setDefaultTimeout(90000)
  await page.goto(URL, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1200)
  await page.evaluate(() => fetch('/api/session', { method: 'POST', credentials: 'include' }))
  return { ctx, page }
}

async function waitMaterial(page, prefix, minCount) {
  for (let i = 0; i < 150; i += 1) {
    const data = await api(page, '/api/materials')
    const mats = data.body.materials || []
    const found = mats.find((m) => m.filename.startsWith(prefix))
    if (found && mats.length >= minCount) return found
    await page.waitForTimeout(1500)
  }
  throw new Error(`material ${prefix} not found in 150s`)
}

async function uploadReal(page, panel, file, expectedCount, prefix) {
  await panel.locator('select.mode-select').first().selectOption('maas')
  await panel.locator('input.file-input').setInputFiles(file)
  const mat = await waitMaterial(page, prefix, expectedCount)
  await page.waitForTimeout(1000)
  await panel.locator('.kg-node').first().waitFor({ state: 'visible', timeout: 120000 })
  return mat
}

const a = await freshPage(1280, 900)
const page = a.page
const matPanel = page.locator('section.card').filter({ hasText: '导入考试材料' }).first()
const examPanel = page.locator('section.card').filter({ hasText: '课程 · 考试 · 共享' }).first()

// 1) 真实生物材料：考点、关系、出处
const bioMat = await uploadReal(page, matPanel, 'docs/materials/D_蒸腾作用_自编示例.pdf', 1, 'D_')
const stateD = (await api(page, `/api/materials/${bioMat.id}/state`)).body
check('生物材料真实考点数量 > 0', stateD.nodes.length > 0, String(stateD.nodes.length))
check('生物材料地图使用真实节点', (await matPanel.locator('.kg-node').count()) === stateD.nodes.length)
const bioTitles = stateD.nodes.map((n) => n.title)
check('生物地图不混入一次函数固定节点',
  !bioTitles.some((t) => /斜率|截距|一次函数|读坐标/.test(t)), bioTitles.join('、'))
check('生物节点带页码与原文依据',
  stateD.nodes.every((n) => n.page_no && n.evidence_quote && n.evidence_verified))
check('生物材料存在先修关系或明确无关系提示',
  stateD.edges.length > 0 || (await matPanel.locator('.kg-note').innerText()).includes('没有先修关系'))

const bioNode = stateD.nodes.find((n) => !n.legacy_point_id)
await matPanel.locator('.kg-node').filter({ hasText: bioNode.title }).first().click()
await page.locator('.kg-detail').waitFor({ state: 'visible' })
const bioDetail = await page.locator('.kg-detail').innerText()
check('点击节点显示名称/状态/材料出处/个人作答',
  bioDetail.includes(bioNode.title) && bioDetail.includes('材料出处') && bioDetail.includes('个人作答'))
check('地图节点详情显示真实材料名', bioDetail.includes('D_蒸腾作用'))
check('地图提供练习/原文/助手入口',
  (await page.locator('.kg-detail .kg-actions button').count()) === 3)

// 2) 确认一条 AI 建议关系，地图区分已确认/建议
let confirmedEdges = 0
let suggestedEdges = 0
const suggestedD = stateD.edges.filter((e) => !e.confirmed)
if (suggestedD.length) {
  const row = matPanel.locator('.edge-row').filter({ hasText: '建议关系' }).first()
  await row.locator('button', { hasText: '确认' }).click()
  await page.waitForTimeout(900)
}
const afterConfirm = (await api(page, `/api/materials/${bioMat.id}/state`)).body
confirmedEdges += afterConfirm.edges.filter((e) => e.confirmed).length
suggestedEdges += afterConfirm.edges.filter((e) => !e.confirmed).length
check('确认后地图出现已确认关系样式', (await matPanel.locator('.kg-edge.confirmed').count()) >= 1)

// 3) 从地图进入练习，作答后地图状态同步
await matPanel.locator('.kg-node').filter({ hasText: bioNode.title }).first().click()
await matPanel.locator('.kg-actions').getByText('进入练习', { exact: true }).click()
await page.locator('#node-practice .practice-box').waitFor({ state: 'visible', timeout: 30000 })
check('从地图节点可进入练习区', (await page.locator('#node-practice .practice-stem').count()) <= 1)
const question = (await api(page, `/api/materials/${bioMat.id}/nodes/${bioNode.id}/questions`, { method: 'POST' })).body.question
check('地图练习可生成真实 AI 题目', Boolean(question?.id), bioNode.title)
let wrong = null
for (let i = 0; i < 4; i += 1) {
  const r = await api(page, `/api/questions/${question.id}/answer`, {
    method: 'POST', body: { selectedIndex: i, submissionId: `map-wrong-${i}` }
  })
  if (r.body.correct === false) { wrong = r; break }
}
check('地图练习可产生答错记录', Boolean(wrong))

await page.reload({ waitUntil: 'networkidle' })
await page.waitForTimeout(1400)
await matPanel.locator('.mat-tab', { hasText: 'D_蒸腾作用' }).first().click()
await page.waitForTimeout(1400)
const mapNode = matPanel.locator('.kg-node').filter({ hasText: bioNode.title }).first()
check('答错后地图节点状态同步为待加强',
  (await mapNode.locator('.status-badge').innerText()) === '待加强')
check('地图节点状态样式同步', (await matPanel.locator('.kg-node.status-needs_improvement').count()) >= 1)

// 4) 从地图节点打开学习助手并验证引用
await mapNode.click()
await matPanel.locator('.kg-actions').getByText('学习助手', { exact: true }).click()
await page.locator('#node-assistant .assistant-box').waitFor({ state: 'visible', timeout: 30000 })
const assistant = page.locator('#node-assistant .assistant-box')
await assistant.locator('textarea').fill('蒸腾作用对植物有什么意义？请给出材料原文依据。')
await assistant.getByText('提问', { exact: true }).click()
await assistant.locator('.assistant-msg.from-ai').first().waitFor({ state: 'visible', timeout: 180000 })
check('地图入口可打开学习助手并回答', (await assistant.locator('.assistant-cite').count()) >= 1)
check('助手回答显示页码与原文依据', (await assistant.innerText()).includes('原文依据'))

// 5) 共享生物材料到课程，并创建考试入口
const courses = (await api(page, '/api/courses')).body.courses
const math = courses.find((c) => c.name === '高等数学')
await api(page, `/api/materials/${bioMat.id}/share`, {
  method: 'POST', body: { course_id: math.id, action: 'submit' }
})
await api(page, `/api/materials/${bioMat.id}/share`, {
  method: 'POST', body: { course_id: math.id, action: 'confirm' }
})
const madeExam = await api(page, '/api/exams', {
  method: 'POST',
  body: {
    name: '知识地图验收考试',
    exam_date: '2027-06-30',
    daily_minutes: 45,
    course_ids: [math.id],
    scope_titles: [bioNode.title],
    description: '知识地图验收'
  }
})
check('考试创建成功并可进入课程地图', Boolean(madeExam.body.exams?.find((e) => e.name === '知识地图验收考试')))

// 6) 真实高数材料：考点、关系、出处
const mathMat = await uploadReal(page, matPanel, 'docs/materials/F_高等数学_导数与极限_自编示例.pdf', 2, 'F_')
const stateF = (await api(page, `/api/materials/${mathMat.id}/state`)).body
const mathTitles = stateF.nodes.map((n) => n.title)
check('高数材料真实考点数量 > 0', stateF.nodes.length > 0, String(stateF.nodes.length))
check('高数地图使用真实节点', (await matPanel.locator('.kg-node').count()) === stateF.nodes.length)
check('高数节点包含极限/导数等真实考点',
  mathTitles.some((t) => /极限|导数/.test(t)), mathTitles.join('、'))
check('高数节点带页码与原文依据',
  stateF.nodes.every((n) => n.page_no && n.evidence_quote && n.evidence_verified))
check('生物+高数至少存在一组真实关系', stateD.edges.length + stateF.edges.length > 0)
const mathNode = stateF.nodes.find((n) => !n.legacy_point_id)
await matPanel.locator('.kg-node').filter({ hasText: mathNode.title }).first().click()
const mathDetail = await page.locator('.kg-detail').innerText()
check('高数地图节点显示材料出处与原文', mathDetail.includes('F_高等数学') && mathDetail.includes('材料出处'))

suggestedEdges += stateF.edges.filter((e) => !e.confirmed).length
confirmedEdges += stateF.edges.filter((e) => e.confirmed).length
if (confirmedEdges === 0 && stateF.edges.length) {
  const row = matPanel.locator('.edge-row').filter({ hasText: '建议关系' }).first()
  if (await row.count()) {
    await row.locator('button', { hasText: '确认' }).click()
    await page.waitForTimeout(900)
    confirmedEdges += 1
    suggestedEdges = Math.max(0, suggestedEdges - 1)
  }
}
check('AI 建议关系与已确认关系可区分', confirmedEdges > 0 && suggestedEdges > 0,
  `confirmed=${confirmedEdges}, suggested=${suggestedEdges}`)

// 7) 桌面截图、缩放与拖动
await page.setViewportSize({ width: 1280, height: 900 })
await page.waitForTimeout(500)
await matPanel.locator('.mat-tab', { hasText: 'D_蒸腾作用' }).first().click()
await page.waitForTimeout(1200)
await matPanel.locator('.kg').screenshot({ path: `${OUT}/knowledge-map-desktop.png` })
const beforeZoom = await matPanel.locator('.kg-world').getAttribute('style')
await matPanel.locator('button[title="放大"]').click()
const afterZoom = await matPanel.locator('.kg-world').getAttribute('style')
check('地图支持缩放', beforeZoom !== afterZoom)
const viewport = matPanel.locator('.kg-viewport')
const box = await viewport.boundingBox()
const beforePan = await matPanel.locator('.kg-world').getAttribute('style')
if (box) {
  await page.mouse.move(box.x + 18, box.y + 18)
  await page.mouse.down()
  await page.mouse.move(box.x + 70, box.y + 70, { steps: 5 })
  await page.mouse.up()
}
const afterPan = await matPanel.locator('.kg-world').getAttribute('style')
check('地图支持拖动', beforePan !== afterPan)

// 8) 课程地图与考试入口（材料页仅个人，课程页共享内容）
await page.reload({ waitUntil: 'networkidle' })
await page.waitForTimeout(1800)
await examPanel.locator('.exam-dashboard').waitFor({ state: 'visible', timeout: 30000 })
const dashboard = await examPanel.locator('.exam-dashboard').innerText()
check('考试入口显示关联课程/范围/今日计划/地图/错题',
  dashboard.includes('关联课程') && dashboard.includes('考试范围') && dashboard.includes('今日计划') &&
  (await examPanel.getByText('知识地图', { exact: true }).count()) >= 1 &&
  (await examPanel.getByText('错题回顾', { exact: true }).count()) >= 1)
await examPanel.locator('#course-map .kg-node').first().waitFor({ state: 'visible', timeout: 60000 })
const courseTitles = await examPanel.locator('#course-map .kg-node .kg-node-title').allInnerTexts()
check('课程地图展示共享课程真实节点', courseTitles.length > 0 && courseTitles.some((t) => t.includes(bioNode.title)))
check('课程地图包含生物材料考点', courseTitles.some((t) => t.includes(bioNode.title)))
const courseDetailA = (await api(page, `/api/courses/${math.id}`)).body
const courseBioNodeA = courseDetailA.nodes.find((n) => n.title === bioNode.title)
check('课程地图个人状态为当前用户数据', courseBioNodeA?.status === 'needs_improvement', courseBioNodeA?.status)
await examPanel.locator('#course-map .kg').screenshot({ path: `${OUT}/knowledge-map-course.png` })

// 9) 第二访客：同一课程节点内容一致，个人状态不同
const b = await freshPage(1280, 900)
const pageB = b.page
const examPanelB = pageB.locator('section.card').filter({ hasText: '课程 · 考试 · 共享' }).first()
const courseDetailB = (await api(pageB, `/api/courses/${math.id}`)).body
const titlesA = courseDetailA.nodes.map((n) => n.title)
const titlesB = courseDetailB.nodes.map((n) => n.title)
check('两个访客课程节点内容一致', JSON.stringify(titlesA) === JSON.stringify(titlesB))
const courseBioNodeB = courseDetailB.nodes.find((n) => n.title === bioNode.title)
check('第二访客个人状态独立（未测）', courseBioNodeB?.status === 'untested', courseBioNodeB?.status)
const mathExamB = (await api(pageB, '/api/exams')).body.exams.find((e) => e.name === '高等数学' && e.is_public)
await api(pageB, `/api/exams/${mathExamB.id}/select`, {
  method: 'POST', body: { exam_date: '2027-06-30', daily_minutes: 30 }
})
await pageB.reload({ waitUntil: 'networkidle' })
await pageB.waitForTimeout(1600)
await examPanelB.locator('.course-tab', { hasText: '高等数学' }).first().click()
await pageB.waitForTimeout(1600)
await examPanelB.locator('#course-map .kg-node').first().waitFor({ state: 'visible', timeout: 60000 })
check('第二访客也能查看同一共享课程地图',
  (await examPanelB.locator('#course-map .kg-node').count()) === courseDetailB.nodes.length)
await examPanelB.locator('#course-map .kg').screenshot({ path: `${OUT}/knowledge-map-course-guest.png` })

// 10) 手机视口
await a.page.setViewportSize({ width: 430, height: 900 })
await page.reload({ waitUntil: 'networkidle' })
await page.waitForTimeout(1600)
await matPanel.locator('.mat-tab', { hasText: 'D_蒸腾作用' }).first().click()
await page.waitForTimeout(1200)
const mobileBox = await matPanel.locator('.kg-viewport').boundingBox()
check('手机视口地图宽度适配', Boolean(mobileBox) && mobileBox.width <= 430, String(mobileBox?.width))
await matPanel.locator('.kg').screenshot({ path: `${OUT}/knowledge-map-mobile.png` })
const beforeMobileZoom = await matPanel.locator('.kg-world').getAttribute('style')
await matPanel.locator('button[title="放大"]').click()
const afterMobileZoom = await matPanel.locator('.kg-world').getAttribute('style')
check('手机视口可操作缩放', beforeMobileZoom !== afterMobileZoom)

await a.ctx.close()
await b.ctx.close()
await browser.close()
results.finishedAt = new Date().toISOString()
results.passed = results.checks.filter((c) => c.ok).length
results.failed = results.checks.filter((c) => !c.ok).length
fs.writeFileSync('docs/screenshots/knowledge-map-results.json', JSON.stringify(results, null, 2), 'utf8')
console.log(`RESULT ${results.passed} passed, ${results.failed} failed`)
if (results.failed) process.exitCode = 1