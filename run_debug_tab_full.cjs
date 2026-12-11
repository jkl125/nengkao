const {chromium}=require('C:/Users/jkl/Downloads/nengkao/node_modules/playwright-core');
const fs=require('fs');const base='http://127.0.0.1:18080';
(async()=>{
 const b=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
 const c=await b.newContext({viewport:{width:1366,height:1000}});
 const creds=JSON.parse(fs.readFileSync('C:/Users/jkl/Downloads/nengkao/.tmp_demo_credentials.json','utf8'));
 console.log('login',(await c.request.post(base+'/api/auth/login',{data:{...creds,migrate_guest:false}})).status());
 const list=await(await c.request.get(base+'/api/materials')).json();let st,m;
 for(const item of list.materials){const d=await(await c.request.get(base+'/api/materials/'+item.id+'/state')).json();if(d.nodes?.some(n=>!n.legacy_point_id)){m=item;st=d;break}}
 const n=st.nodes.find(n=>!n.legacy_point_id);console.log('material',m.filename,m.id,'node',n.title);
 const p=await c.newPage();
 await p.goto(base+'/#/study?materialId='+m.id+'&nodeId='+n.id+'&tab=source');await p.waitForLoadState('networkidle');await p.waitForTimeout(800);
 console.log('start',await p.locator('.study-tabs .active').innerText(),p.url());
 await p.locator('.study-tabs button').filter({hasText:'学习助手'}).click();await p.waitForLoadState('networkidle');await p.waitForTimeout(300);
 console.log('clicked',await p.locator('.study-tabs .active').innerText(),p.url());
 await p.reload();await p.waitForLoadState('networkidle');await p.waitForTimeout(1500);
 console.log('reloaded',await p.locator('.study-tabs .active').innerText().catch(()=>''),p.url());
 await b.close();
})().catch(e=>{console.error(e);process.exit(1)});