"""Read system picker navigation only, never list unrelated private filenames."""
import json,sys
import device_surface as d
from pathlib import Path
ALLOWED={'最近','浏览','下载','Download','文档','我的手机','手机','内部存储','所有文件','选择','确定','取消','文件','搜索','nengkao-acceptance-original.pdf','打开','PDF','应用文件','本地','完成'}
def observe():
 remote='/data/local/tmp/nengkao-picker-acceptance.json';local=d.ROOT/'picker-acceptance-layout.json'
 d.run('shell','uitest','dumpLayout','-p',remote);d.run('file','recv',remote,str(local));d.run('shell','rm',remote)
 root=json.loads(local.read_text(encoding='utf-8'));out=[]
 def walk(n,parents):
  if not isinstance(n,dict):return
  a=n.get('attributes',{});out.append((a,parents))
  for c in n.get('children',[]):walk(c,parents+[a])
 walk(root,[]);return out
if __name__=='__main__':
 ns=observe()
 if len(sys.argv)>1:
  target=sys.argv[1]
  if target not in ALLOWED:raise RuntimeError('Outside picker acceptance scope')
  rows=[(a,p) for a,p in ns if a.get('text')==target]
  direct=[(a,p) for a,p in rows if a.get('clickable')=='true']
  if len(direct)==1:rows=direct
  if len(rows)!=1:raise RuntimeError('Expected one observed picker item')
  a,p=rows[0]
  for x in [a]+list(reversed(p)):
   if x.get('clickable')=='true':d.click(x);break
  else:raise RuntimeError('No clickable picker item')
  ns=observe()
 print(json.dumps([{'text':a.get('text'),'type':a.get('type'),'bounds':a.get('bounds'),'clickable':a.get('clickable')} for a,p in ns if a.get('text') in ALLOWED],ensure_ascii=False))
