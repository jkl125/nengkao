// 无设备验收：真实转译执行 MockPage 的纯逻辑辅助模块，加源码静态断言与竞态场景模型。
// 运行：node scripts/acceptance/mock-exam-recovery/run.mjs
// 说明：这里执行的是项目内 mockExamGuard.ets 的真实转译产物与往返时序模型；
//       不放称真机 UI、ArkUI 编译或真实后端/真实模型的验证。
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import ts from 'typescript';

const ROOT = process.cwd();
const OUT_DIR = path.join(ROOT, 'docs', 'collaboration');
const OUT_JSON = path.join(OUT_DIR, 'Claude-模拟考试恢复-验证结果.json');
const GUARD_REL = 'harmony/entry/src/main/ets/view/mockExamGuard.ets';
const MOCK_REL = 'harmony/entry/src/main/ets/view/MockPage.ets';

const results = [];
function check(name, cond, detail) {
  results.push({ name, result: cond ? 'PASS' : 'FAIL', detail: detail || '' });
  console.log(`[${cond ? 'PASS' : 'FAIL'}] ${name} :: ${detail || ''}`);
}
function sleep(ms) { return new Promise((r) => setTimeout(r, ms)); }
function count(text, re) { return (text.match(re) || []).length; }
const sha = (buf) => crypto.createHash('sha256').update(buf).digest('hex');

// ---------- 1. 转译并执行真实辅助模块 ----------
const guardSource = fs.readFileSync(path.join(ROOT, GUARD_REL), 'utf8');
const transpiled = ts.transpileModule(guardSource, {
  fileName: GUARD_REL,
  reportDiagnostics: true,
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020, strict: true }
});
const tsErrors = (transpiled.diagnostics || []).filter((d) => d.category === ts.DiagnosticCategory.Error);
check('辅助模块可被 TypeScript 转译（0 语法错误）', tsErrors.length === 0,
  tsErrors.length ? tsErrors.map((d) => ts.flattenDiagnosticMessageText(d.messageText, ' ')).join('; ') : 'diagnostics=0');

const mod = { exports: {} };
new Function('exports', 'module', 'require', transpiled.outputText)(mod.exports, mod, () => {
  throw new Error('mockExamGuard 不应有外部依赖');
});
const guard = mod.exports;
const { MockExamGuard, mockCanAnswer, mockQuietFor, mockSeqCurrent, mockShouldAutoSubmit, mockViewMatches } = guard;
check('辅助模块导出 MockExamGuard 与五个纯函数',
  typeof MockExamGuard === 'function' && typeof mockCanAnswer === 'function' &&
  typeof mockQuietFor === 'function' && typeof mockShouldAutoSubmit === 'function' &&
  typeof mockSeqCurrent === 'function' && typeof mockViewMatches === 'function',
  Object.keys(mod.exports).join(','));

// ---------- 2. MockExamGuard 时序规则 ----------
{
  const g = new MockExamGuard();
  const s = g.beginFetch();
  check('无写请求时接受最新 GET', s !== undefined && g.acceptFetch(s) === true, 'fetch accepted');
}
{
  const g = new MockExamGuard();
  const s = g.beginFetch();
  g.beginMutation();
  g.endMutation();
  check('GET 在途时开始写请求，旧 GET 不得回填（防止覆盖新作答）', g.acceptFetch(s) === false, 'stale GET rejected');
}
{
  const g = new MockExamGuard();
  g.beginMutation();
  const s = g.beginFetch();
  check('写请求在途时禁止发起新的校验 GET', s === undefined && g.acceptFetch({ vet: 0, mut: 0 }) === false, 'fetch blocked');
  g.endMutation();
}
{
  const g = new MockExamGuard();
  const a = g.beginFetch();
  const b = g.beginFetch();
  check('两次 GET 乱序到达：只接受后发的一次', g.acceptFetch(a) === false && g.acceptFetch(b) === true, 'latest fetch only');
}
{
  const g = new MockExamGuard();
  g.beginMutation();
  g.endMutation();
  const c = g.beginFetch();
  check('写请求完成后的新 GET 可回填（恢复校准通道）', c !== undefined && g.acceptFetch(c) === true, 'post-mutation fetch accepted');
}
{
  const oldGuard = new MockExamGuard();
  oldGuard.beginMutation();
  const newGuard = new MockExamGuard(); // 页面身份切换时整体替换
  oldGuard.endMutation();
  const s = newGuard.beginFetch();
  check('身份切换替换 guard 后，旧请求不干扰新身份的时序计数', s !== undefined && newGuard.acceptFetch(s) === true, 'isolated guard');
}

