/**
 * 小考的海 Web 验收（真实 Chrome + 本地 18080 + 真实 PostgreSQL 数据）。
 *
 * 运行前由协调者准备好本地容器与具有真实考试/材料的验收账号。
 * 凭据只在运行时从 .tmp_readiness_credentials.json 读取，不打印、不落盘；
 * storageState 只保存在内存里，不写入任何文件。脚本不创建考试或知识点，
 * 不写模型 Key，不修改后端，不制造学习成果。
 */
const fs = require('fs')
const path = require('path')
const { randomUUID } = require('crypto')
const ROOT = path.resolve(__dirname, '..', '..')
const BASE = process.env.NENGKAO_BASE_URL || 'http://127.0.0.1:18080'
const CHROME = process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const OUT = path.join(ROOT, 'docs', 'screenshots', 'ocean-20261209-web')
const CRED_PATH = path.join(ROOT, '.tmp_readiness_credentials.json')
const { chromium, request } = require(path.join(ROOT, 'node_modules', 'playwright-core'))

fs.mkdirSync(OUT, { recursive: true })
const checks = []
const screenshots = []
let browser
let api
let page
let storage
let originalCompanion = null
let originalCurrentExamId = null
let originalExam = null
let chosenExamId = null

function check(name, pass, detail) {
  checks.push({ name, pass: Boolean(pass), ...(detail !== undefined ? { detail } : {}) })
  console.log(`${name}: ${Boolean(pass)}`)
  if (!pass) throw new Error(name)
}
async function shot(name) {
  await page.screenshot({
    path: path.join(OUT, name),
    fullPage: false,
    // 账号名属于运行时凭据的一部分，不进入验收截图。
    mask: [page.locator('.account-entry')]
  })
  screenshots.push(name)
  console.log(`screenshot: ${name}`)
}
async function apiJson(pathname, options) {
  const res = await api.fetch(pathname, options)
  let data = {}
  try {
    data = await res.json()
  } catch {
    data = {}
  }
  return { status: res.status(), ok: res.ok(), data }
}
async function fedCount() {
  const { ok, data } = await apiJson('/api/companion')
  return ok ? Number(data.fed_today_count) || 0 : null
}
async function go(hash) {
  await page.goto(`${BASE}/${hash}`, { waitUntil: 'networkidle' })
  await page.locator('.workspace-main').waitFor({ state: 'visible', timeout: 20000 })
}
async function waitAccountLoaded() {
  await page.waitForFunction(() => {
    const el = document.querySelector('.account-name')
    return Boolean(el && el.textContent && !el.textContent.includes('访客'))
  }, null, { timeout: 15000 })
}
async function noOverflow(label) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1)
  check(`${label} 无横向溢出`, !overflow, overflow ? await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    innerWidth
  })) : undefined)
}

