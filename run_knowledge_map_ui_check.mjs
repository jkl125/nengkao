import fs from 'node:fs'
import { execFileSync } from 'node:child_process'
import { chromium } from 'playwright-core'

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://127.0.0.1:18080/'
const OUT = 'docs/screenshots'
const fixture = JSON.parse(fs.readFileSync('.tmp_pg_map_fixture.json', 'utf8'))
const demo = JSON.parse(fs.readFileSync('.tmp_pg_demo_dataset.json', 'utf8'))
const demoData = JSON.parse(fs.readFileSync(`${OUT}/demo-dataset-results.json`, 'utf8'))
const checks = []
function check(n, ok, d = '') { checks.push({ n, ok: !!ok, d }); console.log(`${ok ? 'PASS' : 'FAIL'} ${n}${d ? ' :: ' + d : ''}`) }

function psql(sql) {
  const env = Object.fromEntries(fs.readFileSync('.tmp_pgtest.env', 'utf8').split(/\r?\n/).filter((l) => l.includes('=') && !l.trim().startsWith('#')).map((l) => { const i = l.indexOf('='); return [l.slice(0, i).trim(), l.slice(i + 1).trim()] }))
  const docker = 'C:/Users/jkl/AppData/Local/Programs/DockerDesktop/resources/bin/docker.exe'
  return execFileSync(docker, ['exec', '-e', `PGPASSWORD=${env.POSTGRES_PASSWORD}`, 'nengkao-pgtest-db-1', 'psql', '-U', env.POSTGRES_USER || 'nengkao', '-d', env.POSTGRES_DB || 'nengkao', '-tAc', sql], { encoding: 'utf8' }).trim()
}

async function ctxPage(browser, token, viewport) {
  const ctx = await browser.newContext({ viewport })
  await ctx.addCookies([{ name: 'nengkao_sid', value: token, domain: '127.0.0.1', path: '/' }])
  const page = await ctx.newPage()
  page.setDefaultTimeout(60000)
  await page.goto(URL + '#/map', { waitUntil: 'networkidle' })
  await page.waitForTimeout(1800)
  return { ctx, page }
}

const browser = await chromium.launch({ executablePath: CHROME, headless: true })
const F = await ctxPage(browser, fixture.token, { width: 1366, height: 1000 })
const page = F.page
let generatedPosts = 0
page.on('request', (r) => { if (r.method() === 'POST' && r.url().includes('/questions')) generatedPosts += 1 })

await page.locator('.explorer').waitFor({ state: 'visible' })
const headText = await page.locator('.explorer-head p').innerText()
const total = Number((headText.match(/(\d+)\s*个知识点/) || [])[1] || 0)
check('桌面关系图加载真实节点（≥80）', total >= 80, headText)
check('桌面默认关系图', (await page.locator('.explorer .kg').count()) === 1 && (await page.locator('.explorer-view button.active').innerText()) === '关系图')
check('关系图区分已确认与 AI 建议', (await page.locator('.explorer .kg-legend').innerText()).includes('已确认关系') && (await page.locator('.explorer .kg-legend').innerText()).includes('AI 建议关系'))

const search = page.locator('.explorer-field.grow input')
await search.fill('地图夹具知识点 079')
await page.waitForTimeout(600)
check('搜索 80 节点中的唯一点位', (await page.locator('.explorer-head p').innerText()).includes('1 个知识点'), await page.locator('.explorer-head p').innerText())
await search.fill('同名夹具考点')
await page.waitForTimeout(600)
check('同名节点按 ID 保留两个条目', (await page.locator('.explorer-head p').innerText()).includes('2 个知识点'), await page.locator('.explorer-head p').innerText())
await page.screenshot({ path: `${OUT}/knowledge-map-desktop.png`, fullPage: true })