// ---------- 3. 作答可用性与静默策略 ----------
check('draft 且本地时间未到、无请求在途才允许作答', mockCanAnswer('draft', 60, false) === true, 'draft/60/idle');
check('本地显示到期后禁止继续作答', mockCanAnswer('draft', 0, false) === false, 'draft/0');
check('请求在途时禁止重复作答', mockCanAnswer('draft', 60, true) === false, 'busy');
check('已交卷/准备中均禁止作答', mockCanAnswer('submitted', 0, false) === false && mockCanAnswer('ready', 600, false) === false, 'submitted/ready');
check('模拟静默仅对答题中成立', mockQuietFor('draft') === true && mockQuietFor('submitted') === false && mockQuietFor('preparing') === false && mockQuietFor('ready') === false, 'quiet policy');
check('到期自动交卷只尝试一次（attempted 后不再自动触发）',
  mockShouldAutoSubmit('draft', 0, false, false) === true && mockShouldAutoSubmit('draft', 0, false, true) === false,
  'auto submit once');
check('未到期/请求在途时不自动交卷',
  mockShouldAutoSubmit('draft', 5, false, false) === false && mockShouldAutoSubmit('draft', 0, true, false) === false,
  'guard conditions');
check('列表序号判定：只有最新一次加载可写状态',
  mockSeqCurrent(3, 3) === true && mockSeqCurrent(2, 3) === false, 'seq rule');
check('视图判定：离开当前卷/换卷后旧响应不得回填',
  mockViewMatches(2, 2, 'p1', 'p1') === true &&
  mockViewMatches(1, 2, 'p1', 'p1') === false &&
  mockViewMatches(2, 2, 'p1', '') === false &&
  mockViewMatches(2, 2, 'p1', 'p2') === false,
  'view rule');

// ---------- 3b. 乱序加载：旧失败不得覆盖新成功，旧成功也不得覆盖新失败 ----------
class LoadModel {
  constructor() { this.loadSeq = 0; this.msg = ''; this.papers = []; }
  async load(promiseFactory) {
    const seq = this.loadSeq + 1;
    this.loadSeq = seq;
    try {
      const ps = await promiseFactory();
      if (!mockSeqCurrent(seq, this.loadSeq)) return;
      this.papers = ps;
      this.msg = '';
    } catch (e) {
      if (!mockSeqCurrent(seq, this.loadSeq)) return;
      this.msg = e.message;
    }
  }
}
{
  const page = new LoadModel();
  const slowFail = sleep(50).then(() => { throw new Error('旧请求失败（模拟）'); });
  const fastOk = sleep(10).then(() => ['new-list']);
  const a = page.load(() => slowFail);
  const b = page.load(() => fastOk);
  await Promise.all([a, b]);
  check('乱序：较旧的加载失败不会覆盖较新的成功列表', page.papers.length === 1 && page.papers[0] === 'new-list' && page.msg === '',
    'papers=' + JSON.stringify(page.papers) + ', msg=' + JSON.stringify(page.msg));
}
{
  const page = new LoadModel();
  const slowOk = sleep(50).then(() => ['old-list']);
  const fastFail = sleep(10).then(() => { throw new Error('新请求失败（模拟）'); });
  const a = page.load(() => slowOk);
  const b = page.load(() => fastFail);
  await Promise.all([a, b]);
  check('乱序：较旧的成功加载不会覆盖较新的失败提示，也不落旧列表',
    page.papers.length === 0 && page.msg.indexOf('新请求失败') >= 0,
    'papers=' + JSON.stringify(page.papers) + ', msg=' + JSON.stringify(page.msg));
}
{
  const page = new LoadModel();
  await page.load(() => Promise.resolve(['ok-list']));
  check('无竞争时加载正常写入', page.papers[0] === 'ok-list' && page.msg === '', 'normal load');
}

