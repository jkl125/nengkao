const fs=require('fs'),path=require('path');
const P='C:/Users/jkl/Downloads/nengkao',O=path.join(__dirname,'final');fs.mkdirSync(O,{recursive:true});
const {chromium,request}=require(P+'/node_modules/playwright-core');
const checks=[];let browser,api;
function check(name,ok,detail){checks.push({name,pass:!!ok,...(detail?{detail}:{} )});if(!ok)throw Error(name);console.log('PASS '+name)}
async function transparent(button){return button.evaluate(e=>{const s=getComputedStyle(e),r=e.getBoundingClientRect();return {transparent:s.backgroundColor==='rgba(0, 0, 0, 0)'||s.backgroundColor==='transparent',height:r.height,width:r.width,font:parseFloat(s.fontSize),bg:s.backgroundColor}})}
(async()=>{
 api=await request.newContext({baseURL:'http://127.0.0.1:18080'});
 const login=await api.post('/api/auth/login',{data:JSON.parse(fs.readFileSync(P+'/.tmp_readiness_credentials.json'))});check('验收账号登录',login.ok());
 browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
 const context=await browser.newContext({storageState:await api.storageState(),viewport:{width:1366,height:1000}});
 const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto('http://127.0.0.1:18080/#/courses',{waitUntil:'networkidle'});
 const course=page.locator('.course-workspace');await course.getByRole('button',{name:'考试设置',exact:true}).click();
 check('考试设置有明确可见字段标签',await course.getByLabel('当前考试',{exact:true}).count()===1&&await course.getByLabel('考试日期',{exact:true}).count()===1&&await course.getByLabel('每日可用（分钟）',{exact:true}).count()===1);
 const newExam=course.getByRole('button',{name:'新建考试',exact:true});const n=await transparent(newExam);check('新建入口透明且触达不少于44',n.transparent&&n.height>=44&&n.width>=44,n);
 await newExam.click();check('透明文字入口能打开新建表单',await course.locator('.create-exam:visible').count()===1);
 await page.screenshot({path:O+'/course-settings-desktop.png'});await course.getByRole('button',{name:'收起新建',exact:true}).click();
 check('收起入口仍能关闭表单',await course.locator('.create-exam:visible').count()===0);
 await page.setViewportSize({width:390,height:844});await page.screenshot({path:O+'/course-settings-mobile.png',fullPage:true});
 check('手机考试设置不横向溢出',await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 await page.goto('http://127.0.0.1:18080/#/map?examId=ed1b96a4c3854e6f884f29ce93d68668&view=graph',{waitUntil:'networkidle'});
 const kg=page.locator('.explorer .kg');await kg.locator('.kg-material').first().waitFor();await kg.locator('.kg-material').first().click();await kg.locator('.kg-current').waitFor();
 const id=await kg.locator('.kg-current').getAttribute('data-node-id');await kg.getByRole('button',{name:'进入学习',exact:true}).click();
 console.log('Study route after click: '+page.url());
 await page.screenshot({path:O+'/map-click-debug.png'});
 await page.waitForURL(/#\/study/,{waitUntil:'commit',timeout:10000});
 check('地图学习入口仍跳转对应稳定知识点',new URLSearchParams(page.url().split('?')[1]).get('nodeId')===id);
 await page.locator('.study-tabs').waitFor();const tabs=page.locator('.study-tabs button');
 for(let i=0;i<await tabs.count();i++){const s=await transparent(tabs.nth(i));check('学习Tab'+(i+1)+'透明且可触达',s.transparent&&s.height>=44,s)}
 await page.screenshot({path:O+'/study-mobile.png',fullPage:true});await page.goBack();await kg.locator('.kg-current').waitFor();
 check('学习返回保留地图焦点',await kg.locator('.kg-current').getAttribute('data-node-id')===id);
 await page.goto('http://127.0.0.1:18080/#/mock',{waitUntil:'networkidle'});
 const sim=page.locator('.sim-list');await sim.waitFor();const refresh=page.locator('.sim-toolbar').getByRole('button',{name:'刷新列表',exact:true});const sr=await transparent(refresh);check('模拟刷新透明且可触达',sr.transparent&&sr.height>=44,sr);await refresh.click();
 await page.locator('.sim-list-row').first().waitFor();const result=page.getByRole('button',{name:'查看结果',exact:true}).first();await result.click();await page.locator('.sim-result').waitFor();
 check('文字查看结果仍显示真实已交卷结果',await page.locator('.sim-result').isVisible());await page.screenshot({path:O+'/mock-result-mobile.png',fullPage:true});
 await page.goto('http://127.0.0.1:18080/#/account',{waitUntil:'networkidle'});const logout=page.getByRole('button',{name:'退出登录',exact:true});await logout.waitFor();const so=await transparent(logout);check('退出为可识别文字操作',so.transparent&&so.height>=44,so);
 await page.screenshot({path:O+'/account-mobile.png',fullPage:true});check('浏览器无运行异常',errors.length===0,errors);
 await context.close();
})().catch(e=>{checks.push({name:'完整UI流程',pass:false,detail:e.message});console.error(e.message);process.exitCode=1}).finally(async()=>{
 if(browser)await browser.close();if(api)await api.dispose();fs.writeFileSync(O+'/interaction-results.json',JSON.stringify({scope:'真实Chrome + 本地PG/API。未生成AI内容，未创建考试/作答/删除记录。',checks,passed:checks.filter(x=>x.pass).length,failed:checks.filter(x=>!x.pass).length},null,2));
});
