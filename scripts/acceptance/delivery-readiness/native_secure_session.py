from device_common import *
checks=[]
def check(name,ok):checks.append({'name':name,'pass':bool(ok)});print(name+': '+str(bool(ok)),flush=True)
try:
 cred=json.loads((PROJECT/'.tmp_readiness_credentials.json').read_text());own_account();ts=texts()
 if '当前身份：'+cred['username'] in ts:
  d.click_text('退出登录');wait_identity('访客');check('Online logout clears current phone identity',True);d.run('shell','aa','force-stop','com.nengkao.study');d.run('shell','aa','start','-a','EntryAbility','-b','com.nengkao.study');time.sleep(1);observe();d.click_text('我的',tab=True);wait_identity('访客');check('Logged-out account is not restored on process restart',True)
 d.click_text('连接服务');time.sleep(1);fill('用户名',cred['username']);fill('密码',cred['password']);d.click_text('登录并同步');ts=wait_identity(cred['username'])
 check('Actual phone authenticated dedicated local account',True)
 check('Real Asset Store saved session without fallback warning',any('安全保存' in t for t in ts) and not any('仅本次会话有效' in t or '安全存储不可用' in t for t in ts));screenshot('native-account-secure-saved')
 d.run('shell','aa','force-stop','com.nengkao.study');d.run('shell','aa','start','-a','EntryAbility','-b','com.nengkao.study');time.sleep(1)
 ns=observe()
 if not any(a.get('text')=='今天，先学一点。' for a,p in ns):raise RuntimeError('Own restarted home not observed')
 d.click_text('我的',tab=True);ts=wait_identity(cred['username']);check('Force-stopped process restores same account without entering credentials','当前身份：'+cred['username'] in ts and '退出登录' in ts and '登录并同步' not in ts);screenshot('native-account-after-process-restart')
except Exception as e:check('Native secure session acceptance completes',False);print(str(e),flush=True)
finally:
 result={'scope':'Actual own Harmony phone, real Asset Store Kit and local PostgreSQL/HTTP; dedicated acceptance account, normal app login and force-stop/start, no token readout or password output. No biometric prompt, cloud login or OS setting change.', 'checks':checks,'passed':sum(c['pass'] for c in checks),'failed':sum(not c['pass'] for c in checks)}
 (OUT/'native-secure-session-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({'passed':result['passed'],'failed':result['failed']}));
 if result['failed']:raise SystemExit(1)