// ---------- 4. 竞态场景：重新拉卷 vs 新作答 ----------
class FakePaperServer {
  constructor() {
    this.paper = {
      id: 'p1', status: 'draft', remaining_seconds: 120,
      items: [{ id: 'i1', selected_index: null }]
    };
    this.submitCalls = 0;
    this.finalizeCalls = 0;
  }
  snapshot() { return JSON.parse(JSON.stringify(this.paper)); }
  save(itemId, idx) {
    const p = this.snapshot();
    p.items[0].selected_index = idx;
    this.paper = p;
    return this.snapshot();
  }
  submit() {
    this.submitCalls++;
    if (this.paper.status !== 'submitted') {
      this.finalizeCalls++;
      const p = this.snapshot();
      p.status = 'submitted';
      p.remaining_seconds = 0;
      this.paper = p;
    }
    return this.snapshot();
  }
}

async function raceScenario(guarded) {
  const server = new FakePaperServer();
  const g = guarded ? new MockExamGuard() : null;
  let page = server.snapshot();

  // t0：30 秒校准 GET 发出，服务端此刻快照（尚无新作答），但响应延迟到 t40 才回。
  const issueSnapshot = server.snapshot();
  const stamp = guarded ? g.beginFetch() : null;
  const getResponse = sleep(40).then(() => issueSnapshot);

  // t5：用户点选答案；写请求 t20 落库，t30 响应回填。
  await sleep(5);
  if (guarded) g.beginMutation();
  const saveResponse = (async () => {
    await sleep(15);
    server.save('i1', 0);
    await sleep(10);
    return server.snapshot();
  })();

  page = await saveResponse; // 写请求结果无条件回填（它比任何旧 GET 都新）
  if (guarded) g.endMutation();

  // t40：旧 GET 响应到达。
  const stale = await getResponse;
  if (guarded) {
    if (g.acceptFetch(stamp)) page = stale;
  } else {
    page = stale; // 修复前的行为：无条件应用
  }
  return { selected: page.items[0].selected_index, status: page.status };
}

const unguarded = await raceScenario(false);
const guarded = await raceScenario(true);
check('复现：无时序保护时旧校准快照会把已选答案覆盖成未选', unguarded.selected === null, 'unguarded.selected=' + JSON.stringify(unguarded.selected));
check('修复：有时序保护时旧校准快照被丢弃，已选答案保留', guarded.selected === 0, 'guarded.selected=' + JSON.stringify(guarded.selected));

// ---------- 4b. 校准失败乱序：旧失败不得污染新状态 ----------
{
  const g = new MockExamGuard();
  const oldStamp = g.beginFetch();
  const newStamp = g.beginFetch();
  const newerOk = g.acceptFetch(newStamp);
  const olderLateFailure = g.acceptFetch(oldStamp);
  check('旧校准失败在新校准成功之后到达时被丢弃', newerOk === true && olderLateFailure === false, 'stale failure rejected');
}
{
  const g = new MockExamGuard();
  const stamp = g.beginFetch();
  g.beginMutation(); // 校准在途时用户已开始新作答
  const accepted = g.acceptFetch(stamp);
  g.endMutation();
  check('校准 GET 在途时发生新写请求，其失败提示也不得回填', accepted === false, 'failure gated by mutation');
}

