import fs from 'node:fs'
import { chromium } from 'playwright-core'

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://127.0.0.1:18080/'
const RAW_DIR = 'docs/demo/raw'
const OUT = 'docs/demo/能考-本地演示初稿-desktop.webm'
const A_TOKEN = fs.readFileSync('.tmp_pg_newuser_token.txt', 'utf8').trim()
const B_TOKEN = fs.readFileSync('.tmp_demo_b_token.txt', 'utf8').trim()
const ids = JSON.parse(fs.readFileSync('.tmp_pg_assistant.json', 'utf8'))
const math = ids.math
fs.mkdirSync(RAW_DIR, { recursive: true })

const browser = await chromium.launch({ executablePath: CHROME, headless: true })
const ctx = await browser.newContext({
  viewport: { width: 1280, height: 720 },
  recordVideo: { dir: RAW_DIR, size: { width: 1280, height: 720 } }
})
const page = await ctx.newPage()
page.setDefaultTimeout(180000)
const video = page.video()
const t0 = Date.now()
function mark(label) {
  console.log(`MARK ${((Date.now() - t0) / 1000).toFixed(1)}s ${label}`)
}
async function overlay(title, sub) {
  await page.evaluate(({ title, sub }) => {
    let el = document.getElementById('demo-overlay')
    if (!el) {
      el = document.createElement('div')
      el.id = 'demo-overlay'
      document.body.appendChild(el)
    }
    el.style.cssText =
      'position:fixed;right:14px;bottom:14px;z-index:2147483647;background:rgba(18,26,46,.88);color:#fff;padding:9px 11px;border-radius:10px;font:12px/1.45 sans-serif;pointer-events:none;max-width:380px;box-shadow:0 6px 20px rgba(0,0,0,.25)'
    el.innerHTML = `<b>${title}</b><br><span style="color:#cfe0ff">${sub}</span>`
  }, { title, sub })
}
async function wait(ms) {
  await page.waitForTimeout(Math.round(ms * 1.45))
}
async function setCookie(token) {
  await ctx.addCookies([{ name: 'nengkao_sid', value: token, domain: '127.0.0.1', path: '/' }])
}
async function goto() {
  await page.goto(URL, { waitUntil: 'networkidle' })
  await wait(1500)
  await overlay('本地运行演示（非云部署）', '真实浏览器 + 本地 Docker / PostgreSQL 16 / Nginx')
}
async function waitAiReveal(selector, before, retryText = '重试') {
  try {
    await page.waitForFunction(
      ({ selector, before }) => document.querySelectorAll(selector).length > before,
      { selector, before },
      { timeout: 120000 }
    )
  } catch {
    const retry = page.locator('.feedback.err .link-btn', { hasText: retryText }).last()
    if (await retry.count()) {
      await retry.click()
      await page.waitForFunction(
        ({ selector, before }) => document.querySelectorAll(selector).length > before,
        { selector, before },
        { timeout: 120000 }
      )
    } else {
      throw new Error('AI 调用失败且未找到重试入口')
    }
  }
}

