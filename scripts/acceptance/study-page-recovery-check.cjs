// 独立验收：知识点页 / 助手页 / 原文页的页码、错误恢复与迟到响应守卫。
// 做真实转译后的行为断言（含失败→重试、迟到响应竞态）；不启动设备、不打包、不访问网络。
const fs = require('fs');
const esbuild = require('esbuild');
const Module = require('module');
const ts = require('typescript');

const root = process.cwd();
const helperPath = root + '/harmony/entry/src/main/ets/view/StudyPageRecovery.ets';
const sourceHelperPath = root + '/harmony/entry/src/main/ets/view/SourcePageRecovery.ets';
const pagePath = root + '/harmony/entry/src/main/ets/view/StudyPointPage.ets';
const tabPath = root + '/harmony/entry/src/main/ets/view/AssistantTab.ets';
const sourcePath = root + '/harmony/entry/src/main/ets/view/SourceTab.ets';

const results = [];
function check(name, ok, detail) {
  results.push({ name, ok: !!ok, detail: detail === undefined ? '' : String(detail) });
}
function same(name, actual, expected) {
  check(name, Object.is(actual, expected), actual);
}
function includes(name, text, part) {
  check(name, String(text).indexOf(part) >= 0, part);
}

function loadTsModule(path) {
  const src = fs.readFileSync(path, 'utf8');
  const js = esbuild.transformSync(src, { loader: 'ts', format: 'cjs' }).code;
  const m = new Module(path, module);
  m.paths = module.paths;
  m._compile(js, path);
  return { exports: m.exports, bytes: js.length };
}

let helper;
try {
  const loaded = loadTsModule(helperPath);
  helper = loaded.exports;
  check('study helper transform', true, loaded.bytes + ' bytes');
} catch (e) {
  check('study helper transform', false, e.message);
}

let sourceHelper;
try {
  const loaded = loadTsModule(sourceHelperPath);
  sourceHelper = loaded.exports;
  check('source helper transform', true, loaded.bytes + ' bytes');
} catch (e) {
  check('source helper transform', false, e.message);
}

if (helper) {
  same('normalize undefined', helper.normalizePageNo(undefined), 1);
  same('normalize 0', helper.normalizePageNo(0), 1);
  same('normalize -3', helper.normalizePageNo(-3), 1);
  same('normalize NaN', helper.normalizePageNo(NaN), 1);
  same('normalize 2.9', helper.normalizePageNo(2.9), 2);
  same('citation undefined', helper.citationPageNo(undefined), 0);
  same('citation 0', helper.citationPageNo(0), 0);
  same('citation -1', helper.citationPageNo(-1), 0);
  same('same page true', helper.samePageIdentity('m', 'n', 'm', 'n'), true);
  same('same page false', helper.samePageIdentity('m', 'n', 'm2', 'n'), false);
  includes('401 recovery advice', helper.recoveryText('登录已过期或尚未连接'), '我的');
  same('empty recovery fallback', helper.recoveryText('   '), '请求失败，请重试。');
  same('network 401 is not login', helper.recoveryText('原生请求参数错误（阶段：GET，NetworkKit 错误码 401，不是登录失效）').indexOf('我的'), -1);
  includes('403 recovery advice', helper.recoveryText('原页不可用或不在共享范围（403）'), '已共享');
  includes('404 recovery advice', helper.recoveryText('请求失败（404）'), '返回目录');
  same('citation 0 no undefined', helper.citationText(0, 'x').indexOf('undefined'), -1);
  includes('citation 0 label', helper.citationText(0, 'x'), '页码缺失');
  includes('citation page label', helper.citationText(2, 'q'), '第 2 页');
}

