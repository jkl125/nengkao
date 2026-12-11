from device_common import *
checks=[]
def check(n,v):checks.append({'name':n,'pass':bool(v)});print(n+': '+str(bool(v)),flush=True)
try:
 ns=observe();ts=texts();check('Study route retains node, material and physical page context','代入一点求截距b' in ts and any('第 2 页' in t for t in ts))
 check('Assistant has visible question label and two writing modes','你的问题' in ts and '自由提问' in ts and '我来讲一遍' in ts)
 inputs=[a for a,p in ns if a.get('type')=='TextArea' and a.get('hint')=='写下你想问的内容']
 if len(inputs)!=1 or inputs[0].get('text'):raise RuntimeError('Empty own assistant input not observed')
 l,t,r,b=d.bounds(inputs[0]);d.run('shell','uitest','uiInput','inputText',str((l+r)//2),str((t+b)//2),'求出斜率后，怎样求截距b？');observe();d.run('shell','uitest','uiInput','keyEvent','Back');observe();d.click_text('发送')
 for _ in range(65):
  ts=texts()
  if any('本次回答' in s or '回答依据' in s or '查看原页' in s for s in ts):break
  if any('请求失败' in s or '502' in s for s in ts):raise RuntimeError('Real assistant request failed')
  time.sleep(.4)
 check('Actual phone receives real model response with source action',any('查看原页' in s for s in ts));screenshot('native-assistant-answer-final')
 print(json.dumps(d.safe_texts(observe()),ensure_ascii=False),flush=True)
except Exception as e:check('Native learning continuation completes',False);print(str(e),flush=True)
finally:
 result={'scope':'Actual installed final Harmony package, dedicated own account, team-original PDF physical page 2; one real MaaS assistant call via product UI. Checks are interface/context/citation presence, not model semantic accuracy.','checks':checks,'passed':sum(c['pass'] for c in checks),'failed':sum(not c['pass'] for c in checks)}
 (OUT/'native-learning-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({'passed':result['passed'],'failed':result['failed']}))
 if result['failed']:raise SystemExit(1)
