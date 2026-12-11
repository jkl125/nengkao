from device_common import *
import re,httpx,uuid
checks=[]
def check(n,v):checks.append({'name':n,'pass':bool(v)});print(n+': '+str(bool(v)),flush=True)
def remaining(ts):
 return next(int(s.split(':')[0])*60+int(s.split(':')[1]) for s in ts if re.fullmatch(r'\d+:\d{2}',s))
try:
 cred=json.loads((PROJECT/'.tmp_readiness_credentials.json').read_text());state=json.loads((PROJECT/'.tmp_readiness_state.json').read_text())
 with httpx.Client(base_url='http://127.0.0.1:18080',timeout=20) as setup:
  assert setup.post('/api/auth/login',json=cred).status_code==200
  made=setup.post('/api/simulations',json={**state['create_body'],'title':'真机确认交卷验收','request_id':uuid.uuid4().hex});assert made.status_code==200 and made.json()['status']=='ready';state['paper_id']=made.json()['id']
 d.click_text('← 返回');d.click_text('进入模拟考场');time.sleep(.5);ns=observe();a=next(a for a,p in ns if a.get('text')=='真机确认交卷验收');l,t,r,b=d.bounds(a);button=next(x for x,p in ns if x.get('text')=='打开' and abs(d.bounds(x)[1]-t)<25);d.click(button);d.click_text('开始考试');time.sleep(.5);ts=texts()
 if '答题中' not in ts:raise RuntimeError('Dedicated running paper not foreground')
 check('Running native paper contains no correct-answer/analysis labels',not any('正确答案' in s or '解析：' in s for s in ts))
 d.click_text('B');before=remaining(texts());d.run('shell','uitest','uiInput','keyEvent','Home');time.sleep(5);d.run('shell','aa','start','-a','EntryAbility','-b','com.nengkao.study');time.sleep(1);ts=texts();after=remaining(ts)
 check('Actual Home/background and foreground retain running paper','真机确认交卷验收' in ts and '答题中' in ts)
 check('Foreground countdown includes real background elapsed time',after<=before-5 and after>0)
 with httpx.Client(base_url='http://127.0.0.1:18080',timeout=20) as api:
  auth=api.post('/api/auth/login',json=cred);assert auth.status_code==200
  p=api.get('/api/simulations/'+state['paper_id']).json();check('Native selection is saved to actual PostgreSQL',p['items'][0]['selected_index']==1)
  check('Native countdown agrees with server within observation latency',abs(remaining(texts())-p['remaining_seconds'])<=5)
  screenshot('native-mock-after-background-final');d.click_text('交卷并查看结果');check('Native submission requires explicit confirmation','确认交卷' in texts());d.click_text('确认交卷')
  for _ in range(12):
   ts=texts()
   if '已交卷' in ts:break
   time.sleep(.3)
  check('Actual native confirmed submit reaches result state','已交卷' in ts)
  p=api.get('/api/simulations/'+state['paper_id']).json();check('PostgreSQL paper is submitted and result is visible',p['status']=='submitted' and 'correct_index' in p['items'][0]);screenshot('native-mock-result-final')
  # Observe ancestor of option label, so read-only state tests actual UI hit target.
  ns=observe();a,ps=next((a,ps) for a,ps in ns if a.get('text')=='B');check('Submitted options are static and noninteractive',not any(x.get('type')=='Button' for x in ps))
  retry=api.post('/api/simulations/'+state['paper_id']+'/submit');check('Repeat actual HTTP submit preserves same final paper/score',retry.status_code==200 and retry.json()['id']==p['id'] and retry.json()['score']==p['score'])
 print(json.dumps(d.safe_texts(observe()),ensure_ascii=False))
except Exception as e:check('Native mock acceptance completes',False);print(str(e),flush=True)
finally:
 result={'scope':'Actual final Harmony package and local PostgreSQL, one real pre-generated question in dedicated account. Normal Home key/background/foreground (5 seconds), server time comparison, UI answer/save/explicit-confirm-submit, read-only result and repeated HTTP submit. Not actual full-duration expiry or external mobile network. Initial harness omitted confirmation and incorrectly inspected pre-submit state; corrected and reran on a separate new paper, preserving old records.','checks':checks,'passed':sum(c['pass'] for c in checks),'failed':sum(not c['pass'] for c in checks)}
 (OUT/'native-mock-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({'passed':result['passed'],'failed':result['failed']}))
 if result['failed']:raise SystemExit(1)
