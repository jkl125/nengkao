const fs=require('fs'),path=require('path');
const P='C:/Users/jkl/Downloads/nengkao';
const {chromium,request}=require(P+'/node_modules/playwright-core');
const phase=process.argv[2]||'before';
const O=path.join(__dirname,phase);fs.mkdirSync(O,{recursive:true});
(async()=>{
 const api=await request.newContext({baseURL:'http://127.0.0.1:18080'});
 const login=await api.post('/api/auth/login',{data:JSON.parse(fs.readFileSync(P+'/.tmp_readiness_credentials.json','utf8'))});
 if(!login.ok())throw Error('Acceptance account login failed: '+login.status());
 const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
 const context=await browser.newContext({storageState:await api.storageState()});
 const page=await context.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));
 const results=[];
 for(const width of [1366,768,390,320]){
  await page.setViewportSize({width,height:width<=390?844:1000});
  for(const route of ['today','materials','courses','map','mock','account']){
   await page.goto('http://127.0.0.1:18080/#/'+route,{waitUntil:'networkidle'});
   await page.locator('.workspace-main').waitFor();
   await page.screenshot({path:path.join(O,route+'-'+width+'.png'),fullPage:width===390});
   results.push({route,width,overflow:await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),main:await page.locator('.workspace-main').getAttribute('data-workspace')});
  }
 }
 fs.writeFileSync(path.join(O,'results.json'),JSON.stringify({results,errors},null,2));
 console.log(JSON.stringify({phase,screenshots:results.length,overflows:results.filter(r=>r.overflow),errors}));
 await browser.close();await api.dispose();
})().catch(e=>{console.error(e.message);process.exit(1)});
