// 无设备静态/逻辑检查：断言本轮 P0/P1 关键代码路径存在且无禁用写法（可复核、可重复）。
// 用法: node scripts/static-check.mjs
import fs from 'node:fs';
import path from 'node:path';

const ROOT = process.cwd();
const ETS = path.join(ROOT, 'entry', 'src', 'main', 'ets');
function read(rel) { return fs.readFileSync(path.join(ETS, rel), 'utf8'); }
function walk(dir) {
  const out = [];
  for (const name of fs.readdirSync(dir)) {
    const p = path.join(dir, name);
    const st = fs.statSync(p);
    if (st.isDirectory()) out.push(...walk(p));
    else if (p.endsWith('.ets')) out.push(p);
  }
  return out;
}
const files = walk(ETS).map((p) => ({ p, rel: path.relative(ETS, p).replace(/\\/g, '/'), t: fs.readFileSync(p, 'utf8') }));
const all = files.map((f) => f.t).join('\n');
const get = (rel) => (files.find((f) => f.rel === rel) || { t: '' }).t;

const results = [];
function check(name, cond, detail) {
  results.push({ name, result: cond ? 'PASS' : 'FAIL', detail });
  console.log(`[${cond ? 'PASS' : 'FAIL'}] ${name} :: ${detail}`);
}

// P0 导航根
const navCount = (all.match(/NavDestination\(\)/g) || []).length;
check('NavDestination() 数量 >= 7', navCount >= 7, `count=${navCount}`);
check('Index 未知路由空状态', get('pages/Index.ets').includes('NotReady') && get('pages/Index.ets').includes('页面不可用'), 'NotReady branch');
check('Index 传 MockParam 给 MockPage', get('pages/Index.ets').includes('MockPage({ stack: this.pageStack, param: param as MockParam })'), 'mock param passthrough');
check('MapPage 绑定 onShown', get('view/MapPage.ets').includes('.onShown('), 'onShown');
check('StudyPointPage 绑定 onShown', get('view/StudyPointPage.ets').includes('.onShown('), 'onShown');
check('MockPage 绑定 onShown/onHidden', get('view/MockPage.ets').includes('.onShown(') && get('view/MockPage.ets').includes('.onHidden('), 'onShown/onHidden');

// P0 登出/身份
const app = get('common/AppStore.ets');
check('AppStore.logout 不吞错并清实例', app.includes('revokeFailed') && app.includes('this.api = undefined') && app.includes('throw new Error'), 'revoke failure clears api + throws');
check('AppStore 认证代次 authGen', app.includes('authGen') && app.includes('bumpAuth'), 'authGen');
check('AppStore 连接失败清理 failConnect', app.includes('failConnect'), 'failConnect');

// P1 考试选择
const today = get('view/TodayPage.ets');
check('TodayPage 调用 selectExam', today.includes('selectExam(') && today.includes('chooseExam'), 'select exam');
check('TodayPage 无考试清 minutes/budget', today.includes('this.minutes = 0') && today.includes('this.budget = 0'), 'clear budget');

// P1 生命周期/草稿
check('StudyPointPage Tab 常驻(Visibility.None)', get('view/StudyPointPage.ets').includes('Visibility.None'), 'kept mounted');
check('StudyPointPage 作答回调刷新状态', get('view/StudyPointPage.ets').includes('refreshStatus'), 'onAnswered');
check('SourceTab 释放 PixelMap + disposed', get('view/SourceTab.ets').includes('this.pixel.release()') && get('view/SourceTab.ets').includes('disposed'), 'release');
check('PracticeTab 质量字段可用', get('view/PracticeTab.ets').includes('quality_status') && get('view/PracticeTab.ets').includes('favExplain'), 'quality + fav');
check('AssistantTab 引用收藏用 citation.page_no', get('view/AssistantTab.ets').includes('c.page_no'), 'citation page');

// P1 陪伴
const cv = get('view/CompanionView.ets');
check('CompanionView 触摸/投喂/休息/安静/收起', cv.includes('pet') && cv.includes('feed') && cv.includes('startRest') && cv.includes('saveQuiet') && cv.includes('hideCompanion'), 'interactions');
check('CompanionView 使用 tone/motion', cv.includes('toneBg') && cv.includes('this.motion'), 'tone/motion');
check('CompanionPage 保存后 bumpCompanion', get('view/CompanionPage.ets').includes('AppStore.bumpCompanion()'), 'bump');

// P1 模拟后台
const mock = get('view/MockPage.ets');
check('MockPage onShown 服务端校准', mock.includes('resync') && mock.includes('.onShown('), 'resync');
check('MockPage 到期单次提交标志', mock.includes('submitAttempted'), 'submit once');
check('MockPage 模拟安静 setSimQuiet', mock.includes('setSimQuiet'), 'sim quiet');

// 禁用写法
check('无 HTTP PATCH', !/RequestMethod\.PATCH/.test(all), 'no PATCH');
check('无 WebView', !/WebView/.test(all), 'no WebView');
check('无 MaaS Key/密钥常量', !/MAAS_API_KEY|maas_key|apiKey\s*:\s*['"]/.test(all), 'no key');
check('共享只读不调用 /activate', !/['"]\/api\/materials\/[^'"]*\/activate['"]/.test(all) && !all.includes('/activate'), 'no owner activate');

const summary = {
  time: new Date().toISOString(),
  pass: results.filter((x) => x.result === 'PASS').length,
  fail: results.filter((x) => x.result === 'FAIL').length,
  results
};
console.log('\n=== JSON ===');
console.log(JSON.stringify(summary, null, 2));
process.exit(summary.fail > 0 ? 1 : 0);