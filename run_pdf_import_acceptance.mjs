import { chromium } from 'playwright-core'
import fs from 'node:fs'

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://localhost:5173/'
const OUT = 'docs/screenshots'
const BASE = 'C:/Users/jkl/Documents/deepseek-harness/default-workspace/harmony/DshPhone/'
const formula = BASE + 'nengkao-differentiation-formulas.pdf'
const calculus = BASE + 'nengkao-calculus-review.pdf'
fs.mkdirSync(OUT, { recursive: true })

const browser = await chromium.launch({ executablePath: CHROME, headless: true })
const results = { startedAt: new Date().toISOString(), checks: [], timings: {} }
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
async function waitMaterial(page, prefix, minCount) {
  for (let i = 0; i < 180; i += 1) {
    const mats = (await api(page, '/api/materials')).body.materials || []
    const found = mats.find((m) => m.filename.startsWith(prefix))
    if (found && mats.length >= minCount) return found
    await page.waitForTimeout(1200)
  }
  throw new Error(`material ${prefix} not found`)
}

const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 2 })
const page = await ctx.newPage()
page.setDefaultTimeout(180000)
await page.goto(URL, { waitUntil: 'networkidle' })
await page.waitForTimeout(1200)
await page.evaluate(() => fetch('/api/session', { method: 'POST', credentials: 'include' }))
const panel = page.locator('section.card').filter({ hasText: '导入考试材料' }).first()
const mode = panel.locator('select.mode-select').first()
const rangeInputs = panel.locator('input.page-input')

// 1) 公式表真实 MaaS 上传
await mode.selectOption('maas')
await rangeInputs.nth(0).fill('')
await rangeInputs.nth(1).fill('')
let t0 = Date.now()
await panel.locator('input.file-input').setInputFiles(formula)
const formulaMat = await waitMaterial(page, 'nengkao-differentiation-formulas', 1)
results.timings.formulaUploadSec = Math.round((Date.now() - t0) / 100) / 10
const formulaState = (await api(page, `/api/materials/${formulaMat.id}/state`)).body
check('公式表真实 MaaS 上传成功', formulaState.material.extraction_method === 'maas' && formulaState.material.is_real_ai === true, `${results.timings.formulaUploadSec}s`)
check('公式表识别原 PDF 2 页', formulaState.material.page_count === 2 && formulaState.material.page_start === 1 && formulaState.material.page_end === 2)
check('公式表生成考点与关系', formulaState.nodes.length >= 3 && formulaState.edges.length >= 1, `${formulaState.nodes.length}/${formulaState.edges.length}`)
check('公式表节点引文全部核验', formulaState.nodes.every((n) => n.evidence_verified))
check('公式表保持个人材料', formulaState.share.status === 'personal', formulaState.share.status)
await panel.locator('.kg').screenshot({ path: `${OUT}/pdf-formula-map.png` })
const firstNode = formulaState.nodes[0]
await panel.locator('.kg-node', { hasText: firstNode.title }).first().click()
await page.locator('.kg-detail').waitFor({ state: 'visible' })
const detailText = await page.locator('.kg-detail').innerText()
check('公式节点详情显示原 PDF 页码与出处', detailText.includes(firstNode.title) && detailText.includes(`第 ${firstNode.page_no} 页`) && detailText.includes('材料出处'))
await panel.locator('.kg').screenshot({ path: `${OUT}/pdf-formula-node.png` })

// 2) 整本 303 页限制
await rangeInputs.nth(0).fill('')
await rangeInputs.nth(1).fill('')
t0 = Date.now()
await panel.locator('input.file-input').setInputFiles(calculus)
await panel.locator('.feedback.err').waitFor({ state: 'visible', timeout: 60000 })
const errText = await panel.locator('.feedback.err').innerText()
results.timings.calculusFullRejectSec = Math.round((Date.now() - t0) / 100) / 10
check('303 页整本被明确限制且快速拒绝', errText.includes('最多处理 20 页') && errText.includes('303 页'), `${results.timings.calculusFullRejectSec}s`)
await page.screenshot({ path: `${OUT}/pdf-book-limit.png`, fullPage: true })

// 3) 303 页讲义按原页码 15–17 导入
await rangeInputs.nth(0).fill('15')
await rangeInputs.nth(1).fill('17')
t0 = Date.now()
await panel.locator('input.file-input').setInputFiles(calculus)
const calculusMat = await waitMaterial(page, 'nengkao-calculus-review', 2)
results.timings.calculusRangeSec = Math.round((Date.now() - t0) / 100) / 10
const calcState = (await api(page, `/api/materials/${calculusMat.id}/state`)).body
check('303 页讲义按范围导入成功', calcState.material.page_count === 303 && calcState.material.page_start === 15 && calcState.material.page_end === 17, `${results.timings.calculusRangeSec}s`)
check('范围导入保留原 PDF 页码', calcState.nodes.every((n) => n.page_no >= 15 && n.page_no <= 17) && calcState.pages.every((p) => p.page_no >= 15 && p.page_no <= 17))
check('范围导入节点引文核验', calcState.nodes.length >= 1 && calcState.nodes.every((n) => n.evidence_verified), String(calcState.nodes.length))
await panel.locator('.kg').screenshot({ path: `${OUT}/pdf-calculus-range.png` })
await page.screenshot({ path: `${OUT}/pdf-calculus-range-page.png`, fullPage: true })

// 4) 手机视口查看范围地图
await page.setViewportSize({ width: 430, height: 900 })
await page.reload({ waitUntil: 'networkidle' })
await page.waitForTimeout(1600)
await panel.locator('.mat-tab', { hasText: 'nengkao-differentiation-formulas' }).first().click()
await page.waitForTimeout(1200)
await panel.locator('.kg').screenshot({ path: `${OUT}/pdf-formula-mobile.png` })
const mobileTransform = await panel.locator('.kg-world').getAttribute('style')
const mobileScale = Number((mobileTransform.match(/scale\(([\d.]+)\)/) || [])[1] || 0)
check('手机视口缩放可读', mobileScale >= 0.78, String(mobileScale))

await ctx.close()
await browser.close()
results.finishedAt = new Date().toISOString()
results.passed = results.checks.filter((c) => c.ok).length
results.failed = results.checks.filter((c) => !c.ok).length
fs.writeFileSync(`${OUT}/pdf-import-results.json`, JSON.stringify(results, null, 2), 'utf8')
console.log(`RESULT ${results.passed} passed, ${results.failed} failed`)
if (results.failed) process.exitCode = 1