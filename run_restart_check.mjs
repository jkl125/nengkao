import { chromium } from 'playwright-core'
import fs from 'node:fs'

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://localhost:5173/'
const OUT = 'docs/screenshots'
const browser = await chromium.launch({ executablePath: CHROME, headless: true })
const ctx = await browser.newContext({
  viewport: { width: 420, height: 900 },
  deviceScaleFactor: 2,
  storageState: '.tmp_guestA_state.json'
})
const page = await ctx.newPage()
page.setDefaultTimeout(25000)
await page.goto(URL, { waitUntil: 'networkidle' })
await page.waitForTimeout(2200)

async function api(path) {
  return page.evaluate(async (p) => {
    const r = await fetch(p, { credentials: 'include' })
    let body = null
    try { body = await r.json() } catch { /* ignore */ }
    return { status: r.status, body }
  }, path)
}

const out = {}
const mats = await api('/api/materials')
out.materialsStatus = mats.status
out.materials = (mats.body?.materials || []).map((m) => m.filename)

for (const filename of ['D_蒸腾作用_自编示例.pdf', 'E_中国近代史_自编示例.pdf', 'F_高等数学_导数与极限_自编示例.pdf']) {
  const m = (mats.body?.materials || []).filter((x) => x.filename === filename).sort((a, b) => b.id.localeCompare(a.id))[0]
  if (!m) {
    out[filename] = { found: false }
    continue
  }
  const st = await api(`/api/materials/${m.id}/state`)
  const nodes = (st.body?.nodes || []).filter((n) => n.questions_count > 0)
  const node = nodes.find((n) => n.status === 'mastered') || nodes[0] || null
  let questionInfo = null
  if (node) {
    const qs = await api(`/api/materials/${m.id}/nodes/${node.id}/questions`)
    const answered = (qs.body?.questions || []).filter((q) => q.answered)
    questionInfo = {
      node: node.title,
      status: node.status,
      questions: (qs.body?.questions || []).length,
      answered: answered.length,
      explanation: answered[0]?.explanation ? true : false,
      page_no: answered[0]?.page_no,
      evidence_quote: answered[0]?.evidence_quote,
    }
  }
  out[filename] = { found: true, materialId: m.id, questionInfo }
}

// Plan task -> practice entry
const materialPanel = page.locator('section.card').filter({ hasText: '导入考试材料' }).first()
const dTab = materialPanel.locator('.mat-tab').filter({ hasText: 'D_蒸腾作用_自编示例.pdf' }).first()
if (await dTab.count()) {
  await dTab.click()
  await page.waitForTimeout(1200)
}
const startButtons = materialPanel.getByRole('button', { name: '开始练习' })
out.planTaskButtons = await startButtons.count()
if (await startButtons.count()) {
  await startButtons.first().click()
  await page.waitForTimeout(1200)
  out.planTaskOpened = (await materialPanel.locator('.node-detail .practice-box').count()) > 0
  out.planTaskNode = (await materialPanel.locator('.node-detail h4').count())
    ? await materialPanel.locator('.node-detail h4').first().innerText()
    : null
}
await page.screenshot({ path: `${OUT}/learning-restart-persist.png`, fullPage: true })
out.finishedAt = new Date().toISOString()
fs.writeFileSync(`${OUT}/learning-restart-results.json`, JSON.stringify(out, null, 2), 'utf8')
console.log(JSON.stringify(out, null, 2))
await browser.close()