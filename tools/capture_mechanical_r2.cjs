/* Isolated recorded-viewer capture. Never accepts a user profile or native app. */
const fs = require('node:fs/promises');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const {createHash} = require('node:crypto');
const sha = b => createHash('sha256').update(b).digest('hex');
async function main() {
  const [urlText, destination, executable] = process.argv.slice(2);
  if (!urlText || !destination || !executable) throw Error('Usage: node tools/capture_mechanical_r2.cjs LOCAL_URL NEW_OUTPUT_DIRECTORY HEADLESS_EXECUTABLE');
  const url = new URL(urlText);
  if (url.hostname !== '127.0.0.1' || url.protocol !== 'http:') throw Error('Only a local test server is allowed');
  const out = path.resolve(destination), root = process.cwd();
  if (!out.startsWith(root + path.sep)) throw Error('Evidence destination must be inside this checkout');
  // Refuse old output before opening any browser. A failed attempt also remains immutable.
  await fs.mkdir(out);
  const sourceCommit = execFileSync('git', ['rev-parse', 'HEAD'], {encoding:'utf8'}).trim();
  const source = {repository:'https://github.com/pwdel/autonomous-crawler-lab', commit:sourceCommit, path:decodeURIComponent(url.pathname.slice(1))};
  const {chromium} = require('playwright-core');
  let browser, result = {source, started_at:new Date().toISOString(), mode:'Recorded CAD replay; no new native execution', isolation:'Fresh temporary profile; Chromium sandbox enabled; local-server network only; no user browser/profile access'};
  try {
    browser = await chromium.launch({executablePath:path.resolve(executable), headless:true, chromiumSandbox:true, args:['--use-gl=angle','--use-angle=swiftshader']});
    const context = await browser.newContext({viewport:{width:1440,height:1040}});
    await context.route('**/*', r => new URL(r.request().url()).origin === url.origin ? r.continue() : r.abort());
    const page = await context.newPage(), errors=[], badResponses=[], validations=[];
    page.on('pageerror', e => errors.push(e.message));
    page.on('response', r => {
      if (r.status() >= 400) badResponses.push({status:r.status(),url:r.url()});
      if (!r.ok()) return;
      validations.push((async()=>{
        const relative = decodeURIComponent(new URL(r.url()).pathname.slice(1));
        if (relative.split('/').includes('..')) throw Error('Invalid served path');
        const expected = execFileSync('git',['show',sourceCommit+':'+relative],{maxBuffer:64*1024*1024});
        const actual = await r.body();
        if (sha(expected)!==sha(actual)) throw Error('Served bytes differ from committed source: '+relative);
        return {path:relative,sha256:sha(actual)};
      })());
    });
    await page.goto(url.href);
    await page.waitForFunction(()=>document.querySelector('#status').textContent.includes('exported native solids'));
    const captures=[], checks=[];
    async function settle(){await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));}
    async function select(id){await page.locator('#station').selectOption(id);await page.waitForFunction(id=>document.querySelector('#title').textContent.startsWith(id+' ·'),id);await settle();}
    async function pixels(){await settle();return sha(await page.locator('#viewport').screenshot());}
    async function capture(name,context){await settle();await page.screenshot({path:path.join(out,name)});captures.push({path:name,captured_at:new Date().toISOString(),url:page.url(),viewport:page.viewportSize(),context});}
    const stations=await page.locator('#station option').evaluateAll(xs=>xs.map(x=>x.value));
    for(const id of stations){await select(id);const fit=await page.locator('#fit').innerText();if(!fit.includes('checks pass'))throw Error(id+': '+fit);const raw=await page.evaluate(async()=>{const r=await fetch(document.querySelector('#raw').href);return r.json()});for(const k of ['bearing_pass','motion_pass'])if(k in raw&&!raw[k])throw Error(id+': '+k+' failed');checks.push({station:id,fit,bearings:raw.bearings?.length,motions:raw.motions?.length,status:await page.locator('#status').innerText()});}
    await select('battery');await capture('battery-desktop.png','Recorded selected battery, sensor holders and native restraint geometry');
    await select('PCB8');await capture('reserve-desktop.png','Recorded reserve cells, sensor and retainers');
    await select('PCB6');await capture('regulator-desktop.png','Recorded regulator, physical terminations and host capacity layout; circuits unrouted');
    await select('PCB9');let before=await pixels();await page.locator('#explode').fill('100');await page.locator('#explode').dispatchEvent('input');if(before===await pixels())throw Error('Explode had no rendered effect');await capture('pi-exploded-desktop.png','Explode viewing aid; not a physically validated removal motion');
    await page.locator('#reset').click();before=await pixels();await page.locator('#section').fill('50');await page.locator('#section').dispatchEvent('input');if(before===await pixels())throw Error('Section had no rendered effect');await capture('pi-section-desktop.png','Recorded Pi with viewing plane at50percent');
    await page.locator('#reset').click();before=await pixels();await page.locator('#support').uncheck();if(before===await pixels())throw Error('Carrier visibility had no rendered effect');await page.locator('#support').check();
    const options=await page.locator('#part option').evaluateAll(xs=>xs.map(x=>x.value));await page.locator('#part').selectOption(options.at(-1));if(!(await page.locator('#inspector').innerText()).includes(options.at(-1)))throw Error('Part inspector did not update');
    await page.setViewportSize({width:390,height:844});await select('battery');
    const mobile=await page.evaluate(()=>({width:innerWidth,document:document.documentElement.scrollWidth,context_lost:document.querySelector('canvas').getContext('webgl2').isContextLost()}));
    if(mobile.document>mobile.width||mobile.context_lost)throw Error('Mobile render/overflow failure: '+JSON.stringify(mobile));
    await capture('battery-mobile.png','Recorded battery cassette at390x844');
    const served = await Promise.all(validations);
    if(errors.length||badResponses.length)throw Error(JSON.stringify({errors,badResponses}));
    result={...result,status:'passed',finished_at:new Date().toISOString(),capture_script:{path:'tools/capture_mechanical_r2.cjs',sha256:sha(await fs.readFile(path.join(root,'tools/capture_mechanical_r2.cjs')))},tools:{node:process.versions.node,playwright:require('playwright-core/package.json').version,browser:browser.version()},station_count:stations.length,checks,captures,served_committed_bytes:[...new Map(served.map(x=>[x.path,x])).values()],controls:{station:true,explode_rendered_change:true,section_rendered_change:true,carrier_rendered_change:true,part_inspector:true,reset:true},mobile,page_errors:errors,bad_responses:badResponses};
    console.log(JSON.stringify({status:result.status,source,station_count:stations.length,captures:captures.length,mobile}));
  } catch(error) {result={...result,status:'failed',finished_at:new Date().toISOString(),error:error.stack};throw error;}
  finally {await fs.writeFile(path.join(out,'capture-audit.json'),JSON.stringify(result,null,2)+'\n',{flag:'wx'});if(browser)await browser.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
