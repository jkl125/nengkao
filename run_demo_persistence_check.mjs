import { chromium } from 'playwright-core'
import fs from 'node:fs'

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://localhost:5173/'
const ev = JSON.parse(fs.readFileSync('docs/screenshots/demo-evidence.json', 'utf8'))
const ids = ev.ids
const out = { startedAt: new Date().toISOString(), checks: [] }
function check(name, ok, detail = '') {
  out.checks.push({ name, ok: Boolean(ok), detail })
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
const browser = await chromium.launch({ executablePath: CHROME, headless: true })
const actx = await browser.newContext({ viewport: { width: 1280, height: 900 }, storageState: '.tmp_demo_A_state.json' })
const page = await actx.newPage()
page.setDefaultTimeout(120000)
await page.goto(URL, { waitUntil: 'networkidle' })
await page.waitForTimeout(1800)

const exams = (await api(page, '/api/exams')).body
const mathExam = exams.exams.find((e) => e.id === ids.mathExam)
check('重启后个人高数考试保留', Boolean(mathExam))
check('重启后考试日期/时间保留', mathExam?.settings?.exam_date === '2027-06-30' && mathExam?.settings?.daily_minutes === 45)
const state = (await api(page, `/api/materials/${ids.mathMaterial}/state`)).body
check('重启后材料与考点保留', state.material.id === ids.mathMaterial && state.nodes.length >= 3)
const node = state.nodes.find((n) => n.id === ids.mathNode)
check('重启后考点学习状态保留', node?.status === 'mastering', node?.status)
check('重启后材料共享状态保留', state.share?.status === 'confirmed', state.share?.status)
const mistakes = (await api(page, '/api/mistakes')).body
check('重启后错题解决状态保留', mistakes.total === 0 && mistakes.resolved_total >= 1, `${mistakes.total}/${mistakes.resolved_total}`)
const assistant = (await api(page, `/api/materials/${ids.mathMaterial}/nodes/${ids.mathNode}/assistant`)).body
check('重启后助手历史保留', (assistant.messages || []).length >= 2, String((assistant.messages || []).length))
const course = (await api(page, `/api/courses/${ids.demoMathCourse}`)).body
check('重启后演示·高数课程只含高数材料', course.materials.every((m) => m.id === ids.mathMaterial) && course.nodes.every((n) => n.material_id === ids.mathMaterial))

// 出题去重修复验证
const q1 = (await api(page, `/api/materials/${ids.mathMaterial}/nodes/${ids.mathNode}/questions`, { method: 'POST' })).body.question
const q2 = (await api(page, `/api/materials/${ids.mathMaterial}/nodes/${ids.mathNode}/questions`, { method: 'POST' })).body.question
check('换一题生成不同题干', Boolean(q1?.id && q2?.id) && q1.stem !== q2.stem, `${q1?.stem || ''} || ${q2?.stem || ''}`)
await page.reload({ waitUntil: 'networkidle' })
await page.waitForTimeout(1600)
await page.screenshot({ path: 'docs/screenshots/demo-after-restart.png', fullPage: true })

const cctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, storageState: '.tmp_demo_C_state.json' })
const pageC = await cctx.newPage()
pageC.setDefaultTimeout(120000)
await pageC.goto(URL, { waitUntil: 'networkidle' })
await pageC.waitForTimeout(1400)
const mathC = (await api(pageC, `/api/courses/${ids.demoMathCourse}`)).body
const bioC = (await api(pageC, `/api/courses/${ids.demoBioCourse}`)).body
const mathTitleA = ev.materials.math.nodes.map((n) => n.title)
const bioTitleA = ev.materials.bio.nodes.map((n) => n.title)
check('重启后访客仍看到一致高数节点', JSON.stringify(mathC.nodes.map((n) => n.title)) === JSON.stringify(mathTitleA))
check('重启后访客仍看到一致生物节点', JSON.stringify(bioC.nodes.map((n) => n.title)) === JSON.stringify(bioTitleA))
const cMathNode = mathC.nodes.find((n) => n.id === ids.mathNode)
const cBioNode = bioC.nodes.find((n) => n.id === ids.bioNode)
check('重启后访客个人状态仍独立', cMathNode?.status === 'untested' && cBioNode?.status === 'untested', `${cMathNode?.status}/${cBioNode?.status}`)

await actx.close()
await cctx.close()
await browser.close()
out.finishedAt = new Date().toISOString()
out.passed = out.checks.filter((x) => x.ok).length
out.failed = out.checks.filter((x) => !x.ok).length
out.questionDedupExample = { first: q1?.stem, second: q2?.stem }
fs.writeFileSync('docs/screenshots/demo-persistence-results.json', JSON.stringify(out, null, 2), 'utf8')
console.log(`RESULT ${out.passed} passed, ${out.failed} failed`)
if (out.failed) process.exitCode = 1