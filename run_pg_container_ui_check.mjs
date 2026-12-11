import { chromium } from 'playwright-core'
import fs from 'node:fs'

const token = fs.readFileSync('.tmp_pg_cookie_a.txt', 'utf8').trim()
const browser = await chromium.launch({ executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe', headless: true })
const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 2 })
await ctx.addCookies([{ name: 'nengkao_sid', value: token, domain: '127.0.0.1', path: '/' }])
const page = await ctx.newPage()
await page.goto('http://127.0.0.1:18080/', { waitUntil: 'networkidle' })
await page.waitForTimeout(1800)
const text = await page.locator('body').innerText()
const ok = text.includes('PG容器验收考试') || text.includes('导入考试材料')
await page.screenshot({ path: 'docs/screenshots/pg-container-frontend.png', fullPage: true })
fs.writeFileSync('docs/screenshots/pg-container-ui-results.json', JSON.stringify({ ok, title: await page.title(), url: page.url() }, null, 2), 'utf8')
console.log(ok ? 'PASS 容器前端 Nginx 页面可见考试/材料入口' : 'FAIL 容器前端页面内容不符')
await ctx.close()
await browser.close()
if (!ok) process.exitCode = 1