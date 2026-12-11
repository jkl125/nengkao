// C 收口新增项的静态/逻辑检查（无设备）。断言本轮 A–F 关键代码路径存在且无禁用写法。
import fs from 'node:fs';
import path from 'node:path';

const ETS = path.resolve(process.cwd(), 'entry', 'src', 'main', 'ets');
function walk(dir) {
  const out = [];
  for (const n of fs.readdirSync(dir)) {
    const p = path.join(dir, n);
    if (fs.statSync(p).isDirectory()) out.push(...walk(p));
    else if (p.endsWith('.ets')) out.push(p);
  }
  return out;
}
const files = walk(ETS).map(p => ({ rel: path.relative(ETS, p).replace(/\\/g, '/'), t: fs.readFileSync(p, 'utf8') }));
const get = rel => (files.find(f => f.rel === rel) || { t: '' }).t;
const all = files.map(f => f.t).join('\n');
const res = [];
const check = (n, c, d) => { res.push({ name: n, pass: !!c }); console.log(`[${c ? 'PASS' : 'FAIL'}] ${n} :: ${d || ''}`); };

check('NavDestination() >= 7', (all.match(/NavDestination\(\)/g) || []).length >= 7, 'count=' + (all.match(/NavDestination\(\)/g) || []).length);
check('无 HTTP PATCH（API17 兼容）', !/RequestMethod\.PATCH/.test(all), 'no PATCH');
check('无 WebView', !/WebView/.test(all), 'no WebView');
check('无 MaaS Key 常量', !/MAAS_API_KEY|maas_key|apiKey\s*:\s*['"]/.test(all), 'no key');
check('不调用所有者 /activate', !all.includes('/activate'), 'no activate');

const study = get('common/StudyApi.ets');
check('StudyApi 提供原位 updateNote', study.includes('async updateNote('), 'updateNote');
check('StudyApi.updateNote 使用 PUT', study.includes('updateNote(') && study.includes('http.RequestMethod.PUT'), 'PUT');
check('StudyApi 提供 unenroll', study.includes('async unenroll('), 'unenroll');

const lib = get('view/LibraryPage.ets');
check('LibraryPage 有纳入/移出入口', lib.includes('api.enroll(') && lib.includes('api.unenroll('), 'enroll ui');
const sp = get('view/StudyPointPage.ets');
check('StudyPointPage 有纳入/移出入口且限制 personal', sp.includes('api.enroll(') && sp.includes('api.unenroll(') && sp.includes('this.param.personal'), 'enroll ui');
const map = get('view/MapPage.ets');
check('MapPage 关联考点聚焦并有明确学习入口', map.includes('focusRelation(') && map.includes('openGraphNode(') && map.includes("pushPathByName('study'"), 'focus + stable study route');
check('MapPage 材料分组与直接关系替代全量网格', map.includes('chooseGraphMaterial(') && map.includes('relationNeighborhood(') && !map.includes('Canvas(this.ctx)'), 'grouped direct relations');
check('MapPage 打开节点携带稳定 id 与 personal', map.includes('personal: this.param.source === \'personal\''), 'personal flag');

const notes = get('view/NotesTab.ets');
check('NotesTab 原位更新同一 id', notes.includes('api.updateNote(') && !notes.includes('api.deleteNote(this.editingId)'), 'updateNote');
check('NotesTab 成功后触发 first_note', notes.includes("companionEvent('first_note'"), 'first_note');
const rec = get('view/RecordsPage.ets');
check('RecordsPage 原位更新同一 id', rec.includes('api.updateNote(this.editId'), 'updateNote');
const practice = get('view/PracticeTab.ets');
check('PracticeTab 作答成功触发 first_answer/learning_event', practice.includes("companionEvent('first_answer'") && practice.includes("companionEvent('learning_event'"), 'events');
check('PracticeTab 解析快照含选项与正确答案', practice.includes('｜选项：') && practice.includes('｜正确答案：'), 'snapshot');
const asst = get('view/AssistantTab.ets');
check('AssistantTab 引用收藏用对应 citation.page_no', asst.includes('c.page_no'), 'citation page');
const cv = get('view/CompanionView.ets');
check('CompanionView 使用 restUntil 截止并恢复', cv.includes('restUntil') && cv.includes('scheduleRest(') && cv.includes('finishRest('), 'restUntil');

const summary = { time: new Date().toISOString(), pass: res.filter(x => x.pass).length, fail: res.filter(x => !x.pass).length, results: res };
console.log('\n=== JSON ==='); console.log(JSON.stringify(summary, null, 2));
process.exit(summary.fail ? 1 : 0);