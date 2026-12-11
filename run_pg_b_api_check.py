import json,pathlib,time,httpx
BASE='http://127.0.0.1:18080';OUT=pathlib.Path('docs/screenshots/pg-b-api-results.json');checks=[]
def ck(n,ok,d=''):checks.append({'name':n,'ok':bool(ok),'detail':d});print(('PASS ' if ok else 'FAIL ')+n+(f' :: {d}' if d else ''))
c=httpx.Client(base_url=BASE,timeout=60,follow_redirects=True);c.post('/api/session')
with open('docs/materials/A_由两点求一次函数式.pdf','rb') as fh:
    up=c.post('/api/materials/upload',files={'file':('A.pdf',fh,'application/pdf')},data={'mode':'sample'})
node=next(n for n in up.json()['nodes'] if not n.get('legacy_point_id'))
mid=node['material_id'];nid=node['id']
ck('取得共享节点',bool(node),node['title'] if node else '')
mid=node['material_id'];nid=node['id']
r=c.post('/api/notes',json={'material_id':mid,'node_id':nid,'page_no':node['page_no'],'quote':node.get('evidence_quote',''),'body':'B API 验收笔记','kind':'note'})
ck('创建笔记',r.status_code==200 and r.json()['created'],str(r.status_code));nid_note=r.json().get('note',{}).get('id')
r2=c.post('/api/notes',json={'material_id':mid,'node_id':nid,'page_no':node['page_no'],'quote':'收藏引文','kind':'favorite'})
r3=c.post('/api/notes',json={'material_id':mid,'node_id':nid,'page_no':node['page_no'],'quote':'收藏引文','kind':'favorite'})
ck('收藏幂等',r2.json().get('created') is True and r3.json().get('created') is False)
ck('笔记搜索',c.get('/api/notes?q=B API').json()['count']>=1)
ck('节点笔记上下文',len(c.get(f'/api/notes/context?materialId={mid}&nodeId={nid}').json()['notes'])>=2)
rec=c.get('/api/learning/records?days=7').json();ck('学习记录时区/口径',rec['timezone'].startswith('Asia/Shanghai') and '不是实际学习时长' in rec['note'])
c.post('/api/learning/session/start'); es=c.post('/api/learning/session/end').json();ck('本次学习窗口结束小结', 'period' in es and 'planned_minutes' in es)
p=c.put('/api/companion',json={'nickname':'验收小考','quiet':True,'appearance':{'theme':'whale','tone':'calm'},'prefs':{'motion':'reduce'}})
ck('陪伴设置持久化',p.json()['nickname']=='验收小考' and p.json()['quiet'] is True)
e1=c.post('/api/companion/events',json={'dedupe_key':'ignored','type':'first_note','meta':{'x':1}})
e2=c.post('/api/companion/events',json={'dedupe_key':'ignored2','type':'first_note','meta':{'x':1}})
ck('陪伴事件幂等',e1.json()['created'] is True and e2.json()['created'] is False)
st=c.get('/api/auth/status').json();ck('auth 计数含笔记/陪伴/偏好/窗口',st['data_counts'].get('learning_notes',0)>=2 and st['data_counts'].get('companion_events',0)>=1 and st['data_counts'].get('companion_profiles',0)>=1 and st['data_counts'].get('study_windows',0)>=1,str(st['data_counts']));ck('仅新数据账号可迁移',st['can_migrate'] is True)
g=httpx.Client(base_url=BASE,timeout=60);g.post('/api/session');ck('笔记账号隔离',g.get('/api/notes').json()['count']==0)
import json as _json
creds=_json.loads(pathlib.Path('.tmp_demo_credentials.json').read_text(encoding='utf-8'))
acc=httpx.Client(base_url=BASE,timeout=60,follow_redirects=True);lr=acc.post('/api/auth/login',json={**creds,'migrate_guest':False});ck('账号登录后可访问 records',lr.status_code==200 and acc.get('/api/learning/records').status_code==200,str(lr.status_code));ck('账号登录后可访问 companion',acc.get('/api/companion').status_code==200)
out={'checks':checks,'passed':sum(x['ok'] for x in checks),'failed':sum(not x['ok'] for x in checks),'at':time.strftime('%Y-%m-%dT%H:%M:%S')}
OUT.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8');print('RESULT',out['passed'],out['failed'])
