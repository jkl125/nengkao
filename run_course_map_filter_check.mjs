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
  throw new Error(`material ${prefix} not found`)
}

async function uploadReal(page, panel, file, expectedCount, prefix) {
  await panel.locator('select.mode-select').first().selectOption('maas')
  await panel.locator('input.file-input').setInputFiles(file)
  const mat = await waitMaterial(page, prefix, expectedCount)
  await page.waitForTimeout(1000)
  await panel.locator('.kg-node').first().waitFor({ state: 'visible', timeout: 120000 })
  return mat
}

async function selectExam(page, examId, minutes = 30) {
  await api(page, `/api/exams/${examId}/select`, {
    method: 'POST',
    body: { exam_date: '2027-06-30', daily_minutes: minutes }
  })
  await page.reload({ waitUntil: 'networkidle' })
  await page.waitForTimeout(1800)
}

const a = await freshPage(1280, 900)
const page = a.page
const matPanel = page.locator('section.card').filter({ hasText: '导入考试材料' }).first()
const examPanel = page.locator('section.card').filter({ hasText: '课程 · 考试 · 共享' }).first()

const courses = (await api(page, '/api/courses')).body.courses
const bioCourse = courses.find((c) => c.name === '生物')
const mathCourse = courses.find((c) => c.name === '高等数学')
check('课程列表包含“生物”和“高等数学”', Boolean(bioCourse && mathCourse))

// 1) 生物材料只共享到“生物”，高数材料只共享到“高等数学”
const bioMat = await uploadReal(page, matPanel, 'docs/materials/D_蒸腾作用_自编示例.pdf', 1, 'D_')
const stateD = (await api(page, `/api/materials/${bioMat.id}/state`)).body
await api(page, `/api/materials/${bioMat.id}/share`, {
  method: 'POST', body: { course_id: bioCourse.id, action: 'submit' }
})
await api(page, `/api/materials/${bioMat.id}/share`, {
  method: 'POST', body: { course_id: bioCourse.id, action: 'confirm' }
})

const mathMat = await uploadReal(page, matPanel, 'docs/materials/F_高等数学_导数与极限_自编示例.pdf', 2, 'F_')
const stateF = (await api(page, `/api/materials/${mathMat.id}/state`)).body
await api(page, `/api/materials/${mathMat.id}/share`, {
  method: 'POST', body: { course_id: mathCourse.id, action: 'submit' }
})
await api(page, `/api/materials/${mathMat.id}/share`, {
  method: 'POST', body: { course_id: mathCourse.id, action: 'confirm' }
})

const bioDetail = (await api(page, `/api/courses/${bioCourse.id}`)).body
const mathDetail = (await api(page, `/api/courses/${mathCourse.id}`)).body

const bioMaterialIds = bioDetail.materials.map((m) => m.id)
const mathMaterialIds = mathDetail.materials.map((m) => m.id)
check('生物课程只包含本次生物材料', bioMaterialIds.includes(bioMat.id) && !bioMaterialIds.includes(mathMat.id))
check('高数课程包含本次高数材料、不包含本次生物材料',
  mathMaterialIds.includes(mathMat.id) && !mathMaterialIds.includes(bioMat.id))
check('生物课程节点全部来自生物材料',
  bioDetail.nodes.length === stateD.nodes.length && bioDetail.nodes.every((n) => n.material_id === bioMat.id))
check('高数课程节点包含高数材料来源', mathDetail.nodes.some((n) => n.material_id === mathMat.id && n.page_text))

const exams = (await api(page, '/api/exams')).body.exams
const bioExam = exams.find((e) => e.name === '生物' && e.is_public)
const mathExam = exams.find((e) => e.name === '高等数学' && e.is_public)
check('存在公共“生物”与“高等数学”考试', Boolean(bioExam && mathExam))

// 2) 生物课程干净地图（桌面）
await selectExam(page, bioExam.id, 30)
await examPanel.locator('#course-map .kg-node').first().waitFor({ state: 'visible', timeout: 60000 })
const bioMapCount = await examPanel.locator('#course-map .kg-node').count()
check('生物课程地图节点数与接口一致', bioMapCount === bioDetail.nodes.length, `${bioMapCount}/${bioDetail.nodes.length}`)
const bioSources = await examPanel.locator('#course-map .kg-source').allInnerTexts()
check('生物地图每个节点显示来源', bioSources.length === bioMapCount && bioSources.every((s) => s.includes('D_蒸腾作用') && s.includes('#')))
const bioTitles = await examPanel.locator('#course-map .kg-node-title').allInnerTexts()
const mathTitles = stateF.nodes.map((n) => n.title)
check('生物课程地图不混入高数节点', !bioTitles.some((t) => mathTitles.includes(t)))
await examPanel.locator('#course-map .kg').screenshot({ path: `${OUT}/course-map-biology-desktop.png` })

