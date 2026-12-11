import json,httpx
from pathlib import Path
P=Path(r'C:/Users/jkl/Downloads/nengkao');O=Path(__file__).parent
with httpx.Client(base_url='http://127.0.0.1:18080',timeout=20) as api:
 cred=json.loads((P/'.tmp_readiness_credentials.json').read_text());assert api.post('/api/auth/login',json=cred).status_code==200
 rows=[];largest=None
 for ex in api.get('/api/exams').json()['exams']:
  r=api.get('/api/exams/'+ex['id']+'/map')
  if r.status_code!=200:continue
  d=r.json();n=d['nodes'];e=d['edges'];row={'id':ex['id'],'name':ex['name'],'nodes':len(n),'materials':len({x['material_id'] for x in n}),'edges':len(e),'confirmed':sum(bool(x['confirmed']) for x in e)};rows.append(row)
  if largest is None or len(n)>len(largest['nodes']):largest=d
 (O/'actual-map.json').write_text(json.dumps(largest,ensure_ascii=False),encoding='utf-8')
 (O/'inventory.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(rows,ensure_ascii=False))