;(async () => {
  check('验收账号凭据文件存在', fs.existsSync(CRED_PATH))
  // 只读取一次；不输出内容。
  const credentials = JSON.parse(fs.readFileSync(CRED_PATH, 'utf8'))
  api = await request.newContext({ baseURL: BASE, timeout: 60000 })
  const login = await api.post('/api/auth/login', { data: credentials })
  check('验收账号登录成功', login.ok(), { status: login.status() })
  storage = await api.storageState()

  // ---------- 真实考试与知识权限 ----------
  const examsRes = await apiJson('/api/exams')
  check('读取真实考试列表成功', examsRes.ok && Array.isArray(examsRes.data.exams), { status: examsRes.status })
  const exams = examsRes.data.exams || []
  originalCurrentExamId = examsRes.data.current_exam_id || null
  originalExam = exams.find((item) => item.id === originalCurrentExamId) || null
  const ordered = [...exams].sort((a, b) => Number(b.id === examsRes.data.current_exam_id) - Number(a.id === examsRes.data.current_exam_id))
  let exam = null
  let knowledge = null
  for (const candidate of ordered) {
    const k = await apiJson(`/api/companion/knowledge?exam_id=${encodeURIComponent(candidate.id)}`)
    if (k.ok && Array.isArray(k.data.items) && k.data.items.length) {
      exam = candidate
      knowledge = k.data
      break
    }
  }
  check('验收账号有可投喂的真实考点', Boolean(exam && knowledge), { examCount: exams.length })
  chosenExamId = exam.id
  const selected = await apiJson(`/api/exams/${encodeURIComponent(exam.id)}/select`, {
    method: 'POST',
    data: {
      exam_date: exam.settings?.exam_date || null,
      daily_minutes: exam.settings?.daily_minutes || 30
    }
  })
  check('把有知识点的真实考试设为当前考试', selected.ok, { status: selected.status })

  const knowledgeRes = await apiJson(`/api/companion/knowledge?exam_id=${encodeURIComponent(exam.id)}`)
  check('知识接口返回固定 DTO', knowledgeRes.ok &&
    knowledgeRes.data.exam_id === exam.id &&
    Array.isArray(knowledgeRes.data.items) &&
    typeof knowledgeRes.data.fed_today_count === 'number' &&
    typeof knowledgeRes.data.note === 'string', { status: knowledgeRes.status })
  const items = knowledgeRes.data.items
  const invalid = items.filter((item) => !item.node_id || !item.material_id || !item.title ||
    !Number.isFinite(Number(item.page_no)) || !item.evidence_quote || item.evidence_verified !== true ||
    typeof item.fed_today !== 'boolean')
  check('知识项都有标题/材料/物理页/已验证引文', invalid.length === 0, invalid[0])
  const firstItem = items[0]

  const bogusExam = randomUUID()
  const unauthorizedKnowledge = await apiJson(`/api/companion/knowledge?exam_id=${encodeURIComponent(bogusExam)}`)
  check('无权或不存在的考试读取知识为 404', unauthorizedKnowledge.status === 404, { status: unauthorizedKnowledge.status })
  const unauthorizedFeed = await apiJson('/api/companion/feed', {
    method: 'POST',
    data: { exam_id: bogusExam, node_id: firstItem.node_id }
  })
  check('无权考试投喂为 404', unauthorizedFeed.status === 404, { status: unauthorizedFeed.status })
  const unknownNode = await apiJson('/api/companion/feed', {
    method: 'POST',
    data: { exam_id: exam.id, node_id: randomUUID() }
  })
  check('未知知识点投喂为 404', unknownNode.status === 404, { status: unknownNode.status })

  // 偏好部分合并：先保存 placement，验证旧 motion 不丢。
  const profileBefore = await apiJson('/api/companion')
  check('读取陪伴偏好成功', profileBefore.ok, { status: profileBefore.status })
  originalCompanion = profileBefore.data
  const motionBefore = profileBefore.data.prefs?.motion || 'standard'
  const placementOnly = await apiJson('/api/companion', { method: 'PUT', data: { prefs: { placement: 'global' } } })
  check('PUT prefs 部分合并后 placement=global', placementOnly.ok && placementOnly.data.prefs?.placement === 'global',
    { status: placementOnly.status })
  check('PUT prefs 部分合并保留原 motion', placementOnly.data.prefs?.motion === motionBefore,
    { before: motionBefore, after: placementOnly.data.prefs?.motion })
  const standard = await apiJson('/api/companion', {
    method: 'PUT',
    data: { prefs: { motion: 'standard', placement: 'global' }, hidden: false, quiet: false }
  })
  check('准备标准动效/各页面陪伴', standard.ok && standard.data.prefs?.placement === 'global' && standard.data.hidden === false,
    { status: standard.status })

  // ---------- 浏览器 ----------
  browser = await chromium.launch({ executablePath: CHROME, headless: true })
  const context = await browser.newContext({ storageState: storage, viewport: { width: 1366, height: 900 } })
  page = await context.newPage()
  const pageErrors = []
  page.on('pageerror', (error) => pageErrors.push(error.message))

  // 各页面陪伴：桌面可见、面板按需展开、键盘可操作。
  await go('#/today')
  await waitAccountLoaded()
  const dock = page.locator('[data-testid="companion-dock"]')
  await dock.waitFor({ state: 'visible', timeout: 15000 })
  check('默认各页面陪伴：桌面今日页出现浮动小考', await dock.isVisible())
  check('未点击时面板不展开', await page.locator('[data-testid="companion-panel"]').count() === 0)
  const character = page.locator('[data-testid="companion-character"]')
  const characterBoxBefore = await character.boundingBox()
  check('浮动小考有可见鱼体', Boolean(characterBoxBefore && characterBoxBefore.width >= 44 && characterBoxBefore.height >= 44),
    characterBoxBefore)
  await character.click()
  await page.locator('[data-testid="companion-panel"]').waitFor({ state: 'visible', timeout: 5000 })
  check('点击鱼体才展开面板', await page.locator('[data-testid="companion-panel"]').isVisible())
  await page.keyboard.press('Escape')
  check('Escape 收起面板', await page.locator('[data-testid="companion-panel"]').count() === 0)
  await character.focus()
  const keyBoxBefore = await character.boundingBox()
  await page.keyboard.press('ArrowLeft')
  await page.waitForTimeout(120)
  const keyBoxAfter = await character.boundingBox()
  check('方向键可移动浮动小考', Boolean(keyBoxBefore && keyBoxAfter && keyBoxAfter.x < keyBoxBefore.x - 4),
    { before: keyBoxBefore?.x, after: keyBoxAfter?.x })

  // 拖动只抑制拖动中的页面滚动，抬起后恢复。
  await go('#/records')
  const scrollInfo = await page.evaluate(() => ({
    max: Math.max(0, document.documentElement.scrollHeight - innerHeight),
    y: scrollY
  }))
  check('记录页有足够滚动空间', scrollInfo.max >= 120, scrollInfo)
  await page.evaluate(() => window.scrollTo(0, 40))
  await page.waitForTimeout(150)
  const scrollStart = await page.evaluate(() => window.scrollY)
  const dragBox = await character.boundingBox()
  check('记录页可滚动且浮动小考可见', scrollStart > 20 && Boolean(dragBox), { scrollStart, max: scrollInfo.max })
  await page.mouse.move(dragBox.x + dragBox.width / 2, dragBox.y + dragBox.height / 2)
  await page.mouse.down()
  await page.mouse.move(dragBox.x + dragBox.width / 2 + 90, dragBox.y + dragBox.height / 2 - 50, { steps: 8 })
  await page.mouse.wheel(0, 600)
  await page.waitForTimeout(250)
  const scrollDuring = await page.evaluate(() => window.scrollY)
  check('拖动中小考期间页面不滚走', Math.abs(scrollDuring - scrollStart) <= 2, { scrollStart, scrollDuring })
  await page.mouse.up()
  await page.waitForTimeout(200)
  const draggedBox = await character.boundingBox()
  await page.mouse.wheel(0, 420)
  await page.waitForTimeout(350)
  const scrollAfter = await page.evaluate(() => window.scrollY)
  check('抬起后页面滚动恢复', scrollAfter > scrollStart + 40, { scrollStart, scrollAfter, max: scrollInfo.max })
  const savedKeys = await page.evaluate(() => Object.keys(localStorage).filter((key) => key.startsWith('nengkao:companion-pos:web:')))
  check('位置按账号+服务+设备写入本地', savedKeys.length > 0)
  await page.reload({ waitUntil: 'networkidle' })
  await dock.waitFor({ state: 'visible', timeout: 15000 })
  const reloadBox = await character.boundingBox()
  check('刷新后位置仍在拖动附近', Boolean(reloadBox && draggedBox &&
    Math.abs(reloadBox.x - draggedBox.x) < 80 && Math.abs(reloadBox.y - draggedBox.y) < 80),
    { dragged: draggedBox, reload: reloadBox })
  await shot('global-desktop.png')

  // 手机上也可见，且不压住底部导航。
  await page.setViewportSize({ width: 390, height: 844 })
  await go('#/today')
  await dock.waitFor({ state: 'visible', timeout: 15000 })
  const mobileDock = await dock.boundingBox()
  const mobileNav = await page.locator('.mobile-nav').boundingBox()
  check('手机上各页面陪伴仍可见', Boolean(mobileDock && mobileDock.width >= 44), mobileDock)
  check('手机鱼体在底部导航上方', Boolean(mobileDock && mobileNav && mobileDock.y + mobileDock.height <= mobileNav.y + 2),
    { dock: mobileDock, nav: mobileNav })
  await noOverflow('手机今日页')
  await character.click()
  await page.locator('[data-testid="companion-panel"]').waitFor({ state: 'visible', timeout: 5000 })
  const mobilePanel = await page.locator('[data-testid="companion-panel"]').boundingBox()
  check('手机面板在视口内', Boolean(mobilePanel && mobilePanel.x >= -1 && mobilePanel.x + mobilePanel.width <= 391),
    mobilePanel)
  await shot('global-mobile.png')
  await page.keyboard.press('Escape')

  // ---------- 抽象的层叠海浪 ----------
  await page.setViewportSize({ width: 1366, height: 900 })
  await go('#/companion')
  const fish = page.locator('[data-testid="ocean-fish"]')
  await fish.waitFor({ state: 'visible', timeout: 15000 })
  check('海洋页只保留一只主鱼', await fish.count() === 1 && await page.locator('[data-testid="companion-dock"]').count() === 0,
    { fish: await fish.count(), dock: await page.locator('[data-testid="companion-dock"]').count() })
  check('海洋场景不再使用位图背景', await page.locator('.ocean-stage img').count() === 0)
  const layers = page.locator('[data-testid="ocean-waves"] .wave-track')
  check('三层几何海浪都在', await layers.count() === 3, { layers: await layers.count() })
  const layerInfo = await page.evaluate(() => {
    const stages = Array.from(document.querySelectorAll('[data-testid="ocean-waves"] .wave-track'))
    return stages.map((layer) => {
      const path = layer.querySelector('path')
      const style = getComputedStyle(path)
      return {
        fill: style.fill,
        opacity: style.opacity,
        animation: getComputedStyle(layer).animationName,
        paths: layer.querySelectorAll('path').length
      }
    })
  })
  check('海浪层有各自的颜色与实际路径', layerInfo.length === 3 &&
    new Set(layerInfo.map((layer) => layer.fill)).size === 3 &&
    layerInfo.every((layer) => layer.paths >= 2), layerInfo)
  check('标准动效下海浪有游动动画', layerInfo.every((layer) => layer.animation && layer.animation !== 'none'), layerInfo)
  const transformBefore = await page.evaluate(() => getComputedStyle(document.querySelector('.wave-track.far')).transform)
  await page.waitForTimeout(700)
  const transformAfter = await page.evaluate(() => getComputedStyle(document.querySelector('.wave-track.far')).transform)
  check('海浪实际在移动而不是静止贴图', transformBefore !== transformAfter, { transformBefore, transformAfter })
  await shot('ocean-day-desktop.png')

  const dayFill = await page.evaluate(() => getComputedStyle(document.querySelector('.wave-track.far path')).fill)
  await page.locator('.sea-top button').click()
  await page.waitForTimeout(300)
  check('夜晚模式切换抽象海色', await page.locator('[data-testid="ocean-waves"].night').count() === 1)
  const nightFill = await page.evaluate(() => getComputedStyle(document.querySelector('.wave-track.far path')).fill)
  check('昼夜色值确实不同', dayFill !== nightFill, { dayFill, nightFill })
  await shot('ocean-night-desktop.png')
  await page.locator('.sea-top button').click()

  // 减少动效：海浪停帧，手动互动仍可。
  const reduce = await apiJson('/api/companion', { method: 'PUT', data: { prefs: { motion: 'reduce' } } })
  check('设置减少动态', reduce.ok && reduce.data.prefs?.motion === 'reduce', { status: reduce.status })
  await page.reload({ waitUntil: 'networkidle' })
  await fish.waitFor({ state: 'visible', timeout: 15000 })
  const reducedWave = await page.evaluate(() => {
    const layer = document.querySelector('.wave-track.far')
    const waves = document.querySelector('[data-testid="ocean-waves"]')
    return { animation: getComputedStyle(layer).animationName, staticClass: waves.classList.contains('static') }
  })
  check('减少动效时海浪停帧', reducedWave.staticClass && reducedWave.animation === 'none', reducedWave)
  const logBefore = await page.locator('.sea-log p').first().textContent()
  await page.getByRole('button', { name: '摸摸', exact: true }).click()
  await page.waitForTimeout(250)
  const logAfter = await page.locator('.sea-log p').first().textContent()
  check('减少动效时手动摸摸仍可交互', logBefore !== logAfter, { logBefore, logAfter })
  const restoreMotion = await apiJson('/api/companion', {
    method: 'PUT',
    data: { prefs: { motion: 'standard', placement: 'global' }, hidden: false }
  })
  check('恢复标准动效', restoreMotion.ok && restoreMotion.data.prefs?.motion === 'standard')
  await page.reload({ waitUntil: 'networkidle' })
  await fish.waitFor({ state: 'visible', timeout: 15000 })

  // ---------- 知识投喂：主动选择、服务端幂等、真实引用 ----------
  await page.locator('[data-testid="knowledge-open"]').click()
  await page.locator('[data-testid="knowledge-deck"]').waitFor({ state: 'visible', timeout: 10000 })
  await page.keyboard.press('Escape')
  await page.locator('[data-testid="knowledge-deck"]').waitFor({ state: 'detached', timeout: 5000 })
  check('Escape 关闭知识投喂面板', await page.locator('[data-testid="knowledge-deck"]').count() === 0)
  await page.locator('[data-testid="knowledge-open"]').click()
  await page.locator('[data-testid="knowledge-deck"]').waitFor({ state: 'visible', timeout: 10000 })
  await page.locator('[data-testid="knowledge-item"]').first().waitFor({ state: 'visible', timeout: 15000 })
  const uiItems = page.locator('[data-testid="knowledge-item"]')
  check('知识投喂只列出真实考点', await uiItems.count() > 0, { count: await uiItems.count() })
  const firstUiItem = uiItems.first()
  const uiNodeId = await firstUiItem.getAttribute('data-node-id')
  const apiItem = items.find((item) => item.node_id === uiNodeId)
  check('UI 考点与接口知识点一致', Boolean(apiItem), { uiNodeId })
  const countBefore = await fedCount()
  check('读取投喂计数成功', Number.isFinite(countBefore), { countBefore })
  await firstUiItem.locator('[data-testid="knowledge-feed"]').click()
  await page.waitForTimeout(350)
  await shot('knowledge-chase-desktop.png')
  const doneResult = page.locator('[data-testid="knowledge-result"][data-state="done"]')
  await doneResult.waitFor({ state: 'visible', timeout: 25000 })
  const resultText = await doneResult.textContent()
  check('投喂后显示考点标题', resultText.includes(apiItem.title), { title: apiItem.title })
  check('投喂后显示材料与物理页码', resultText.includes(apiItem.material_filename) && resultText.includes(`第 ${apiItem.page_no} 页`),
    { material: apiItem.material_filename, page: apiItem.page_no })
  check('投喂后显示原文依据', resultText.includes(apiItem.evidence_quote.slice(0, 24)), { quote: apiItem.evidence_quote.slice(0, 24) })
  check('投喂后明确不增加掌握度/成绩', resultText.includes('不增加作答、掌握度、计划或成绩'))
  const created = await doneResult.getAttribute('data-created')
  check('投喂结果显示服务端 created', created === 'true' || created === 'false', { created })
  const countAfter = await fedCount()
  check('首次投喂计数与 created 一致', created === 'true' ? countAfter === countBefore + 1 : countAfter === countBefore,
    { created, countBefore, countAfter })
  check('首次投喂计数只增不减', countAfter >= countBefore, { countBefore, countAfter })
  await doneResult.scrollIntoViewIfNeeded()
  await page.waitForTimeout(500)
  await shot('knowledge-result-desktop.png')

  // 重复当天同一知识点：服务端不增加。
  await page.locator('[data-testid="knowledge-repeat"]').click()
  await page.locator('[data-testid="knowledge-result"][data-state="chasing"]').waitFor({ state: 'visible', timeout: 5000 }).catch(() => {})
  await doneResult.waitFor({ state: 'visible', timeout: 25000 })
  const repeatCreated = await doneResult.getAttribute('data-created')
  const repeatText = await doneResult.textContent()
  const countRepeat = await fedCount()
  check('重复投喂服务端返回 created=false', repeatCreated === 'false', { repeatCreated })
  check('重复投喂明确提示今天已喂过', repeatText.includes('今天已投喂过') || repeatText.includes('服务端没有新增'), { repeatText: repeatText.slice(0, 80) })
  check('重复投喂不增加服务端计数', countRepeat === countAfter, { countAfter, countRepeat })
  const directRepeat = await apiJson('/api/companion/feed', {
    method: 'POST',
    data: { exam_id: exam.id, node_id: uiNodeId }
  })
  check('直接重复 POST 也幂等', directRepeat.ok && directRepeat.data.created === false &&
    Number(directRepeat.data.fed_today_count) === countRepeat,
    { status: directRepeat.status, created: directRepeat.data.created })

  // 受控 500：只验证 UI 不伪造成功且能重试；不伪造知识点或学习成果。
  let failNextFeed = true
  await page.route('**/api/companion/feed', async (route) => {
    if (failNextFeed) {
      failNextFeed = false
      await route.fulfill({
        status: 500,
        contentType: 'application/json',
        body: JSON.stringify({ detail: '验收注入的一次网络失败' })
      })
    } else {
      await route.continue()
    }
  })
  const stableItem = page.locator(`[data-testid="knowledge-item"][data-node-id="${uiNodeId}"]`)
  await stableItem.locator('[data-testid="knowledge-feed"]').click()
  const errorResult = page.locator('[data-testid="knowledge-result"][data-state="error"]')
  await errorResult.waitFor({ state: 'visible', timeout: 25000 })
  const errorText = await errorResult.textContent()
  check('投喂失败明确提示且不伪造成功', errorText.includes('这次没有投喂成功') && errorText.includes('没有伪造成功'),
    { text: errorText.slice(0, 120) })
  const countError = await fedCount()
  check('失败投喂不增加服务端计数', countError === countRepeat, { countRepeat, countError })
  await errorResult.getByRole('button', { name: '重试投喂', exact: true }).click()
  await doneResult.waitFor({ state: 'visible', timeout: 25000 })
  const retryCreated = await doneResult.getAttribute('data-created')
  const countRetry = await fedCount()
  check('失败后可重试并拿到服务端真实结果', retryCreated === 'true' || retryCreated === 'false', { retryCreated })
  check('重试结果与计数一致', retryCreated === 'true' ? countRetry === countError + 1 : countRetry === countError,
    { retryCreated, countError, countRetry })
  await page.unroute('**/api/companion/feed')

  // 深链学习 / 原文。
  const expectedMaterial = await doneResult.locator('header p').textContent()
  await page.locator('[data-testid="knowledge-study"]').click()
  await page.waitForURL(/#\/study/, { timeout: 10000 })
  const studyUrl = new URL(page.url())
  check('投喂卡可跳到该知识点学习', studyUrl.hash.includes(`nodeId=${encodeURIComponent(uiNodeId)}`) &&
    studyUrl.hash.includes(`materialId=${encodeURIComponent(apiItem.material_id)}`) &&
    studyUrl.hash.includes(`pageNo=${apiItem.page_no}`), { url: page.url(), expectedMaterial })
  await go('#/companion')
  await fish.waitFor({ state: 'visible', timeout: 15000 })
  await page.setViewportSize({ width: 390, height: 844 })
  await page.locator('[data-testid="knowledge-open"]').click()
  await page.locator('[data-testid="knowledge-deck"]').waitFor({ state: 'visible', timeout: 10000 })
  await page.waitForTimeout(650)
  await noOverflow('手机知识投喂页')
  const deckBox = await page.locator('[data-testid="knowledge-deck"]').boundingBox()
  check('手机知识投喂面板在视口内', Boolean(deckBox && deckBox.x >= -1 && deckBox.x + deckBox.width <= 391), deckBox)
  await noOverflow('手机海洋页')
  await shot('knowledge-mobile.png')

  // ---------- 陪伴范围设置：global / ocean / hidden ----------
  await page.setViewportSize({ width: 1366, height: 900 })
  await go('#/records')
  await page.getByRole('button', { name: '小考设置', exact: true }).click()
  await page.locator('[data-testid="placement-global"]').waitFor({ state: 'visible', timeout: 5000 })
  await page.locator('.feed-summary').scrollIntoViewIfNeeded()
  const summaryCount = Number((await page.locator('.feed-summary b').textContent())?.trim())
  check('设置页显示服务端今日投喂计数', summaryCount === countRetry, { summaryCount, countRetry })
  const feedHistory = page.locator('.feed-history')
  await feedHistory.waitFor({ state: 'visible', timeout: 5000 })
  const feedHistoryText = await feedHistory.textContent()
  check('最近投喂显示材料/页码与真实日期', /\d{4}[\/-]\d{2}[\/-]\d{2}/.test(feedHistoryText) &&
    feedHistoryText.includes(apiItem.material_filename), { text: feedHistoryText.slice(0, 160) })
  await page.locator('[data-testid="placement-ocean"]').check()
  await page.locator('[data-testid="companion-save"]').click()
  await page.locator('.records-ok').filter({ hasText: '仅小考的海' }).waitFor({ state: 'visible', timeout: 10000 })
  const oceanPref = await apiJson('/api/companion')
  check('设置“仅小考的海”已持久化', oceanPref.data.prefs?.placement === 'ocean' && oceanPref.data.hidden === false,
    { placement: oceanPref.data.prefs?.placement, hidden: oceanPref.data.hidden })
  await go('#/today')
  check('仅海洋模式下今日页没有第二只鱼', await page.locator('[data-testid="companion-dock"]').count() === 0)
  await go('#/companion')
  await fish.waitFor({ state: 'visible', timeout: 15000 })
  check('仅海洋模式仍保留海洋页主鱼', await fish.count() === 1 &&
    await page.locator('[data-testid="companion-dock"]').count() === 0)
  await page.setViewportSize({ width: 390, height: 844 })
  await go('#/today')
  const mobileEntry = page.locator('.mobile-companion-entry')
  check('仅海洋模式手机仍有明确入口', await mobileEntry.isVisible())
  await mobileEntry.click()
  await page.waitForURL(/#\/companion/, { timeout: 10000 })
  await fish.waitFor({ state: 'visible', timeout: 15000 })
  check('手机入口进入海洋页', page.url().includes('#/companion'))

  await page.setViewportSize({ width: 1366, height: 900 })
  await go('#/records')
  await page.getByRole('button', { name: '小考设置', exact: true }).click()
  await page.locator('[data-testid="placement-hidden"]').waitFor({ state: 'visible', timeout: 5000 })
  await page.locator('[data-testid="placement-hidden"]').check()
  await page.locator('[data-testid="companion-save"]').click()
  await page.locator('.records-ok').filter({ hasText: '隐藏' }).waitFor({ state: 'visible', timeout: 10000 })
  const hiddenPref = await apiJson('/api/companion')
  check('设置“隐藏”同时提交 hidden=true', hiddenPref.data.prefs?.placement === 'hidden' && hiddenPref.data.hidden === true,
    { placement: hiddenPref.data.prefs?.placement, hidden: hiddenPref.data.hidden })
  await go('#/today')
  check('隐藏模式今日页不再显示小考', await page.locator('[data-testid="companion-dock"]').count() === 0 &&
    await page.locator('[data-testid="companion-restore"]').count() === 0)
  await go('#/companion')
  await page.locator('.sea-hidden').waitFor({ state: 'visible', timeout: 10000 })
  check('隐藏模式海洋页给出恢复出口', (await page.locator('.sea-hidden').textContent()).includes('恢复各页面陪伴') &&
    await fish.count() === 0)

  // 恢复各页面陪伴并验证刷新后仍生效。
  await page.setViewportSize({ width: 1366, height: 900 })
  await go('#/records')
  await page.getByRole('button', { name: '小考设置', exact: true }).click()
  await page.locator('[data-testid="placement-global"]').waitFor({ state: 'visible', timeout: 5000 })
  await page.locator('[data-testid="placement-global"]').check()
  await page.locator('[data-testid="companion-save"]').click()
  await page.locator('.records-ok').filter({ hasText: '各页面陪伴' }).waitFor({ state: 'visible', timeout: 10000 })
  await shot('records-settings.png')
  await go('#/today')
  await dock.waitFor({ state: 'visible', timeout: 15000 })
  check('恢复各页面陪伴后今日页可见', await dock.isVisible())
  await page.reload({ waitUntil: 'networkidle' })
  await dock.waitFor({ state: 'visible', timeout: 15000 })
  const finalPref = await apiJson('/api/companion')
  check('陪伴范围刷新后持久', finalPref.data.prefs?.placement === 'global' && finalPref.data.hidden === false,
    { placement: finalPref.data.prefs?.placement, hidden: finalPref.data.hidden })

  // 跨页导航并保持单一鱼。
  await page.locator('.product-sidebar nav button', { hasText: '小考陪你' }).click()
  await page.waitForURL(/#\/companion/, { timeout: 10000 })
  await fish.waitFor({ state: 'visible', timeout: 15000 })
  check('导航到海洋页只有主鱼', await fish.count() === 1 &&
    await page.locator('[data-testid="companion-dock"]').count() === 0)
  await page.locator('.product-sidebar nav button', { hasText: '今日' }).click()
  await page.waitForURL(/#\/today/, { timeout: 10000 })
  await dock.waitFor({ state: 'visible', timeout: 15000 })
  check('导航回今日页恢复浮动小考', await dock.isVisible())

  await page.setViewportSize({ width: 390, height: 844 })
  for (const route of ['#/today', '#/records', '#/companion']) {
    await go(route)
    await noOverflow(`手机 ${route}`)
  }
  await page.setViewportSize({ width: 320, height: 720 })
  for (const route of ['#/today', '#/companion']) {
    await go(route)
    await noOverflow(`320px ${route}`)
  }
  check('浏览器无未捕获运行时错误', pageErrors.length === 0, pageErrors)

  // 最终恢复标准动效和各页面陪伴，避免验收账号停在临时状态。
  await apiJson('/api/companion', {
    method: 'PUT',
    data: { prefs: { motion: 'standard', placement: 'global' }, hidden: false, quiet: false }
  })
})().catch((error) => {
  checks.push({ name: '验收执行完成', pass: false, detail: error.message })
  console.error(`验收中止: ${error.message}`)
  process.exitCode = 1
}).finally(async () => {
  try {
    if (api && originalCompanion) {
      const prefs = originalCompanion.prefs || {}
      await api.put('/api/companion', {
        data: {
          prefs: {
            motion: prefs.motion || 'standard',
            placement: prefs.placement || (originalCompanion.hidden ? 'hidden' : 'global')
          },
          hidden: Boolean(originalCompanion.hidden),
          quiet: Boolean(originalCompanion.quiet)
        }
      })
    }
    if (api && originalCurrentExamId && originalCurrentExamId !== chosenExamId) {
      await api.post(`/api/exams/${encodeURIComponent(originalCurrentExamId)}/select`, {
        data: {
          exam_date: originalExam?.settings?.exam_date || null,
          daily_minutes: originalExam?.settings?.daily_minutes || 30
        }
      })
    }
  } catch { /* best-effort restore; never print credentials */ }
  try {
    if (browser) await browser.close()
  } catch { /* ignore */ }
  try {
    if (api) await api.dispose()
  } catch { /* ignore */ }
  const passed = checks.filter((item) => item.pass).length
  const failed = checks.filter((item) => !item.pass).length
  fs.writeFileSync(path.join(OUT, 'results.json'), JSON.stringify({
    scope: '真实 Chrome 1366/390/320 + 本地 18080 + 真实 PostgreSQL。覆盖抽象三层海浪、昼夜、减少动效、全局/仅海洋/隐藏、移动端可见、拖动滚动隔离与位置持久、知识投喂权限/幂等/深链、无横溢；另用一次受控 500 验证失败提示与重试，不伪造知识或学习成果。凭据仅运行时读取，未输出或保存。',
    checks,
    screenshots,
    passed,
    failed
  }, null, 2), 'utf8')
  console.log(JSON.stringify({ passed, failed, screenshots: screenshots.length }))
})