await search.fill('地图夹具')
await page.waitForTimeout(700)
await page.locator('.explorer .kg-node').first().click()
await page.locator('.study-page').waitFor({ state: 'visible' })
const studyTitle = await page.locator('.study-title h1').innerText()
check('单击节点进入统一学习页', studyTitle.includes('地图夹具'), studyTitle)
check('学习页含练习/原文/助手三入口', (await page.locator('.study-tabs button').allInnerTexts()).join('|').includes('练习') && (await page.locator('.study-tabs button').allInnerTexts()).join('|').includes('原文') && (await page.locator('.study-tabs button').allInnerTexts()).join('|').includes('学习助手'))
check('打开节点不自动付费出题', generatedPosts === 0, String(generatedPosts))
await page.getByRole('button', { name: '原文', exact: true }).click()
await page.waitForTimeout(400)
check('原文页签显示页码与原文', (await page.locator('.study-source-head').innerText()).includes('第') && (await page.locator('.study-page-text, .pdf-open').count()) > 0)
await page.getByRole('button', { name: '学习助手', exact: true }).click()
await page.waitForTimeout(400)
check('助手页签可用', (await page.locator('.study-page .assistant-box').count()) > 0)
await page.getByRole('button', { name: '练习', exact: true }).click()
await page.waitForTimeout(300)
check('练习页签保留已保存题入口', (await page.locator('.study-page .practice-box').count()) === 1)
await page.screenshot({ path: `${OUT}/knowledge-point-study.png`, fullPage: true })

await page.locator('.study-back').click()
await page.locator('.explorer').waitFor({ state: 'visible' })
await page.waitForTimeout(800)
check('返回地图恢复搜索条件', (await search.inputValue()) === '地图夹具', await search.inputValue())
check('返回地图保留选中节点', Boolean(await page.evaluate(() => JSON.parse(sessionStorage.getItem('nengkao:map-state:v1') || '{}').selectedId)))
await page.screenshot({ path: `${OUT}/knowledge-map-restored.png`, fullPage: true })

await page.locator('.explorer .kg-node').first().click()
await page.locator('.study-page').waitFor({ state: 'visible' })
const beforeReload = await page.locator('.study-title h1').innerText()
await page.reload({ waitUntil: 'networkidle' })
await page.locator('.study-page').waitFor({ state: 'visible' })
check('刷新后恢复当前知识点', (await page.locator('.study-title h1').innerText()) === beforeReload, beforeReload)
await page.goBack()
await page.locator('.explorer').waitFor({ state: 'visible' })
check('浏览器后退回到地图', (await page.locator('.explorer').count()) === 1)
await page.goForward()
await page.locator('.study-page').waitFor({ state: 'visible' })
check('浏览器前进恢复学习页', (await page.locator('.study-title h1').innerText()) === beforeReload)

// 首页任务入口
await page.goto(URL + '#/today', { waitUntil: 'networkidle' })
await page.waitForTimeout(1200)
const todayTasks = page.locator('.today-task:not([disabled])')
check('首页任务入口存在可用任务', (await todayTasks.count()) > 0, String(await todayTasks.count()))
if (await todayTasks.count()) {
  await todayTasks.first().click()
  await page.locator('.study-page').waitFor({ state: 'visible' })
  check('首页任务进入同一知识点学习页', page.url().includes('/study') && page.url().includes('materialId='), page.url())
}

// 错题入口（demo 账号构造一个错误作答）
const demoCtx = await browser.newContext({ viewport: { width: 1366, height: 1000 } })
await demoCtx.addCookies([{ name: 'nengkao_sid', value: demo.token, domain: '127.0.0.1', path: '/' }])
const dp = await demoCtx.newPage(); dp.setDefaultTimeout(60000)
await dp.goto(URL, { waitUntil: 'networkidle' })
const q = demoData.questions.find((x) => x.status === 200)
if (q) {
  const ci = Number(psql(`select correct_index from generated_questions where id='${q.id}'`))
  const wrong = (ci + 1) % 4
  const ans = await dp.evaluate(async ({ id, wrong }) => {
    const r = await fetch(`/api/questions/${id}/answer`, { method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ selectedIndex: wrong, submissionId: 'map-acc-wrong-' + Date.now() }) })
    return r.status
  }, { id: q.id, wrong })
  check('构造一条错题作答（接口）', ans === 200, String(ans))
  await dp.goto(URL + '#/practice', { waitUntil: 'networkidle' })
  await dp.waitForTimeout(1000)
  await dp.getByRole('button', { name: '错题回顾' }).click()
  await dp.waitForTimeout(1000)
  const openBtns = dp.getByRole('button', { name: '打开知识点' })
  check('错题列表提供同一知识点入口', (await openBtns.count()) > 0, String(await openBtns.count()))
  if (await openBtns.count()) {
    await openBtns.first().click()
    await dp.locator('.study-page').waitFor({ state: 'visible' })
    check('错题入口进入统一学习页', dp.url().includes('/study'), dp.url())
  }
}

