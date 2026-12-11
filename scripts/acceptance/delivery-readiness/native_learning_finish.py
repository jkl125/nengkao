from device_common import *
checks=[]
def check(n,v):checks.append({'name':n,'pass':bool(v)});print(n+': '+str(bool(v)),flush=True)
try:
 ns=observe();ts=texts();check('Final study header retains real node and physical page context','代入一点求截距b' in ts and any('第 2 页' in t for t in ts))
 check('Assistant exposes visible question label and writing modes','你的问题' in ts and '自由提问' in ts and '我来讲一遍' in ts)
 check('Phone receives actual real MaaS answer to entered question',any('b=y-kx' in s for s in ts))
 scroll=next(a for a,p in ns if a.get('type')=='Scroll');l,t,r,b=d.bounds(scroll);d.run('shell','uitest','uiInput','swipe',str(r-35),str(b-180),str(r-35),str(t+800),'700');time.sleep(.5);ts=texts()
 check('Real answer provides physical page citation and source action',any('第 2 页' in s for s in ts) and '查看原页' in ts);screenshot('native-assistant-answer-final')
 print(json.dumps(d.safe_texts(observe()),ensure_ascii=False))
except Exception as e:check('Native learning verification completes',False);print(str(e),flush=True)
finally:
 result={'scope':'Actual final Harmony package, dedicated own account, team-original PDF physical page 2. One real MaaS question entered through UI; checks cover current answer/context/citation action, not broad semantic accuracy. Initial harness attempt had shared layout-file collision and citation below fold; fixed local harness to unique temporary filenames, then verified saved real response without another model call.','checks':checks,'passed':sum(c['pass'] for c in checks),'failed':sum(not c['pass'] for c in checks)}
 (OUT/'native-learning-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({'passed':result['passed'],'failed':result['failed']}))
 if result['failed']:raise SystemExit(1)
