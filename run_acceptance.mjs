import { chromium } from 'playwright-core'
import fs from 'node:fs'

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://localhost:5173/'
const tag = process.argv[2] || 'run'
const outDir = 'docs/screenshots'
fs.mkdirSync(outDir, { recursive: true })

const browser = await chromium.launch({ executablePath: CHROME, headless: true })
const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 })
const page = await ctx.newPage()
const results = {}

async function mapBadges() {
  return await page.$$eval('.map-node', (nodes) => {
    const o = {}
    for (const n of nodes) {
      const name = n.querySelector('.node-name')?.textContent?.trim()
      const badge = n.querySelector('.status-badge')?.textContent?.trim()
      if (name) o[name] = badge
    }
    return o
  })
}
async function plan() {
  const tasks = await page.$$eval('.task-item .task-name', (els) => els.map((e) => e.textContent?.trim()))
  const defers = await page.$$eval('.defer-item .defer-title', (els) => els.map((e) => e.textContent?.trim()))
  return { tasks, defers }
}
const reset = async () => {
  await page.getByText('重新体验', { exact: true }).click()
  await page.waitForTimeout(250)
}

await page.goto(URL, { waitUntil: 'networkidle' })
await reset()

// 场景1：斜率取点顺序不一致
await page.locator('.option', { hasText: '(3-7)/(3-1)' }).click()
await page.getByText('提交斜率', { exact: true }).click()
await page.waitForTimeout(250)
results.scene1_badges = await mapBadges()
results.scene1_isolatedBtn = (await page.getByText('单独测截距', { exact: false }).count()) > 0
await page.screenshot({ path: `${outDir}/${tag}-scene1-order-inconsistent.png`, fullPage: true })

// 场景1b：单独测截距是否明确给出 k=2
if (results.scene1_isolatedBtn) {
  await page.getByText('单独测截距', { exact: false }).first().click()
  await page.waitForTimeout(200)
  results.scene1b_k2given = (await page.getByText('k = 2', { exact: false }).count()) > 0
  await page.screenshot({ path: `${outDir}/${tag}-scene1b-isolated.png`, fullPage: true })
}

// 场景2：斜率正确、截距错误
await reset()
await page.locator('.option', { hasText: '(7-3)/(3-1)' }).click()
await page.getByText('提交斜率', { exact: true }).click()
await page.waitForTimeout(250)
await page.locator('input[placeholder="输入 b 的值"]').fill('2')
await page.getByText('提交', { exact: true }).last().click()
await page.waitForTimeout(250)
results.scene2_badges = await mapBadges()
await page.getByText('10 分钟', { exact: true }).click()
await page.waitForTimeout(250)
results.scene2_plan10 = await plan()
await page.screenshot({ path: `${outDir}/${tag}-scene2-10min.png`, fullPage: true })

// 场景3：分子分母同时反向 → 判对
await reset()
await page.locator('.option', { hasText: '(3-7)/(1-3)' }).click()
await page.getByText('提交斜率', { exact: true }).click()
await page.waitForTimeout(250)
results.scene3_slopeCorrect = (await page.getByText('斜率正确', { exact: false }).count()) > 0
results.scene3_badges = await mapBadges()
await page.screenshot({ path: `${outDir}/${tag}-scene3-reversed-correct.png`, fullPage: true })

// 场景5：使用提示后做对 → 借提示做对
await reset()
await page.getByText('给我一点提示', { exact: true }).first().click()
await page.waitForTimeout(150)
await page.locator('.option', { hasText: '(7-3)/(3-1)' }).click()
await page.getByText('提交斜率', { exact: true }).click()
await page.waitForTimeout(250)
results.scene5_hintBadges = await mapBadges()
await page.screenshot({ path: `${outDir}/${tag}-scene5-used-hint.png`, fullPage: true })

// 场景4：刷新保留 + 重新体验清空
await page.reload({ waitUntil: 'networkidle' })
await page.waitForTimeout(350)
results.afterReload_badges = await mapBadges()
await reset()
results.afterReset_badges = await mapBadges()

fs.writeFileSync(`${outDir}/${tag}-results.json`, JSON.stringify(results, null, 2), 'utf-8')
console.log(JSON.stringify(results, null, 2))
await browser.close()