// 权限：新访客不能读取 demo 个人材料，但可读取已共享夹具材料
const guestCtx = await browser.newContext({ viewport: { width: 800, height: 600 } })
const gp = await guestCtx.newPage()
await gp.goto(URL, { waitUntil: 'networkidle' })
const perm = await gp.evaluate(async ({ personalMid, sharedMid }) => {
  const a = await fetch(`/api/materials/${personalMid}/state`, { credentials: 'include' })
  const b = await fetch(`/api/materials/${sharedMid}/state`, { credentials: 'include' })
  return { personal: a.status, shared: b.status }
}, { personalMid: demo.midD, sharedMid: fixture.midA })
check('他人个人材料不能读取', perm.personal === 404, String(perm.personal))
check('已确认共享材料可读取（页面权限由服务端判断）', perm.shared === 200, String(perm.shared))
await gp.goto(URL + `#/study?materialId=${demo.midD}&nodeId=${demo.nidD}&tab=practice`, { waitUntil: 'networkidle' })
await gp.locator('.study-error').waitFor({ state: 'visible' })
check('他人个人材料深链接明确拒绝', (await gp.locator('.study-error').innerText()).includes('没有访问权限') || (await gp.locator('.study-error').innerText()).includes('不存在'), await gp.locator('.study-error').innerText())
await gp.goto(URL + `#/study?materialId=${fixture.midA}&nodeId=missing-node-id`, { waitUntil: 'networkidle' })
await gp.locator('.study-error').waitFor({ state: 'visible' })
check('失效节点链接给出可操作提示', (await gp.locator('.study-error').innerText()).includes('返回知识地图'), await gp.locator('.study-error').innerText())
await gp.screenshot({ path: `${OUT}/knowledge-point-error.png`, fullPage: true })


// 手机视图
const M = await ctxPage(browser, fixture.token, { width: 390, height: 844 })
await M.page.locator('.explorer-tree').waitFor({ state: 'visible' })
const activeView = await M.page.locator('.explorer-view button.active').innerText()
check('手机默认目录树', activeView === '目录树', activeView)
const box = await M.page.locator('.tree-node').first().boundingBox()
check('目录条目点击高度 ≥ 44px', Boolean(box && box.height >= 44), box ? `${box.height}` : 'none')
const overflow = await M.page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)
check('手机无横向页面溢出', overflow)
const mSearch = M.page.locator('.explorer-field.grow input')
await mSearch.fill('地图夹具知识点 079')
await M.page.waitForTimeout(600)
check('手机搜索定位 80 节点', (await M.page.locator('.tree-node').count()) === 1, String(await M.page.locator('.tree-node').count()))
await M.page.screenshot({ path: `${OUT}/knowledge-map-mobile.png`, fullPage: true })
await M.page.locator('.tree-node').first().click()
await M.page.locator('.study-page').waitFor({ state: 'visible' })
await M.page.locator('.study-tabs').waitFor({ state: 'visible' })
check('手机目录进入学习页', (await M.page.locator('.study-tabs button').count()) === 3)
await M.page.screenshot({ path: `${OUT}/knowledge-point-mobile.png`, fullPage: true })

await browser.close()
const out = { checks, passed: checks.filter((c) => c.ok).length, failed: checks.filter((c) => !c.ok).length }
fs.writeFileSync(`${OUT}/knowledge-map-ui-results.json`, JSON.stringify(out, null, 2))
console.log(`RESULT ${out.passed} passed, ${out.failed} failed`)
if (out.failed) process.exit(1)