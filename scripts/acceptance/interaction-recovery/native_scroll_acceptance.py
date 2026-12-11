import sys,time,json
from pathlib import Path
ROOT=Path(__file__).parent
sys.path.insert(0,str(ROOT/'native_helpers'))
import device_surface as d,document_picker_probe as g
d.observe=g.observe
checks=[]
def view():
 ns=d.observe(); ts=[a.get('text','') for a,p in ns]
 if not any(s in ts for s in ['小考的海','今天，先学一点。']) and not (any(a.get('id')=='ocean-native-stage' for a,p in ns) and '今日' in ts and '小考' in ts):raise RuntimeError('Own foreground not observed; no input sent')
 return ns,ts
def get(ns,id):return next(a for a,p in ns if a.get('id')==id)
def box(ns,id):return d.bounds(get(ns,id))
def check(name,passed,detail=None):
 checks.append({'name':name,'pass':bool(passed),**({'detail':detail} if detail is not None else {})});print(name+': '+str(bool(passed)),flush=True)
def swipe(x,y,tx,ty,duration=700):d.run('shell','uitest','uiInput','swipe',str(x),str(y),str(tx),str(ty),str(duration));time.sleep(.8)
original_toggle=None
try:
 ns,ts=view()
 if not any(a.get('id')=='ocean-native-stage' for a,p in ns):d.click_text('小考',tab=True)
 ns,ts=view()
 # Return to the top through ordinary observed background gestures.
 if '小考的海' not in ts:swipe(1024,500,1024,1300,500)
 ns,ts=view();tog=next(a for a,p in ns if a.get('type')=='Toggle');original_toggle=tog.get('checked')=='true'
 if original_toggle:d.click(tog)
 ns,ts=view();first=box(ns,'ocean-native-stage');l,t,r,b=first
 # Swipe ordinary sea background, then drag from a genuinely scrolled page.
 swipe(r-12,t+540,r-12,t+460,1100)
 ns,ts=view();before=box(ns,'ocean-native-stage');f=box(ns,'ocean-native-fish');x=(f[0]+f[2])//2;y=(f[1]+f[3])//2
 check('Ordinary vertical page swipe works before dragging',before[3]<first[3],{'initial_stage':first,'scrolled_stage':before})
 swipe(x,y,x+80,y-95)
 ns,ts=view();after=box(ns,'ocean-native-stage');a=box(ns,'ocean-native-fish')
 check('Dragging vertically preserves the partially scrolled page offset',abs(after[3]-before[3])<=3,{'before_stage':before,'after_stage':after,'shift_px':after[3]-before[3]})
 check('Actual finger drag moves fish',abs(a[0]-f[0])+abs(a[1]-f[1])>35)
 f=a;x=(f[0]+f[2])//2;y=(f[1]+f[3])//2
 # Use the direction with room so a horizontal pan could otherwise steal a Tab swipe.
 dx=230 if x<540 else -230
 swipe(x,y,x+dx,y)
 ns,ts=view();after_h=box(ns,'ocean-native-stage')
 check('Horizontal fish drag keeps the ocean tab and page offset',any(a.get('id')=='ocean-native-stage' for a,p in ns) and abs(after_h[3]-after[3])<=3)
 d.screenshot('scroll-fixed-native-drag')
 l,t,r,b=after_h
 swipe(r-12,max(440,t+480),r-12,max(290,t+290),1000)
 ns,ts=view();scrolled=box(ns,'ocean-native-stage')
 check('Normal page scrolling resumes after fish release',scrolled[3]<after_h[3]-30,{'after_release_stage':after_h,'after_normal_swipe_stage':scrolled})
 # Tab clicks remain usable; onActive resets any stale interaction state.
 d.click_text('今日',tab=True);view();d.click_text('小考',tab=True);ns,ts=view()
 check('Leaving and returning to ocean keeps navigation usable',any(a.get('id')=='ocean-native-stage' for a,p in ns))
 # Scroll back down enough to observe the original visible toggle before restoring.
 st=box(ns,'ocean-native-stage')
 if st[3]<first[3]:swipe(1020,500,1020,1000,1000)
 ns,ts=view();tog=next(a for a,p in ns if a.get('type')=='Toggle')
 if (tog.get('checked')=='true')!=original_toggle:d.click(tog)
except Exception as e:
 check('Native scroll acceptance completes',False,str(e))
finally:
 result={'scope':'Actual own Harmony phone, installed package; continuous one-finger swipes on partially scrolled ocean. Measures scene coordinates, fish movement, horizontal tab arbitration, normal scroll after release. No real OS-background or multitouch claim.', 'checks':checks,'passed':sum(x['pass'] for x in checks),'failed':sum(not x['pass'] for x in checks)}
 (ROOT.parents[2]/'docs/screenshots/drag-scroll/native-scroll-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({'passed':result['passed'],'failed':result['failed']}))
 if result['failed']:sys.exit(1)
