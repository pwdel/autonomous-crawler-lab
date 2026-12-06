/* Isolated historical source-record replay. No native producer or user profile. */
'use strict';
const fs=require('node:fs/promises');
const path=require('node:path');
const {execFileSync}=require('node:child_process');
const {createHash}=require('node:crypto');
const sha=b=>createHash('sha256').update(b).digest('hex');
async function main(){
  const [urlText,destination,executable]=process.argv.slice(2);
  if(!urlText||!destination||!executable)throw Error('Usage: node tools/capture_mechanical_r2_sourcing.cjs LOCAL_URL NEW_OUTPUT_DIRECTORY HEADLESS_EXECUTABLE');
  const url=new URL(urlText),root=process.cwd();
  if(url.protocol!=='http:'||url.hostname!=='127.0.0.1'||url.username||url.password||url.pathname!=='/web/mechanical-r2/sourcing.html'||url.search||url.hash)throw Error('Only the local committed sourcing viewer URL is allowed');
  const out=path.resolve(destination);
  if(!out.startsWith(root+path.sep))throw Error('Evidence destination must be inside the checkout');
  const sourceCommit=execFileSync('git',['rev-parse','HEAD'],{encoding:'utf8',env:{...process.env,GIT_NO_LAZY_FETCH:'1'}}).trim();
  const source={repository:'https://github.com/pwdel/autonomous-crawler-lab',commit:sourceCommit,path:'web/mechanical-r2/sourcing.html'};
  const gitBytes=p=>execFileSync('git',['show',sourceCommit+':'+p],{maxBuffer:64*1024*1024,env:{...process.env,GIT_NO_LAZY_FETCH:'1'}});
  const toolPath='tools/capture_mechanical_r2_sourcing.cjs';
  if(sha(gitBytes(toolPath))!==sha(await fs.readFile(path.join(root,toolPath))))throw Error('Capture tool bytes must match consumer HEAD before browser launch');
  if(sha(gitBytes(source.path))!==sha(await fs.readFile(path.join(root,source.path))))throw Error('Viewer bytes must match consumer HEAD before browser launch');
  await fs.mkdir(out); // Never overwrite a prior attempt, including a failed one.
  const {chromium}=require('playwright-core');
  let browser,result={source,started_at:new Date().toISOString(),mode:'historical-source-record-replay',context:'Actual browser appearance and controls of dated 2026-12-05 manufacturer/source documentation; no native CAD, solver, bench test, purchase or live supplier lookup.',isolation:'Fresh temporary Chromium profile; sandbox enabled; 127.0.0.1 server origin only; no user browser/profile access'};
  try{
    browser=await chromium.launch({executablePath:path.resolve(executable),headless:true,chromiumSandbox:true});
    const context=await browser.newContext({viewport:{width:1440,height:1240}});
    const blocked=[];
    await context.route('**/*',r=>{if(new URL(r.request().url()).origin===url.origin)return r.continue();blocked.push(r.request().url());return r.abort();});
    const page=await context.newPage(),errors=[],badResponses=[],validations=[],validationErrors=[];
    page.on('pageerror',e=>errors.push(e.message));
    page.on('response',r=>{if(r.status()>=400)badResponses.push({url:r.url(),status:r.status()});if(!r.ok())return;validations.push((async()=>{const p=decodeURIComponent(new URL(r.url()).pathname.slice(1));if(p.split('/').includes('..'))throw Error('Invalid served path');const actual=await r.body(),expected=gitBytes(p);if(sha(actual)!==sha(expected))throw Error('Served bytes differ from consumer HEAD: '+p);return{path:p,sha256:sha(actual),bytes:actual.length};})().catch(e=>{validationErrors.push(e.message);return null;}));});
    await page.goto(url.href);
    await page.waitForFunction(()=>document.querySelector('#status').textContent.startsWith('Historical source record loaded'));
    await page.waitForFunction(()=>[...document.images].every(i=>i.complete&&i.naturalWidth>0));
    if(!(await page.locator('#selected').innerText()).includes('GA-A-60C-3500-2S1P-XT60-GT'))throw Error('Selected exact identity missing');
    const controls=[],captures=[];
    const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
    async function capture(name,description){await page.evaluate(()=>scrollTo(0,0));await settle();const file=path.join(out,name);await page.screenshot({path:file});captures.push({path:name,sha256:sha(await fs.readFile(file)),captured_at:new Date().toISOString(),url:page.url(),viewport:page.viewportSize(),description});}
    if((await page.locator('#compare').inputValue())!=='GEA222S60X76GT'||!(await page.locator('#delta').innerText()).includes('+9.62 Wh; +64 g nominal; +6.3 USD'))throw Error('2200 comparison arithmetic mismatch');
    controls.push({control:'reference-comparison',value:'GEA222S60X76GT',displayed:await page.locator('#delta').innerText()});
    await capture('sourcing-reference-desktop.png','Actual historical sourcing record viewer: selected 3500 mAh versus 2200 mAh reference, desktop');
    await page.locator('#compare').selectOption('GEA402S60DGT');
    if(!(await page.locator('#comparison').innerText()).includes('GA-B-60C-4000-2S1P-HardCase-8-GT')||!(await page.locator('#comparisonRows').innerText()).includes('Deans')||!(await page.locator('#comparisonRows').innerText()).includes('143 × 50 × 24 mm'))throw Error('4000 adverse comparator identity/body/interface borrowed from selection');
    controls.push({control:'adverse-comparison',value:'GEA402S60DGT',displayed:await page.locator('#comparison').innerText()});
    await capture('sourcing-adverse-desktop.png','Actual source record: separate 4000 mAh Deans adverse comparator; not selected');
    await page.locator('#search').fill('BT1');
    if(await page.locator('#inventoryRows tr').count()!==1||!(await page.locator('#inventoryRows').innerText()).includes('GEA352S60X6GT'))throw Error('BT1 source replacement filter failed');
    controls.push({control:'inventory-search',value:'BT1',displayed:await page.locator('#inventoryRows').innerText()});
    await page.locator('#search').fill('J1103');
    if(!(await page.locator('#inventoryRows').innerText()).includes('BT1')||!(await page.locator('#inventoryRows').innerText()).includes('exact part number unresolved'))throw Error('J1103 included-parent/interface uncertainty lost');
    controls.push({control:'included-connector',value:'J1103',displayed:await page.locator('#inventoryRows').innerText()});
    await page.locator('#search').fill('');await page.locator('#included').check();
    const childCount=await page.locator('#inventoryRows tr').count();
    if(childCount===0||await page.locator('#inventoryRows tr').evaluateAll(xs=>xs.some(x=>x.lastElementChild.textContent==='—')))throw Error('Included-child filter failed');
    controls.push({control:'included-children-only',displayed_count:childCount});
    await page.locator('#included').uncheck();
    if(await page.locator('#inventoryRows tr').count()!==520)throw Error('Full released population did not restore');
    await page.locator('#compare').selectOption('GEA222S60X76GT');
    await page.setViewportSize({width:390,height:844});await settle();
    const mobile=await page.evaluate(()=>({width:innerWidth,document:document.documentElement.scrollWidth}));
    if(mobile.document>mobile.width)throw Error('Mobile document overflow');
    await capture('sourcing-reference-mobile.png','Actual historical source record viewer at 390 × 844; tables scroll inside their containers');
    const served=await Promise.all(validations);
    if(errors.length||badResponses.length||validationErrors.length||blocked.length)throw Error(JSON.stringify({errors,badResponses,validationErrors,blocked}));
    const required=['web/mechanical-r2/sourcing.html','web/mechanical-r2/sourcing.js','research/evidence/mechanical-sourcing-047/battery-comparison.svg','research/evidence/mechanical-sourcing-047/source-record.json','research/sources/mechanical-r2-2026-12-05/battery-options.json','research/sources/mechanical-r2-2026-12-05/baseline-harness-bom.json','research/sources/mechanical-r2-2026-12-05/baseline-placement-register.csv','research/sources/mechanical-r2-2026-12-05/sourcing-observations.json','configs/mechanical-r2/selection.json'];
    if(required.some(p=>!served.some(x=>x&&x.path===p)))throw Error('Missing committed served-byte coverage');
    result={...result,status:'passed',finished_at:new Date().toISOString(),capture_script:{path:toolPath,sha256:sha(gitBytes(toolPath))},tools:{platform:process.platform,arch:process.arch,os_release:require('node:os').release(),node:process.versions.node,playwright:require('playwright-core/package.json').version,browser:browser.version()},captures,controls,mobile,served_committed_bytes:[...new Map(served.filter(Boolean).map(x=>[x.path,x])).values()],page_errors:errors,bad_responses:badResponses,blocked_requests:blocked};
    console.log(JSON.stringify({status:result.status,source,captures:captures.length,controls:controls.length,mobile}));
  }catch(error){result={...result,status:'failed',finished_at:new Date().toISOString(),error:error.stack};throw error;}
  finally{await fs.writeFile(path.join(out,'capture-audit.json'),JSON.stringify(result,null,2)+'\n',{flag:'wx'});if(browser)await browser.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
