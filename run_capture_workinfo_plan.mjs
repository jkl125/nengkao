import fs from 'node:fs'
import { chromium } from 'playwright-core'

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://127.0.0.1:18080/'
const token = fs.readFileSync('.tmp_pg_newuser_token.txt', 'utf8').trim()
const ids = JSON.parse(fs.readFileSync('.tmp_pg_assistant.json', 'utf8'))

const browser = await chromium.launch({ executablePath: CHROME, headless: true })
const ctx = await browser.newContext({ viewport: { width: 390, height: 844 } })
await ctx.addCookies([{ name: 'nengkao_sid', value: token, domain: '127.0.0.1', path: '/' }])
const page = await ctx.newPage()
await page.goto(URL, { waitUntil: 'networkidle' })
await page.waitForTimeout(1200)
await page.evaluate(async (mid) => {
  await fetch(`/api/materials/${mid}/activate`, { method: 'POST', credentials: 'include' })
}, ids.math.mid)
await page.reload({ waitUntil: 'networkidle' })
await page.waitForTimeout(1200)
const plan = page.getByText(/当前考试 · 今日复习计划/).first()
await plan.scrollIntoViewIfNeeded()
await page.evaluate(() => window.scrollBy(0, -8))
await page.waitForTimeout(800)
await page.screenshot({ path: 'docs/screenshots/demo-current-mobile-plan2.png' })
await browser.close()
console.log('captured plan2')