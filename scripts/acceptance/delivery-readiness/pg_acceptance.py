import json,time,uuid,secrets,concurrent.futures
from pathlib import Path
import httpx
ROOT=Path(r'C:/Users/jkl/Downloads/nengkao');OUT=ROOT/'docs/screenshots/delivery-readiness';OUT.mkdir(parents=True,exist_ok=True)
checks=[]
def check(name,ok,detail=None):
 checks.append({'name':name,'pass':bool(ok),**({'detail':detail} if detail is not None else {})});print(name+': '+str(bool(ok)),flush=True)
 if not ok:raise RuntimeError(name)
credpath=ROOT/'.tmp_readiness_credentials.json';statepath=ROOT/'.tmp_readiness_state.json'
try:
 with httpx.Client(base_url='http://127.0.0.1:18080',timeout=240) as a:
  if credpath.exists():
   cred=json.loads(credpath.read_text());r=a.post('/api/auth/login',json=cred)
  else:
   cred={'username':'readiness_'+uuid.uuid4().hex[:10],'password':secrets.token_urlsafe(24),'migrate_guest':False};r=a.post('/api/auth/register',json=cred)
   check('Dedicated local acceptance account created',r.status_code==200)
   credpath.write_text(json.dumps(cred),encoding='utf-8')
  check('Acceptance account authenticated',r.status_code==200 and r.json()['authenticated'])
  courses=a.get('/api/courses').json()['courses'];math=next(c for c in courses if c['name']=='高等数学')
  if statepath.exists():
   state=json.loads(statepath.read_text());mid=state['material_id'];nid=state['node_id'];eid=state['exam_id'];q=state['question']
  else:
   with (ROOT/'docs/materials/A_由两点求一次函数式.pdf').open('rb') as pdf:
    up=a.post('/api/materials/upload',files={'file':('交付验收-团队原创一次函数.pdf',pdf,'application/pdf')},data={'mode':'maas','start_page':'2','end_page':'2'})
   check('Real MaaS imports selected physical PDF page',up.status_code==200,{'status':up.status_code})
   st=up.json();mid=st['material']['id'];nodes=[n for n in st['nodes'] if not n.get('legacy_point_id')];check('Imported nodes carry physical page 2',bool(nodes) and all(n['page_no']==2 for n in nodes))
   nid=nodes[0]['id'];qr=a.post(f'/api/materials/{mid}/nodes/{nid}/questions');check('Real MaaS generates one actual practice question',qr.status_code==200,{'status':qr.status_code});q=qr.json()['question']
   check('Generated question structurally valid with source',len(q['options'])==4 and len(set(q['options']))==4 and q['page_no']==2 and bool(q['evidence_quote']))
   made=a.post('/api/exams',json={'name':'交付验收·个人材料与恢复','exam_date':'2026-12-31','daily_minutes':15,'course_ids':[math['id']],'scope_titles':[nodes[0]['title']]})
   check('Private acceptance exam created',made.status_code==200);eid=next(e['id'] for e in made.json()['exams'] if e['name']=='交付验收·个人材料与恢复')
   check('Personal material enrolled without sharing',a.post(f'/api/materials/{mid}/exam',json={'exam_id':eid}).status_code==200)
   state={'material_id':mid,'node_id':nid,'exam_id':eid,'course_id':math['id'],'question':q,'node_title':nodes[0]['title']};statepath.write_text(json.dumps(state,ensure_ascii=False),encoding='utf-8')
  body={'exam_id':eid,'question_count':1,'duration_minutes':5,'title':'交付验收·幂等试卷','request_id':uuid.uuid4().hex}
  preview=a.post('/api/simulations/preview',json=body);check('Real PG preview includes private enrolled material',preview.status_code==200 and mid in [n['material_id'] for n in preview.json()['nodes']])
  before=len(a.get('/api/simulations').json()['simulations'])
  with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
   rs=list(pool.map(lambda _:a.post('/api/simulations',json=body),range(6)))
  check('Six concurrent real HTTP creates all succeed',all(r.status_code==200 for r in rs),{'statuses':[r.status_code for r in rs]})
  ids={r.json()['id'] for r in rs};check('Database constraint returns one paper for concurrent retries',len(ids)==1)
  pid=next(iter(ids));check('Concurrent retries append exactly one paper',len(a.get('/api/simulations').json()['simulations'])==before+1)
  paper=rs[0].json();check('Private material question is selected without public sharing',paper['status']=='ready' and all(i['material_id']==mid for i in paper['items']))
  check('Retry payload never exposes answers before submit',all('correct_index' not in i and 'explanation' not in i for i in paper['items']))
  check('Same id with changed configuration is rejected',a.post('/api/simulations',json={**body,'question_count':2}).status_code==409)
  check('Retry after response loss resolves same paper',a.post('/api/simulations',json=body).json()['id']==pid)
  with httpx.Client(base_url='http://127.0.0.1:18080') as b:
   b.post('/api/session');check('Different identity cannot read acceptance paper',b.get('/api/simulations/'+pid).status_code==404)
  state.update({'paper_id':pid,'create_body':body});statepath.write_text(json.dumps(state,ensure_ascii=False),encoding='utf-8')
except Exception as e:
 checks.append({'name':'PG acceptance completes','pass':False,'detail':str(e)});print(type(e).__name__+': '+str(e),flush=True)
finally:
 result={'scope':'Real PostgreSQL + HTTP. Dedicated local test account, team-original page 2, real MaaS import and one question on first run; no AI calls for creation/replay. Automatic structural checks are not semantic accuracy validation. Credentials are stored only in ignored local temporary file, never printed.', 'checks':checks,'passed':sum(c['pass'] for c in checks),'failed':sum(not c['pass'] for c in checks)}
 (OUT/'pg-creation-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({'passed':result['passed'],'failed':result['failed']}));
 if result['failed']:raise SystemExit(1)
