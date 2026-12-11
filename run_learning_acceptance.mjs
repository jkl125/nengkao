import { chromium } from 'playwright-core'
import fs from 'node:fs'
import { execFileSync } from 'node:child_process'

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://localhost:5173/'
const OUT = 'docs/screenshots'
const ROOT = process.cwd()
fs.mkdirSync(OUT, { recursive: true })

const browser = await chromium.launch({ executablePath: CHROME, headless: true })
const results = { startedAt: new Date().toISOString() }

function materialPanel(page) {
  return page.locator('section.card').filter({ hasText: '导入考试材料' }).first()
}
function coursePanel(page) {
  return page.locator('section.card').filter({ hasText: '课程 · 考试 · 共享' }).first()
}
function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms))
}

async function newGuest(name) {
  const ctx = await browser.newContext({ viewport: { width: 420, height: 900 }, deviceScaleFactor: 2 })
  const page = await ctx.newPage()
  page.setDefaultTimeout(25000)
  await page.goto(URL, { waitUntil: 'networkidle' })
  await page.waitForTimeout(2000)
  await page.evaluate((n) => { window.__guest = n }, name)
  return { ctx, page, name }
}

async function api(page, path, opts) {
  return page.evaluate(async ({ path, opts }) => {
    const r = await fetch(path, { credentials: 'include', ...(opts || {}) })
    let body = null
    try { body = await r.json() } catch { /* ignore */ }
    return { status: r.status, body }
  }, { path, opts })
}

async function upload(page, filePath, mode) {
  const p = materialPanel(page)
  await p.locator('select').first().selectOption(mode)
  await p.locator('input[type=file]').setInputFiles(filePath)
  const name = filePath.split(/[\\/]/).pop()
  for (let i = 0; i < 300; i++) {
    await page.waitForTimeout(1000)
    const uploadError = p.locator(':scope > .feedback.err')
    if (await uploadError.count()) {
      return { ok: false, filename: name, error: await uploadError.first().innerText() }
    }
    const meta = (await p.locator('.mat-meta').count()) ? await p.locator('.mat-meta').first().innerText() : ''
    const nodes = await p.locator('.knode').count()
    if (meta.includes(name) && nodes > 0) return { ok: true, filename: name }
  }
  return { ok: false, filename: name, error: '等待上传超时' }
}

async function currentMaterial(page) {
  const r = await api(page, '/api/materials')
  return (r.body?.materials || []).find((m) => m.is_current) || null
}

async function materialState(page, mid) {
  return api(page, `/api/materials/${mid}/state`)
}

async function selectMaterialTab(page, filename) {
  const p = materialPanel(page)
  await p.locator('.mat-tab').filter({ hasText: filename }).first().click()
  await page.waitForTimeout(1200)
}

async function selectNode(page, title, where = 'material') {
  const p = where === 'course' ? coursePanel(page) : materialPanel(page)
  await p.locator('.knode').filter({ hasText: title }).first().click()
  await page.waitForTimeout(800)
  return p
}

function practiceArea(page, where = 'material') {
  return where === 'course'
    ? coursePanel(page).locator('#course-practice .practice-box').first()
    : materialPanel(page).locator('.node-detail .practice-box').first()
}

async function questionList(page, mid, nid) {
  const r = await api(page, `/api/materials/${mid}/nodes/${nid}/questions`)
  return r.body?.questions || []
}

async function generatePractice(page, mid, nid, where = 'material') {
  const area = practiceArea(page, where)
  await area.scrollIntoViewIfNeeded()
  const before = (await questionList(page, mid, nid)).length
  const ai = area.getByRole('button', { name: 'AI 出题' })
  const again = area.getByRole('button', { name: '换一题' })
  if (await ai.count() && await ai.isEnabled()) {
    await ai.click()
  } else if (await again.count() && await again.isEnabled()) {
    await again.click()
  } else {
    return { error: '未找到出题按钮' }
  }
  await page.waitForTimeout(1500)
  for (let i = 0; i < 150; i++) {
    const qs = await questionList(page, mid, nid)
    if (qs.length > before) return { question: qs[0], all: qs }
    const err = area.locator('.feedback.err')
    if (await err.count()) {
      const msg = await err.first().innerText()
      const retry = area.getByRole('button', { name: '重试' })
      if (await retry.count()) {
        await retry.first().click()
        await page.waitForTimeout(1500)
        continue
      }
      return { error: msg }
    }
    await page.waitForTimeout(2000)
  }
  return { error: '出题等待超时' }
}