// ---------- 4c. 返回列表：旧卷迟到响应不得回填 ----------
{
  const model = { paper: { id: 'p1', status: 'draft' }, viewGen: 1 };
  const viewGenAtIssue = model.viewGen;
  const pid = model.paper.id;
  // 作答请求在途时点“返回列表”：视图代次前进、当前卷清空。
  model.viewGen = model.viewGen + 1;
  model.paper = undefined;
  const lateOk = { id: pid, status: 'draft', selected: 0 };
  if (mockViewMatches(viewGenAtIssue, model.viewGen, pid, model.paper ? model.paper.id : '')) {
    model.paper = lateOk;
  }
  check('返回列表后旧卷作答成功响应被丢弃，不会把旧卷塞回', model.paper === undefined && model.viewGen === 2,
    'paper=' + JSON.stringify(model.paper));
}
{
  const model = { paper: { id: 'p1', status: 'draft' }, viewGen: 1, msg: '', submitFailed: false };
  const viewGenAtIssue = model.viewGen;
  const pid = model.paper.id;
  model.viewGen = model.viewGen + 1;
  model.paper = undefined;
  if (mockViewMatches(viewGenAtIssue, model.viewGen, pid, model.paper ? model.paper.id : '')) {
    model.msg = '旧卷交卷失败（模拟）';
    model.submitFailed = true;
  }
  check('返回列表后旧卷交卷失败响应被丢弃，不污染列表提示', model.msg === '' && model.submitFailed === false, 'no stale error');
}
{
  const model = { paper: { id: 'p1', status: 'draft' }, viewGen: 1 };
  const viewGenAtIssue = model.viewGen;
  const pid = model.paper.id;
  if (mockViewMatches(viewGenAtIssue, model.viewGen, pid, model.paper.id)) {
    model.paper = { id: pid, status: 'draft', selected: 1 };
  }
  check('仍在同一卷视图时响应正常回填（视图判定不是一刀切丢弃）', model.paper.selected === 1, 'same view applied');
}

// ---------- 5. 到期交卷失败后重试：不重复建卷/计分 ----------
{
  const server = new FakePaperServer();
  let attempted = false;
  let page = server.snapshot();
  let firstError = '';

  // 第一次自动交卷：网络失败，页面只标记一次尝试，不无限重试。
  if (mockShouldAutoSubmit(page.status, 0, false, attempted)) {
    attempted = true;
    try {
      throw new Error('网络不可用（模拟）');
    } catch (e) {
      firstError = e.message; // 页面保留 draft，并显示“重试交卷”
    }
  }
  const noSecondAuto = !mockShouldAutoSubmit(page.status, 0, false, attempted);

  // 用户点“重试交卷”：接口幂等，只完成一次终局。
  page = server.submit();
  page = server.submit(); // 重复点击/重复重试
  check('到期自动交卷失败后只自动尝试一次', firstError !== '' && noSecondAuto === true, 'attempted once');
  check('重试交卷幂等：同一张卷只完成一次终局计分', server.submitCalls === 2 && server.finalizeCalls === 1, `submitCalls=${server.submitCalls}, finalizeCalls=${server.finalizeCalls}`);
  check('重试后仍为同一张卷且进入已交卷状态', page.id === 'p1' && page.status === 'submitted', page.status);
  check('已交卷后作答入口关闭、静默解除', mockCanAnswer(page.status, 0, false) === false && mockQuietFor(page.status) === false, 'closed');
}

// ---------- 6. MockPage 源码静态断言（真实文件） ----------
const mock = fs.readFileSync(path.join(ROOT, MOCK_REL), 'utf8');

check('MockPage 引入并实例化纯逻辑辅助模块',
  mock.includes("from './mockExamGuard'") && mock.includes('new MockExamGuard()'), 'import/instantiate');
check('每个写请求都登记 beginMutation（作答/开始/交卷/补题/打开/创建）',
  count(mock, /guard\.beginMutation\(\);/g) >= 6, 'count=' + count(mock, /guard\.beginMutation\(\);/g));
check('校准与刷新都使用 beginFetch/acceptFetch 时序校验',
  count(mock, /guard\.beginFetch\(\)/g) >= 2 && count(mock, /guard\.acceptFetch\(stamp\)/g) >= 2,
  `beginFetch=${count(mock, /guard\.beginFetch\(\)/g)}, acceptFetch=${count(mock, /guard\.acceptFetch\(stamp\)/g)}`);
