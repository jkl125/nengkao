import fs from 'node:fs'
import { chromium } from 'playwright-core'

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
const URL = 'http://127.0.0.1:18080/'
const OUT = 'docs/screenshots'
const tokens = JSON.parse(fs.readFileSync('.tmp_pg_attempt_scope_tokens.json', 'utf8'))
const results = { startedAt: new Date().toISOString(), checks: [] }

function check(name, ok, detail = '') {
  results.checks.push({ name, ok: Boolean(ok), detail })
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ' :: ' + detail : ''}`)
}

async function api(page, path, opts = {}) {
  return page.evaluate(async ({ path, opts }) => {
    const init = { credentials: 'include', ...opts }
    if (opts.body && typeof opts.body === 'object') {
      init.headers = { 'Content-Type': 'application/json' }
      init.body = JSON.stringify(opts.body)
    }
    const r = await fetch(path, init)
    return { status: r.status, body: await r.json().catch(() => ({})) }
  }, { path, opts })
}

async function newPage(browser, token, viewport) {
  const ctx = await browser.newContext({ viewport })
  await ctx.addCookies([{ name: 'nengkao_sid', value: token, domain: '127.0.0.1', path: '/' }])
  const page = await ctx.newPage()
  page.setDefaultTimeout(120000)
  await page.goto(URL, { waitUntil: 'networkidle' })
  await page.waitForTimeout(1200)
  return { ctx, page }
}

async function openNode(page, mid, nid) {
  await api(page, `/api/materials/${mid}/activate`, { method: 'POST' })
  await page.reload({ waitUntil: 'networkidle' })
  await page.waitForTimeout(1200)
  const state = (await api(page, `/api/materials/${mid}/state`)).body
  const index = state.nodes.findIndex((n) => n.id === nid)
  await page.locator('.knode').nth(Math.max(0, index)).click()
  await page.locator('#node-detail').waitFor({ state: 'visible' })
  return state
}

const browser = await chromium.launch({ executablePath: CHROME, headless: true })

const D = await newPage(browser, tokens.a, { width: 1366, height: 900 })
await api(D.page, `/api/materials/${tokens.mid}/activate`, { method: 'POST' })
await D.page.reload({ waitUntil: 'networkidle' })
await D.page.waitForTimeout(1200)

const shareText = await D.page.locator('.share-box').first().innerText()
check('共享区展示原件总页数', shareText.includes('原件总页数：2 页'), shareText.split('\n').slice(0, 6).join(' / '))
check('共享区展示已导入页码', shareText.includes('已导入页码：2'))
check('共享区展示对外共享页码', shareText.includes('对外共享页码：') && shareText.includes('2'))
check('共享区保留来源/许可说明', shareText.includes('演示审核流程') && shareText.includes('版权审核'))

const st = await openNode(D.page, tokens.mid, tokens.nid)
const detail = await D.page.locator('#node-detail').innerText()
check('节点状态显示较熟练', detail.includes('较熟练'), detail.slice(0, 40))
check('依据使用独立答对口径', detail.includes('独立作答') && detail.includes('独立答对'), detail.split('\n').find((x) => x.includes('依据')) || '')
check('依据标注原题重做不计入独立', detail.includes('原题重做') && detail.includes('不计入独立'))
check('依据标注提示辅助不计入独立', detail.includes('提示辅助') && detail.includes('不计入独立'))
await D.page.screenshot({ path: `${OUT}/attempt-scope-desktop.png`, fullPage: true })

await openNode(D.page, tokens.mid2, tokens.nid2)
const detail2 = await D.page.locator('#node-detail').innerText()
check('仅有提示辅助时显示待独立验证', detail2.includes('待独立验证'), detail2.slice(0, 40))
check('待独立验证的依据为零独立答对', detail2.includes('独立答对 0 道') && detail2.includes('提示辅助 1 次'), detail2.split('\n').find((x) => x.includes('依据')) || '')
await D.page.screenshot({ path: `${OUT}/attempt-unverified-desktop.png`, fullPage: true })

const B = await newPage(browser, tokens.b, { width: 1366, height: 900 })

const blocked = await B.page.evaluate(async (mid) => {
  const r = await fetch(`/api/materials/${mid}/pages/1/preview.png`, { credentials: 'include' })
  return { status: r.status, type: r.headers.get('content-type') || '' }
}, tokens.mid)
check('共享用户在浏览器内直接请求未共享页被拒', blocked.status === 403, JSON.stringify(blocked))

const src = await B.page.evaluate(async (mid) => {
  const r = await fetch(`/api/materials/${mid}/source`, { credentials: 'include' })
  return { status: r.status, type: r.headers.get('content-type') || '', bytes: (await r.arrayBuffer()).byteLength }
}, tokens.mid)
check('共享用户下载到共享范围 PDF', src.status === 200 && src.type.startsWith('application/pdf') && src.bytes > 1000, JSON.stringify(src))

const M = await newPage(browser, tokens.a, { width: 390, height: 844 })
await api(M.page, `/api/materials/${tokens.mid}/activate`, { method: 'POST' })
await M.page.reload({ waitUntil: 'networkidle' })
await M.page.waitForTimeout(1200)
const mobileShare = await M.page.locator('.share-box').first().innerText()
check('手机视口展示共享范围', mobileShare.includes('对外共享页码') && mobileShare.includes('已导入页码'), mobileShare.split('\n').slice(0, 5).join(' / '))
await M.page.screenshot({ path: `${OUT}/attempt-scope-mobile.png`, fullPage: true })

await browser.close()
const out = {
  ...results,
  passed: results.checks.filter((c) => c.ok).length,
  failed: results.checks.filter((c) => !c.ok).length,
}
fs.writeFileSync(`${OUT}/attempt-scope-ui-results.json`, JSON.stringify(out, null, 2))
console.log(`RESULT ${out.passed} passed, ${out.failed} failed`)
if (out.failed) process.exit(1)