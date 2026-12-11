"""Observed own-app HDC test helpers. No unlocking, credentials, uninstall, or permissions."""
import json
import re
import subprocess
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[4]/'docs/screenshots/drag-scroll/device-local'
ROOT.mkdir(parents=True,exist_ok=True)
HDC=r'D:\Program Files\Huawei\DevEco Studio\sdk\default\openharmony\toolchains\hdc.exe'

def device():
    rows=subprocess.check_output([HDC,'list','targets'],text=True).splitlines()
    rows=[s.strip() for s in rows if s.strip() and s.strip()!='[Empty]']
    if len(rows)!=1: raise RuntimeError('Expected one connected own device')
    return rows[0]

def run(*args):
    result=subprocess.run([HDC,'-t',device(),*args],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=30)
    if result.returncode or '[Fail]' in result.stdout: raise RuntimeError('Device action failed: '+str(args[:3]))
    return result.stdout

def observe():
    remote='/data/local/tmp/nengkao-reference-ui.json'
    local=ROOT/'reference-device-layout.json'
    run('shell','uitest','dumpLayout','-b','com.nengkao.study','-p',remote)
    run('file','recv',remote,str(local))
    run('shell','rm',remote)
    root=json.loads(local.read_text(encoding='utf-8'))
    nodes=[]
    def walk(n,parents):
        if not isinstance(n,dict): return
        if 'attributes' in n:
            nodes.append((n['attributes'],parents))
            parents=parents+[n['attributes']]
        for c in n.get('children',[]): walk(c,parents)
    walk(root,[])
    if not nodes: raise RuntimeError('Own app is not visible; no action sent')
    return nodes

def bounds(node):
    result=list(map(int,re.findall(r'-?\d+',node.get('bounds',''))))
    if len(result)!=4: raise RuntimeError('No observed rectangle')
    return result

def click(node):
    x1,y1,x2,y2=bounds(node)
    if x2<=x1 or y2<=y1: raise RuntimeError('Observed target has no area')
    run('shell','uitest','uiInput','click',str((x1+x2)//2),str((y1+y2)//2))
    time.sleep(.25)

def click_text(text,tab=False):
    nodes=observe()
    rows=[(a,p) for a,p in nodes if a.get('text')==text and (not tab or any(q.get('type')=='TabBar' for q in p))]
    if len(rows)!=1: raise RuntimeError('Expected one observed target: '+text)
    a,p=rows[0]
    for q in [a]+list(reversed(p)):
        if q.get('clickable')=='true':
            click(q)
            return
    raise RuntimeError('Observed text is not clickable: '+text)

def screenshot(name):
    if not re.fullmatch(r'[a-z0-9-]+',name): raise RuntimeError('Invalid artifact label')
    observe()
    remote='/data/local/tmp/nengkao-reference-ui.jpeg'
    dest=ROOT/(name+'.jpeg')
    run('shell','snapshot_display','-f',remote)
    run('file','recv',remote,str(dest))
    run('shell','rm',remote)
    return str(dest)

def safe_texts(nodes):
    return [{'type':a.get('type'),'text':a.get('text'),'bounds':a.get('bounds'),'clickable':a.get('clickable')} for a,p in nodes if a.get('text') and a.get('type') not in ('TextInput','TextArea')]

if __name__=='__main__':
    print(json.dumps(safe_texts(observe()),ensure_ascii=False,indent=2))
