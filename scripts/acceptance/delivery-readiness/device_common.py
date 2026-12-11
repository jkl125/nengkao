import sys,time,json,shutil,uuid
from pathlib import Path
ROOT=Path(__file__).parent;PRIVATE=ROOT/'device-local';PRIVATE.mkdir(exist_ok=True);(PRIVATE/'.gitignore').write_text('*\n!.gitignore\n')
sys.path.insert(0,str(ROOT/'native_helpers'));import device_surface as d
# Store raw device layout only in a private, ignored local directory; never print inputs.
def observe():
 key=uuid.uuid4().hex;remote='/data/local/tmp/nengkao-readiness-'+key+'.json';local=PRIVATE/(key+'.json')
 d.run('shell','uitest','dumpLayout','-p',remote);d.run('file','recv',remote,str(local));d.run('shell','rm',remote)
 data=json.loads(local.read_text(encoding='utf-8'));local.unlink();out=[]
 def visit(n,parents):
  if not isinstance(n,dict):return
  a=n.get('attributes',{});out.append((a,parents))
  for c in n.get('children',[]):visit(c,parents+[a])
 visit(data,[]);return out
d.observe=observe
PROJECT=ROOT.parents[2];OUT=PROJECT/'docs/screenshots/delivery-readiness';OUT.mkdir(exist_ok=True)
def texts():return [a.get('text','') for a,p in observe() if a.get('type') not in ('TextInput','TextArea')]
def own_account():
 ns=observe()
 if not any(a.get('text')=='我的学习空间' for a,p in ns):raise RuntimeError('Own account not foreground')
 return ns
def fill(hint,value):
 ns=own_account();rows=[a for a,p in ns if a.get('type')=='TextInput' and a.get('hint')==hint]
 if len(rows)!=1:raise RuntimeError('Account input not observed')
 if rows[0].get('text'):
  if hint=='用户名' and rows[0].get('text')==value:return
  raise RuntimeError('Preserving pre-existing account input')
 l,t,r,b=d.bounds(rows[0]);d.run('shell','uitest','uiInput','inputText',str((l+r)//2),str((t+b)//2),value);observe();d.run('shell','uitest','uiInput','keyEvent','Back');observe()
def wait_identity(name,timeout=18):
 end=time.monotonic()+timeout
 while time.monotonic()<end:
  ts=texts()
  if '当前身份：'+name in ts:return ts
  time.sleep(.3)
 raise RuntimeError('Expected identity was not restored')
def screenshot(name):
 d.ROOT=PRIVATE;path=d.screenshot(name);shutil.copy2(path,OUT/(name+'.jpeg'))
