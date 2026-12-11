from device_common import *
import subprocess,urllib.request
checks=[]
DOCKER=r'C:/Users/jkl/AppData/Local/Programs/DockerDesktop/resources/bin/docker.exe'
base=[DOCKER,'compose','--env-file','.tmp_pgtest.env','-p','nengkao-pgtest','-f','docker-compose.yml','-f','docker-compose.local.yml']
def frontend(action):
 r=subprocess.run(base+[action,'frontend'],cwd=PROJECT,capture_output=True,text=True,timeout=45)
 if r.returncode:raise RuntimeError('Local frontend lifecycle failed')
def ready():
 for _ in range(35):
  try:
   with urllib.request.urlopen('http://127.0.0.1:18080/api/health',timeout=2) as r:
    if r.status==200:return
  except Exception:time.sleep(.4)
 raise RuntimeError('Local frontend did not recover')
def check(name,ok):checks.append({'name':name,'pass':bool(ok)});print(name+': '+str(bool(ok)),flush=True)
def restart():
 d.run('shell','aa','force-stop','com.nengkao.study');d.run('shell','aa','start','-a','EntryAbility','-b','com.nengkao.study');time.sleep(1)
 ns=observe()
 if not any(a.get('text')=='今天，先学一点。' for a,p in ns):raise RuntimeError('Own restarted app not observed')
 d.click_text('我的',tab=True)
def wait_text(s):
 for _ in range(45):
  ts=texts()
  if any(s in t for t in ts):return ts
  time.sleep(.3)
 raise RuntimeError('Expected app recovery state not observed')
try:
 cred=json.loads((PROJECT/'.tmp_readiness_credentials.json').read_text());own_account();wait_identity(cred['username'])
 frontend('stop');restart();ts=wait_text('已保留安全保存的登录凭据')
 check('Unavailable endpoint does not present unverified account as logged in','当前身份：访客' in ts)
 check('Unavailable endpoint retains secure credential and offers explicit retry','重试恢复登录' in ts);screenshot('native-offline-recovery')
 frontend('start');ready();d.click_text('重试恢复登录');wait_identity(cred['username']);check('Restored endpoint retry recovers same account without password entry',True);screenshot('native-retried-login')
 frontend('stop');d.click_text('退出登录');wait_identity('访客');wait_text('登录');check('Offline logout immediately switches local identity to guest',True)
 frontend('start');ready();restart();wait_identity('访客');ts=texts();check('Offline logout remains logged out after service and process restart','退出登录' not in ts)
 d.click_text('连接服务');time.sleep(.7);fill('用户名',cred['username']);fill('密码',cred['password']);d.click_text('登录并同步');wait_identity(cred['username']);check('Explicit fresh login works after offline logout',True)
except Exception as e:check('Native offline recovery acceptance completes',False);print(str(e),flush=True)
finally:
 frontend('start')
 result={'scope':'Actual own Harmony phone and real Asset Store, local PostgreSQL via USB. Local Nginx frontend is temporarily stopped to cause actual connection refusal, then restarted. No WiFi/OS settings changed; not a public/mobile-network test. Dedicated acceptance account only.','checks':checks,'passed':sum(c['pass'] for c in checks),'failed':sum(not c['pass'] for c in checks)}
 (OUT/'native-offline-session-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({'passed':result['passed'],'failed':result['failed']}))
 if result['failed']:raise SystemExit(1)
