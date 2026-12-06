import * as THREE from 'three';
import { OrbitControls } from '../solar/vendor/OrbitControls.js';

const base=new URL('../../results/mechanical-r2/056-run-01/',import.meta.url);
const url=name=>new URL(name,base).href, $=id=>document.getElementById(id);
const cases={
 'nominal-selected':['Selected assembly','Finished surfaces and the supplier’s upper pack envelope. The installation check includes native interference, containment, wiring, hardware and STEP reimport.'],
 'worst-supplier-print-tolerance':['Manufacturing allowance','The displayed model uses finished dimensions. The adverse calculation adds 0.5 mm per printed face and checks the resulting openings.'],
 'service-extraction':['Service access','Recorded removal sequences have individual prerequisites. The display shows their starting geometry. Read the report for disconnections and obstructed operations.'],
 'old-box-negative-control':['Original housing','The original shell and tray are centered under the same equipment positions. A failed screen applies to this arrangement.'],
 'commercial-comparator':['Hammond 1554VB2GY','The drawing-based enclosure reconstruction reserves conservative obstructions around the same equipment positions. The factory STEP was unavailable.'],
 'larger-pack-adverse':['4,000 mAh comparison','The GEA402S60DGT body proxy replaces the selected pack at the same centre. Other geometry retains the installed 3,500 mAh configuration. The connector family is checked separately.']
};
const downloads={'Datum and feature tables':'features.html','Fabrication stock':'stock-schedule.json','Service unit index':'unit-schedule.json','Assembly STEP · gzip':'assembly.step.gz','Assembly GLB':'assembly.glb','Projected plan · gzip':'all-plan.svg.gz','Side elevation · gzip':'all-elevation.svg.gz','Inventory':'inventory.json','Custom part drawings':'cut-schedule.json','Wire cuts':'wire-schedule.json','Wire loads at 1g':'wire-loads.json','Hardware':'fastener-schedule.json','Net properties':'native-properties.json','Case summary':'report.json','Run manifest':'manifest.json'};
const colors={printed:0x338191,board:0x267a56,fastener:0xadb9be,connector:0xd7a155,component:0x3b5363,wire:0xb46b35,cable:0xe0a54f,padding:0x758490,carbon:0x304357,comparison:0xc36136};
const make=(tag,text)=>{const el=document.createElement(tag);el.textContent=text;return el;};
function link(text,href){
 const a=make('a',text);
 if(/^https?:/.test(href))a.href=href;
 return a;
}
function list(el,rows){
 el.replaceChildren();
 for(const [k,v] of rows)if(v!=null)el.append(make('dt',k),make('dd',v));
}
async function get(name){
 const resp=await fetch(url(name));if(!resp.ok)throw Error(name+' · HTTP '+resp.status);
 if(!name.endsWith('.gz'))return resp.json();
 const bytes=new Uint8Array(await resp.arrayBuffer());
 if(bytes[0]!==31)return JSON.parse(new TextDecoder().decode(bytes));
 const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
 return new Response(stream).json();
}
let summary,ledger,parts,units,baseObjects,model=[],selected,view='complete',version=0;
let renderer,camera,orbit,scene,clip,serial=0,groups={},extents;
const host=$('viewport');
function paint(){if(renderer&&!serial)serial=requestAnimationFrame(()=>{serial=0;renderer.render(scene,camera);});}
function initialize(){
 scene=new THREE.Scene();
 camera=new THREE.PerspectiveCamera(32,1,.5,8000);camera.up.set(0,0,1);
 renderer=new THREE.WebGLRenderer({antialias:true,alpha:true});renderer.setPixelRatio(Math.min(devicePixelRatio,2));renderer.localClippingEnabled=true;
 host.append(renderer.domElement);
 clip=new THREE.Plane(new THREE.Vector3(0,0,-1),3000);
 scene.add(new THREE.HemisphereLight(0xffffff,0xe1ebf1,1.85));
 for(const [x,y,z,p] of [[1,-2,3,2.1],[-3,2,1,1.5],[3,1,-2,.85]]){
   const lamp=new THREE.DirectionalLight(0xfff8ea,p);lamp.position.set(x,y,z);scene.add(lamp);
 }
 orbit=new OrbitControls(camera,renderer.domElement);orbit.addEventListener('change',paint);
 const resize=()=>{camera.aspect=host.clientWidth/host.clientHeight;camera.updateProjectionMatrix();renderer.setSize(host.clientWidth,host.clientHeight);if(model.length)reset();};
 resize();new ResizeObserver(resize).observe(host);
 let start=null;
 renderer.domElement.addEventListener('pointerdown',e=>{start=[e.clientX,e.clientY];});
 renderer.domElement.addEventListener('pointerup',e=>{
  if(!start||Math.hypot(e.clientX-start[0],e.clientY-start[1])>4)return;
  const box=host.getBoundingClientRect(),ray=new THREE.Raycaster();
  ray.setFromCamera(new THREE.Vector2(2*(e.clientX-box.left)/box.width-1,1-2*(e.clientY-box.top)/box.height),camera);
  const hit=ray.intersectObjects(model.filter(o=>o.visible)).find(h=>clip.distanceToPoint(h.point)>=0);
  if(hit)inspect(hit.object.userData.id);
 });
}
function build(records){
 for(const obj of model){scene.remove(obj);obj.geometry.dispose();obj.material.dispose();}
 model=[];groups={};selected=null;
 $('groups').replaceChildren();$('item').replaceChildren(new Option('Choose an object',''));
 for(const p of records){
  const geo=new THREE.BufferGeometry();
  geo.setAttribute('position',new THREE.Float32BufferAttribute(p.vertices.flat(),3));geo.setIndex(p.triangles.flat());geo.computeVertexNormals();geo.computeBoundingBox();
  let color=colors[p.role]||0x556776;
  if(p.reference==='PV1')color=0x233759;
  if(p.reference==='BT1')color=0xe79938;
  if(p.id.includes('wheel'))color=0x35424c;
  if(p.group==='enclosure')color=0x537f8d;
  const m=new THREE.MeshStandardMaterial({color,roughness:.69,metalness:p.role==='fastener'?.48:.14,side:THREE.DoubleSide,clippingPlanes:[clip]});
  const obj=new THREE.Mesh(geo,m);obj.userData=p;
  model.push(obj);scene.add(obj);$('item').add(new Option(p.id,p.id));
  if(!Object.hasOwn(groups,p.group)){
   const input=document.createElement('input');input.type='checkbox';input.checked=true;groups[p.group]=input;
   input.addEventListener('change',update);const label=document.createElement('label');label.append(input,' '+p.group);$('groups').append(label);
  }
 }
 $('meshstate').textContent=records.length.toLocaleString()+' objects';
}
function update(){
 const spread=Number($('explode').value)*.48;
 extents=new THREE.Box3();
 for(const obj of model){
  const p=obj.userData;
  const layer=p.layer===4?3:(p.layer===5?1:p.layer);
  obj.visible=groups[p.group].checked;
  if(view==='inside'&&(p.layer===3||p.layer===4))obj.visible=false;
  if(view==='pack'&&(p.layer!==0&&p.layer!==5&&p.layer!==6))obj.visible=false;
  obj.position.z=(layer-1)*spread;
  if(p.layer===5 && spread>0)obj.visible=false;
  if(obj.visible)extents.union(obj.geometry.boundingBox.clone().translate(obj.position));
 }
 const fraction=+$('section').value/100;
 clip.constant=extents.isEmpty()?3000:extents.min.z+(extents.max.z-extents.min.z)*fraction+.0001;
 paint();
}
function reset(){
 if(!extents||extents.isEmpty())return;
 const target=extents.getCenter(new THREE.Vector3());
 const dir=(view==='pack'?new THREE.Vector3(-.38,-.46,-1.25):view==='inside'?new THREE.Vector3(.6,-.8,1.45):new THREE.Vector3(1.15,-1.68,1.02)).normalize();
 const right=new THREE.Vector3().crossVectors(camera.up,dir).normalize(),up=new THREE.Vector3().crossVectors(dir,right);
 const tan=Math.tan(camera.fov*Math.PI/360);let depth=0;
 for(const o of model.filter(m=>m.visible)){
  const box=o.geometry.boundingBox.clone().translate(o.position);
  for(const x of [box.min.x,box.max.x])for(const y of [box.min.y,box.max.y])for(const z of [box.min.z,box.max.z]){
    const v=new THREE.Vector3(x,y,z).sub(target);
    depth=Math.max(depth,v.dot(dir)+1.1*Math.max(Math.abs(v.dot(right))/(camera.aspect*tan),Math.abs(v.dot(up))/tan));
  }
 }
 camera.position.copy(target).addScaledVector(dir,depth);orbit.target.copy(target);orbit.update();paint();
}
function preset(name){
 view=name;
 document.querySelectorAll('[data-view]').forEach(el=>el.setAttribute('aria-pressed',el.dataset.view===view));
 $('section').value='100';$('explode').value=name==='exploded'?'100':'0';update();reset();
 if(name==='pack')inspect($('case').value==='larger-pack-adverse'?'comparison/GEA402S60DGT':'battery/BT1');
}
function inspect(id){
 if(selected)selected.material.emissive.set(0);
 selected=model.find(o=>o.userData.id===id);
 $('partfiles').replaceChildren();
 if(!selected){$('properties').replaceChildren();paint();return;}
 const p=selected.userData;
 $('item').value=id;selected.material.emissive.set(0x57330c);
 const matches=Object.values(ledger).filter(r=>r.instances.includes(id));
 const comparison=p.group==='comparison';
 const item=comparison?p:matches.find(r=>p.mpn&&r.mpn===p.mpn)||matches.find(r=>r.reference===p.reference)||matches[0];
 if(comparison&&p.comparison_step)$('partfiles').append(link('Comparison body STEP · gzip',url(p.comparison_step)));
 const unit=!comparison&&Object.entries(units).find(([,r])=>r.members.includes(id));
 if(unit)$('partfiles').append(link(unit[0]+' STEP · gzip',url(unit[1].step)));
 const [lo,hi]=p.bounds_mm;
 list($('properties'),[['Group',p.group],['Role',p.role],['Reference',p.reference||item?.reference],['MPN',p.mpn||item?.mpn],['Stock',item?.stock_mpn||item?.stock_vendor_sku],['Material',item?.material],['Supply row',item?.stock_ref],['Geometry basis',p.evidence],['Size',hi.map((x,i)=>(x-lo[i]).toFixed(2)).join(' × ')+' mm'],['Evidence',p.source],['Display',selected.visible?'In view':'Hidden by display controls']]);
 if(item?.vendor_url)$('partfiles').append(link(item.vendor_url_via_parent?'Parent vendor':item.stock_ref?'Stock vendor':'Vendor',item.vendor_url));
 if(item?.manual_url)$('partfiles').append(link(item.manual_url_via_parent?'Parent manual':item.stock_ref?'Stock data':'Technical source',item.manual_url));
 for(const k of ['step','stl','plan','elevation','features'])if(parts[id]?.[k])$('partfiles').append(link(k.toUpperCase(),url(parts[id][k])));
 paint();
}
function showLedger(){
 const q=$('search').value.trim().toLowerCase(),body=$('rows'),frag=document.createDocumentFragment();
 let n=0;
 for(const [ref,r] of Object.entries(ledger)){
  if(q&&![ref,r.description,r.mpn,r.stock_mpn].join(' ').toLowerCase().includes(q))continue;
  n++;const tr=document.createElement('tr'),c=make('td',''),part=make('td',r.mpn),sources=make('td','');
  const target=r.instances[0];
  if(target){
   const btn=make('button',ref);btn.onclick=async()=>{if($('case').value!=='nominal-selected'){$('case').value='nominal-selected';await switchCase();}for(const [g,el] of Object.entries(groups))el.checked=g===model.find(o=>o.userData.id===target)?.userData.group;preset('complete');inspect(target);$('item').focus();host.scrollIntoView({block:'center'});};c.append(btn);
  } else c.textContent=ref;
  part.append(make('small',r.description));if(r.stock_mpn&&r.stock_mpn!==r.mpn)part.append(make('small','Stock '+r.stock_mpn));if(r.vendor_url)sources.append(link(r.vendor_url_via_parent?'Parent vendor':r.stock_ref?'Stock vendor':'Vendor',r.vendor_url));if(r.manual_url)sources.append(link(r.manual_url_via_parent?'Parent manual':r.stock_ref?'Stock data':'Technical',r.manual_url));if(parts[target]?.features)sources.append(link('Features',url(parts[target].features)));if(parts[target]?.plan)sources.append(link('Drawing',url(parts[target].plan)));if(!sources.children.length)sources.textContent=r.quantity===0?'Superseded':'Unresolved';
  tr.append(c,part,make('td',r.quantity+' '+(r.quantity_unit||'')+' · buy '+r.procurement_quantity+' '+(r.procurement_unit||r.quantity_unit||'')),make('td',r.included_in?'Included in '+r.included_in:r.disposition),sources);frag.append(tr);
 }
 body.replaceChildren(frag);$('results').textContent=n+' matching inventory rows';
}
async function switchCase(){
 const token=++version,key=$('case').value,c=summary.cases[key];
 $('status').textContent='Loading case geometry…';
 let records=baseObjects;
 if(['commercial-comparator','old-box-negative-control','larger-pack-adverse'].includes(key)){
  const extra=(await get('cases/'+key+'.mesh.json.gz')).objects;
  if(token!==version)return;
  records=records.filter(p=>key==='larger-pack-adverse'?p.id!=='battery/BT1':!p.id.startsWith('frame/')&&[0,1,2,5].includes(p.layer)).concat(extra);
 }
 build(records);$('casename').textContent=cases[key][0];$('scope').textContent=cases[key][1];
 $('outcome').dataset.pass=c.pass;$('outcome').textContent=c.pass?'Modeled check passed':'Modeled check failed';
 $('casefile').href=url(c.report);
 const ext=summary.outside_envelopes;const dim=v=>v?.size_mm.map(x=>+x.toFixed(2)).join(' × ')+' mm';
 list($('counts'),[['Shell with ears',key==='nominal-selected'?dim(ext.case_solid):null],['Shell with fasteners',key==='nominal-selected'?dim(ext.case_with_fasteners):null],['Whole rover',key==='nominal-selected'?dim(ext.complete):null],['PV connector',key==='nominal-selected'&&summary.pv_mate?.validated===false?'5 mm assumed · unverified':null],['Native solids',c.solid_count],['Pairs checked',c.native_pairs],['Unintended overlaps',c.collisions],['Outside cavity',c.outside],['Invalid solids',c.invalid],['Operations',c.operation_count],['Obstructed',c.obstructions],['Raw pocket minimum',c.raw_min_pocket_af_mm==null?null:c.raw_min_pocket_af_mm+' mm'],...Object.entries(c.checks).filter(([,ok])=>!ok).map(([k])=>[k,'Failed'])]);
 preset(key==='service-extraction'||key==='larger-pack-adverse'?'pack':'complete');
 inspect(key==='larger-pack-adverse'?'comparison/GEA402S60DGT':key==='service-extraction'?'battery/BT1':'');
 $('status').textContent='Recorded case · '+key+' · '+summary.reference_count+' released references · '+summary.station_count+' cassettes. Exploding hides cross-deck wires.';
}
function fail(e){$('status').textContent='Unable to display recorded data. '+e.message;$('outcome').textContent='Case unavailable';delete $('outcome').dataset.pass;console.error(e);}
try{
 [summary,ledger,parts,units]=await Promise.all(['report.json','inventory.json','cut-schedule.json','unit-schedule.json'].map(get));
 for(const [title,file] of Object.entries(downloads))$('downloads').append(link(title,url(file)));
 for(const s of summary.limits)$('limits').append(make('li',s));
 for(const k of Object.keys(cases))$('case').add(new Option(cases[k][0],k));
 $('origin').textContent=summary.stage+' · Three.js '+THREE.REVISION+' · mm · +Z up · see manifest for source and tool versions';
 showLedger();$('search').oninput=showLedger;initialize();
 baseObjects=(await get('mesh.json.gz')).objects;
 await switchCase();
 $('case').onchange=()=>switchCase().catch(fail);
 $('reset').onclick=()=>{for(const el of Object.values(groups))el.checked=true;preset(view);};
 $('explode').oninput=()=>{update();reset();};$('section').oninput=update;$('item').onchange=e=>inspect(e.target.value);
 for(const el of document.querySelectorAll('[data-view]'))el.onclick=()=>preset(el.dataset.view);
}catch(e){fail(e);}
