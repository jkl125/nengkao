import fs from 'node:fs'
import { chromium } from 'playwright-core'

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://127.0.0.1:18080/'
const OUT = 'docs/screenshots'
const data = JSON.parse(fs.readFileSync('.tmp_pg_cross_course_plan.json', 'utf8'))
const results = { startedAt: new Date().toISOString(), checks: [] }

function check(name, ok, detail = '') {
  results.checks.push({ name, ok: Boolean(ok), detail })
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ' :: ' + detail : ''}`)
}

async function newPage(browser, token, viewport) {
  const ctx = await browser.newContext({ viewport })
  if (token) {
    await ctx.addCookies([{ name: 'nengkao_sid', value: token, domain: '127.0.0.1', path: '/' }])
  }
  const page = await ctx.newPage()
  page.setDefaultTimeout(120000)
  await page.goto(URL, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1500)
  return { ctx, page }
}

async function selectExam(page) {
  const select = page.locator('.exam-toolbar select').first()
  await select.selectOption(data.exam_id)
  await page.waitForTimeout(1500)
}

const browser = await chromium.launch({ executablePath: CHROME, headless: true })

const A = await newPage(browser, data.token, { width: 1366, height: 1000 })
await selectExam(A.page)

const dash = await A.page.locator('.exam-dashboard').first().innerText()
check('考试总览显示统一预算额度', dash.includes('10/10 分钟'), dash.split('\n').slice(-4).join(' / '))

const planTitle = await A.page.locator('#course-plan').innerText()
check('计划标题写明考试统一复习计划与预算', planTitle.includes('考试统一复习计划') && planTitle.includes('10 分钟'), planTitle)

await A.page.locator('.plan-groups').first().waitFor({ state: 'visible' })
const groups = await A.page.locator('.plan-groups').first().innerText()
check('按课程分组展示两门课程', groups.includes('生物') && groups.includes('高等数学'), groups.replace(/\n/g, ' / '))
check('统一计划合计不超预算', groups.includes('10 / 10 分钟'), groups.split('\n').slice(-2).join(' / '))

await A.page.locator('.course-tab', { hasText: /^生物$/ }).click()
await A.page.waitForTimeout(1200)
const bioPlan = await A.page.locator('#course-plan').innerText()
const bioCurrent = await A.page.locator('.mini-head', { hasText: '当前课程任务：生物' }).count()
check('切换课程后仍显示同一份统一计划', bioPlan.includes('考试统一复习计划') && bioCurrent > 0, `${bioPlan} / 当前课程头 ${bioCurrent}`)

await A.page.locator('.course-tab', { hasText: /^高等数学$/ }).click()
await A.page.waitForTimeout(1200)
const courseSection = A.page.locator('section.card', { hasText: '课程 · 考试 · 共享' }).first()
const nodeIndex = await A.page.evaluate(async ({ mid, nid }) => {
  const r = await fetch(`/api/materials/${mid}/state`, { credentials: 'include' })
  const st = await r.json()
  return st.nodes.findIndex((n) => n.id === nid)
}, { mid: data.mid1, nid: data.nid1 })
await courseSection.locator('.knode').nth(Math.max(0, nodeIndex)).click()
await courseSection.locator('#course-detail').waitFor({ state: 'visible' })
const nodeText = await courseSection.locator('#course-detail').innerText()
check('课程地图节点显示待独立验证', nodeText.includes('待独立验证'), nodeText.slice(0, 60))
check('节点依据保留提示辅助且不计独立', nodeText.includes('提示辅助') && nodeText.includes('不计入独立'), nodeText.split('\n').find((x) => x.includes('依据')) || '')
await A.page.screenshot({ path: `${OUT}/unverified-in-course-map.png`, fullPage: true })

const materialPanel = A.page.locator('.card', { hasText: '导入考试材料' }).first()
const materialPlan = await materialPanel.innerText()
check('材料面板显示统一复习计划', materialPlan.includes('统一复习计划') && materialPlan.includes('本材料已排 / 考试统一计划'), materialPlan.split('\n').find((x) => x.includes('统一复习计划')) || '')

await A.page.screenshot({ path: `${OUT}/cross-course-plan-desktop.png`, fullPage: true })

const M = await newPage(browser, data.token, { width: 390, height: 844 })
await selectExam(M.page)
await M.page.locator('.plan-groups').first().waitFor({ state: 'visible' })
const mobileGroups = await M.page.locator('.plan-groups').first().innerText()
check('手机视口可见统一计划分组与预算', mobileGroups.includes('10 / 10 分钟') && mobileGroups.includes('高等数学'), mobileGroups.replace(/\n/g, ' / '))
await M.page.screenshot({ path: `${OUT}/cross-course-plan-mobile.png`, fullPage: true })

const B = await newPage(browser, null, { width: 1366, height: 1000 })
const bCheck = await B.page.evaluate(async ({ mid, nid, cid }) => {
  const st = await (await fetch(`/api/materials/${mid}/state`, { credentials: 'include' })).json()
  const c = await (await fetch(`/api/courses/${cid}`, { credentials: 'include' })).json()
  const mn = st.nodes.find((n) => n.id === nid)
  const cn = c.nodes.find((n) => n.id === nid)
  return {
    materialStatus: mn?.status,
    courseStatus: cn?.status,
    independent: cn?.independent_correct,
    hint: cn?.hint_attempts
  }
}, { mid: data.mid1, nid: data.nid1, cid: data.math_course })
check('其他账号看到共享材料/课程节点为未测', bCheck.materialStatus === 'untested' && bCheck.courseStatus === 'untested', JSON.stringify(bCheck))
check('其他账号不混入他人证据', bCheck.independent === 0 && bCheck.hint === 0, JSON.stringify(bCheck))
await B.page.screenshot({ path: `${OUT}/cross-course-plan-b-untested.png`, fullPage: true })

await browser.close()
const out = {
  ...results,
  passed: results.checks.filter((c) => c.ok).length,
  failed: results.checks.filter((c) => !c.ok).length,
}
fs.writeFileSync(`${OUT}/cross-course-plan-ui-results.json`, JSON.stringify(out, null, 2))
console.log(`RESULT ${out.passed} passed, ${out.failed} failed`)
if (out.failed) process.exit(1)