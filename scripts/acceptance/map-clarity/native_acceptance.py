import sys,json,time,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'delivery-readiness'))
from device_common import *
import httpx
out=PROJECT/'docs/screenshots/map-clarity';checks=[];d.ROOT=PRIVATE
def check(n,v):checks.append({'name':n,'pass':bool(v)});print(n+': '+str(bool(v)),flush=True);assert v,n
def photo(name):shutil.copy2(d.screenshot('map-'+name),out/('native-'+name+'.jpeg'))
def own():
 ns=observe();assert any(a.get('text')=='关系图' for a,p in ns) and any(a.get('text')=='目录' for a,p in ns),'Own map not foreground';return ns
def scroll(up=False):
 ns=own();a=next(a for a,p in ns if a.get('type')=='Scroll');l,t,r,b=d.bounds(a);top=t+80;bottom=b-120;d.run('shell','uitest','uiInput','swipe',str(r-18),str(top if up else bottom),str(r-18),str(bottom if up else top),'1100');time.sleep(.3)
def find_text(s):
 for _ in range(5):
  ns=own()
  if any(a.get('text')==s for a,p in ns):return ns
  scroll()
 raise RuntimeError('Observed target not reachable: '+s)
try:
 ns=own()
 if any(a.get('text')=='返回材料总览' for a,p in ns):d.click_text('返回材料总览')
 ns=own();choices=[a for a,p in ns if a.get('id','').startswith('map-material-')];check('31-point exam presents material overview instead of full canvas',bool(choices) and not any(a.get('type')=='Canvas' for a,p in ns));photo('overview')
 material=choices[0]['id'].removeprefix('map-material-');d.click(choices[0]);ns=own();photo('focus')
 check('Current point and explicit learn action are visible',any(a.get('id')=='map-current-point' for a,p in ns) and '进入学习' in texts())
 check('Native point title is readable rather than seven-character canvas label',any(a.get('text')=='一次函数表达式 y=kx+b' and a.get('type')=='Text' for a,p in ns))
 toggle=next(a for a,p in ns if a.get('type')=='Toggle');d.click(toggle);find_text('暂无已确认的后续关系，可开启 AI 建议查看。');check('Turning off suggestions clearly shows no confirmed relation',True);photo('confirmed-only')
 scroll(True);ns=own();toggle=next(a for a,p in ns if a.get('type')=='Toggle');d.click(toggle)
 for _ in range(4):
  ns=own();links=[a for a,p in ns if a.get('id','').startswith('map-relation-after-') and d.bounds(a)[3]-d.bounds(a)[1]>100]
  if links:break
  scroll()
 check('Actual direct relationship is available as readable target',bool(links));photo('related');link=links[0];d.click(link);scroll(True);ns=own()
 check('Selecting neighbor focuses it without leaving exam map','由两点求斜率 k' in texts() and '关系图' in texts())
 find_text('进入学习');d.click_text('进入学习');ns=observe();check('Graph learn action opens exact related point','由两点求斜率 k' in texts() and '练习' in texts() and '原文' in texts());photo('study-route')
 d.click_text('← 返回');own();check('Returning retains material and focused point','由两点求斜率 k' in texts() and '返回材料总览' in texts())
 find_text('展开本材料全部知识点（4）');d.click_text('展开本材料全部知识点（4）');check('Full material point list remains available','收起本材料全部知识点（4）' in texts());photo('all-points')
 d.click_text('目录');check('Directory remains a readable alternative',any(a.get('text')=='一次函数表达式 y=kx+b' for a,p in own()));d.click_text('关系图');check('Returning to graph preserves focused point','由两点求斜率 k' in texts())
except Exception as e:checks.append({'name':'Native map acceptance completes','pass':False,'detail':str(e)});print(str(e),flush=True)
finally:
 report={'scope':'Actual own Harmony phone with final signed package and real 31-point/8-material exam. No model calls, user data edits or relation confirmations. Checks cover material overview, full readable title, suggestion filtering, direct-neighbor focus, exact learning route, return, all-points and directory. Not all devices/max font.','checks':checks,'passed':sum(c['pass'] for c in checks),'failed':sum(not c['pass'] for c in checks)}
 (out/'native-results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({'passed':report['passed'],'failed':report['failed']}))
 if report['failed']:raise SystemExit(1)
