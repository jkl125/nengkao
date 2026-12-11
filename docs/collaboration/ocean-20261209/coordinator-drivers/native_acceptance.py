"""Coordinator's real-device acceptance. Only observed Nengkao targets; no unlock or clear."""
from pathlib import Path
import sys,json,time,shutil,hashlib,httpx
sys.path.insert(0,str(Path(__file__).resolve().parent))
from device_review import d,own

PROJECT=Path(r'C:/Users/jkl/Downloads/nengkao')
OUT=PROJECT/'docs/screenshots/ocean-20261209-native'
OUT.mkdir(parents=True,exist_ok=True)
CHECKS=[]
def check(name,ok,detail=None):
    row={'name':name,'pass':bool(ok)}
    if detail is not None:row['detail']=detail
    CHECKS.append(row);print(name+': '+str(bool(ok)),flush=True)
    return bool(ok)
def ns():return own()
def ids(n):return {a.get('id') for a,p in n}
def text(n):return [a.get('text','') for a,p in n if a.get('type') not in ('TextInput','TextArea')]
def wait(pred,seconds=8):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        n=ns()
        if pred(n):return n
        time.sleep(.35)
    return n
def click(label,tab=False):
    rows=[(a,p) for a,p in ns() if a.get('text')==label and (not tab or any(q.get('type')=='TabBar' for q in p))]
    direct=[a for a,p in rows if a.get('clickable')=='true']
    if len(direct)==1:
        d.click(direct[0]);time.sleep(.25);return ns()
    targets={}
    for a,parents in rows:
        target=next((q for q in [a]+list(reversed(parents)) if q.get('clickable')=='true'),None)
        if target is not None:targets[(target.get('type'),target.get('bounds'),target.get('accessibilityId'))]=target
    # Native menus expose the same label on Option and its Text child; both resolve to one target.
    if len(targets)!=1:raise RuntimeError('Expected one observed clickable target: '+label)
    target=next(iter(targets.values()))
    d.click(target);time.sleep(.25);return ns()
def by_id(key):
    rows=[a for a,p in ns() if a.get('id')==key]
    if len(rows)!=1:raise RuntimeError('Expected observed id '+key)
    return rows[0]
def shot(name):
    ns();d.ROOT=Path(__file__).resolve().parent
    p=Path(d.screenshot(name));shutil.copy2(p,OUT/p.name)
def swipe(x1,y1,x2,y2):
    ns();d.run('shell','uitest','uiInput','swipe',str(x1),str(y1),str(x2),str(y2),'600');time.sleep(.45);return ns()
def write():
    hap=PROJECT/'harmony/entry/build/default/outputs/default/entry-default-signed.hap'
    result={'scope':'Actual installed own Harmony phone, observed UI and real local PostgreSQL HTTP; no fabricated feed result.',
        'checks':CHECKS,'passed':sum(c['pass'] for c in CHECKS),'failed':sum(not c['pass'] for c in CHECKS),
        'hap':{'bytes':hap.stat().st_size,'sha256':hashlib.sha256(hap.read_bytes()).hexdigest()}}
    (OUT/'results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'passed':result['passed'],'failed':result['failed']}),flush=True)

def main():
    try:
        n=ns()
        click('今日',True)
        n=wait(lambda n:'global-companion-fish' in ids(n))
        if not check('启动恢复后今日页显示全局鱼','global-companion-fish' in ids(n)):
            raise RuntimeError('Global fish absent; native implementation returned for correction')
        check('今日页只有一个全局鱼',sum(a.get('id')=='global-companion-fish' for a,p in n)==1)
        shot('global-today')
        a=by_id('global-companion-fish');l,t,r,b=d.bounds(a);before=(l,t)
        target_x=(l+r)//2+240 if l<400 else (l+r)//2-240
        target_y=(t+b)//2+170 if t<500 else (t+b)//2-170
        n=swipe((l+r)//2,(t+b)//2,max(180,min(900,target_x)),max(320,min(1900,target_y)))
        a=by_id('global-companion-fish');l,t,r,b=d.bounds(a)
        check('拖动改变真实鱼体位置',abs(l-before[0])+abs(t-before[1])>60,{'before':before,'after':[l,t]})
        check('拖后边界留出底导航',0<=l<r<=1084 and 105<t<b<2148,{'bounds':[l,t,r,b]})
        d.click(a);time.sleep(.4);n=ns()
        check('点击鱼体按需展开互动面板',all(s in text(n) for s in ['摸摸','翻身','泡泡','隐藏','收起']))
        shot('global-panel')
        click('摸摸');n=ns();check('面板摸摸有反馈',any('摸摸收到' in s for s in text(n)))
        if not check('面板操作不会触发下层页面导航','今天，先学一点。' in text(n) and '学习记录与小结' not in text(n)):
            raise RuntimeError('Panel touch passed through to underlying page')
        click('收起');n=ns();check('收起后保留真实鱼而无常驻面板','global-companion-fish' in ids(n) and '摸摸' not in text(n))
        click('资料',True);n=ns();check('切资料页仍有一条全局鱼','global-companion-fish' in ids(n))
        shot('global-materials')
        # The own-materials fixture has one short card and cannot scroll. Use the actual long exam directory.
        click('考试地图')
        n1=ns();visible1={(a.get('text'),a.get('bounds')) for a,p in n1 if a.get('type')=='Text' and a.get('text')}
        n2=swipe(170,1840,170,850)
        visible2={(a.get('text'),a.get('bounds')) for a,p in n2 if a.get('type')=='Text' and a.get('text')}
        check('拖鱼结束后普通页面仍可纵向滚动',visible1!=visible2)
        click('小考',True);n=ns()
        check('海洋页只有主鱼无第二条全局鱼','ocean-native-fish' in ids(n) and 'global-companion-fish' not in ids(n))
        check('海洋页有真实知识投喂入口','知识投喂' in text(n) and ('选择知识点' in text(n) or '收起' in text(n)))
        shot('ocean-day')
        click('切换夜晚');n=ns();check('夜间切换更新界面标签','月光海湾' in text(n) and '切换白天' in text(n));shot('ocean-night')
        click('切换白天')
        if '选择知识点' in text(ns()):click('选择知识点')
        n=wait(lambda n:any('第 ' in s and '页' in s for s in text(n)))
        check('知识点来自真实材料且标原页',any('第 ' in s and '页' in s for s in text(n)))
        # Further feed/settings/deep-link tests are coordinated after inspecting actual layout.
        shot('knowledge-source')
        click('今日',True);n=ns();check('离开海洋页恢复全局鱼','global-companion-fish' in ids(n) and 'ocean-native-fish' not in ids(n))
    except Exception as e:
        check('真机主流程完整执行',False,type(e).__name__+': '+str(e)[:160])
    finally:write()

if __name__=='__main__':main()