function dbCorrect(qid) {
  const code = "import sqlite3,sys; c=sqlite3.connect('backend/nengkao_dev.db'); r=c.execute('select correct_index from generated_questions where id=?',(sys.argv[1],)).fetchone(); print(r[0] if r else -1)"
  const out = execFileSync('python', ['-c', code, qid], { cwd: ROOT, encoding: 'utf8' })
  return Number(out.trim())
}

async function answerPractice(page, area, mid, nid, index) {
  await area.locator('.option').nth(index).click()
  await area.getByRole('button', { name: '提交答案' }).click()
  await page.waitForTimeout(1200)
  const qs = await questionList(page, mid, nid)
  const answered = qs.find((q) => q.answered) || qs[0] || null
  let feedback = ''
  const fb = area.locator('.feedback')
  if (await fb.count()) feedback = await fb.first().innerText()
  return { answered, feedback }
}

function nodeOf(stateBody, nodeId) {
  return (stateBody?.nodes || []).find((n) => n.id === nodeId) || null
}
function planForNode(stateBody, nodeId, title) {
  const p = stateBody?.plan || { fitted: [], deferred: [], exempted: [] }
  const fitted = (p.fitted || []).find((t) => t.nodeId === nodeId)
  const deferred = (p.deferred || []).find((t) => t.nodeId === nodeId)
  return {
    fitted: fitted || null,
    deferred: deferred || null,
    exempted: (p.exempted || []).find((e) => e.pointName === title) || null,
    note: p.note || null,
    budget: p.budget,
  }
}
async function screenshot(page, name) {
  await page.screenshot({ path: `${OUT}/${name}`, fullPage: true })
}

async function shareToCourse(page, courseName) {
  const p = materialPanel(page)
  const box = p.locator('.share-box')
  await box.scrollIntoViewIfNeeded()
  const select = box.locator('select')
  if (await select.count()) await select.selectOption({ label: courseName })
  await box.getByRole('button', { name: '提交共享' }).click()
  await page.waitForTimeout(700)
  const confirm = box.getByRole('button', { name: '确认共享（演示审核）' })
  if (await confirm.count()) await confirm.click()
  await page.waitForTimeout(900)
  return await box.locator('.share-badge').innerText()
}

async function courseInfo(page, courseName) {
  const list = await api(page, '/api/courses')
  const course = (list.body?.courses || []).find((c) => c.name === courseName)
  if (!course) return null
  const detail = await api(page, `/api/courses/${course.id}`)
  return { course, detail: detail.body }
}

async function setupCourse(page, examName, courseName) {
  const cp = coursePanel(page)
  await cp.scrollIntoViewIfNeeded()
  const exams = await api(page, '/api/exams')
  const exam = (exams.body?.exams || []).find((e) => e.name === examName)
  if (!exam) return { error: `未找到考试 ${examName}` }
  await cp.locator('.exam-toolbar select').first().selectOption(exam.id)
  await page.waitForTimeout(800)
  await cp.locator('.date-input').fill('2026-12-31')
  await cp.locator('.minute-input').fill('60')
  await cp.getByRole('button', { name: '使用此考试' }).click()
  await page.waitForTimeout(1500)
  await cp.locator('.course-tab').filter({ hasText: courseName }).first().click()
  await page.waitForTimeout(1200)
  const refresh = cp.getByRole('button', { name: '刷新共享内容' })
  if (await refresh.count()) {
    await refresh.click()
    await page.waitForTimeout(1200)
  }
  return { ok: true, exam }
}

