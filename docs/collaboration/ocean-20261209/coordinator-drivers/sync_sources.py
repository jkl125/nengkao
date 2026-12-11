from pathlib import Path
import hashlib,json,shutil
P=Path(r'C:/Users/jkl/Downloads/nengkao');S=Path(__file__).resolve().parent
W=S.parent/'nengkao-harmony';m=json.loads((S/'manifest.json').read_text(encoding='utf-8')); rows=[]
for f in (P/'harmony/entry/src/main/ets').rglob('*.ets'):
    rel=f.relative_to(P).as_posix();sha=hashlib.sha256(f.read_bytes()).hexdigest()
    if m.get(rel)==sha:continue
    dest=W/f.relative_to(P/'harmony');dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(f,dest)
    rows.append({'path':rel,'sha256':sha,'new':rel not in m})
(S/'native-source-sync.json').write_text(json.dumps({'scope':'Changed/new ArkTS source only; no signing, credentials, SDK or build config copied.','files':rows},ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'synced_ets_count':len(rows),'files':[r['path'] for r in rows]},ensure_ascii=False))
