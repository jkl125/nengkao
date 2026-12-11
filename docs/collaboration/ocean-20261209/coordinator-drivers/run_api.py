from pathlib import Path
import json,os,subprocess,httpx
P=Path(r'C:\Users\jkl\Downloads\nengkao')
with httpx.Client(base_url='http://127.0.0.1:18080',timeout=20) as api:
 r=api.post('/api/auth/login',json=json.loads((P/'.tmp_readiness_credentials.json').read_text(encoding='utf-8')));r.raise_for_status()
 exams=api.get('/api/exams').json().get('exams',[])
 eligible=[]
 for e in exams:
  r=api.get('/api/companion/knowledge',params={'exam_id':e['id']})
  if r.status_code==200 and r.json().get('items'):eligible.append((e['id'],len(r.json()['items'])))
 print('Accessible exams with verified knowledge:',len(eligible),flush=True)
 if not eligible:raise SystemExit('No eligible fixture; cannot claim real feeding verified')
 env=os.environ.copy();env['OCEAN_EXAM_ID']=eligible[0][0];env['OCEAN_OUT']=str(P/'docs/collaboration/ocean-20261209/acceptance-api-fed-results.json')
 print('Eligible fixture point count:',eligible[0][1],flush=True)
 Path(__file__).with_name('feed-fixture.json').write_text(json.dumps({'exam_id':eligible[0][0],'point_count':eligible[0][1]}),encoding='utf-8')
 raise SystemExit(subprocess.run(['python','scripts/acceptance/ocean-20261209-api.py'],cwd=P,env=env).returncode)
