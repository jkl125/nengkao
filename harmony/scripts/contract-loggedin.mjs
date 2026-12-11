// 真实已登录账号接口契约核对（本地后端，只读为主；会创建一个本地探针账号用于登录态）。
// 用法: node scripts/contract-loggedin.mjs
// 可用 NK_USER / NK_PASS 指定既有账号；未指定时使用固定探针账号 contract_probe（登录失败则注册） 。
const BASE = process.env.NK_BASE || 'http://127.0.0.1:18080';
const USER = process.env.NK_USER || 'contract_probe';
const PASS = process.env.NK_PASS || 'Probe-2026-Study';
let cookie = '';

async function req(path, method = 'GET', body = null) {
  const headers = {};
  if (body !== null) headers['Content-Type'] = 'application/json';
  if (cookie) headers['Cookie'] = cookie;
  const res = await fetch(BASE + path, { method, headers, body: body !== null ? JSON.stringify(body) : undefined });
  const sc = typeof res.headers.getSetCookie === 'function' ? res.headers.getSetCookie() : [];
  for (const s of sc) { const m = /nengkao_sid=[^;]+/.exec(s); if (m) cookie = m[0]; }
  let json = null;
  try { json = await res.json(); } catch (e) { json = null; }
  return { status: res.status, json };
}

const results = [];
function rec(name, pass, detail) {
  results.push({ name, result: pass ? 'PASS' : 'FAIL', detail });
  console.log(`[${pass ? 'PASS' : 'FAIL'}] ${name} :: ${detail}`);
}
function info(name, detail) {
  results.push({ name, result: 'INFO', detail });
  console.log(`[INFO] ${name} :: ${detail}`);
}

(async () => {
  try {
    await req('/api/session', 'POST');
    let login = await req('/api/auth/login', 'POST', { username: USER, password: PASS, migrate_guest: false });
    if (!(login.status === 200 && login.json && login.json.authenticated)) {
      const reg = await req('/api/auth/register', 'POST', { username: USER, password: PASS, migrate_guest: false });
      rec('登录或注册探针账号', reg.status === 200 && reg.json && reg.json.authenticated, `login=${login.status} register=${reg.status} user=${USER}`);
    } else {
      rec('登录既有/探针账号', true, `HTTP ${login.status} user=${USER}`);
    }
    const st = await req('/api/auth/status');
    rec('GET /api/auth/status 已认证', st.status === 200 && st.json && st.json.authenticated === true, `HTTP ${st.status} authenticated=${st.json && st.json.authenticated}`);

    // 考试选择与参数透传
    let ex = await req('/api/exams');
    const exams = (ex.json && ex.json.exams) ? ex.json.exams : [];
    rec('GET /api/exams（登录态）', ex.status === 200 && exams.length > 0, `HTTP ${ex.status} exams=${exams.length} current=${ex.json && ex.json.current_exam_id}`);
    if (exams.length > 0) {
      const current = ex.json.current_exam_id;
      let eid = exams[0].id;
      for (const e of exams) { if (e.id !== current) { eid = e.id; break; } }
      const sel = await req('/api/exams/' + eid + '/select', 'POST', {});
      rec('POST /api/exams/{eid}/select', sel.status === 200, `HTTP ${sel.status}`);
      const ex2 = await req('/api/exams');
      rec('选择后 current_exam_id 生效', ex2.status === 200 && ex2.json && ex2.json.current_exam_id === eid, `current=${ex2.json && ex2.json.current_exam_id} expected=${eid}`);
      const plan = await req('/api/exams/' + eid + '/plan');
      rec('GET /api/exams/{eid}/plan（同一考试）', plan.status === 200 && plan.json && plan.json.plan, `HTTP ${plan.status}`);
    }

    // 课程真实节点/边（共享可读）
    const cr = await req('/api/courses');
    const courses = (cr.json && cr.json.courses) ? cr.json.courses : [];
    let withNodes = null;
    for (const c of courses) { if (c.node_count && c.node_count > 0) { withNodes = c; break; } }
    rec('GET /api/courses（登录态）', cr.status === 200 && courses.length > 0, `HTTP ${cr.status} courses=${courses.length}`);
    if (withNodes) {
      const cd = await req('/api/courses/' + withNodes.id);
      const n = (cd.json && cd.json.nodes) ? cd.json.nodes.length : 0;
      const e = (cd.json && cd.json.edges) ? cd.json.edges.length : 0;
      rec('GET /api/courses/{id} 真实节点/边', cd.status === 200 && n > 0, `HTTP ${cd.status} course="${withNodes.name}" nodes=${n} edges=${e}`);
    } else {
      info('GET /api/courses/{id}', '当前登录账号可见课程均无节点，跳过');
    }

    // 个人材料（登录态，可能为空）
    const mat = await req('/api/materials');
    rec('GET /api/materials（登录态）', mat.status === 200 && mat.json && Array.isArray(mat.json.materials), `HTTP ${mat.status} materials=${mat.json && mat.json.materials ? mat.json.materials.length : '?'}`);

    // B：记录 / 笔记 / 伙伴
    const recd = await req('/api/learning/records?days=7');
    rec('GET /api/learning/records?days=7', recd.status === 200 && recd.json && recd.json.today && recd.json.days && recd.json.days.length === 7, `HTTP ${recd.status} days=${recd.json && recd.json.days ? recd.json.days.length : '?'}`);
    const notes = await req('/api/notes');
    rec('GET /api/notes', notes.status === 200 && notes.json && Array.isArray(notes.json.notes), `HTTP ${notes.status} notes=${notes.json && notes.json.notes ? notes.json.notes.length : '?'}`);
    const comp = await req('/api/companion');
    rec('GET /api/companion', comp.status === 200 && comp.json && ('nickname' in comp.json), `HTTP ${comp.status}`);
    const nick = '契约探针小考';
    const put = await req('/api/companion', 'PUT', { nickname: nick, appearance: { theme: 'whale', tone: 'calm' }, prefs: { motion: 'standard' }, quiet: false, hidden: false });
    const comp2 = await req('/api/companion');
    rec('PUT/GET /api/companion 同账号持久', put.status === 200 && comp2.status === 200 && comp2.json && comp2.json.nickname === nick, `put=${put.status} get=${comp2.status} nickname=${comp2.json && comp2.json.nickname}`);
    const es = await req('/api/learning/end-summary');
    if (es.status === 409) { info('GET /api/learning/end-summary', 'HTTP 409（无进行中窗口，预期可操作分支）'); }
    else { rec('GET /api/learning/end-summary', es.status === 200, `HTTP ${es.status}`); }
  } catch (e) {
    rec('loggedin-contract', false, String(e));
  }
  const summary = {
    base: BASE, user: USER, time: new Date().toISOString(),
    pass: results.filter((x) => x.result === 'PASS').length,
    fail: results.filter((x) => x.result === 'FAIL').length,
    info: results.filter((x) => x.result === 'INFO').length,
    results
  };
  console.log('\n=== JSON ===');
  console.log(JSON.stringify(summary, null, 2));
  process.exit(summary.fail > 0 ? 1 : 0);
})();