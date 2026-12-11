from pathlib import Path
import sys,json,time
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'delivery-readiness-round'))
from device_common import d,observe

def own():
    markers={'今日','资料','复习','小考','我的','小考的海','我的学习空间','知识投喂','小考设置与纪念','学习记录与小结'}
    # Window/Select transitions may briefly expose no app tree. Retry observation, never send blind input.
    for _ in range(3):
        ns=observe()
        own_bundle=any(a.get('bundleName')=='com.nengkao.study' for a,p in ns)
        if own_bundle or any(a.get('text') in markers for a,p in ns):return ns
        time.sleep(.25)
    raise RuntimeError('Own app not foreground; no interaction sent')

def safe(ns):
    return [{'type':a.get('type'),'text':a.get('text'),'id':a.get('id'),'bounds':a.get('bounds'),'clickable':a.get('clickable'),'description':a.get('description')} for a,p in ns if a.get('type') not in ('TextInput','TextArea') and (a.get('text') or a.get('id') or '小考' in a.get('description',''))]

if __name__=='__main__':
    print(json.dumps(safe(own()),ensure_ascii=False,indent=2))