if (sourceHelper) {
  const g = new sourceHelper.SourceRequestGuard();
  const t1 = g.begin('m1', 3, 1);
  same('source begin current', g.isCurrent(t1, 'm1', 3, 1, false), true);
  g.invalidate();
  same('source invalidated token stale', g.isCurrent(t1, 'm1', 3, 1, false), false);

  const retry = g.begin('m1', 3, 1);
  same('source retry token current', g.isCurrent(retry, 'm1', 3, 1, false), true);
  same('source old token stale after retry', g.isCurrent(t1, 'm1', 3, 1, false), false);

  const oldPage = g.begin('m1', 4, 1);
  g.invalidate();
  const newPage = g.begin('m1', 5, 1);
  same('source old page stale', g.isCurrent(oldPage, 'm1', 5, 1, false), false);
  same('source new page current', g.isCurrent(newPage, 'm1', 5, 1, false), true);

  const oldAccount = g.begin('m1', 5, 1);
  g.invalidate();
  const newAccount = g.begin('m1', 5, 2);
  same('source old account stale', g.isCurrent(oldAccount, 'm1', 5, 2, false), false);
  same('source new account current', g.isCurrent(newAccount, 'm1', 5, 2, false), true);

  same('source disposed token stale', sourceHelper.sourceResultCurrent(g, newAccount, 'm1', 5, 2, true), false);
  same('source wrapped current', sourceHelper.sourceResultCurrent(g, newAccount, 'm1', 5, 2, false), true);
  same('source material mismatch stale', g.isCurrent(newAccount, 'm2', 5, 2, false), false);
}

function read(path) {
  return fs.readFileSync(path, 'utf8');
}
function stripNoise(text) {
  let out = '';
  let i = 0;
  while (i < text.length) {
    const c = text[i];
    const n = text[i + 1];
    if (c === '/' && n === '/') {
      while (i < text.length && text[i] !== '\n') { i++; }
      continue;
    }
    if (c === '/' && n === '*') {
      i += 2;
      while (i < text.length && !(text[i] === '*' && text[i + 1] === '/')) { i++; }
      i += 2;
      continue;
    }
    if (c === "'" || c === '"') {
      const q = c;
      i++;
      while (i < text.length) {
        if (text[i] === '\\') { i += 2; continue; }
        if (text[i] === q) { i++; break; }
        i++;
      }
      out += '""';
      continue;
    }
    out += c;
    i++;
  }
  return out;
}
function balanced(text) {
  const clean = stripNoise(text);
  const stack = [];
  let line = 1;
  const pairs = { ')': '(', ']': '[', '}': '{' };
  for (let i = 0; i < clean.length; i++) {
    const c = clean[i];
    if (c === '\n') { line++; continue; }
    if (c === '(' || c === '[' || c === '{') { stack.push({ c, line }); continue; }
    if (c === ')' || c === ']' || c === '}') {
      const top = stack.pop();
      if (!top || top.c !== pairs[c]) { return { ok: false, line, detail: 'unmatched ' + c }; }
    }
  }
  if (stack.length) { return { ok: false, line: stack[stack.length - 1].line, detail: 'unclosed ' + stack[stack.length - 1].c }; }
  return { ok: true, line: 0, detail: '' };
}

// ArkUI 的 build() 是 DSL，不能用 TS 解析；其余逻辑方法做一次真实 TS 语法解析。
function cutBlock(text, marker) {
  const idx = text.indexOf(marker);
  if (idx < 0) { return text; }
  const brace = text.indexOf('{', idx);
  if (brace < 0) { return text; }
  let depth = 0;
  let started = false;
  for (let i = brace; i < text.length; i++) {
    if (text[i] === '{') { depth++; started = true; }
    if (text[i] === '}') {
      depth--;
      if (started && depth === 0) { return text.slice(0, idx) + text.slice(i + 1); }
    }
  }
  return text;
}
function removeBuildBlock(text) {
  let out = text;
  function cut(marker) {
    const idx = out.indexOf(marker);
    if (idx < 0) return false;
    const brace = out.indexOf('{', idx);
    let depth = 0, quote = '', escaped = false;
    for (let i = brace; i < out.length; i++) {
      const c = out[i];
      if (quote) {
        if (escaped) escaped = false;
        else if (c === '\\') escaped = true;
        else if (c === quote) quote = '';
        continue;
      }
      if (c === "'" || c === '"' || c === '`') {quote=c;continue;}
      if (c === '{') depth++;
      if (c === '}' && --depth === 0) {out=out.slice(0,idx)+out.slice(i+1);return true;}
    }
    return false;
  }
  while(cut('@Builder')) {}
  cut('  build() {');
  return out;
}
function tsSyntax(text, name) {
  let body = removeBuildBlock(text);
  body = body.replace(/export\s+struct\s+/g, 'export class ');
  body = body.replace(/^\s*@Component\s*$/gm, '');
  body = body.replace(/@Watch\(['"][^'"]+['"]\)\s*/g, '');
  const out = ts.transpileModule(body, {
    fileName: name + '.ts',
    compilerOptions: { target: ts.ScriptTarget.ES2020, experimentalDecorators: true },
    reportDiagnostics: true
  });
  const errors = (out.diagnostics || []).filter(d => d.category === ts.DiagnosticCategory.Error);
  return { ok: errors.length === 0, detail: errors.map(d => ts.flattenDiagnosticMessageText(d.messageText, ' ')).join('; ') };
}

