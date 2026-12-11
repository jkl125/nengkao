import fs from 'node:fs'
import { chromium } from 'playwright-core'

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://127.0.0.1:18080/'
const OUT = 'docs/screenshots'
const fx = JSON.parse(fs.readFileSync('.tmp_pg_map_fixture.json', 'utf8'))
const checks = []
function check(n, ok, d = '') { checks.push({ n, ok: !!ok, d }); console.log(`${ok ? 'PASS' : 'FAIL'} ${n}${d ? ' :: ' + d : ''}`) }
function state(page) { return page.evaluate(() => JSON.parse(sessionStorage.getItem('nengkao:map-state:v2:guest') || 'null')) }

const browser = await chromium.launch({ executablePath: CHROME, headless: true })
const ctx = await browser.newContext({ viewport: { width: 1366, height: 1000 } })
await ctx.addCookies([{ name: 'nengkao_sid', value: fx.token, domain: '127.0.0.1', path: '/' }])
const page = await ctx.newPage(); page.setDefaultTimeout(90000)
await page.goto(URL + `#/map?examId=${fx.exam_id}&view=tree`, { waitUntil: 'networkidle' })
await page.waitForTimeout(1600)

const groups = await page.locator('.tree-group h2').allInnerTexts()
const same = groups.filter((g) => g.includes('A_由两点求一次函数式.pdf'))
check('同文件名不同材料按 materialId 分组', same.length >= 2 && new Set(same).size >= 2, same.join(' | '))
await page.screenshot({ path: `${OUT}/knowledge-map-tree-groups.png`, fullPage: true })

await page.locator('.explorer-view button', { hasText: '关系图' }).click()
await page.waitForTimeout(600)
check('切换关系图写入 URL', page.url().includes('view=graph'), page.url())

const beforeUrl = page.url()
const box = await page.locator('.explorer .kg-viewport').boundingBox()
if (box) {
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2)
  await page.mouse.down()
  await page.mouse.move(box.x + box.width / 2 + 80, box.y + box.height / 2 + 50, { steps: 8 })
  await page.mouse.up()
  await page.waitForTimeout(500)
}
check('拖动关系图不误跳学习页', page.url().includes('/#/map') && !page.url().includes('/study'), page.url())

const g0 = (await state(page))?.graph
await page.locator('.explorer .kg-zoom-btn[title="放大"]').click()

await page.locator('.explorer .kg-zoom-btn[title="放大"]').click()
await page.waitForTimeout(700)
const g1 = (await state(page))?.graph
check('缩放写入地图状态', Boolean(g1 && g0 && g1.scale > g0.scale), `${JSON.stringify(g0)} -> ${JSON.stringify(g1)}`)
await page.locator('.explorer-field.grow input').fill('地图夹具')
await page.waitForTimeout(500)
await page.locator('.explorer .kg-node').first().click()
await page.locator('.study-page').waitFor({ state: 'visible' })
await page.locator('.study-back').click()
await page.locator('.explorer').waitFor({ state: 'visible' })
await page.waitForTimeout(1200)
const g2 = (await state(page))?.graph
check('返回地图恢复缩放与位置', Boolean(g1 && g2 && Math.abs(g1.scale - g2.scale) < 0.001 && Math.abs(g1.panX - g2.panX) < 1), `${JSON.stringify(g1)} vs ${JSON.stringify(g2)}`)
check('返回地图恢复搜索筛选', (await page.locator('.explorer-field.grow input').inputValue()) === '地图夹具')
await page.screenshot({ path: `${OUT}/knowledge-map-zoom-restored.png`, fullPage: true })
await page.reload({ waitUntil: 'networkidle' })
await page.waitForTimeout(1600)
const g3 = (await state(page))?.graph
check('刷新地图恢复缩放与位置', Boolean(g1 && g3 && Math.abs(g1.scale - g3.scale) < 0.001), `${JSON.stringify(g1)} vs ${JSON.stringify(g3)}`)

// 空状态：固定空考试（0 节点）
if (fx.empty_exam_id) {
  await page.goto(URL + `#/map?examId=${fx.empty_exam_id}`, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1600)
  const emptyVisible = await page.locator('.explorer-empty').count()
  if (emptyVisible) {
    await page.locator('.explorer-empty .chip-btn').click()
    await page.waitForTimeout(700)
    check('空状态“返回课程与考试”去 courses', page.url().includes('/courses'), page.url())
  } else {
    check('空状态返回课程与考试', false, '空课程地图未显示空状态')
  }
} else {
  checks.push({ n: '空状态返回课程与考试（未验证）', ok: false, d: '缺少固定空考试' })
}

await browser.close()
const out = { checks, passed: checks.filter((c) => c.ok).length, failed: checks.filter((c) => !c.ok).length }
fs.writeFileSync(`${OUT}/knowledge-map-acceptance3-results.json`, JSON.stringify(out, null, 2))
console.log(`RESULT ${out.passed} passed, ${out.failed} failed`)
if (out.failed) process.exit(1)