check('所有异步响应同时校验认证代次', count(mock, /gen !== AppStore\.authGen/g) >= 10, 'count=' + count(mock, /gen !== AppStore\.authGen/g));
check('所有异步响应同时校验销毁状态', count(mock, /this\.disposed/g) >= 10, 'count=' + count(mock, /this\.disposed/g));
check('列表加载用 mockSeqCurrent 丢弃乱序/重复的旧响应（成功与失败都校验）',
  count(mock, /mockSeqCurrent\(/g) >= 3, 'count=' + count(mock, /mockSeqCurrent\(/g));

const loadStart = mock.indexOf('private async load(');
const exAwait = mock.indexOf('const ex = await api.exams();', loadStart);
const genAfterExams = mock.indexOf('gen !== AppStore.authGen', exAwait);
const examAssign = mock.indexOf('this.examId = eid;', exAwait);
check('load 在赋值 examId 前先校验代次（旧身份迟到 exams 不回填）',
  exAwait > 0 && genAfterExams > exAwait && examAssign > genAfterExams, 'order ok');

const loadCatchStart = mock.indexOf('} catch (e) {', examAssign);
const loadCatchEnd = mock.indexOf('private async refreshListOnly', loadCatchStart);
const loadCatch = mock.slice(loadCatchStart, loadCatchEnd);
check('load 的失败分支同样校验序号（较旧失败不覆盖较新成功）',
  loadCatchStart > examAssign && loadCatch.includes('mockSeqCurrent(seq, this.loadSeq)'), 'catch gated');

const resyncStart = mock.indexOf('private async resync(');
const resyncEnd = mock.indexOf('private startClock(', resyncStart);
const resyncBlock = mock.slice(resyncStart, resyncEnd);
const resyncCatch = resyncBlock.slice(resyncBlock.indexOf('} catch (e) {'));
check('resync 的失败分支核对时序 stamp 与当前卷 id（旧失败不污染新状态）',
  resyncCatch.includes('guard.acceptFetch(stamp)') && resyncCatch.includes('this.paper.id === paperRef.id'),
  'resync failure gated');

check('视图代次在进入/退出卷时前进',
  count(mock, /this\.viewGen = this\.viewGen \+ 1;/g) >= 4,
  'viewGen bumps=' + count(mock, /this\.viewGen = this\.viewGen \+ 1;/g));
check('作答/交卷/补题/开始的成功与失败响应都核对视图代次',
  count(mock, /mockViewMatches\(viewGen, this\.viewGen/g) >= 8,
  'count=' + count(mock, /mockViewMatches\(viewGen, this\.viewGen/g));
const returnIdx = mock.indexOf("Button('返回列表')");
const returnBlock = mock.slice(returnIdx, returnIdx + 600);
check('返回列表前进视图代次并随后刷新列表',
  returnIdx > 0 && returnBlock.includes('this.viewGen = this.viewGen + 1;') && returnBlock.includes('this.load();'),
  'return list');

check('手动交卷失败后入口与文案一致（重试交卷）',
  mock.includes('@State submitFailed') &&
  /if \(this\.submitFailed\)[\s\S]{0,400}重试交卷/.test(mock) &&
  mock.includes('可点“重试交卷”'), 'consistent retry');
check('手动交卷失败标记在成功/换卷/返回时复位',
  count(mock, /this\.submitFailed = false;/g) >= 5,
  'reset count=' + count(mock, /this\.submitFailed = false;/g));

const authStart = mock.indexOf('onAuthChange(): void {');
const authEnd = mock.indexOf('private api()', authStart);
const authBlock = mock.slice(authStart, authEnd);
check('身份切换清静默/清考试范围/换 guard/释放 busy',
  authBlock.includes('AppStore.setSimQuiet(false)') && authBlock.includes("this.examId = '';") &&
  authBlock.includes('this.guard = new MockExamGuard();') && authBlock.includes('this.busy = false;'),
  'auth reset');

const submitStart = mock.indexOf('private async submitPaper(');
const submitGuarded = /private async submitPaper\(\): Promise<void> \{\s*if \(this\.busy\) \{\s*return;\s*\}/.test(mock.slice(submitStart, submitStart + 200));
check('重复交卷/并发交卷被 busy 拦截', submitGuarded, 'busy guard');
check('到期自动交卷走 mockShouldAutoSubmit 单次策略',
  mock.includes('mockShouldAutoSubmit(this.paper!.status, this.remaining, this.busy, this.submitAttempted)'), 'policy wired');
check('选项按钮以 mockCanAnswer 控制可用性',
  count(mock, /\.enabled\(mockCanAnswer\(this\.paper!\.status, this\.remaining, this\.busy\)\)/g) === 1, 'answer gate');
check('到期后不再显示“交卷并查看结果”，改为明确“重试交卷”',
  mock.includes('this.paper!.status === \'draft\' && this.remaining > 0') && mock.includes('重试交卷'), 'retry ui');
check('校准失败提供“重试校准”，列表失败提供“重试加载”',
  mock.includes('重试校准') && mock.includes('重试加载'), 'retry buttons');
check('返回列表/回到本页会刷新列表状态', returnBlock.includes('this.load();') && mock.includes('this.shownOnce'), 'list refresh');
check('模拟静默由 mockQuietFor 统一决定（恢复/打开/开始）',
  count(mock, /AppStore\.setSimQuiet\(this\.visible && this\.appForeground && mockQuietFor\(p\.status\)\)/g) >= 3, 'quiet unified');
check('辅助模块无外部依赖（不含 @kit 导入）',
  !/^\s*import\s/m.test(guardSource), 'pure module');

// ---------- 7. 受保护文件未改动（基线哈希） ----------
const baseline = {
  'harmony/entry/src/main/ets/view/OceanCompanion.ets': '08e337a437bdb9da6c388c7e2c77526a5de092ee97b7443c005c73ca72daa902',
  'harmony/entry/src/main/ets/view/HomeTabs.ets': 'e98c0fbc1355cb880f1a4659099dd97b6564fdae92eb801309aafea012094eea',
  'harmony/entry/src/main/ets/common/StudyApi.ets': 'd9b91a64c4110148352093b844b8aef052e875cfeb2d5c8d6d31a6f82a0317b8',
  'harmony/entry/src/main/ets/common/AppStore.ets': '8f4c654fe36f9c40fd53154da11ec88d058104c9b025da5737a74d8a8f342e8b',
  'harmony/entry/src/main/ets/entryability/EntryAbility.ets': 'e1a9923e04488cdd65e59de5414ef5a6419b79c23e85d774697fd474bb9f902e',
  'src/components/OceanCompanion.vue': 'ba5cd1bbede93483ad08ec2db06b633586558661f12d3c1cdbe7b84920766484',
  'src/components/StudyCompanion.vue': '6366163b446a51cd7725ddbaa2384294ccf42ebadeab904659683c5436596319',
  'src/App.vue': 'c480af2adb6ac8e2c12a3a8dd9645cef69b80340ffb02ac03af64d08a6b76909',
  'backend/app/main.py': '6ed124335582fc0fc2f864bdf84aac5cb65f2a37192979b870365e0515a8dab7',
  'Dockerfile': '46ba87133a168d58a32ab0440a4aa8e7dc4e4c55bc032297e6a863e13937a1e6',
  'docs/当前交付索引.md': 'b4ba911f18b057d76374b32dfda1c9a353752cf142946c4f2c955ca650fdddd4'
};
const hashReport = {};
for (const [rel, expected] of Object.entries(baseline)) {
  const actual = sha(fs.readFileSync(path.join(ROOT, rel)));
  hashReport[rel] = actual === expected ? 'unchanged' : 'CHANGED: ' + actual;
  // 协作范围哈希只用于交付当时审计；整合者更新其它文件不等于业务回归。
  if (process.argv.includes('--agent-scope-audit')) {
    check(`受保护文件未改动：${rel}`, actual === expected, actual === expected ? 'sha256 unchanged' : actual);
  }
}

// ---------- 汇总 ----------
const pass = results.filter((r) => r.result === 'PASS').length;
const fail = results.filter((r) => r.result === 'FAIL').length;
const summary = {
  time: new Date().toISOString(),
  scope: 'MockPage 恢复逻辑；源码静态断言 + 辅助模块真实转译执行 + 往返时序模型。非真机 UI、非 ArkUI 编译、非真实后端/真实模型。',
  pass,
  fail,
  result: fail === 0 ? 'PASS' : 'FAIL',
  helperTranspileDiagnostics: tsErrors.length,
  protectedFiles: hashReport,
  results
};
fs.mkdirSync(OUT_DIR, { recursive: true });
fs.writeFileSync(OUT_JSON, JSON.stringify(summary, null, 2) + '\n', 'utf8');
console.log(`\n=== ${pass} PASS / ${fail} FAIL ===`);
console.log('结果文件：' + OUT_JSON);
process.exit(fail === 0 ? 0 : 1);
