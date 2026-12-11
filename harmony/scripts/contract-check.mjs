// 与真实后端做接口契约核对（只读，不触发出题/模型生成）。
// 用法: node scripts/contract-check.mjs  (可用 NK_BASE 覆盖服务地址)
const BASE = process.env.NK_BASE || 'http://127.0.0.1:18080';
let cookie = '';

async function req(path, method = 'GET', body = null) {
  const headers = {};
  if (body) headers['Content-Type'] = 'application/json';
  if (cookie) headers['Cookie'] = cookie;
  const res = await fetch(BASE + path, { method, headers, body: body ? JSON.stringify(body) : undefined });
  let setCookies = [];
  if (typeof res.headers.getSetCookie === 'function') setCookies = res.headers.getSetCookie();
  for (const sc of setCookies) {
    const m = /nengkao_sid=[^;]+/.exec(sc);
    if (m) cookie = m[0];
  }
  const ct = res.headers.get('content-type') || '';
  let json = null;
  let text = '';
  if (ct.includes('application/json')) {
    try { json = await res.json(); } catch (e) { json = null; }
  } else {
    text = await res.text();
  }
  return { status: res.status, json, text, ct };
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
    let r = await req('/api/session', 'POST');
    rec('POST /api/session', r.status === 200, `HTTP ${r.status}`);

    r = await req('/api/materials');
    const materials = (r.json && r.json.materials) ? r.json.materials : [];
    rec('GET /api/materials', r.status === 200 && Array.isArray(materials), `HTTP ${r.status} materials=${materials.length}`);

    r = await req('/api/courses');
    const courses = (r.json && r.json.courses) ? r.json.courses : [];
    rec('GET /api/courses', r.status === 200 && Array.isArray(courses), `HTTP ${r.status} courses=${courses.length}`);

    r = await req('/api/exams');
    const exams = (r.json && r.json.exams) ? r.json.exams : [];
    rec('GET /api/exams', r.status === 200 && Array.isArray(exams) && r.json && ('current_exam_id' in r.json), `HTTP ${r.status} exams=${exams.length}`);

    r = await req('/api/learning/records?days=7');
    const daysOk = r.json && Array.isArray(r.json.days) && r.json.days.length === 7;
    rec('GET /api/learning/records?days=7', r.status === 200 && r.json && !!r.json.today && daysOk, `HTTP ${r.status} days=${r.json && r.json.days ? r.json.days.length : '?'}`);

    r = await req('/api/notes');
    rec('GET /api/notes', r.status === 200 && r.json && Array.isArray(r.json.notes), `HTTP ${r.status} notes=${r.json && r.json.notes ? r.json.notes.length : '?'}`);

    r = await req('/api/companion');
    rec('GET /api/companion', r.status === 200 && !!r.json && ('nickname' in r.json) && ('quiet' in r.json) && ('hidden' in r.json), `HTTP ${r.status}`);

    r = await req('/api/learning/end-summary');
    if (r.status === 409) {
      info('GET /api/learning/end-summary', `HTTP 409（当前无学习窗口，属可操作提示的预期分支）`);
    } else {
      rec('GET /api/learning/end-summary', r.status === 200, `HTTP ${r.status}`);
    }

    if (materials.length > 0) {
      const mid = materials[0].id;
      r = await req('/api/materials/' + mid + '/state');
      const ok = r.status === 200 && !!r.json && Array.isArray(r.json.nodes) && Array.isArray(r.json.edges);
      rec('GET /api/materials/{id}/state', ok, `HTTP ${r.status} nodes=${r.json && r.json.nodes ? r.json.nodes.length : '?'} edges=${r.json && r.json.edges ? r.json.edges.length : '?'}`);
    } else {
      info('GET /api/materials/{id}/state', '无本人材料（guest/空账号），跳过');
    }

    if (exams.length > 0) {
      const eid = exams[0].id;
      r = await req('/api/exams/' + eid + '/map');
      const ok = r.status === 200 && !!r.json && Array.isArray(r.json.nodes) && Array.isArray(r.json.edges);
      rec('GET /api/exams/{id}/map', ok, `HTTP ${r.status} nodes=${r.json && r.json.nodes ? r.json.nodes.length : '?'} edges=${r.json && r.json.edges ? r.json.edges.length : '?'}`);
    } else {
      info('GET /api/exams/{id}/map', '无考试，跳过');
    }
  } catch (e) {
    rec('contract-check', false, String(e));
  }
  const summary = {
    base: BASE,
    time: new Date().toISOString(),
    pass: results.filter((x) => x.result === 'PASS').length,
    fail: results.filter((x) => x.result === 'FAIL').length,
    info: results.filter((x) => x.result === 'INFO').length,
    results
  };
  console.log('\n=== JSON ===');
  console.log(JSON.stringify(summary, null, 2));
  process.exit(summary.fail > 0 ? 1 : 0);
})();