import { chromium } from 'playwright-core'
import fs from 'node:fs'

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://localhost:5173/'
const OUT = 'docs/screenshots'
const A_FILE = 'docs/materials/A_由两点求一次函数式.pdf'
fs.mkdirSync(OUT, { recursive: true })

const browser = await chromium.launch({ executablePath: CHROME, headless: true })
const results = { startedAt: new Date().toISOString(), checks: [], accounts: {} }
const suffix = Date.now().toString(36)
const accounts = {
  a: { username: `acct_a_${suffix}`, password: `Passw0rd!A${suffix}` },
  b: { username: `acct_b_${suffix}`, password: `Passw0rd!B${suffix}` },
  c: { username: `acct_c_${suffix}`, password: `Passw0rd!C${suffix}` }
}
results.accounts = { a: accounts.a.username, b: accounts.b.username, c: accounts.c.username }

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
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 2 })
  const page = await ctx.newPage()
  page.setDefaultTimeout(90000)
  await page.goto(URL, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1600)
  return { ctx, page }
}
async function cookieToken(ctx) {
  const cookies = await ctx.cookies()
  return cookies.find((c) => c.name === 'nengkao_sid')?.value || ''
}
async function pageWithToken(token) {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } })
  await ctx.addCookies([{ name: 'nengkao_sid', value: token, domain: 'localhost', path: '/' }])
  const page = await ctx.newPage()
  await page.goto(URL, { waitUntil: 'networkidle' })
  await page.waitForTimeout(900)
  return { ctx, page }
}
async function waitForAccount(page, expected = null) {
  await page.waitForFunction(
    (expected) => {
      const badge = document.querySelector('.account-badge')?.textContent || ''
      return badge.includes('已登录') && (!expected || badge.includes(expected))
    },
    expected,
    { timeout: 30000 }
  )
  await page.waitForTimeout(1200)
  await page.waitForLoadState('networkidle').catch(() => {})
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
async function register(page, cred, migrate = false) {
  const card = page.locator('.account-card')
  await card.locator('.account-tabs button', { hasText: '注册' }).click()
  await page.waitForTimeout(500)
  await card.locator('input[autocomplete="username"]').fill(cred.username)
  await card.locator('input[type="password"]').fill(cred.password)
  if (migrate) {
    const checkbox = card.locator('.account-migrate input[type="checkbox"]')
    await checkbox.waitFor({ state: 'visible' })
    await checkbox.check()
  }
  await card.locator('button.account-submit').click()
  await waitForAccount(page, cred.username)
}
async function login(page, cred, wrongPasswordFirst = false) {
  const card = page.locator('.account-card')
  await card.locator('.account-tabs button', { hasText: '登录' }).click()
  await page.waitForTimeout(300)
  if (wrongPasswordFirst) {
    await card.locator('input[autocomplete="username"]').fill(cred.username)
    await card.locator('input[type="password"]').fill('definitely-wrong-password')
    await card.locator('button.account-submit').click()
    await card.locator('.feedback.err').waitFor({ state: 'visible', timeout: 20000 })
    check('登录错误提示清楚', (await card.locator('.feedback.err').innerText()).includes('用户名或密码错误'))
  }
  await card.locator('input[autocomplete="username"]').fill(cred.username)
  await card.locator('input[type="password"]').fill(cred.password)
  await card.locator('button.account-submit').click()
  await waitForAccount(page, cred.username)
}
async function createExam(page, name) {
  const courses = (await api(page, '/api/courses')).body.courses
  const course = courses.find((c) => c.name === '高等数学')
  const r = await api(page, '/api/exams', {
    method: 'POST',
    body: {
      name, exam_date: '2027-06-30', daily_minutes: 45,
      course_ids: [course.id], scope_titles: [], description: '账号验收考试'
    }
  })
  return { status: r.status, exam: r.body.exams?.find((e) => e.name === name), course }
}
async function uploadSample(page) {
  const panel = page.locator('section.card').filter({ hasText: '导入考试材料' }).first()
  await panel.locator('select.mode-select').first().selectOption('sample')
  await panel.locator('input.file-input').setInputFiles(A_FILE)
  const mat = await waitMaterial(page, 'A_')
  await panel.locator('.kg-node').first().waitFor({ state: 'visible', timeout: 60000 })
  return { panel, mat }
}
async function answerMaterial(page, mat) {
  const state = (await api(page, `/api/materials/${mat.id}/state`)).body
  const node = state.nodes.find((n) => !n.legacy_point_id)
  const q = (await api(page, `/api/materials/${mat.id}/nodes/${node.id}/questions`, { method: 'POST' })).body.question
  let ans = null
  for (let i = 0; i < 4; i += 1) {
    ans = (await api(page, `/api/questions/${q.id}/answer`, {
      method: 'POST', body: { selectedIndex: i, submissionId: `acct-${suffix}-a${i}` }
    })).body
    if (!ans.correct) break
  }
  return { node, q, ans }
}

// A: register, create exam, import material, answer, assistant, share
const A = await freshPage()
await register(A.page, accounts.a)
check('浏览器注册账号 A 并登录', true)
const examA = await createExam(A.page, `账号考试-${suffix}`)
check('账号 A 创建个人考试', examA.status === 200 && Boolean(examA.exam))
const uploadedA = await uploadSample(A.page)
check('账号 A 导入材料并显示知识地图', (await uploadedA.panel.locator('.kg-node').count()) >= 1)
const answeredA = await answerMaterial(A.page, uploadedA.mat)
check('账号 A 完成材料作答', Boolean(answeredA.ans))
const mistakesA = (await api(A.page, '/api/mistakes')).body
check('账号 A 错题记录存在', mistakesA.total >= 1 && mistakesA.resolved_total >= 0)
const assistantA = (await api(A.page, `/api/materials/${uploadedA.mat.id}/nodes/${answeredA.node.id}/assistant`, {
  method: 'POST', body: { question: '这个考点的核心结论是什么？请给出材料原文依据。' }
})).body
check('账号 A 学习助手历史与引用', assistantA.answer?.supported === true && assistantA.answer?.citations?.length >= 1)
const shareA = await api(A.page, `/api/materials/${uploadedA.mat.id}/share`, {
  method: 'POST', body: { course_id: examA.course.id, action: 'submit' }
})
const confirmA = await api(A.page, `/api/materials/${uploadedA.mat.id}/share`, {
  method: 'POST', body: { course_id: examA.course.id, action: 'confirm' }
})
check('账号 A 材料共享确认', shareA.status === 200 && confirmA.status === 200)
await A.page.screenshot({ path: `${OUT}/account-a-home.png`, fullPage: true })
await A.ctx.storageState({ path: '.tmp_account_a2_state.json' })

// A2: another browser context logs in A, sees same data
const A2 = await freshPage()
await login(A2.page, accounts.a, true)
const a2Materials = (await api(A2.page, '/api/materials')).body.materials
const a2Exams = (await api(A2.page, '/api/exams')).body.exams
check('另一浏览器登录 A 恢复材料', a2Materials.some((m) => m.id === uploadedA.mat.id))
check('另一浏览器登录 A 恢复考试', a2Exams.some((e) => e.name === `账号考试-${suffix}`))
check('另一浏览器登录 A 恢复错题', (await api(A2.page, '/api/mistakes')).body.total >= 1)
await A2.page.screenshot({ path: `${OUT}/account-a-second-browser.png`, fullPage: true })
await A2.ctx.storageState({ path: '.tmp_account_a_state.json' })

// A3: 第三个设备退出，只撤销自己的登录凭据，不影响 A2
const A3 = await freshPage()
await login(A3.page, accounts.a)
const a3Token = await cookieToken(A3.ctx)
await A3.page.locator('.account-card button', { hasText: '退出登录' }).click()
await A3.page.waitForTimeout(1200)
check('A3 退出后变为访客', (await api(A3.page, '/api/auth/status')).body.authenticated === false)
const staleA = await pageWithToken(a3Token)
const staleAStatus = (await api(staleA.page, '/api/auth/status')).body
const staleAMaterials = (await api(staleA.page, '/api/materials')).body.materials
check(
  'A3 已撤销旧凭据不能访问账号数据',
  staleAStatus.authenticated === false && !staleAMaterials.some((m) => m.id === uploadedA.mat.id),
  `auth=${staleAStatus.authenticated}`
)
check('A2 的独立登录仍有效', (await api(A2.page, '/api/auth/status')).body.authenticated === true)
await staleA.ctx.close()
await A3.ctx.close()

// B: separate account cannot see A private data but sees public course
const B = await freshPage()
await register(B.page, accounts.b)
const bMaterials = (await api(B.page, '/api/materials')).body.materials
const bExams = (await api(B.page, '/api/exams')).body.exams
check('账号 B 看不到 A 的材料', bMaterials.length === 0)
check('账号 B 看不到 A 的个人考试', !bExams.some((e) => e.name === `账号考试-${suffix}`))
check('账号 B 能看到公共考试/课程', bExams.some((e) => e.is_public) && (await api(B.page, '/api/courses')).body.courses.length > 0)
await B.page.screenshot({ path: `${OUT}/account-b-isolation.png`, fullPage: true })

// Guest migration: create guest data, register C with migration
const G = await freshPage()
const guestStatusBefore = (await api(G.page, '/api/auth/status')).body
const guestUpload = await uploadSample(G.page)
const guestExam = await createExam(G.page, `访客迁移考试-${suffix}`)
const guestAnswer = await answerMaterial(G.page, guestUpload.mat)
await G.page.waitForTimeout(800)
const guestStatus = (await api(G.page, '/api/auth/status')).body
check('访客数据可迁移且计数可见', guestStatus.can_migrate === true && guestStatus.data_counts.total > 0)
const oldGuestToken = await cookieToken(G.ctx)
await register(G.page, accounts.c, true)
const cMaterials = (await api(G.page, '/api/materials')).body.materials
const cExams = (await api(G.page, '/api/exams')).body.exams
check('访客注册 C 后材料随账号可见', cMaterials.some((m) => m.id === guestUpload.mat.id))
check('访客注册 C 后考试随账号可见', cExams.some((e) => e.name === `访客迁移考试-${suffix}`))
check('C 账号状态已登录', (await api(G.page, '/api/auth/status')).body.authenticated === true)
const staleGuest = await pageWithToken(oldGuestToken)
const staleGuestStatus = (await api(staleGuest.page, '/api/auth/status')).body
const staleGuestMaterials = (await api(staleGuest.page, '/api/materials')).body.materials
check(
  '迁移前旧访客凭据已失效',
  staleGuestStatus.authenticated === false && !staleGuestMaterials.some((m) => m.id === guestUpload.mat.id),
  `auth=${staleGuestStatus.authenticated}, materials=${staleGuestMaterials.length}`
)
await staleGuest.ctx.close()
await G.page.screenshot({ path: `${OUT}/account-guest-migrated.png`, fullPage: true })
await G.ctx.storageState({ path: '.tmp_account_c_state.json' })

// Repeat migration on C is idempotent
const repeatC = await api(G.page, '/api/auth/login', {
  method: 'POST', body: { username: accounts.c.username, password: accounts.c.password, migrate_guest: true }
})
check('重复迁移幂等', repeatC.status === 200 && repeatC.body.migrated === false)

// B already has exam data; a different guest cannot overwrite it
await createExam(B.page, `B已有考试-${suffix}`)
const G2 = await freshPage()
await uploadSample(G2.page)
const conflict = await api(G2.page, '/api/auth/login', {
  method: 'POST', body: { username: accounts.b.username, password: accounts.b.password, migrate_guest: true }
})
check('目标账号已有数据时迁移被拒绝', conflict.status === 409)
const bStill = (await api(B.page, '/api/exams')).body.exams
check('迁移失败不覆盖 B 数据', bStill.some((e) => e.name === `B已有考试-${suffix}`))
const loginB = await api(G2.page, '/api/auth/login', {
  method: 'POST', body: { username: accounts.b.username, password: accounts.b.password, migrate_guest: false }
})
check('取消迁移后可正常登录', loginB.status === 200 && loginB.body.authenticated === true)
await G2.ctx.storageState({ path: '.tmp_account_b_state.json' })

// Public course shared material is visible to B after A share
const bCourse = (await api(B.page, `/api/courses/${examA.course.id}`)).body
check('B 可查看 A 已确认共享的课程材料', bCourse.materials.some((m) => m.id === uploadedA.mat.id))

await A.ctx.close()
await A2.ctx.close()
await B.ctx.close()
await G.ctx.close()
await G2.ctx.close()
await browser.close()
results.finishedAt = new Date().toISOString()
results.passed = results.checks.filter((c) => c.ok).length
results.failed = results.checks.filter((c) => !c.ok).length
fs.writeFileSync(`${OUT}/account-results.json`, JSON.stringify(results, null, 2), 'utf8')
console.log(`RESULT ${results.passed} passed, ${results.failed} failed`)
if (results.failed) process.exitCode = 1