// 3) 高数课程按材料筛选，避免同名材料混在一起
await selectExam(page, mathExam.id, 30)
await examPanel.locator('#course-map .kg-node').first().waitFor({ state: 'visible', timeout: 60000 })
const filter = examPanel.locator('#course-map .kg-select')
check('高数课程提供按材料筛选', (await filter.count()) === 1)
await filter.selectOption(mathMat.id)
await page.waitForTimeout(1200)
const filteredCount = await examPanel.locator('#course-map .kg-node').count()
check('按材料筛选只显示所选材料节点', filteredCount === stateF.nodes.length, `${filteredCount}/${stateF.nodes.length}`)
const filteredSources = await examPanel.locator('#course-map .kg-source').allInnerTexts()
const shortMathId = mathMat.id.slice(0, 4)
check('筛选后节点来源指向所选材料', filteredSources.every((s) => s.includes(shortMathId) && s.includes('F_高等数学')))
const filteredTitles = await examPanel.locator('#course-map .kg-node-title').allInnerTexts()
check('筛选后不混入生物/一次函数节点',
  !filteredTitles.some((t) => bioDetail.nodes.some((n) => n.title === t)) &&
  !filteredTitles.some((t) => /斜率|截距/.test(t)))
await examPanel.locator('#course-map .kg').screenshot({ path: `${OUT}/course-map-math-filtered.png` })

// 4) 同名材料/重复标题可通过来源标识区分，且不自动合并
await filter.selectOption('')
await page.waitForTimeout(1200)
const duplicateTitle = (() => {
  const counts = new Map()
  for (const n of mathDetail.nodes) counts.set(n.title, (counts.get(n.title) || 0) + 1)
  return Array.from(counts.entries()).find(([, c]) => c > 1)?.[0] || ''
})()
const duplicateInfo = await examPanel.locator('#course-map .kg-node').evaluateAll((nodes, title) => {
  return nodes
    .filter((n) => n.textContent.includes(title))
    .map((n) => ({
      text: n.textContent,
      source: n.querySelector('.kg-source')?.textContent || ''
    }))
}, duplicateTitle)
check('课程地图存在真实重复标题', duplicateInfo.length >= 2, `${duplicateTitle} x${duplicateInfo.length}`)
check('重复标题显示不同来源标识', new Set(duplicateInfo.map((x) => x.source)).size >= 2)
check('重复标题节点没有被合并', new Set(duplicateInfo.map((x) => x.text)).size === duplicateInfo.length)

// 5) 手机默认缩放与点击区域
await selectExam(page, bioExam.id, 30)
await page.setViewportSize({ width: 430, height: 900 })
await page.reload({ waitUntil: 'networkidle' })
await page.waitForTimeout(1800)
await examPanel.locator('#course-map .kg-node').first().waitFor({ state: 'visible', timeout: 60000 })
const mobileTransform = await examPanel.locator('#course-map .kg-world').getAttribute('style')
const mobileScale = Number((mobileTransform.match(/scale\(([\d.]+)\)/) || [])[1] || 0)
check('手机默认缩放便于阅读（>=0.78）', mobileScale >= 0.78, String(mobileScale))
const firstNodeBox = await examPanel.locator('#course-map .kg-node').first().boundingBox()
check('手机节点点击区域足够大', Boolean(firstNodeBox) && firstNodeBox.width >= 130 && firstNodeBox.height >= 60,
  firstNodeBox ? `${Math.round(firstNodeBox.width)}x${Math.round(firstNodeBox.height)}` : 'none')
await examPanel.locator('#course-map .kg').screenshot({ path: `${OUT}/course-map-biology-mobile.png` })

// 6) 当前用户练习后状态同步；第二访客共享内容一致、状态隔离
const bioNode = stateD.nodes.find((n) => !n.legacy_point_id)
const q = (await api(page, `/api/materials/${bioMat.id}/nodes/${bioNode.id}/questions`, { method: 'POST' })).body.question
for (let i = 0; i < 4; i += 1) {
  const r = await api(page, `/api/questions/${q.id}/answer`, {
    method: 'POST', body: { selectedIndex: i, submissionId: `course-map-wrong-${i}` }
  })
  if (r.body.correct === false) break
}
const bioAfter = (await api(page, `/api/courses/${bioCourse.id}`)).body
const nodeAfter = bioAfter.nodes.find((n) => n.id === bioNode.id)
check('当前用户课程地图状态同步为待加强', nodeAfter?.status === 'needs_improvement', nodeAfter?.status)

const b = await freshPage(1280, 900)
const pageB = b.page
const examPanelB = pageB.locator('section.card').filter({ hasText: '课程 · 考试 · 共享' }).first()
const bioDetailB = (await api(pageB, `/api/courses/${bioCourse.id}`)).body
check('两访客生物课程节点内容一致',
  JSON.stringify(bioAfter.nodes.map((n) => n.title)) === JSON.stringify(bioDetailB.nodes.map((n) => n.title)))
const nodeB = bioDetailB.nodes.find((n) => n.id === bioNode.id)
check('第二访客个人状态独立（未测）', nodeB?.status === 'untested', nodeB?.status)
await selectExam(pageB, bioExam.id, 30)
await examPanelB.locator('#course-map .kg-node').first().waitFor({ state: 'visible', timeout: 60000 })
check('第二访客可查看同一生物课程地图',
  (await examPanelB.locator('#course-map .kg-node').count()) === bioDetailB.nodes.length)
await examPanelB.locator('#course-map .kg').screenshot({ path: `${OUT}/course-map-biology-guest.png` })

await a.ctx.close()
await b.ctx.close()
await browser.close()
results.finishedAt = new Date().toISOString()
results.passed = results.checks.filter((c) => c.ok).length
results.failed = results.checks.filter((c) => !c.ok).length
fs.writeFileSync(`${OUT}/course-map-filter-results.json`, JSON.stringify(results, null, 2), 'utf8')
console.log(`RESULT ${results.passed} passed, ${results.failed} failed`)
if (results.failed) process.exitCode = 1