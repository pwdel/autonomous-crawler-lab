/* Isolated recorded-viewer capture. Never accepts a user profile or native app. */
const fs = require('node:fs/promises');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const {createHash} = require('node:crypto');
const sha = b => createHash('sha256').update(b).digest('hex');
async function main() {
  const [urlText, destination, executable] = process.argv.slice(2);
  if (!urlText || !destination || !executable) throw Error('Usage: node tools/capture_mechanical_r2_interruption.cjs LOCAL_URL NEW_OUTPUT_DIRECTORY HEADLESS_EXECUTABLE');
  const url = new URL(urlText);
  if (url.hostname !== '127.0.0.1' || url.protocol !== 'http:') throw Error('Only a local test server is allowed');
  if (!url.pathname.endsWith('/web/mechanical-r2/trials/055.html') || url.search) throw Error('Only the retained 055 interruption replay is supported');
  const out = path.resolve(destination), root = process.cwd();
  if (!out.startsWith(root + path.sep)) throw Error('Evidence destination must be inside this checkout');
  // Refuse old output before opening any browser. A failed attempt also remains immutable.
  await fs.mkdir(out);
  const sourceCommit = execFileSync('git', ['rev-parse', 'HEAD'], {encoding:'utf8'}).trim();
  const source = {repository:'https://github.com/pwdel/autonomous-crawler-lab', commit:sourceCommit, path:decodeURIComponent(url.pathname.slice(1))};
  const {chromium} = require('playwright-core');
  let browser, result = {source, started_at:new Date().toISOString(), mode:'Actual interrupted-execution record replay; no final native case packet and no new native execution', isolation:'Fresh temporary profile; Chromium sandbox enabled; local-server network only; no user browser/profile access'};
  try {
    browser = await chromium.launch({executablePath:path.resolve(executable), headless:true, chromiumSandbox:true, args:['--use-gl=angle','--use-angle=swiftshader']});
    const context = await browser.newContext({viewport:{width:1440,height:1040}});
    await context.route('**/*', r => new URL(r.request().url()).origin === url.origin ? r.continue() : r.abort());
    const page = await context.newPage(), errors=[], badResponses=[], validations=[];
    page.on('pageerror', e => errors.push(e.message));
    page.on('response', r => {
      if (r.status() >= 400) badResponses.push({status:r.status(),url:r.url()});
      if (!r.ok()) return;
      const validation=(async()=>{
        const relative = decodeURIComponent(new URL(r.url()).pathname.slice(1));
        if (relative.split('/').includes('..')) throw Error('Invalid served path');
        const expected = execFileSync('git',['show',sourceCommit+':'+relative],{maxBuffer:64*1024*1024});
        const actual = await r.body();
        if (sha(expected)!==sha(actual)) throw Error('Served bytes differ from committed source: '+relative);
        return {path:relative,sha256:sha(actual)};
      })();
      validation.catch(()=>{}); // Keep rejection observable by the awaited audit and its finally record.
      validations.push(validation);
    });
    await page.goto(url.href);
    await page.waitForFunction(()=>document.querySelector('#status').textContent.startsWith('Interrupted at time limit'));
    await page.waitForFunction(()=>[...document.images].every(x=>x.complete&&x.naturalWidth>0));
    const producer=await page.evaluate(async()=>{const r=await fetch(new URL('../../../research/evidence/mechanical-native-guide-055/interruption-summary.json',location.href));if(!r.ok)throw Error('No retained summary');return r.json();});
    if(producer.run_id!=='055-run-01'||producer.stage_id!=='mechanical-native-guide-055'||producer.status!=='interrupted'||producer.actual_result_files!==0||!(await page.locator('#reason').innerText()).includes('90-minute execution limit'))throw Error('Page does not match retained interruption');
    await page.locator('#trace summary').click();
    if(!(await page.locator('#exception').innerText()).includes('has timed out after 90 minutes.'))throw Error('Execution log disclosure failed');
    await page.locator('#trace summary').click();
    const captures=[];
    async function capture(name,description){const file=path.join(out,name);await page.screenshot({path:file});captures.push({path:name,sha256:sha(await fs.readFile(file)),captured_at:new Date().toISOString(),viewport:page.viewportSize(),description});}
    await page.setViewportSize({width:1440,height:1240});await page.evaluate(()=>scrollTo(0,0));
    await capture('native-study-interruption-desktop.png','Actual replay of the interrupted 055 execution record; no final native packet exists');
    await page.setViewportSize({width:390,height:844});await page.evaluate(()=>scrollTo(0,0));
    const mobile=await page.evaluate(()=>({width:innerWidth,document:document.documentElement.scrollWidth}));
    if(mobile.document>mobile.width)throw Error('Mobile overflow');
    await capture('native-study-interruption-mobile.png','Actual retained interruption record at 390x844');
    const served=await Promise.all(validations);
    if(errors.length||badResponses.length)throw Error(JSON.stringify({errors,badResponses}));
    result={...result,status:'passed',finished_at:new Date().toISOString(),capture_script:{path:'tools/capture_mechanical_r2_interruption.cjs',sha256:sha(await fs.readFile(path.join(root,'tools/capture_mechanical_r2_interruption.cjs')))},tools:{platform:process.platform,arch:process.arch,os_release:require('node:os').release(),node:process.versions.node,playwright:require('playwright-core/package.json').version,browser:browser.version()},native_execution:{stage_id:producer.stage_id,source_commit:producer.source_commit,started_at:producer.step_started_at,finished_at:producer.step_completed_at,status:producer.status},captures,served_committed_bytes:[...new Map(served.map(x=>[x.path,x])).values()],controls:{execution_log_disclosure:true},mobile,page_errors:errors,bad_responses:badResponses};
    console.log(JSON.stringify({status:result.status,source,captures:captures.length,mobile}));
  } catch(error) {result={...result,status:'failed',finished_at:new Date().toISOString(),error:error.stack};throw error;}
  finally {await fs.writeFile(path.join(out,'capture-audit.json'),JSON.stringify(result,null,2)+'\n',{flag:'wx'});if(browser)await browser.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
