from pathlib import Path
import sys,json,time,httpx
sys.path.insert(0,str(Path(__file__).resolve().parent))
import native_acceptance as t

def main():
    with httpx.Client(base_url='http://127.0.0.1:18080',timeout=20) as api:
        api.post('/api/auth/login',json=json.loads((t.PROJECT/'.tmp_readiness_credentials.json').read_text(encoding='utf-8'))).raise_for_status()
        original=api.get('/api/companion').json()
        def saved(placement):
            end=time.monotonic()+6
            while time.monotonic()<end:
                c=api.get('/api/companion').json()
                if c.get('prefs',{}).get('placement')==placement and c['hidden']==(placement=='hidden'):return True
                time.sleep(.25)
            return False
        def settings():
            if '← 返回' in t.text(t.ns()):t.click('← 返回')
            if '今日' in t.text(t.ns()):t.click('小考',True)
            if '外观与纪念' not in t.text(t.ns()):
                t.swipe(180,650,180,1900);t.swipe(180,650,180,1900)
            t.click('外观与纪念')
            # Keep the user-positioned mascot clear of the form's save action during this test.
            fish=[a for a,p in t.ns() if a.get('id')=='global-companion-fish']
            if fish:
                l,top,r,b=t.d.bounds(fish[0]);t.swipe((l+r)//2,(top+b)//2,920,1900)
        def set_range(current,new,expected):
            t.click(current);t.click(new);t.click('保存设置');t.check('原生选择'+new+'保存到服务端',saved(expected));t.shot('prefs-'+expected)
        try:
            settings();set_range('各页面陪伴','仅小考的海','ocean')
            t.click('← 返回');n=t.ns();t.check('仅海洋范围保留海中主鱼','ocean-native-fish' in t.ids(n) and 'global-companion-fish' not in t.ids(n))
            t.click('今日',True);t.check('仅海洋范围在今日页不显示鱼','global-companion-fish' not in t.ids(t.ns()))
            settings();set_range('仅小考的海','隐藏','hidden')
            t.click('← 返回');n=t.ns();t.check('隐藏范围海洋页可唤回而无鱼体','唤回小考' in t.text(n) and 'ocean-native-fish' not in t.ids(n) and 'global-companion-fish' not in t.ids(n))
            t.click('今日',True);t.ns();t.d.run('shell','aa','force-stop','com.nengkao.study');t.d.run('shell','aa','start','-a','EntryAbility','-b','com.nengkao.study');time.sleep(1.5)
            n=t.ns();t.check('原生重启保留隐藏偏好','global-companion-fish' not in t.ids(n) and api.get('/api/companion').json()['hidden'] is True)
            settings();set_range('隐藏','各页面陪伴','global')
            t.click('← 返回');t.click('今日',True);n=t.wait(lambda n:'global-companion-fish' in t.ids(n));t.check('恢复各页面陪伴后今日鱼体重新出现','global-companion-fish' in t.ids(n))
        except Exception as e:t.check('三档范围真机配置流程完整执行',False,type(e).__name__+': '+str(e)[:140])
        finally:
            api.put('/api/companion',json={k:original[k] for k in ('nickname','appearance','prefs','quiet','hidden') if k in original}).raise_for_status()
            result={'scope':'Actual own phone native UI Select/save and real HTTP verification; original profile restored.','checks':t.CHECKS,'passed':sum(c['pass'] for c in t.CHECKS),'failed':sum(not c['pass'] for c in t.CHECKS)}
            (t.OUT/'prefs-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({'passed':result['passed'],'failed':result['failed']}))

if __name__=='__main__':main()
