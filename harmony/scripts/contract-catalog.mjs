// 核对课程目录与考试地图的真实节点/边来源（只读）。
const BASE = process.env.NK_BASE || 'http://127.0.0.1:18080';
let cookie = '';
async function req(path, method = 'GET') {
  const headers = {};
  if (cookie) headers['Cookie'] = cookie;
  const res = await fetch(BASE + path, { method, headers });
  const sc = typeof res.headers.getSetCookie === 'function' ? res.headers.getSetCookie() : [];
  for (const s of sc) { const m = /nengkao_sid=[^;]+/.exec(s); if (m) cookie = m[0]; }
  let json = null; try { json = await res.json(); } catch (e) { json = null; }
  return { status: res.status, json };
}
(async () => {
  await req('/api/session', 'POST');
  const c = (await req('/api/courses')).json.courses || [];
  let totalNodes = 0, totalEdges = 0, coursesWithData = 0;
  for (const co of c) {
    const d = (await req('/api/courses/' + co.id)).json || {};
    const n = (d.nodes || []).length, e = (d.edges || []).length;
    totalNodes += n; totalEdges += e; if (n > 0) coursesWithData++;
    console.log(`course "${co.name}": nodes=${n} edges=${e} materials=${(d.materials || []).length}`);
  }
  console.log(`TOTAL courses=${c.length} withData=${coursesWithData} nodes=${totalNodes} edges=${totalEdges}`);
  const ex = (await req('/api/exams')).json.exams || [];
  let exNodes = 0, exEdges = 0;
  for (const e of ex) {
    const d = (await req('/api/exams/' + e.id + '/map')).json || {};
    const n = (d.nodes || []).length, ed = (d.edges || []).length;
    exNodes += n; exEdges += ed;
    console.log(`exam "${e.name}": nodes=${n} edges=${ed}`);
  }
  console.log(`TOTAL exams=${ex.length} mapNodes=${exNodes} mapEdges=${exEdges}`);
})();