async function selectCourseNode(page, title) {
  const cp = coursePanel(page)
  await cp.locator('.knode').filter({ hasText: title }).first().click()
  await page.waitForTimeout(800)
  return cp
}

function newCourseNode(courseBody, excludeTitle) {
  return (courseBody?.nodes || []).find((n) => !n.legacy_point_id && n.title !== excludeTitle) || null
}

async function main() {
  const A = await newGuest('A')
  results.stage1 = {}
  results.differentSubject = {}
  results.sharing = {}
  results.regression = {}

  // --- Stage 1: biology D ---
  const dPath = `${ROOT}/docs/materials/D_蒸腾作用_自编示例.pdf`
  const upD = await upload(A.page, dPath, 'maas')
  results.stage1.upload = upD
  let midD = null, nodeD = null, qD1 = null, qD2 = null
  if (upD.ok) {
    const cur = await currentMaterial(A.page)
    midD = cur?.id
    const st = await materialState(A.page, midD)
    nodeD = (st.body?.nodes || []).find((n) => !n.legacy_point_id) || st.body?.nodes?.[0] || null
    if (nodeD) {
      await selectNode(A.page, nodeD.title, 'material')
      const gen1 = await generatePractice(A.page, midD, nodeD.id, 'material')
      qD1 = gen1.question || null
      if (qD1) {
        const ci1 = dbCorrect(qD1.id)
        const wrongIndex = (ci1 + 1) % 4
        const area = practiceArea(A.page, 'material')
        const ans1 = await answerPractice(A.page, area, midD, nodeD.id, wrongIndex)
        await A.page.waitForTimeout(500)
        const st1 = await materialState(A.page, midD)
        const n1 = nodeOf(st1.body, nodeD.id)
        results.stage1.wrong = {
          questionId: qD1.id,
          correctIndex: ci1,
          selectedIndex: wrongIndex,
          answer: ans1.answered,
          feedback: ans1.feedback,
          status: n1?.status,
          evidence: n1?.evidence,
          plan: planForNode(st1.body, nodeD.id, nodeD.title),
        }
        await screenshot(A.page, 'learning-stage1-wrong.png')
      }

      const gen2 = await generatePractice(A.page, midD, nodeD.id, 'material')
      qD2 = gen2.question || null
      if (qD2) {
        const ci2 = dbCorrect(qD2.id)
        const area = practiceArea(A.page, 'material')
        const ans2 = await answerPractice(A.page, area, midD, nodeD.id, ci2)
        await A.page.waitForTimeout(500)
        const st2 = await materialState(A.page, midD)
        const n2 = nodeOf(st2.body, nodeD.id)
        results.stage1.right = {
          questionId: qD2.id,
          correctIndex: ci2,
          selectedIndex: ci2,
          answer: ans2.answered,
          feedback: ans2.feedback,
          status: n2?.status,
          evidence: n2?.evidence,
          plan: planForNode(st2.body, nodeD.id, nodeD.title),
        }
        await screenshot(A.page, 'learning-stage1-right.png')
      }

      // refresh persistence
      await A.page.reload({ waitUntil: 'networkidle' })
      await A.page.waitForTimeout(1800)
      await selectMaterialTab(A.page, 'D_蒸腾作用_自编示例.pdf')
      await selectNode(A.page, nodeD.title, 'material')
      await A.page.waitForTimeout(1200)
      const areaAfterReload = practiceArea(A.page, 'material')
      const reloadFeedback = (await areaAfterReload.locator('.feedback').count())
        ? await areaAfterReload.locator('.feedback').first().innerText()
        : ''
      const reloadQuestions = await questionList(A.page, midD, nodeD.id)
      results.stage1.reload = {
        feedback: reloadFeedback,
        questions: reloadQuestions.length,
        answered: reloadQuestions.filter((q) => q.answered).length,
        preserved: reloadQuestions.some((q) => q.id === qD2?.id && q.answered),
      }
      await screenshot(A.page, 'learning-stage1-reload.png')
    }
  }

  // --- Different subject: history E ---
  const ePath = `${ROOT}/docs/materials/E_中国近代史_自编示例.pdf`
  const upE = await upload(A.page, ePath, 'maas')
  results.differentSubject.upload = upE
  let midE = null, nodeE = null
  if (upE.ok) {
    const cur = await currentMaterial(A.page)
    midE = cur?.id
    const st = await materialState(A.page, midE)
    nodeE = (st.body?.nodes || []).find((n) => !n.legacy_point_id) || null
    if (nodeE) {
      await selectNode(A.page, nodeE.title, 'material')
      const gen = await generatePractice(A.page, midE, nodeE.id, 'material')
      if (gen.question) {
        const ci = dbCorrect(gen.question.id)
        const area = practiceArea(A.page, 'material')
        const ans = await answerPractice(A.page, area, midE, nodeE.id, ci)
        const st2 = await materialState(A.page, midE)
        results.differentSubject.result = {
          filename: upE.filename,
          nodeTitle: nodeE.title,
          nodeCount: st.body?.nodes?.length,
          questionId: gen.question.id,
          answer: ans.answered,
          status: nodeOf(st2.body, nodeE.id)?.status,
        }
        await screenshot(A.page, 'learning-history-question.png')
      } else {
        results.differentSubject.generateError = gen.error
      }
    }
  }

  // --- Shared course: math F ---
  const fPath = `${ROOT}/docs/materials/F_高等数学_导数与极限_自编示例.pdf`
  const upF = await upload(A.page, fPath, 'maas')
  results.sharing.uploadF = upF
  let midF = null
  if (upF.ok) {
    const cur = await currentMaterial(A.page)
    midF = cur?.id
    results.sharing.shareStatus = await shareToCourse(A.page, '高等数学')
    const setup = await setupCourse(A.page, '考研数学', '高等数学')
    results.sharing.setupA = setup
    if (setup.ok) {
      const ci = await courseInfo(A.page, '高等数学')
      const sharedNodes = (ci?.detail?.nodes || []).filter((n) => !n.legacy_point_id)
      const aNode = sharedNodes[0] || null
      results.sharing.courseA_before = {
        materials: ci?.detail?.materials?.map((m) => m.filename),
        nodeTitles: sharedNodes.map((n) => n.title),
      }
      if (aNode) {
        await selectCourseNode(A.page, aNode.title)
        const gen = await generatePractice(A.page, aNode.material_id, aNode.id, 'course')
        if (gen.question) {
          const correct = dbCorrect(gen.question.id)
          const area = practiceArea(A.page, 'course')
          await answerPractice(A.page, area, aNode.material_id, aNode.id, correct)
          const after = await courseInfo(A.page, '高等数学')
          const status = (after?.detail?.nodes || []).find((n) => n.id === aNode.id)?.status
          results.sharing.A_answer = { node: aNode.title, questionId: gen.question.id, status }
          await screenshot(A.page, 'learning-shared-course-A.png')
        } else {
          results.sharing.A_generateError = gen.error
        }
      }
    }
  }

  // --- Guest B: same course, independent state ---
  const B = await newGuest('B')
  const setupB = await setupCourse(B.page, '考研数学', '高等数学')
  results.sharing.setupB = setupB
  if (setupB.ok) {
    const cb = await courseInfo(B.page, '高等数学')
    const nodesB = (cb?.detail?.nodes || []).filter((n) => !n.legacy_point_id)
    results.sharing.courseB = {
      materials: cb?.detail?.materials?.map((m) => m.filename),
      nodeTitles: nodesB.map((n) => n.title),
    }
    const bNode = newCourseNode(cb?.detail, results.sharing.A_answer?.node) || nodesB[0] || null
    if (bNode) {
      try {
        await selectCourseNode(B.page, bNode.title)
        const gen = await generatePractice(B.page, bNode.material_id, bNode.id, 'course')
        if (gen.question) {
          const correct = dbCorrect(gen.question.id)
          const area = practiceArea(B.page, 'course')
          await answerPractice(B.page, area, bNode.material_id, bNode.id, correct)
          const cbAfter = await courseInfo(B.page, '高等数学')
          results.sharing.B_answer = {
            node: bNode.title,
            questionId: gen.question.id,
            status: (cbAfter?.detail?.nodes || []).find((n) => n.id === bNode.id)?.status,
          }
          await screenshot(B.page, 'learning-shared-course-B.png')
        } else {
          results.sharing.B_generateError = gen.error
        }
      } catch (e) {
        results.sharing.B_error = String(e?.message || e)
      }
    }
    const ca = await courseInfo(A.page, '高等数学')
    const cb2 = await courseInfo(B.page, '高等数学')
    const nodeA = results.sharing.A_answer?.node
    const nodeB = results.sharing.B_answer?.node
    results.sharing.compare = {
      sameNodeTitles: JSON.stringify((ca?.detail?.nodes || []).map((n) => n.title)) === JSON.stringify((cb2?.detail?.nodes || []).map((n) => n.title)),
      A_materials: ca?.detail?.materials?.map((m) => m.filename),
      B_materials: cb2?.detail?.materials?.map((m) => m.filename),
      A_node_answered_by_A: (ca?.detail?.nodes || []).find((n) => n.title === nodeA)?.status,
      B_node_answered_by_A: (cb2?.detail?.nodes || []).find((n) => n.title === nodeA)?.status,
      A_node_answered_by_B: (ca?.detail?.nodes || []).find((n) => n.title === nodeB)?.status,
      B_node_answered_by_B: (cb2?.detail?.nodes || []).find((n) => n.title === nodeB)?.status,
      A_plan_exempted: ca?.detail?.plan?.exempted?.map((e) => e.pointName),
      B_plan_exempted: cb2?.detail?.plan?.exempted?.map((e) => e.pointName),
      personalE_in_A: (ca?.detail?.materials || []).some((m) => String(m.filename).startsWith('E_')),
      personalD_in_B: (cb2?.detail?.materials || []).some((m) => String(m.filename).startsWith('D_')),
    }
  }

  // --- Save A session for backend-restart check ---
  await A.ctx.storageState({ path: '.tmp_guestA_state.json' })
  results.ids = { midD, nodeD: nodeD?.id, midE, nodeE: nodeE?.id, midF }

  // --- Regression: legacy example + sample A provenance (guest C) ---
  const C = await newGuest('C')
  const bodyBefore = await C.page.locator('body').innerText()
  results.regression.legacyExample = bodyBefore.includes('一次函数诊断地图') && bodyBefore.includes('诊断题')
  await screenshot(C.page, 'learning-regression-legacy.png')
  const upSample = await upload(C.page, `${ROOT}/docs/materials/A_由两点求一次函数式.pdf`, 'sample')
  results.regression.sampleUpload = upSample
  if (upSample.ok) {
    const p = materialPanel(C.page)
    const node = p.locator('.knode').first()
    await node.click()
    await C.page.waitForTimeout(500)
    const quote = await p.locator('.node-detail .quote').innerText()
    await p.locator('.node-detail .link-btn').first().click()
    await C.page.waitForTimeout(500)
    const pageText = await p.locator('.page-text pre').innerText()
    results.regression.sampleProvenance = {
      quote,
      pageTextLength: pageText.length,
      hasPageText: pageText.length > 0,
    }
    await screenshot(C.page, 'learning-regression-sample.png')
  }

  results.finishedAt = new Date().toISOString()
  fs.writeFileSync(`${OUT}/learning-acceptance-results.json`, JSON.stringify(results, null, 2), 'utf8')
  console.log(JSON.stringify(results, null, 2))
  await browser.close()
}

main().catch((e) => {
  results.fatal = String(e?.stack || e)
  fs.writeFileSync(`${OUT}/learning-acceptance-results.json`, JSON.stringify(results, null, 2), 'utf8')
  console.error(results.fatal)
  browser.close().catch(() => {})
  process.exit(1)
})