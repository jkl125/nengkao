from pathlib import Path
import sys,json,time,httpx
sys.path.insert(0,str(Path(__file__).resolve().parent))
import native_acceptance as t

def visible_buttons(label):
    return [a for a,p in t.ns() if a.get('type')=='Button' and a.get('text')==label and 105<t.d.bounds(a)[1]<t.d.bounds(a)[3]<2145]

def seek(label,down=True,limit=8):
    for _ in range(limit):
        rows=visible_buttons(label)
        if rows:return rows
        t.swipe(180,1850 if down else 650,180,850 if down else 1850)
    raise RuntimeError('Observed button not reachable: '+label)

def run():
    root=Path(__file__).parent; fixture=json.loads((root/'native-feed-candidate.json').read_text(encoding='utf-8'))
    old=json.loads((t.OUT/'results.json').read_text(encoding='utf-8'));t.CHECKS.extend(old['checks'])
    with httpx.Client(base_url='http://127.0.0.1:18080',timeout=20) as api:
        api.post('/api/auth/login',json=json.loads((t.PROJECT/'.tmp_readiness_credentials.json').read_text(encoding='utf-8'))).raise_for_status()
        original=api.get('/api/companion').json();original_exam=api.get('/api/exams').json().get('current_exam_id')
        def count():return api.get('/api/companion').json()['fed_today_count']
        def status():return {n['id']:n.get('status') for n in api.get('/api/exams/'+fixture['exam_id']+'/map').json().get('nodes',[])}
        try:
            api.post('/api/exams/'+fixture['exam_id']+'/select',json={}).raise_for_status()
            before=count();before_status=status()
            t.ns();t.d.run('shell','aa','force-stop','com.nengkao.study');t.d.run('shell','aa','start','-a','EntryAbility','-b','com.nengkao.study');time.sleep(1.5)
            t.wait(lambda n:'global-companion-fish' in t.ids(n));t.click('小考',True)
            # Start actual breathing before feeding, to catch the previous early-return bug.
            t.d.click(seek('呼吸休息')[0]);time.sleep(.3)
            # The end-rest control is below the viewport; inspect the actual breathing stage at the top.
            t.swipe(180,650,180,1900);t.swipe(180,650,180,1900)
            t.check('投喂前真实进入呼吸休息',any(('陪你呼吸' in s or s in ('慢慢吸气','轻轻呼气')) for s in t.text(t.ns())))
            t.d.click(seek('选择知识点',False)[0]);time.sleep(.7)
            t.check('读取新考试真实可投喂节点',fixture['title'] in t.text(t.ns()) or len(api.get('/api/companion/knowledge',params={'exam_id':fixture['exam_id']}).json()['items'])>=4)
            buttons=seek('投喂这个知识点');t.d.click(buttons[0]);time.sleep(.25)
            n=t.wait(lambda n:any('吃到「' in s for s in t.text(n)),5)
            t.check('呼吸中投喂不等待三分钟即可完成追逐反馈',any('吃到「' in s for s in t.text(n)))
            t.check('投喂后自动回到可见海舞台','ocean-native-stage' in t.ids(n) and any(s=='小考的海' for s in t.text(n)))
            after=count();t.check('手机真实投喂在服务端新增一次',after==before+1,{'before':before,'after':after})
            t.check('手机投喂不改变任何节点状态',status()==before_status,{'nodes':len(before_status)})
            t.shot('knowledge-fed')
            # Disabled controls may expose a Text child, not a clickable Button; inspect labels.
            t.swipe(180,650,180,1900);t.swipe(180,650,180,1900)
            marked=False
            for _ in range(12):
                if '今天已投喂' in t.text(t.ns()):marked=True;break
                t.swipe(180,1650,180,1250)
            t.check('成功后对应按钮变为今天已投喂',marked)
            t.shot('knowledge-fed-card')
            # Examine the newest real server feed rather than assuming the first item ordering.
            latest=api.get('/api/companion').json()['feeds'][0]
            duplicate=api.post('/api/companion/feed',json={'exam_id':fixture['exam_id'],'node_id':latest['node_id']}).json()
            t.check('跨端重复投喂仍幂等',duplicate.get('created') is False and count()==after)
            t.d.click(seek('去学习')[0]);time.sleep(.7);n=t.ns()
            t.check('投喂来源可进入原生学习页',any('原文' in s for s in t.text(n)))
            t.check('学习目标页也有一条全局鱼','global-companion-fish' in t.ids(t.wait(lambda n:'global-companion-fish' in t.ids(n))))
            t.shot('global-learning')
        except Exception as e:t.check('真实知识投喂流程完整执行',False,type(e).__name__+': '+str(e)[:160])
        finally:
            api.put('/api/companion',json={k:original[k] for k in ('nickname','appearance','prefs','quiet','hidden') if k in original}).raise_for_status()
            if original_exam:api.post('/api/exams/'+original_exam+'/select',json={}).raise_for_status()
            t.write()

if __name__=='__main__':run()
