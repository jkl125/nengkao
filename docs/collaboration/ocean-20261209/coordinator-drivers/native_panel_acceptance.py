from pathlib import Path
import sys,json,time,httpx
sys.path.insert(0,str(Path(__file__).resolve().parent))
import native_acceptance as t

def main():
    with httpx.Client(base_url='http://127.0.0.1:18080',timeout=20) as api:
        api.post('/api/auth/login',json=json.loads((t.PROJECT/'.tmp_readiness_credentials.json').read_text(encoding='utf-8'))).raise_for_status()
        original=api.get('/api/companion').json()
        def unchanged_page(n):return '今天，先学一点。' in t.text(n) and '学习记录与小结' not in t.text(n)
        try:
            if '← 返回' in t.text(t.ns()):t.click('← 返回')
            t.click('今日',True)
            n=t.wait(lambda n:'global-companion-fish' in t.ids(n));t.d.click(t.by_id('global-companion-fish'));time.sleep(.4)
            for label,feedback in [('摸摸','摸摸收到'),('翻身','翻个跟头'),('泡泡','泡泡飘起来'),('呼吸','陪你呼吸')]:
                t.click(label);n=t.ns()
                t.check('面板'+label+'仅触发自身并有反馈',unchanged_page(n) and any(feedback in s for s in t.text(n)))
            t.click('安静');n=t.ns();t.check('安静开关不穿透并真实保存',unchanged_page(n) and api.get('/api/companion').json()['quiet'] is True)
            t.click('恢复回应');n=t.ns();t.check('恢复回应不穿透并真实保存',unchanged_page(n) and api.get('/api/companion').json()['quiet'] is False)
            t.click('收起');n=t.ns();t.check('收起不穿透且鱼仍可用',unchanged_page(n) and 'global-companion-fish' in t.ids(n) and '摸摸' not in t.text(n))
            t.d.click(t.by_id('global-companion-fish'));time.sleep(.4);t.click('隐藏');n=t.ns()
            t.check('隐藏不误点下页且真实保存',unchanged_page(n) and 'global-companion-fish' not in t.ids(n) and api.get('/api/companion').json()['hidden'] is True)
        except Exception as e:t.check('面板各操作真机流程完整执行',False,type(e).__name__+': '+str(e)[:140])
        finally:
            api.put('/api/companion',json={k:original[k] for k in ('nickname','appearance','prefs','quiet','hidden') if k in original}).raise_for_status()
            r={'scope':'Actual installed own phone companion panel actions + real HTTP; own profile restored afterwards.','checks':t.CHECKS,'passed':sum(c['pass'] for c in t.CHECKS),'failed':sum(not c['pass'] for c in t.CHECKS)}
            (t.OUT/'panel-results.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({'passed':r['passed'],'failed':r['failed']}))

if __name__=='__main__':main()
