import json,time,subprocess
from pathlib import Path
import httpx
ROOT=Path(r'C:/Users/jkl/Downloads/nengkao');OUT=ROOT/'docs/screenshots/delivery-readiness';checks=[]
base=[r'C:/Users/jkl/AppData/Local/Programs/DockerDesktop/resources/bin/docker.exe','compose','--env-file','.tmp_pgtest.env','-p','nengkao-pgtest','-f','docker-compose.yml','-f','docker-compose.local.yml']
def check(n,v):checks.append({'name':n,'pass':bool(v)});print(n+': '+str(bool(v)),flush=True)
try:
 cred=json.loads((ROOT/'.tmp_readiness_credentials.json').read_text());state=json.loads((ROOT/'.tmp_readiness_state.json').read_text())
 r=subprocess.run(base+['restart','backend'],cwd=ROOT,capture_output=True,text=True,timeout=45);assert r.returncode==0
 with httpx.Client(base_url='http://127.0.0.1:18080',timeout=15) as api:
  for _ in range(45):
   try:
    if api.get('/api/health').status_code==200:break
   except Exception:pass
   time.sleep(.5)
  auth=api.post('/api/auth/login',json=cred);check('Account retained after actual backend restart',auth.status_code==200 and auth.json()['authenticated'])
  before=len(api.get('/api/simulations').json()['simulations']);replay=api.post('/api/simulations',json=state['create_body']);check('Durable creation receipt survives backend process restart',replay.status_code==200 and replay.json()['id']==state['paper_id'])
  check('Replay returns current submitted state rather than cached ready state',replay.json()['status']=='submitted' and 'score' in replay.json())
  check('Replay after restart does not append another paper',len(api.get('/api/simulations').json()['simulations'])==before)
  check('Original PDF persisted and physical page preview remains available',api.get('/api/materials/'+state['material_id']+'/pages/2/preview.png').status_code==200)
  notes=api.get('/api/notes').json();check('Native-created note survives backend restart','真机验收笔记' in json.dumps(notes,ensure_ascii=False))
 command='psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "select version_num from alembic_version"'
 r=subprocess.run(base+['exec','-T','db','sh','-c',command],cwd=ROOT,capture_output=True,text=True,timeout=20)
 check('Real PostgreSQL migration head is 0017',r.returncode==0 and r.stdout.strip()=='0017')
except Exception as e:check('PostgreSQL persistence check completes',False);print(type(e).__name__+': '+str(e),flush=True)
finally:
 result={'scope':'Real PostgreSQL/local Compose backend restarted without clearing volumes; existing dedicated account, creation receipt/current submitted result, PDF and native-created note. No model call or cloud resource.','checks':checks,'passed':sum(c['pass'] for c in checks),'failed':sum(not c['pass'] for c in checks)}
 (OUT/'pg-persistence-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({'passed':result['passed'],'failed':result['failed']}))
 if result['failed']:raise SystemExit(1)
