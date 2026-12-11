// 真实登录态契约（使用演示账号）：enroll/移出、PUT 原位更新同 id（不新增记录、保留创建时间/页码/来源）。
// 只读为主；测试创建的笔记在结束时删除；enroll 后立即 unenroll 恢复。不新增模型调用。
import fs from 'node:fs';
const BASE = process.env.NK_BASE || 'http://127.0.0.1:18080';
const CRED = JSON.parse(fs.readFileSync('C:/Users/jkl/Downloads/nengkao/.tmp_demo_credentials.json', 'utf8'));
let cookie = '';
async function req(path, method = 'GET', body = null) {
  const headers = {};
  if (body !== null) headers['Content-Type'] = 'application/json';
  if (cookie) headers['Cookie'] = cookie;
  const res = await fetch(BASE + path, { method, headers, body: body !== null ? JSON.stringify(body) : undefined });
  const sc = typeof res.headers.getSetCookie === 'function' ? res.headers.getSetCookie() : [];
  for (const s of sc) { const m = /nengkao_sid=[^;]+/.exec(s); if (m) cookie = m[0]; }
  let json = null; try { json = await res.json(); } catch (e) { json = null; }
  return { status: res.status, json };
}
const out = [];
const rec = (n, ok, d) => { out.push({ name: n, pass: !!ok, detail: d }); console.log(`[${ok ? 'PASS' : 'FAIL'}] ${n} :: ${d || ''}`); };
const info = (n, d) => { out.push({ name: n, result: 'INFO', detail: d }); console.log(`[INFO] ${n} :: ${d}`); };
(async () => {
  await req('/api/session', 'POST');
  const login = await req('/api/auth/login', 'POST', { ...CRED, migrate_guest: false });
  rec('演示账号登录', login.status === 200 && login.json && login.json.authenticated, 'HTTP ' + login.status);

  const ex = await req('/api/exams');
  const exams = (ex.json && ex.json.exams) || [];
  let eid = ex.json && ex.json.current_exam_id;
  if (!eid && exams.length) eid = exams[0].id;
  if (eid) { await req('/api/exams/' + eid + '/select', 'POST', {}); }
  rec('选择当前考试', !!eid, 'exam=' + (eid || '?'));

  // enroll / unenroll（个人材料）
  const mats = await req('/api/materials');
  const materials = (mats.json && mats.json.materials) || [];
  if (materials.length && eid) {
    const mid = materials[0].id;
    const en = await req('/api/materials/' + mid + '/exam', 'POST', { exam_id: eid });
    const map1 = await req('/api/exams/' + eid + '/map');
    const inMap = (map1.json && map1.json.materials || []).some(m => m.id === mid);
    const un = await req('/api/materials/' + mid + '/exam/' + eid, 'DELETE');
    rec('个人材料纳入当前考试并出现在考试地图', en.status === 200 && inMap, 'enroll=' + en.status + ' inMap=' + inMap);
    rec('个人材料移出当前考试', un.status === 200, 'unenroll=' + un.status);
  } else {
    info('个人材料 enroll', '演示账号无个人材料，跳过（页面入口与端点已存在）');
  }

  // 选择可读材料+节点用于笔记 PUT 同 id
  let mid = '', nid = '', page = 1, quote = '';
  if (materials.length) {
    const st = await req('/api/materials/' + materials[0].id + '/state');
    const node = (st.json && st.json.nodes || []).find(n => !n.legacy_point_id);
    if (node) { mid = node.material_id; nid = node.id; page = node.page_no; quote = node.evidence_quote || ''; }
  }
  if (!mid) {
    const cs = await req('/api/courses');
    const cs2 = (cs.json && cs.json.courses) || [];
    for (const c of cs2) {
      if (!c.node_count) continue;
      const cd = await req('/api/courses/' + c.id);
      const node = (cd.json && cd.json.nodes || []).find(n => !n.legacy_point_id);
      if (node) { mid = node.material_id; nid = node.id; page = node.page_no; quote = node.evidence_quote || ''; break; }
    }
  }
  rec('存在可读知识点用于笔记契约', !!mid && !!nid, 'material=' + (mid || '?') + ' node=' + (nid || '?') + ' page=' + page);

  if (mid && nid) {
    const before = await req('/api/notes/context?materialId=' + encodeURIComponent(mid) + '&nodeId=' + encodeURIComponent(nid));
    const n0 = (before.json && before.json.notes || []).length;
    const created = await req('/api/notes', 'POST', { material_id: mid, node_id: nid, page_no: page, quote: quote, body: '[C契约] 初始正文', kind: 'note', ref_type: 'node' });
    const note = created.json && created.json.note;
    rec('新建笔记返回稳定 id', created.status === 200 && note && note.id && note.created_at, 'id=' + (note && note.id));
    const upd = await req('/api/notes/' + (note && note.id), 'PUT', { body: '[C契约] 已更新正文' });
    const note2 = upd.json && upd.json.note;
    rec('PUT 原位更新同一 id 成功', upd.status === 200 && note2 && note2.id === note.id, 'PUT=' + upd.status);
    rec('原位更新保留创建时间/页码/来源', note2 && note2.created_at === note.created_at && note2.page_no === note.page_no && note2.ref_type === note.ref_type, 'created/page/ref');
    rec('原位更新生效（正文已变）', note2 && note2.body === '[C契约] 已更新正文', 'body');
    const after = await req('/api/notes/context?materialId=' + encodeURIComponent(mid) + '&nodeId=' + encodeURIComponent(nid));
    const n1 = (after.json && after.json.notes || []).length;
    rec('原位更新不新增记录（无重复/半编辑）', n1 === n0 + 1, 'before=' + n0 + ' after=' + n1);
    if (note && note.id) await req('/api/notes/' + note.id, 'DELETE');
  }

  const summary = { base: BASE, time: new Date().toISOString(), pass: out.filter(x => x.pass === true).length, fail: out.filter(x => x.pass === false).length, info: out.filter(x => x.result === 'INFO').length, results: out };
  console.log('\n=== JSON ==='); console.log(JSON.stringify(summary, null, 2));
  process.exit(summary.fail ? 1 : 0);
})().catch(e => { rec('contract-extra completed', false, e.message); process.exit(1); });