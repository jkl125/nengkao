import { chromium } from 'playwright-core'
import fs from 'node:fs'

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://localhost:5173/'
const OUT = 'docs/screenshots'
const browser = await chromium.launch({ executablePath: CHROME, headless: true })
const results = {}

function materialPanel(page) {
  return page.locator('section.card').filter({ hasText: '导入考试材料' }).first()
}
function coursePanel(page) {
  return page.locator('section.card').filter({ hasText: '课程 · 考试 · 共享' }).first()
}

async function newGuest() {
  const ctx = await browser.newContext({ viewport: { width: 420, height: 900 }, deviceScaleFactor: 2 })
  const page = await ctx.newPage()
  page.setDefaultTimeout(25000)
  await page.goto(URL, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1800)
  return { ctx, page }
}

async function uploadSample(page) {
  const p = materialPanel(page)
  await p.locator('select').first().selectOption('sample')
  await p.locator('input[type=file]').setInputFiles('C:/Users/jkl/Downloads/nengkao/docs/materials/A_由两点求一次函数式.pdf')
  for (let i = 0; i < 60; i++) {
    await page.waitForTimeout(500)
    const meta = (await p.locator('.mat-meta').count()) ? await p.locator('.mat-meta').first().innerText() : ''
    const nodes = await p.locator('.knode').count()
    if (meta.includes('A_由两点求一次函数式.pdf') && nodes > 0) return true
    if (await p.locator(':scope > .feedback.err').count()) return false
  }
  return false
}

// 1) Legacy sample: unavailable plan tasks + relation confirm
{
  const g = await newGuest()
  const p = materialPanel(g.page)
  const before = await g.page.locator('body').innerText()
  results.legacyExample = before.includes('一次函数诊断地图') && before.includes('诊断题')
  results.sampleUploaded = await uploadSample(g.page)
  if (results.sampleUploaded) {
    const tasks = p.locator('.task-item')
    const count = await tasks.count()
    const names = []
    let unavailable = 0
    for (let i = 0; i < count; i++) {
      const name = (await tasks.nth(i).locator('.task-name').count()) ? await tasks.nth(i).locator('.task-name').innerText() : ''
      names.push(name)
      if (await tasks.nth(i).locator('.task-unavailable').count()) unavailable += 1
    }
    results.legacyPlan = { tasks: names, unavailable }
    const edge = p.locator('.edge-row').first()
    if (await edge.count()) {
      const confirm = edge.getByRole('button', { name: '确认' })
      if (await confirm.count()) {
        await confirm.click()
        await g.page.waitForTimeout(600)
        results.relationConfirm = await edge.locator('.edge-tag').innerText()
      }
    }
    await g.page.screenshot({ path: `${OUT}/learning-legacy-plan-edge.png`, fullPage: true })
  }
  await g.ctx.close()
}

// 2) Create exam UI: multi-course + scope + date/time
{
  const g = await newGuest()
  const cp = coursePanel(g.page)
  await cp.scrollIntoViewIfNeeded()
  await cp.getByRole('button', { name: '新建考试' }).click()
  await g.page.waitForTimeout(300)
  const form = cp.locator('.create-exam')
  await form.locator('input[placeholder*="考研数学冲刺"]').fill('演示期末考试')
  await form.locator('input[type=date]').fill('2026-12-31')
  await form.locator('input[type=number]').fill('45')
  const labels = form.locator('.check-label')
  const labelCount = await labels.count()
  for (let i = 0; i < labelCount; i++) {
    await labels.nth(i).locator('input').check()
  }
  await form.locator('.scope-input').fill('函数在某点的极限')
  await cp.getByRole('button', { name: '创建并使用' }).click()
  await g.page.waitForTimeout(1200)
  const optionText = await cp.locator('.exam-toolbar select').innerText()
  const body = await cp.innerText()
  results.examCreate = {
    optionHasExam: optionText.includes('演示期末考试'),
    optionText,
    hintHasScope: body.includes('函数在某点的极限'),
    hintHasCourses: body.includes('高等数学') && body.includes('线性代数'),
    bodySnippet: body.slice(0, 500),
  }
  await g.page.screenshot({ path: `${OUT}/learning-exam-create.png`, fullPage: true })
  await g.ctx.close()
}

fs.writeFileSync(`${OUT}/learning-regression-results.json`, JSON.stringify(results, null, 2), 'utf8')
console.log(JSON.stringify(results, null, 2))
await browser.close()