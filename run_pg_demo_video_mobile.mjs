import fs from 'node:fs'
import { chromium } from 'playwright-core'

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://127.0.0.1:18080/'
const RAW_DIR = 'docs/demo/raw-mobile'
const OUT = 'docs/demo/能考-本地演示初稿-mobile.webm'
const A_TOKEN = fs.readFileSync('.tmp_pg_newuser_token.txt', 'utf8').trim()
const ids = JSON.parse(fs.readFileSync('.tmp_pg_assistant.json', 'utf8'))
const math = ids.math
fs.mkdirSync(RAW_DIR, { recursive: true })

const browser = await chromium.launch({ executablePath: CHROME, headless: true })
const ctx = await browser.newContext({
  viewport: { width: 390, height: 844 },
  recordVideo: { dir: RAW_DIR, size: { width: 390, height: 844 } }
})
await ctx.addCookies([{ name: 'nengkao_sid', value: A_TOKEN, domain: '127.0.0.1', path: '/' }])
const page = await ctx.newPage()
page.setDefaultTimeout(180000)
const video = page.video()
const t0 = Date.now()
function mark(label) { console.log(`MARK ${((Date.now() - t0) / 1000).toFixed(1)}s ${label}`) }
async function overlay(title, sub) {
  await page.evaluate(({ title, sub }) => {
    let el = document.getElementById('demo-overlay')
    if (!el) {
      el = document.createElement('div')
      el.id = 'demo-overlay'
      document.body.appendChild(el)
    }
    el.style.cssText = 'position:fixed;right:10px;bottom:10px;z-index:2147483647;background:rgba(18,26,46,.88);color:#fff;padding:8px 10px;border-radius:10px;font:11px/1.45 sans-serif;pointer-events:none;max-width:300px'
    el.innerHTML = `<b>${title}</b><br><span style="color:#cfe0ff">${sub}</span>`
  }, { title, sub })
}
async function hideOverlay() {
  await page.evaluate(() => { const el = document.getElementById('demo-overlay'); if (el) el.style.display = 'none' })
}
async function showOverlay() {
  await page.evaluate(() => { const el = document.getElementById('demo-overlay'); if (el) el.style.display = '' })
}
async function wait(ms) { await page.waitForTimeout(ms) }

try {
  await page.goto(URL, { waitUntil: 'networkidle' })
  await wait(1500)
  await overlay('本地运行演示 · 手机视口', '真实浏览器；非云部署；未显示密码/Cookie/密钥')
  await wait(3000)

  const materialPanel = page.locator('section.card').filter({ hasText: '导入考试材料' }).first()
  await materialPanel.scrollIntoViewIfNeeded()
  await wait(3000)
  await hideOverlay()
  await page.screenshot({ path: 'docs/screenshots/demo-current-mobile-map.png' })
  await showOverlay()
  await wait(3000)
  mark('mobile-map')

  const simPanel = page.locator('section.card').filter({ hasText: '模拟考试' }).first()
  await simPanel.scrollIntoViewIfNeeded()
  await wait(2000)
  await simPanel.locator('.sim-list-row', { hasText: '新用户演示模拟卷' }).locator('button', { hasText: '查看结果' }).click()
  await page.locator('.sim-result').waitFor({ state: 'visible' })
  await wait(4000)
  mark('mobile-result')

  const state = await page.evaluate(async (mid) => (await fetch(`/api/materials/${mid}/state`, { credentials: 'include' })).json(), math.mid)
  const index = state.nodes.findIndex((n) => n.id === math.nid)
  await materialPanel.scrollIntoViewIfNeeded()
  await page.locator('.knode').nth(Math.max(0, index)).click()
  await page.locator('#node-detail').waitFor({ state: 'visible' })
  await page.locator('#node-detail > .kv .pdf-open').click()
  await page.locator('.pdf-mask').waitFor({ state: 'visible' })
  await page.waitForFunction(() => {
    const im = document.querySelector('.pdf-img')
    return !!(im && im.complete && im.naturalWidth > 0)
  }, null, { timeout: 30000 }).catch(() => {})
  await wait(5000)
  await page.locator('.pdf-modal-head .link-btn').click()
  await wait(1500)
  mark('mobile-pdf')

  await page.getByText(/当前考试 · 今日复习计划/).first().scrollIntoViewIfNeeded().catch(() => {})
  await wait(2500)
  await hideOverlay()
  await page.screenshot({ path: 'docs/screenshots/demo-current-mobile-plan.png' })
  await showOverlay()
  await wait(3500)
  mark('mobile-plan')

  await page.locator('#node-assistant .assistant-box').first().scrollIntoViewIfNeeded()
  await page.locator('#node-assistant .assistant-tabs button', { hasText: '学习提示' }).click()
  await wait(4000)
  await overlay('学习提示历史（真实 AI）', '历史按账号隔离；刷新/重登可恢复')
  await wait(3000)
  mark('mobile-assistant')

  await overlay('手机视口演示结束', '时长与编码为暂定方案；本地运行，非云部署')
  await wait(3000)
} catch (err) {
  console.error('MOBILE_FAILED', err)
  try { await page.screenshot({ path: 'docs/demo/mobile-record-failed.png', fullPage: true }) } catch {}
} finally {
  await ctx.close()
  try {
    const raw = await video.path()
    if (raw) {
      fs.copyFileSync(raw, OUT)
      console.log('VIDEO_SAVED', OUT, fs.statSync(OUT).size)
    }
  } catch (e) { console.error('VIDEO_SAVE_FAILED', e) }
  await browser.close()
}
mark('end')