const page = read(pagePath);
const tab = read(tabPath);
const helperSrc = read(helperPath);
const source = read(sourcePath);
const sourceHelperSrc = read(sourceHelperPath);

const pageBalance = balanced(page);
check('page balanced', pageBalance.ok, pageBalance.detail + ' line ' + pageBalance.line);
const tabBalance = balanced(tab);
check('tab balanced', tabBalance.ok, tabBalance.detail + ' line ' + tabBalance.line);
const helperBalance = balanced(helperSrc);
check('helper balanced', helperBalance.ok, helperBalance.detail + ' line ' + helperBalance.line);
const sourceBalance = balanced(source);
check('source balanced', sourceBalance.ok, sourceBalance.detail + ' line ' + sourceBalance.line);
const sourceHelperBalance = balanced(sourceHelperSrc);
check('source helper balanced', sourceHelperBalance.ok, sourceHelperBalance.detail + ' line ' + sourceHelperBalance.line);

const pageSyntax = tsSyntax(page, 'StudyPointPage');
check('page logic TS syntax (build DSL excluded)', pageSyntax.ok, pageSyntax.detail);
const tabSyntax = tsSyntax(tab, 'AssistantTab');
check('tab logic TS syntax (build DSL excluded)', tabSyntax.ok, tabSyntax.detail);
const sourceSyntax = tsSyntax(source, 'SourceTab');
check('source logic TS syntax (build DSL excluded)', sourceSyntax.ok, sourceSyntax.detail);
const sourceHelperSyntax = tsSyntax(sourceHelperSrc, 'SourcePageRecovery');
check('source helper TS syntax', sourceHelperSyntax.ok, sourceHelperSyntax.detail);

check('page imports recovery helper', page.indexOf("from './StudyPageRecovery'") >= 0);
check('page normalizes route page', page.indexOf('normalizePageNo(this.param.pageNo)') >= 0);
check('page normalizes server page', page.indexOf('normalizePageNo(found.page_no)') >= 0);
check('page clears old citation on auth', /onAuthChange[\s\S]{0,320}this\.evidenceQuote = ''/.test(page));
check('page reappears usable', /aboutToAppear\(\)[\s\S]{0,90}this\.disposed = false/.test(page));
check('page invalidates stale response on hide', /aboutToDisappear\(\)[\s\S]{0,90}this\.seq\+\+/.test(page));
check('page shows refresh failure', page.indexOf('refreshMsg') >= 0 && page.indexOf('this.fetchNode(false)') >= 0);
check('page retry keeps route', /Button\('重试', \{ type: ButtonType\.Normal \}\)[\s\S]{0,240}this\.fetchNode\(true\)/.test(page));
check('page has no api path change', page.indexOf("'/api/") < 0 && page.indexOf('"/api/') < 0);

