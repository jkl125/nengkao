import { chromium } from 'playwright-core'
import fs from 'node:fs'

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://localhost:5173/'
const states = {
  a: '.tmp_account_a_state.json',
  b: '.tmp_account_b_state.json',
  c: '.tmp_account_c_state.json'
}
const results = { startedAt: new Date().toISOString(), checks: [] }
function check(name, ok, detail = '') {
  results.checks.push({ name, ok: Boolean(ok), detail })
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ' :: ' + detail : ''}`)
}
async function api(page, path) {
  return page.evaluate(async (path) => {
    const r = await fetch(path, { credentials: 'include' })
    const text = await r.text()
    let body
    try { body = JSON.parse(text) } catch { body = text }
    return { status: r.status, body }
  }, path)
}
const browser = await chromium.launch({ executablePath: CHROME, headless: true })
const ctxA = await browser.newContext({ viewport: { width: 1280, height: 900 }, storageState: states.a })
const pageA = await ctxA.newPage()
await pageA.goto(URL, { waitUntil: 'networkidle' })
await pageA.waitForTimeout(1400)
const aStatus = (await api(pageA, '/api/auth/status')).body
const aMaterials = (await api(pageA, '/api/materials')).body.materials
const aExams = (await api(pageA, '/api/exams')).body.exams
const aCourses = (await api(pageA, '/api/courses')).body.courses
check('重启后账号 A 登录状态保留', aStatus.authenticated === true)
check('重启后 A 的材料保留', aMaterials.length > 0)
check('重启后 A 的个人考试保留', aExams.some((e) => !e.is_public))
const aMat = aMaterials[0]
const aState = (await api(pageA, `/api/materials/${aMat.id}/state`)).body
const aNode = aState.nodes.find((n) => n.questions_count > 0) || aState.nodes[0]
const aAssistant = (await api(pageA, `/api/materials/${aMat.id}/nodes/${aNode.id}/assistant`)).body
check('重启后 A 的助手历史保留', (aAssistant.messages || []).length >= 2)
const aCourse = aCourses.find((c) => c.name === '高等数学')
if (aCourse) {
  const aPlan = (await api(pageA, `/api/courses/${aCourse.id}`)).body
  check('重启后 A 的复习计划可读取', Boolean(aPlan.plan))
}
await pageA.screenshot({ path: 'docs/screenshots/account-after-restart.png', fullPage: true })

const ctxC = await browser.newContext({ viewport: { width: 1280, height: 900 }, storageState: states.c })
const pageC = await ctxC.newPage()
await pageC.goto(URL, { waitUntil: 'networkidle' })
await pageC.waitForTimeout(1400)
const cStatus = (await api(pageC, '/api/auth/status')).body
const cMaterials = (await api(pageC, '/api/materials')).body.materials
const cExams = (await api(pageC, '/api/exams')).body.exams
check('重启后迁移账号 C 登录状态保留', cStatus.authenticated === true)
check('重启后 C 的迁移材料保留', cMaterials.length > 0)
check('重启后 C 的迁移考试保留', cExams.some((e) => e.visibility === 'personal'))

const ctxB = await browser.newContext({ viewport: { width: 1280, height: 900 }, storageState: states.b })
const pageB = await ctxB.newPage()
await pageB.goto(URL, { waitUntil: 'networkidle' })
await pageB.waitForTimeout(1400)
const bStatus = (await api(pageB, '/api/auth/status')).body
const bMaterials = (await api(pageB, '/api/materials')).body.materials
const bExams = (await api(pageB, '/api/exams')).body.exams
check('重启后 B 账号仍隔离个人材料', bStatus.authenticated === true && bMaterials.length === 0)
check('重启后 B 仍可看到公共考试', bExams.some((e) => e.is_public))

await ctxA.close(); await ctxC.close(); await ctxB.close(); await browser.close()
results.finishedAt = new Date().toISOString()
results.passed = results.checks.filter((c) => c.ok).length
results.failed = results.checks.filter((c) => !c.ok).length
fs.writeFileSync('docs/screenshots/account-persistence-results.json', JSON.stringify(results, null, 2), 'utf8')
console.log(`RESULT ${results.passed} passed, ${results.failed} failed`)
if (results.failed) process.exitCode = 1