from pathlib import Path
import json,subprocess,httpx
P=Path(r'C:\Users\jkl\Downloads\nengkao')
with httpx.Client(base_url='http://127.0.0.1:18080',timeout=20) as api:
 r=api.post('/api/auth/login',json=json.loads((P/'.tmp_readiness_credentials.json').read_text(encoding='utf-8')));r.raise_for_status()
 original=api.get('/api/companion').json();exam=api.get('/api/exams').json().get('current_exam_id')
 try:
  code=subprocess.run(['node','scripts/acceptance/ocean-20261209-web.cjs'],cwd=P).returncode
 finally:
  api.put('/api/companion',json={k:original[k] for k in ['nickname','appearance','prefs','quiet','hidden'] if k in original})
  if exam:api.post('/api/exams/'+exam+'/select',json={})
 raise SystemExit(code)