try {
  await setCookie(A_TOKEN)
  await goto()
  mark('opened')
  await wait(5000)

  const coursePanel = page.locator('section.card').filter({ hasText: '课程 · 考试 · 共享' }).first()
  await coursePanel.scrollIntoViewIfNeeded()
  await wait(7000)
  mark('course-context')

  const materialPanel = page.locator('section.card').filter({ hasText: '导入考试材料' }).first()
  await materialPanel.scrollIntoViewIfNeeded()
  await wait(6000)
  const matMeta = await page.locator('.mat-meta').first().innerText().catch(() => '')
  if (!matMeta.includes('nengkao-differentiation-formulas')) {
    await page.evaluate(async (mid) => {
      await fetch(`/api/materials/${mid}/activate`, { method: 'POST', credentials: 'include' })
    }, math.mid)
    await page.reload({ waitUntil: 'networkidle' })
    await wait(1500)
    await overlay('预生成材料与知识地图', '真实 MaaS 解析；现场不重复调用')
  }
  mark('material')
  const shareBox = page.locator('.share-box').first()
  if (await shareBox.count()) {
    await shareBox.scrollIntoViewIfNeeded()
    await overlay('本人材料与共享状态', '默认不公开；确认共享后才进入课程公共空间')
    await wait(7000)
    mark('share-box')
  }

  const state = await page.evaluate(async (mid) => (await fetch(`/api/materials/${mid}/state`, { credentials: 'include' })).json(), math.mid)
  const index = state.nodes.findIndex((n) => n.id === math.nid)
  await page.locator('.knode').nth(Math.max(0, index)).click()
  await page.locator('#node-detail').waitFor({ state: 'visible' })
  await wait(5000)
  if (await page.locator('#node-detail > .kv button', { hasText: '查看该页原文' }).count()) {
    await page.locator('#node-detail > .kv button', { hasText: '查看该页原文' }).first().click()
    await overlay('保留整页文本查看', '原页图片 + 逐页文本；不把材料放进公开静态目录')
    await wait(7000)
    mark('page-text')
  }
  await overlay('PDF 原页与物理页码', '保留原始 PDF；引用可回原页；整页文本仍可查看')
  await page.locator('#node-detail > .kv .pdf-open').click()
  await page.locator('.pdf-mask').waitFor({ state: 'visible' })
  await page.waitForFunction(() => {
    const im = document.querySelector('.pdf-img')
    return !!(im && im.complete && im.naturalWidth > 0)
  }, null, { timeout: 30000 }).catch(() => {})
  await wait(8000)
  mark('pdf-preview')
  await page.locator('.pdf-modal-head .link-btn').click()
  await wait(2000)
  const edge = page.locator('.edge-row').first()
  if (await edge.count()) {
    await edge.scrollIntoViewIfNeeded()
    await overlay('知识地图与先修关系', '建议关系可确认/删除；同名考点不合并')
    await wait(6000)
    mark('edges')
  }

  const mistakePanel = page.locator('section.card').filter({ hasText: '错题回顾' }).first()
  await mistakePanel.scrollIntoViewIfNeeded()
  await wait(7000)
  const redo = mistakePanel.locator('.mistake-item .chip-btn', { hasText: '原题重做' }).first()
  if (await redo.count()) {
    await redo.click()
    await page.locator('#mistake-redo').waitFor({ state: 'visible' })
    await overlay('错题回顾与原题重做入口', '演示仅打开入口，不提交；避免改变演示后的错题状态')
    await wait(9000)
    const closeRedo = page.locator('#mistake-redo .link-btn', { hasText: '关闭' }).first()
    if (await closeRedo.count()) await closeRedo.click()
    await wait(2000)
  }
  mark('mistakes')

  await page.getByText(/当前考试 · 今日复习计划/).first().scrollIntoViewIfNeeded().catch(() => {})
  await overlay('学习证据与今日计划', '按考试范围和每日预算；超出预算顺延并说明原因')
  await wait(9000)
  mark('plan')

  const simPanel = page.locator('section.card').filter({ hasText: '模拟考试' }).first()
  await simPanel.scrollIntoViewIfNeeded()
  await wait(3000)
  await overlay('预生成模拟考试结果', '真实 MaaS 命题；两阶段准备→开始→交卷')
  await simPanel.locator('.sim-list-row', { hasText: '新用户演示模拟卷' }).locator('button', { hasText: '查看结果' }).click()
  await page.locator('.sim-result').waitFor({ state: 'visible' })
  await wait(5000)
  await page.locator('.sim-review').first().scrollIntoViewIfNeeded().catch(() => {})
  await wait(8000)
  const secondReview = page.locator('.sim-review').nth(1)
  if (await secondReview.count()) {
    await secondReview.scrollIntoViewIfNeeded()
    await wait(5000)
  }
  mark('simulation-result')

  await page.locator('#node-assistant .assistant-box').first().scrollIntoViewIfNeeded()
  await wait(3000)
  await page.locator('#node-assistant .assistant-tabs button', { hasText: '学习提示' }).click()
  await overlay('预生成的助手历史（真实 AI）', '历史按账号隔离；刷新与重新登录可恢复')
  await wait(8000)
  await overlay('现场真实 AI 调用 · 学习提示', '只给方向，不显示正确选项或完整答案；非正式解析')
  const hintBefore = await page.locator('#node-assistant .assistant-msg.mode-hint').count()
  await page.locator('#node-assistant .assistant-panel.hint-panel .primary-btn').click()
  await waitAiReveal('#node-assistant .assistant-msg.mode-hint', hintBefore)
  await wait(9000)
  mark('hint-level1')

  const more = page.locator('#node-assistant .assistant-panel.hint-panel .chip-btn', { hasText: '更具体一点' })
  if (await more.count()) {
    await overlay('现场真实 AI 调用 · 更具体提示', '逐级递进；仍不公布正确选项')
    const h2 = await page.locator('#node-assistant .assistant-msg.mode-hint').count()
    await more.click()
    await waitAiReveal('#node-assistant .assistant-msg.mode-hint', h2)
    await wait(9000)
    mark('hint-level2')
  }

  await page.locator('#node-assistant .assistant-tabs button', { hasText: '我来讲一遍' }).click()
  await page.locator('#node-assistant .assistant-panel.explain-panel .assistant-input').fill(
    '两个因子相乘的导数，就是两个因子各自导数的乘积。'
  )
  await overlay('现场真实 AI 调用 · 我来讲一遍', '学习建议：讲对/遗漏/需纠正/材料外；不计入掌握度')
  const explainBefore = await page.locator('#node-assistant .assistant-msg.mode-explain').count()
  await page.locator('#node-assistant .assistant-panel.explain-panel .primary-btn').click()
  await waitAiReveal('#node-assistant .assistant-msg.mode-explain', explainBefore)
  await wait(6000)
  await page.locator('#node-assistant .assistant-msg.mode-explain .assistant-points').first().scrollIntoViewIfNeeded().catch(() => {})
  await wait(8000)
  mark('explain')

  await setCookie(B_TOKEN)
  await page.reload({ waitUntil: 'networkidle' })
  await wait(1800)
  await overlay('第二演示账号（预生成）', '同一共享课程；个人材料与模拟卷为空')
  await wait(7000)
  const bExamId = await page.evaluate(async () => {
    const data = await (await fetch('/api/exams', { credentials: 'include' })).json()
    const exam = data.exams.find((e) => e.is_public && e.name === '演示·高等数学')
    return exam ? exam.id : ''
  })
  if (bExamId) {
    const selector = page.locator('.exam-toolbar select.mode-select').first()
    if (await selector.count()) {
      await selector.selectOption(bExamId)
      await wait(6000)
    }
  }
  await page.locator('section.card').filter({ hasText: '导入考试材料' }).first().scrollIntoViewIfNeeded()
  await wait(7000)
  await page.locator('section.card').filter({ hasText: '课程 · 考试 · 共享' }).first().scrollIntoViewIfNeeded()
  await wait(9000)
  mark('second-account')

  await setCookie(A_TOKEN)
  await page.reload({ waitUntil: 'networkidle' })
  await wait(1800)
  await overlay('切回演示账号', '个人考试、材料与学习记录恢复')
  await wait(8000)
  await page.reload({ waitUntil: 'networkidle' })
  await wait(1500)
  await overlay('刷新后仍保留', '本地 PostgreSQL 持久化；非云部署')
  await wait(7000)
  const simPanelEnd = page.locator('section.card').filter({ hasText: '模拟考试' }).first()
  if (await simPanelEnd.count()) {
    await simPanelEnd.scrollIntoViewIfNeeded()
    await wait(5000)
  }
  mark('restored-refresh')

  await overlay('演示结束', '预生成数据与现场真实 AI 调用已分别标注；未使用假响应')
  await wait(6000)
} catch (err) {
  console.error('RECORD_FAILED', err)
  try { await page.screenshot({ path: 'docs/demo/record-failed.png', fullPage: true }) } catch {}
} finally {
  await ctx.close()
  try {
    const raw = await video.path()
    if (raw) {
      fs.copyFileSync(raw, OUT)
      console.log('VIDEO_SAVED', OUT, fs.statSync(OUT).size)
    }
  } catch (e) {
    console.error('VIDEO_SAVE_FAILED', e)
  }
  await browser.close()
}
mark('end')