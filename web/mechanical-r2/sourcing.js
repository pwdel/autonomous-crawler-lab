/* Historical repository source record; no native CAD, purchase or external fetch. */
'use strict';
(async function () {
  const base = new URL('../../', location.href);
  const sourceDir = 'research/sources/mechanical-r2-2026-12-05/';
  const $ = id => document.getElementById(id);
  const get = async p => { const r = await fetch(new URL(p, base)); if (!r.ok) throw Error(p + ': ' + r.status); return r.json(); };
  const [options, selection, baseline, observations, record] = await Promise.all([
    get(sourceDir+'battery-options.json'), get('configs/mechanical-r2/selection.json'),
    get(sourceDir+'baseline-harness-bom.json'), get(sourceDir+'sourcing-observations.json'),
    get('research/evidence/mechanical-sourcing-047/source-record.json')
  ]);
  const chosen = options.candidates.find(c => c.mpn === options.preferred_design_candidate);
  if (chosen.mpn !== selection.battery.mpn || baseline.length !== 520) throw Error('Source selection or population mismatch');
  const link = (label, href) => { const a = document.createElement('a'); a.textContent=label; a.href=href; return a; };
  const para = (target, value, cls) => { const p=document.createElement('p'); p.textContent=value; if(cls)p.className=cls; target.append(p); return p; };
  const dims = x => x ? x.join(' × ')+' mm' : 'Unspecified; no upper bound established';
  const money = c => c.vendor_observation.currency+' '+c.vendor_observation.displayed_price.toFixed(2);
  function card(id,c) {
    const e=$(id);e.replaceChildren();const s=c.manufacturer_specification;
    para(e,c.mpn);para(e,c.manufacturer_part_number || 'Manufacturer part number unresolved','dim');
    const m=document.createElement('div');m.className='metrics';
    [[s.capacity_mah+' mAh',c.calculated.nominal_energy_wh+' Wh nominal'],[s.whole_pack_net_mass_g+' g','listed whole-pack net mass']].forEach(([v,l])=>{const d=document.createElement('div');d.className='metric';const b=document.createElement('strong');b.textContent=v;d.append(b,document.createTextNode(l));m.append(d);});e.append(m);
    para(e,c.status);para(e,'Observed '+c.observed_date+' · '+money(c)+' displayed','dim');
    e.append(link('Manufacturer / vendor',c.vendor_url),document.createTextNode(' · '),link('Family manual',c.manual_url));
  }
  options.candidates.forEach(c=>{const o=document.createElement('option');o.value=c.mpn;o.textContent=c.mpn+' · '+c.manufacturer_specification.capacity_mah+' mAh'+(c.mpn===chosen.mpn?' · selected':'');$('compare').append(o);});
  function compare(){
    const c=options.candidates.find(c=>c.mpn===$('compare').value);card('comparison',c);$('comparisonName').textContent=c.mpn;
    const rows=[['Nominal energy (Wh)',chosen.calculated.nominal_energy_wh,c.calculated.nominal_energy_wh],['Body nominal (L × W × H)',dims(chosen.manufacturer_specification.nominal_body_lwh_mm),dims(c.manufacturer_specification.nominal_body_lwh_mm)],['Body upper (L × W × H)',dims(chosen.calculated.body_max_lwh_mm),dims(c.calculated.body_max_lwh_mm)],['Whole-pack mass range (g)',chosen.calculated.whole_pack_net_mass_range_g?.join('–'),c.calculated.whole_pack_net_mass_range_g?.join('–')||'Unspecified'],['Factory main / balance leads (mm)',chosen.manufacturer_specification.main_factory_lead_length_mm+' / '+chosen.manufacturer_specification.balance_factory_lead_length_mm,(c.manufacturer_specification.main_factory_lead_length_mm??'unknown')+' / '+(c.manufacturer_specification.balance_factory_lead_length_mm??'unknown')],['Main connector (listed)',chosen.manufacturer_specification.main_connector,c.manufacturer_specification.main_connector],['Dated displayed / regular price',money(chosen)+' / '+chosen.vendor_observation.regular_price_if_identified,(money(c)+' / '+(c.vendor_observation.regular_price_if_identified??'unidentified'))]];
    $('comparisonRows').replaceChildren();rows.forEach(values=>{const tr=document.createElement('tr');values.forEach(v=>{const td=document.createElement('td');td.textContent=v;tr.append(td);});$('comparisonRows').append(tr);});
    const de=chosen.calculated.nominal_energy_wh-c.calculated.nominal_energy_wh;const dm=chosen.manufacturer_specification.whole_pack_net_mass_g-c.manufacturer_specification.whole_pack_net_mass_g;const sign=n=>(n>=0?'+':'')+Number(n.toFixed(2));
    $('delta').textContent='Selected minus '+c.mpn+': '+sign(de)+' Wh; '+sign(dm)+' g nominal; '+(chosen.vendor_observation.currency===c.vendor_observation.currency?sign(chosen.vendor_observation.displayed_price-c.vendor_observation.displayed_price)+' '+c.vendor_observation.currency+' dated displayed price.':'price difference not comparable across currencies.');
    $('delta').dataset.comparison=c.mpn;
  }
  card('selected',chosen);$('compare').value=options.compared_to;compare();$('compare').addEventListener('change',compare);
  observations.items.forEach(i=>{const tr=document.createElement('tr');const a=document.createElement('td');para(a,i.mpn);para(a,i.role,'dim');const b=document.createElement('td');para(b,i.observed_date);para(b,i.note||i.source_kind,'dim');const c=document.createElement('td');if(i.vendor_url||i.product_url)c.append(link('Vendor / product',i.vendor_url||i.product_url));if(i.manual_url)c.append(document.createElement('br'),link('Technical source',i.manual_url));if(i.raw_archive_status==='retained'&&i.raw_archive_file)c.append(document.createElement('br'),link('Local raw bytes',new URL(sourceDir+i.raw_archive_file,base)));para(c,'Archive: '+i.raw_archive_status,'dim');tr.append(a,b,c);$('mechanicalRows').append(tr);});
  const rows=baseline.map(r=>({...r,...(selection.replacements[r.reference]||{})}));
  const units=await fetch(new URL(sourceDir+'baseline-placement-register.csv',base)).then(r=>{if(!r.ok)throw Error('Placement register unavailable');return r.text();});
  // RFC4180 parser, including embedded newlines and escaped quotation marks.
  const parsed=[];let row=[],field='',quoted=false;for(let i=0;i<units.length;i++){const ch=units[i];if(ch==='"'){if(quoted&&units[i+1]==='"'){field+='"';i++;}else quoted=!quoted;}else if(ch===','&&!quoted){row.push(field);field='';}else if((ch==='\n'||ch==='\r')&&!quoted){if(ch==='\r'&&units[i+1]==='\n')i++;row.push(field);if(row.some(Boolean))parsed.push(row);row=[];field='';}else field+=ch;}if(field||row.length){row.push(field);parsed.push(row);}const header=parsed.shift();const unitIndex=header.indexOf('quantity_unit'),refIndex=header.indexOf('reference');if(unitIndex<0||refIndex<0)throw Error('Placement units missing');const unitMap=new Map(parsed.map(r=>[r[refIndex],r[unitIndex]]));
  function inventory(){const q=$('search').value.toLowerCase();const visible=rows.filter(r=>(!$('included').checked||r.included_in)&&[r.reference,r.mpn,r.assembly].some(v=>String(v).toLowerCase().includes(q)));$('inventoryRows').replaceChildren();visible.forEach(r=>{const tr=document.createElement('tr');[r.reference,r.mpn,r.quantity+' '+(unitMap.get(r.reference)||'unit unresolved'),r.assembly,r.included_in||'—'].forEach(v=>{const td=document.createElement('td');td.textContent=v;tr.append(td);});$('inventoryRows').append(tr);});$('rowCount').textContent=visible.length+' of '+rows.length+' released references displayed';}
  $('search').addEventListener('input',inventory);$('included').addEventListener('change',inventory);inventory();
  const h=record.inventory.harness,c=record.inventory.carrier;
  $('population').textContent=h.reference_count+' harness references, including '+h.included_child_count+' included-child references; '+c.reference_count+' carrier comparator references. Exactly one selected pack at BT1 in each source reconciliation. Included parents and reference membership are preserved.';
  const sources=[['Candidate options',sourceDir+'battery-options.json'],['Battery decision',sourceDir+'battery-decision.md'],['Baseline manifest',sourceDir+'baseline-manifest.json'],['Released harness BOM',sourceDir+'baseline-harness-bom.json'],['Placement register / quantity units',sourceDir+'baseline-placement-register.csv'],['Source observations',sourceDir+'sourcing-observations.json'],['Retained US pack listing',sourceDir+'battery-gea352s60x6gt-manufacturer.html'],['Retained EU listing / revision conflict',sourceDir+'battery-gea352s60x6gt-eu-manufacturer.html'],['Retained family instructions',sourceDir+'battery-family-operating-instructions.pdf'],['R2 source selection','configs/mechanical-r2/selection.json']];
  sources.forEach(([label,p])=>{const li=document.createElement('li');li.append(link(label,new URL(p,base)));const pin=record.inputs.find(x=>x.path===p);if(pin)para(li,'SHA-256 '+pin.sha256,'small');$('sources').append(li);});
  $('status').textContent='Historical source record loaded · 2026-12-05 · 520 released harness references';
})().catch(error=>{document.getElementById('status').textContent='Source record unavailable: '+error.message;document.getElementById('status').dataset.error='true';console.error(error);});
