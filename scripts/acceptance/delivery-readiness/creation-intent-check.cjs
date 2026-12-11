const fs=require('fs'),path=require('path');const root=process.cwd();const ts=require(root+'/node_modules/typescript');const rows=[];
const source=fs.readFileSync(root+'/harmony/entry/src/main/ets/view/SimulationCreateIntent.ets','utf8').replace(/^import .*;\r?\n/gm,'');
const code=ts.transpileModule(source,{compilerOptions:{target:ts.ScriptTarget.ES2020,module:ts.ModuleKind.CommonJS},reportDiagnostics:true});
function check(name,pass){rows.push({name,pass:!!pass});console.log(name+': '+!!pass)}
const data=new Map();let unavailable=false,n=0;
const prefs={getPreferences:async()=>{if(unavailable)throw Error('unavailable');return{getSync:(k,f)=>data.get(k)||f,putSync:(k,v)=>data.set(k,v),deleteSync:k=>data.delete(k),flush:async()=>{}}}};
const exports_={};new Function('exports','preferences','util',code.outputText)(exports_,prefs,{generateRandomUUID:()=>`test-intent-${++n}`});const Intent=exports_.SimulationCreateIntent;
(async()=>{
 check('Actual native intent helper transpiles without syntax errors',!code.diagnostics?.length);
 const a=new Intent();let one=await a.begin({},'account/exam/count/duration');check('First intent is durably saved',one.persisted&&data.size===1);
 const retry=await a.begin({},'account/exam/count/duration');check('Unconfirmed retry preserves request id',retry.requestId===one.requestId);
 const restored=await new Intent().begin({},'account/exam/count/duration');check('Fresh page/process instance reuses persisted intent',restored.requestId===one.requestId);
 await a.finish({},one.requestId);const after=await a.begin({},'account/exam/count/duration');check('Confirmed creation starts next independent intent',after.requestId!==one.requestId);
 const next=await a.begin({},'other-account/exam/count/duration');check('Identity/config change gets distinct request id',next.requestId!==after.requestId);
 await a.finish({},after.requestId);const still=await new Intent().begin({},'other-account/exam/count/duration');check('Old completion cannot erase newer persisted intent',still.requestId===next.requestId);
 const parallel=await Promise.all([new Intent().begin({},'same-new-config'),new Intent().begin({},'same-new-config')]);check('Parallel page instances serialize to same id',parallel[0].requestId===parallel[1].requestId);
 unavailable=true;const memory=new Intent();const m=await memory.begin({},'no-store');const mr=await memory.begin({},'no-store');check('Storage failure remains explicit and memory retries stable',!m.persisted&&!mr.persisted&&m.requestId===mr.requestId);unavailable=false;
 check('Persistent intent contains only signature/id metadata',[...data.values()].every(v=>Object.keys(JSON.parse(v)).sort().join(',')==='id,signature'));
})().catch(e=>{check('Intent test completes',false);console.error(e.message)}).finally(()=>{const out={scope:'Actual transpiled native SimulationCreateIntent with injected nonsecret Preferences and UUID. Storage semantics/queue tests; not actual device process persistence of creation intent.',checks:rows,passed:rows.filter(r=>r.pass).length,failed:rows.filter(r=>!r.pass).length};fs.writeFileSync(path.join(root,'docs/screenshots/delivery-readiness/native-creation-intent-results.json'),JSON.stringify(out,null,2));if(out.failed)process.exitCode=1});