check('tab imports recovery helper', tab.indexOf("from './StudyPageRecovery'") >= 0);
check('tab reappears usable', /aboutToAppear\(\)[\s\S]{0,90}this\.disposed = false/.test(tab));
check('tab invalidates in-flight on hide', /aboutToDisappear\(\)[\s\S]{0,130}this\.sendSeq\+\+[\s\S]{0,80}this\.histSeq\+\+/.test(tab));
check('tab busy guard', /private async send\(\)[\s\S]{0,140}if \(this\.loading\)/.test(tab));
check('tab send identity guard', /askAssistant\(mid, nid, question, mode\)[\s\S]{0,620}samePageIdentity\(mid, nid, this\.materialId, this\.nodeId\)/.test(tab));
check('tab history identity guard', /assistantHistory\(mid, nid\)[\s\S]{0,420}samePageIdentity\(mid, nid/.test(tab));
check('tab auth clears old context', /onAuthChange[\s\S]{0,520}this\.feedback = undefined[\s\S]{0,360}this\.history = \[\]/.test(tab));
check('tab citation page guard', /private openCitation[\s\S]{0,260}citationPageNo\(c\.page_no\)[\s\S]{0,220}page <= 0/.test(tab));
check('tab favorite page guard', /private async favCitation[\s\S]{0,520}citationPageNo\(c\.page_no\)[\s\S]{0,220}page <= 0/.test(tab));
check('tab no fake empty history', tab.indexOf('this.history.length === 0 && !this.historyMsg') >= 0);
check('tab missing body not silent', tab.indexOf('这次没有返回可用内容') >= 0);
check('tab unsupported answer warned', tab.indexOf('supported === false') >= 0);
check('tab has no api path change', tab.indexOf("'/api/") < 0 && tab.indexOf('"/api/') < 0);
check(
  'tab favorite button needs valid page',
  /Button\('收藏', \{ type: ButtonType\.Normal \}\)[\s\S]{0,240}\.enabled\(!this\.favBusy && citationPageNo\(c\.page_no\) > 0\)/.test(tab)
);

check('source imports lifecycle guard', source.indexOf("from './SourcePageRecovery'") >= 0);
check('source watches material change', /@Prop @Watch\('onMaterialChange'\) materialId/.test(source));
check('source watches page change', /@Prop @Watch\('onPageChange'\) pageNo/.test(source));
check('source watches account change', source.indexOf("@StorageLink('authGen') @Watch('onAuthChange')") >= 0);
check('source reappears usable', /aboutToAppear\(\)[\s\S]{0,120}this\.disposed = false/.test(source));
check(
  'source hide invalidates and releases',
  /aboutToDisappear\(\)[\s\S]{0,220}this\.guard\.invalidate\(\)[\s\S]{0,100}this\.releasePixel\(\)/.test(source)
);
const activeRegion = source.slice(source.indexOf('onActiveChange'), source.indexOf('onPageChange(): void'));
check('source inactive invalidates', activeRegion.indexOf('this.guard.invalidate()') >= 0);
check(
  'source page/material/auth reset',
  /onPageChange\(\): void \{\s*this\.resetAndReload\(\);/.test(source) &&
    /onMaterialChange\(\): void \{\s*this\.resetAndReload\(\);/.test(source) &&
    /onAuthChange\(\): void \{\s*this\.resetAndReload\(\);/.test(source)
);
check(
  'source reset invalidates and releases',
  /private resetAndReload\(\): void \{[\s\S]{0,150}this\.guard\.invalidate\(\)[\s\S]{0,80}this\.releasePixel\(\)/.test(source)
);
const currentGuards = (source.match(/this\.current\(token\)/g) || []).length;
check('source success/catch/finally use current guard', currentGuards >= 4, currentGuards + ' uses');
check('source retry shown after failure', source.indexOf("this.msg ? '重试加载原页'") >= 0 && /else if \(!this\.loading\)/.test(source));
check('source has no api path change', source.indexOf("'/api/") < 0 && source.indexOf('"/api/') < 0);

function delay(ms) {
  return new Promise(resolve => setTimeout(resolve, ms));
}

// 用真实 SourceRequestGuard/sourceResultCurrent 模拟原文页的异步成功/失败与迟到收尾。
function fakePreview(guard, state, req, waitMs, fail) {
  const token = guard.begin(req.materialId, req.pageNo, req.authGen);
  state.loading = true;
  state.msg = '';
  const work = delay(waitMs).then(() => {
    if (fail) {
      throw new Error('原页不可用或不在共享范围（403）');
    }
    return 'buffer';
  });
  return work.then(
    () => {
      const current = sourceHelper.sourceResultCurrent(guard, token, req.materialId, req.pageNo, req.authGen, false);
      if (!current) {
        return { applied: false, failed: false };
      }
      state.loading = false;
      state.pixelPage = req.pageNo;
      state.appliedGen = req.authGen;
      state.msg = '';
      return { applied: true, failed: false };
    },
    e => {
      const current = sourceHelper.sourceResultCurrent(guard, token, req.materialId, req.pageNo, req.authGen, false);
      if (!current) {
        return { applied: false, failed: true };
      }
      state.loading = false;
      state.msg = e.message;
      return { applied: true, failed: true };
    }
  );
}

async function runBehaviorScenarios() {
  if (!sourceHelper) {
    return;
  }

  const retryGuard = new sourceHelper.SourceRequestGuard();
  const retryState = { pixelPage: 0, appliedGen: 0, loading: false, msg: '' };
  const failed = await fakePreview(retryGuard, retryState, { materialId: 'm1', pageNo: 3, authGen: 1 }, 5, true);
  same('behavior failure applied to message', failed.failed, true);
  same('behavior failure keeps page blank', retryState.pixelPage, 0);
  includes('behavior failure gives reason', retryState.msg, '403');
  const retried = await fakePreview(retryGuard, retryState, { materialId: 'm1', pageNo: 3, authGen: 1 }, 5, false);
  same('behavior retry applies', retried.applied, true);
  same('behavior retry loads same page', retryState.pixelPage, 3);
  same('behavior retry clears message', retryState.msg, '');

  const lateGuard = new sourceHelper.SourceRequestGuard();
  const lateState = { pixelPage: 0, appliedGen: 0, loading: false, msg: '' };
  const slowOld = fakePreview(lateGuard, lateState, { materialId: 'm1', pageNo: 4, authGen: 1 }, 40, false);
  await delay(5);
  lateGuard.invalidate();
  const fastNew = fakePreview(lateGuard, lateState, { materialId: 'm1', pageNo: 5, authGen: 1 }, 5, false);
  const newResult = await fastNew;
  const oldResult = await slowOld;
  same('behavior new page applies first', newResult.applied, true);
  same('behavior late old page discarded', oldResult.applied, false);
  same('behavior pixel stays new page', lateState.pixelPage, 5);

  const accountGuard = new sourceHelper.SourceRequestGuard();
  const accountState = { pixelPage: 0, appliedGen: 0, loading: false, msg: '' };
  const oldAccount = fakePreview(accountGuard, accountState, { materialId: 'm1', pageNo: 6, authGen: 1 }, 40, false);
  await delay(5);
  accountGuard.invalidate();
  const newAccountReq = fakePreview(accountGuard, accountState, { materialId: 'm1', pageNo: 6, authGen: 2 }, 5, false);
  await newAccountReq;
  const oldAccountResult = await oldAccount;
  same('behavior old account discarded', oldAccountResult.applied, false);
  same('behavior new account applies', accountState.appliedGen, 2);

  const hiddenGuard = new sourceHelper.SourceRequestGuard();
  const hiddenState = { pixelPage: 0, appliedGen: 0, loading: true, msg: '' };
  const hiddenReq = fakePreview(hiddenGuard, hiddenState, { materialId: 'm1', pageNo: 7, authGen: 1 }, 25, false);
  await delay(5);
  hiddenGuard.invalidate();
  hiddenState.loading = false;
  const hiddenResult = await hiddenReq;
  same('behavior inactive request discarded', hiddenResult.applied, false);
  same('behavior inactive keeps no pixel', hiddenState.pixelPage, 0);
  same('behavior inactive not left loading', hiddenState.loading, false);

  const lateFailGuard = new sourceHelper.SourceRequestGuard();
  const lateFailState = { pixelPage: 0, appliedGen: 0, loading: false, msg: '' };
  const lateFail = fakePreview(lateFailGuard, lateFailState, { materialId: 'm1', pageNo: 8, authGen: 1 }, 35, true);
  await delay(5);
  lateFailGuard.invalidate();
  const nextPage = fakePreview(lateFailGuard, lateFailState, { materialId: 'm1', pageNo: 9, authGen: 1 }, 5, false);
  await nextPage;
  await lateFail;
  same('behavior late failure does not pollute new page', lateFailState.msg, '');
  same('behavior new page survives late failure', lateFailState.pixelPage, 9);
}

let passed = 0;
function report() {
  passed = 0;
  for (const r of results) {
    if (r.ok) { passed++; }
    console.log((r.ok ? 'PASS' : 'FAIL') + ' ' + r.name + (r.detail ? ' => ' + r.detail : ''));
  }
  console.log('RESULT ' + passed + '/' + results.length);
  process.exit(passed === results.length ? 0 : 1);
}

runBehaviorScenarios().then(report).catch(e => {
  check('behavior scenarios completed', false, e.message);
  report();
});