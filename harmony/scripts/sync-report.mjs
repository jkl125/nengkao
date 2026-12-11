// 生成 SRC→DST 相对路径 SHA256 报告（排除 build/.hvigor/oh_modules/node_modules/签名/local）。
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';

const SRC = path.resolve(process.argv[2]);
const DST = path.resolve(process.argv[3]);
const includes = ['entry/src', 'AppScope', 'hvigor', 'scripts'];
const singleFiles = ['build-profile.json5', 'hvigorfile.ts', 'oh-package.json5', 'README.md', '.gitignore', 'entry/build-profile.json5', 'entry/hvigorfile.ts', 'entry/oh-package.json5'];
function walk(root, rel, out) {
  const abs = path.join(root, rel);
  if (!fs.existsSync(abs)) return;
  const st = fs.statSync(abs);
  if (st.isDirectory()) {
    for (const n of fs.readdirSync(abs)) walk(root, path.join(rel, n), out);
  } else {
    out.push(rel.replace(/\\/g, '/'));
  }
}
function excluded(p) {
  const low = p.toLowerCase();
  return p.includes('/build/') || p.includes('/.hvigor/') || p.includes('/oh_modules/') || p.includes('/node_modules/')
    || low.endsWith('local.properties') || /\.(p12|cer|p7b)$/.test(low) || p.endsWith('scripts/sync-report.json');
}
const list = [];
for (const d of includes) walk(SRC, d, list);
for (const f of singleFiles) if (fs.existsSync(path.join(SRC, f))) list.push(f);
const uniq = [...new Set(list)].filter((p) => !excluded(p)).sort();
const sha = (p) => crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
const rows = [];
let mismatch = 0;
for (const rel of uniq) {
  const a = path.join(SRC, rel);
  const b = path.join(DST, rel);
  if (!fs.existsSync(b)) {
    rows.push({ path: rel, status: 'MISSING_IN_DST' });
    mismatch++;
    continue;
  }
  const ha = sha(a);
  const hb = sha(b);
  const ok = ha === hb;
  if (!ok) mismatch++;
  rows.push({ path: rel, status: ok ? 'MATCH' : 'DIFF', src: ha, dst: hb });
}
const report = { src: SRC, dst: DST, time: new Date().toISOString(), total: uniq.length, mismatch, rows };
fs.writeFileSync(path.join(SRC, 'scripts', 'sync-report.json'), JSON.stringify(report, null, 2));
console.log(JSON.stringify({ total: uniq.length, mismatch }, null, 2));
process.exit(mismatch ? 1 : 0);