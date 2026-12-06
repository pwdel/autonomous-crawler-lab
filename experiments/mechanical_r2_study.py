"""Integrated revision 056. Descriptor preparation is pure; root guard owns execution."""
from collections import defaultdict
from copy import deepcopy
import itertools
import json
import math
from pathlib import Path
from experiments import mechanical_r2_cad as cad, mechanical_r2_population as pop

LOCAL='results/mechanical-r2/051-run-01/design.json'
SRC='research/sources/mechanical-r2-2026-12-05/'
BASE=SRC+'baseline-harness-bom.json'
SEL='configs/mechanical-r2/selection.json'
ROUTING_POSES='configs/mechanical-r2/routing-placement.json'
L,W,H=310,210,210
# Station installed bounding box minima in XY except controls (central axes).
LAYERS=[
    (12,{'battery':[8,8],'J1103':[187,18],'PCB2':[228,65],
         'PCB1':[9,138],'PCB3':[93,135],'PCB4':[174,139],'PCB7':[255,153],
         'PCB10':[164,68],'ESC':[252,8],'J1536':[14,89],'J1539':[99,89]}),
    (79,{'J'+str(1500+3*n):[[32,115,206][n//4],33+43*(n%4)] for n in range(12)}),
    (138,{'PCB5':[6,7],'PCB6':[116,7],'PCB11':[218,7],
          'PCB8':[6,123],'PCB9':[133,137],'GNSS':[222,163]}),
    (H,{'stop':[274,110],'pv-switch':[224,125]})]

def read(p):
    return json.loads(Path(p).read_text())

def plus(a,b):
    return [x+y for x,y in zip(a,b)]

def moved(p,offset):
    return dict(deepcopy(p),xyz=plus(p['xyz'],offset))

def place(d,key,p,group,layer,role=None,reference=None,source=None):
    if key in d['instances']:raise ValueError(key)
    rec=dict(p,id=key,group=group,layer=layer)
    rec.update(role=role or p.get('role','printed'),reference=reference or p.get('reference'),
               source=source or p.get('source','053 design dimension. Finish and inspect PETG.'))
    d['instances'][key]=rec
    return rec

def _flat_poses(root):
    root=Path(root)
    local=read(root/LOCAL)
    d=dict(stage='mechanical-checkpointed-system-056',units='mm',shell_mm=[L,W,H],chassis_origin_mm=[L/2,W/2,-28],
           local=local,placements={},layers={},instances={},contacts=[],mounts=[],endpoints={},baseline=read(root/BASE),
           selection=read(root/SEL),required_native=[],required_refs=[x['reference'] for x in read(root/BASE)])
    layers=deepcopy(LAYERS)
    override=root/ROUTING_POSES
    if override.exists():layers[0][1].update(read(override))
    for layer,(z,points) in enumerate(layers):
        for station,(x,y) in points.items():
            u=local['stations'][station]
            a=cad.envelope(u)[0]
            shift=[x,y,z] if layer==3 else [x-a[0],y-a[1],z]
            d['placements'][station]=shift
            d['layers'][station]=layer
            for key,p in u['instances'].items():
                name=station+'/'+key
                place(d,name,moved(p,shift),station,layer)
                d['required_native'].append(name)
            for c in u['contacts']:
                d['contacts'].append(dict(pair=[station+'/'+v for v in c['pair']],region=moved(c['region'],shift),reason=c['reason']))
    for w in local['wire_schedule']:
        for side,e in w['local_endpoints'].items():
            if e and e.get('station'):
                d['endpoints'][w[side]]=moved(e,d['placements'][e['station']])
    return d


FLIP_Z=75

def flip(p):
    return [p[0],W-p[1],FLIP_Z-p[2]]

def invert(r,plane=(W,FLIP_Z)):
    item=deepcopy(r)
    x,y,z=item['xyz'];dx,dy,dz=item['size']
    item['xyz']=[x,plane[0]-y-dy,plane[1]-z-dz]
    if 'holes' in r:item['holes']=[[x,dy-y,d] for x,y,d in r['holes']]
    for key in ('union','cuts'):
        if key in r:item[key]=[invert(s,(dy,dz)) for s in r[key]]
    return item

def transform_direction(d,station,v):
    return [v[0],-v[1],-v[2]] if d['layers'][station]==0 else list(v)

def transform_point(d,station,p):
    return plus(d['placements'][station],transform_direction(d,station,p))

def transform_region(d,station,r):
    if d['layers'][station]==0:r=invert(r,(0,0))
    return moved(r,d['placements'][station])

def turn_lower(d):
    flipped=set()
    for k,r in d['instances'].items():
        if r['layer']<=0:
            d['instances'][k]=invert(r)
            flipped.add(k)
    for p in d['contacts']:
        if p['pair'][0] in flipped:p['region']=invert(p['region'])
    for k,p in d['placements'].items():
        if d['layers'][k]==0:d['placements'][k]=flip(p)
    for p in d['endpoints'].values():
        if d['layers'][p['station']]==0:
            p['xyz']=flip(p['xyz'])
            p['direction']=transform_direction(d,p['station'],p['direction'])
    for m in d['mounts']:
        if m['layer']<=0:
            m['tool']=invert(m['tool'])
            m['axis_mm'][1]=W-m['axis_mm'][1]
            m['axis_sign']=-1
            for key in ('seat_z_mm','tip_mm','nut_bottom_mm'):m[key]=FLIP_Z-m[key]
    d['pose_basis']='Lower deck rotated 180 degrees about +X before applying station translation'

def pose_design(root):
    d=_flat_poses(root)
    turn_lower(d)
    return d

def gap(a,b):
    return max(max(a[0][i]-b[1][i],b[0][i]-a[1][i]) for i in range(3))

def station_bounds(d):
    def world(k,u):
        pts=[transform_point(d,k,b) for b in cad.envelope(u)]
        return [[f(x,y) for x,y in zip(*pts)] for f in (min,max)]
    return {k:world(k,u)
            for k,u in d['local']['stations'].items()}

def installation_gaps(d,limit):
    bb=station_bounds(d)
    failures=[]
    for (k,a),(j,b) in itertools.combinations(bb.items(),2):
        g=gap(a,b)
        if g<limit:failures.append(dict(pair=[k,j],gap_mm=g))
    for k,(a,b) in bb.items():
        g=min(a[0]-2,a[1]-2,L-2-b[0],W-2-b[1],a[2]-2)
        if d['layers'][k]!=3:g=min(g,H-2-b[2])
        if g<limit:failures.append(dict(station=k,wall_gap_mm=g))
    return failures

def relative(rec,p):
    return moved(p,[-x for x in rec['xyz']])

def union(p,v):
    p.setdefault('union',[]).append(relative(p,v))

def cut(p,v):
    p.setdefault('cuts',[]).append(relative(p,v))

M3_SCREW='SSCF-M3-10-A2'
M3_NUT='HPN-M3-A2'
def fasten(d,key,station,layer,xy,z,h,upper,lower):
    """Through nut captured from open underside of supporting rail. Axis +Z."""
    x,y=xy
    seat=z+h
    screw=key+'-screw'
    nut=key+'-nut'
    tip=seat-10
    r=cad.round_at(x,y,tip,3,10)
    union(r,cad.round_at(x,y,seat,5.5,3))
    n=cad.round_at(x,y,z-5.4,5.5/math.cos(math.pi/6),2.4,'hex')
    cut(n,cad.round_at(x,y,z-5.5,3,2.6))
    for name,p,part,owner in [(screw,r,M3_SCREW,layer),(nut,n,M3_NUT,lower['layer'])]:
        place(d,name,dict(p,mpn=part),'frame hardware',owner,'fastener',
              source='M3 nominal cylinder / hexagon, no helical threads. '+part)
    cut(lower,cad.round_at(x,y,z-8.1,5.7/math.cos(math.pi/6),5.1,'hex'))
    cut(lower,cad.round_at(x,y,z-3.1,3.5,3.2))
    d['mounts'].append(dict(station=station,layer=layer,axis_mm=xy,seat_z_mm=seat,seat=upper['id'],
        support=lower['id'],screw=screw,nut=nut,tip_mm=tip,nut_bottom_mm=z-5.4,
        engagement_mm=min(2.4,z-3-tip),projection_mm=z-5.4-tip,
        tool=cad.round_at(x,y,seat+3,4,35),pocket_af_mm=5.7,finish_af_mm=[5.65,5.75],
        tip_bottom='through pocket, no opposing screw'))
    for i,j,lo,hh,why in [(screw,nut,z-5.4,2.4,'thread proxy'),
                           (nut,lower['id'],z-3.001,.002,'captured nut shoulder'),
                           (screw,upper['id'],seat-.001,.002,'head seating')]:
        d['contacts'].append(dict(pair=[i,j],region=cad.primitive([x-3.2,y-3.2,lo],[6.4,6.4,hh]),reason=why))

def frame_design(root):
    d=_flat_poses(root)
    box=cad.primitive
    levels=[4,71,130,H-2]
    shell=[]
    for index,start in enumerate(levels[:-1]):
        height=levels[index+1]-start+(2 if index==0 else 0)
        rec=place(d,f'frame/deck-{index}',box([0,0,start],[L,2,height]),'enclosure',index,reference='MECH2')
        union(rec,box([0,W-2,start],[L,2,height]))
        for x in [0,L-2]:union(rec,box([x,2,start],[2,W-4,height]))
        shell.append(rec)
    lid=place(d,'frame/lid',box([0,0,H-2],[L,W,2]),'enclosure',3,reference='MECH2')
    shell.append(lid)
    # Console stays with the wired rack when the main roof is lifted. Its own
    # panels lie in the lane between upper board extraction footprints.
    console=shell[2]
    union(console,box([2,113,193],[206,3.5,8]))
    union(console,box([205,113,198],[5,3.5,7]))
    union(console,box([238,113,202],[8,3.5,5]))
    union(console,box([302,113,202],[6,3.5,5]))
    for station,(w,h,a,b) in {'stop':(60,45,37,37),'pv-switch':(32,25,16,15)}.items():
        x,y,_=d['placements'][station]
        cut(lid,box([x-w/2-1,y-h/2-1,H-2.1],[w+2,h+2,2.2]))
        union(console,box([x-w/2,y-h/2,H-8],[w,h,8]))
        cut(console,box([x-a/2,y-b/2,H-8.1],[a,b,8.2]))
    for x in (127,169):
        union(console,box([x-4.5,112.5,193],[9,9,8]))
    d['console']=dict(support=console['id'],jack_mounts=[[127,117,201],[169,117,201]],
                      jack_axis=[148,124],jack_tabs_mm=3,controls=['stop','pv-switch'])
    # Relief at two PV support bosses close to the right wall of the roof.
    for x in (25,179):
        cut(console,box([x-5,1,201.5],[10,1.2,7]))
    # Thin dielectric divider across power deck with open ends and overhead route space.
    union(shell[0],box([2,131,4],[147,1.6,32]))
    rails=defaultdict(set)
    for station,shift in d['placements'].items():
        layer=d['layers'][station]
        rec=shell[2 if layer==3 else layer]
        mounts=[m for m in d['local']['stations'][station]['interfaces'] if m['name']=='frame mount']
        for number,axis in enumerate(mounts):
            local_axis=axis['axis_mm']
            if station=='J1103' and number==0:
                # Move forward frame fastener out of the XT60 unplug path.
                tray=d['instances']['J1103/J1103-tray']
                union(tray,box(plus([-9,19,0],shift),[9,9,3]))
                tray['cuts'][0]=cad.round_at(4,25.5,-.1,4.2,3.2)
                local_axis=[-5,23.5]
            if station=='PCB11' and number==1:
                local_axis=[local_axis[0],local_axis[1]+13.]
                tray=d['instances']['PCB11/PCB11-tray']
                cut_axis,=[v for v in tray['cuts'] if v['size'][0]==4.2 and v['xyz'][0]>50]
                cut_axis['xyz'][1]+=13.
                union(rec,box([298.5,39.5,130],[3,13,8]))
            if station=='GNSS' and number==1:
                # Offset the driver clear of the receiver's right-facing SMA.
                local_axis=[43.1,4.5]
                tray=d['instances']['GNSS/GNSS-tray']
                tray['cuts'][-1]=cad.round_at(52.1,6.5,-.1,4.2,3.2)
                union(rec,box([272.6,169.5,130],[3,11.5,8]))
            x,y=plus(local_axis,shift[:2])
            z=shift[2]
            if layer in (0,1,2):
                if station not in ('GNSS','PCB11') or number!=1:rails[layer].add(y)
            member=station+'/'+station+('-panel' if layer==3 else '-tray')
            fasten(d,f'frame/{station}-{number}',station,layer,[x,y],z,axis['seat_mm'],d['instances'][member],rec)
    for layer,ys in rails.items():
        # Continuous 3 mm webs with 9 mm bosses at each captive nut.
        rec=shell[layer]
        start=levels[layer]
        for y in sorted(ys):
            span=L-4
            if layer==2 and y==58.5:
                span=213
                union(rec,box([212,39.5,start],[3,19,8]))
            union(rec,box([2,y-1.5,start],[span,3,8]))
        for mount in d['mounts']:
            if mount['layer']==layer:
                x,y=mount['axis_mm']
                union(rec,box([x-4.5,y-4.5,start],[9,9,8]))
    floor=place(d,'frame/base',box([0,0,73],[L,W,2]),'enclosure',-1,reference='MECH2')
    for k,(x,y) in enumerate(itertools.product([18,L-18],[-5,W+5])):
        union(shell[0],box([x-5,y-5,65],[10,10,8]))
        union(floor,box([x-5,y-5,73],[10,10,3]))
        cut(floor,cad.round_at(x,y,72.9,3.5,3.2))
        fasten(d,f'frame/joint-base-{k}','band-base',-1,[x,y],73,3,floor,shell[0])
    from experiments import mechanical_r2_docking as docking
    docking.prepare(root,d,shell)
    turn_lower(d)
    shell[0]=d['instances']['frame/deck-0']
    docking.attach_floor(d)
    # Stagger joints so the next pair of ears cannot block a driver.
    for layer,start in enumerate(levels[1:],1):
        low,up=shell[layer-1:layer+1]
        off=18+20*(layer%2)
        for k,(x,y) in enumerate(itertools.product([off,L-off],[-5,W+5])):
            for part,z,h in ((low,start-8,8),(up,start,3)):
                union(part,box([x-5,y-5,z],[10,10,h]))
            cut(up,cad.round_at(x,y,start-.1,3.5,3.2))
            fasten(d,f'frame/joint-{layer}-{k}',f'band-{layer}',layer,[x,y],start,3,up,low)
    for station in d['console']['controls']:
        for key,p in d['instances'].items():
            if p['group']==station or key.startswith('frame/'+station+'-'):
                p['lid_stationary']=True
    d['sheet_stock']=read(Path(root)/SHEET_STOCK)
    for part in d['instances'].values():
        row=d['sheet_stock']['items'].get(part.get('reference'))
        if row:
            if part['size']!=row['cut_mm']:raise ValueError('Source blank would change the finished envelope')
            part.update(cut_id=row['cut_id'],source=row['source'])
    d['required_native']=sorted(d['instances'])
    return d

def refs(p):
    return set(filter(None,[p.get('reference'),*p.get('references',[])]))

def inventory(d):
    rows={}
    by_ref=defaultdict(list)
    for k,p in d['instances'].items():
        for r in refs(p):by_ref[r].append(k)
    for item in d['baseline']:
        ref=item['reference']
        link=d['local']['crosswalk'][ref]
        instances=by_ref[ref]
        row=dict(item,baseline_source=item.get('source'),baseline_mpn=item['mpn'],instances=instances,
                 disposition='installed' if instances else link['status'],
                 procurement_quantity=0 if item['included_in'] else item['quantity'])
        info=d.get('links',{}).get(ref,{})
        row.update(vendor_url=info.get('vendor_url') or None,
                   manual_url=info.get('manual_or_product_url') or d.get('manuals',{}).get(row['mpn']),
                   quantity_unit=info.get('quantity_unit') or 'piece',
                   ownership='Candidate only. Ownership unconfirmed.')
        product=d.get('product_links',{}).get(row['mpn'],{})
        for key,url in product.items():
            if not row.get(key):row[key]=url
        maker=row['mass'].get('provenance',{}) if isinstance(row['mass'],dict) else {}
        if maker.get('source_kind')=='manufacturer_specification' and not row.get('manual_url'):
            if str(maker.get('source','')).startswith('https://'):row['manual_url']=maker['source']
        if link.get('replacement'):
            row.update(mpn=link['replacement'],price_basis=None,mass=None,cost=None,manual_url=None,vendor_url=None)
            if not instances:row.update(quantity=0,procurement_quantity=0)
        if ref in ('BT1','J1103'):
            b=d['selection']['battery']
            row.update(d['selection']['replacements'][ref])
            row.update(manual_url=b['manual_url'],vendor_url=b['vendor_url'])
            if ref=='J1103':row.update(mass=None,cost=None,price_basis=None)
        if ref=='MECH2' or ref.startswith('PCB'):
            row.update(mpn='R2-C-enclosure' if ref=='MECH2' else row['mpn'],mass={'source':'native volume × material density'},cost=None)
        for mod in ('exterior','routing'):
            row.update(d.get(mod,{}).get('inventory_overrides',{}).get(ref,{}))
        rows[ref]=row
    material=d['local']['cut_schedule']['material']
    hardware={r['mpn']:r for r in [*d['local']['cut_schedule']['hardware'],*d.get('comparator',{}).get('hardware',[])]}
    for k,p in d['instances'].items():
        if refs(p) or p.get('parent'):continue
        if p['role'] not in ('printed','fastener','padding','board','insulation','insulator','carbon','connector','adhesive','contact'):continue
        ref='custom/'+(p.get('mpn') or k)
        row=rows.setdefault(ref,dict(reference=ref,instances=[],mpn=p.get('mpn') or 'R2-C-'+k,quantity=0,procurement_quantity=0,source=p['source'],description=p['role'],disposition='installed'))
        info=material if p['role']=='printed' else hardware.get(p.get('mpn'),{})
        row.update(material_or_hardware=info.get('mpn'),vendor_url=info.get('vendor_url'),manual_url=info.get('manual_url'),
                   supplier_unit_mass_g=info.get('supplier_unit_mass_g'),density_g_cm3=info.get('density_g_cm3'),
                   quantity_unit='piece',ownership='Candidate only. Ownership unconfirmed.')
        row['instances'].append(k)
        row['quantity']+=1;row['procurement_quantity']+=1
    rows['MECH2'].update(vendor_url=material['vendor_url'],manual_url=material['manual_url'],material_or_hardware=material['mpn'],density_g_cm3=material['density_g_cm3'])
    for section in ('exterior','routing','docking'):
        for k,v in d.get(section,{}).get('inventory_overrides',{}).items():
            rows[k].update(v)
    if rows['MECH13']['instances']:
        rows['MECH13'].update(vendor_url=material['vendor_url'],manual_url=material['manual_url'],material_or_hardware=material['mpn'],density_g_cm3=material['density_g_cm3'])
    for ref,v in d.get('sheet_stock',{}).get('items',{}).items():rows[ref].update(v)
    for row in rows.values():
        parent=rows.get(row.get('included_in'))
        if parent:
            for key in ('vendor_url','manual_url'):
                if not row.get(key) and parent.get(key):
                    row[key]=parent[key]
                    row[key+'_via_parent']=row['included_in']
    for k,row in rows.items():
        if 'baseline_source' not in row or row.get('source')!=row['baseline_source']:continue
        links=[row.get('manual_url'),row.get('vendor_url')]
        if k.startswith('PCB') or k=='MECH2':
            row['source']='053 custom geometry and manufacturing features. See cut schedule for this installed item.'
        elif row['quantity']==0:row['source']='Superseded by the 053 design. Earlier evidence retained in baseline_source.'
        else:row['source']=next((s for s in links if s),'Released component declaration. Source document unresolved.')
    if 'solder_stock' in d:rows['MAT046'].update(d['solder_stock'])
    if 'materials' in d:pop.apply_inventory(d['materials'],rows)
    for row in rows.values():
        row['geometry_sources']=sorted({d['instances'][k]['source'] for k in row['instances']})
    return rows

def coverage(d,rows,shapes):
    required=set(d['required_refs'])
    unplaced=[]
    for r in sorted(required&rows.keys()):
        row=rows[r]
        if row.get('included_in') and row['included_in'] in rows:continue
        if row['disposition'] in ('replaced','distributed-solder'):continue
        if not row['instances'] or set(row['instances'])-shapes.keys():unplaced.append(r)
    pack=rows.get('BT1',{})
    report=dict(missing_rows=sorted(required-rows.keys()),missing_native=sorted(set(d['required_native'])-shapes.keys()),
                unplaced=unplaced,unexpected_native=sorted(shapes.keys()-d['instances'].keys()),
                battery_error=not (pack.get('mpn')=='GEA352S60X6GT' and pack.get('quantity')==1 and
                    sum(p.get('reference')=='BT1' and p['role']=='component' for p in d['instances'].values())==1))
    report['pass']=not any(report.values())
    return report


SHEET_STOCK='research/sources/mechanical-r2-system-2026-12-05/sheet-stock.json'
COMP_LINKS='research/sources/mechanical-r2-system-2026-12-05/component-links.json'
COMPARATOR='configs/mechanical-r2/comparator-source.json'
OLD=['results/solar-routed-clearance/revision-P126-camera100-upright/'+key+'.step' for key in ('base','lid','tray')]
PLACEMENT=SRC+'baseline-placement-register.csv'
OBSERVATIONS=SRC+'component-dimension-observations.json'
CASES=['nominal-selected','worst-supplier-print-tolerance','service-extraction',
       'old-box-negative-control','commercial-comparator','larger-pack-adverse']

def helpers():
    from experiments import mechanical_r2_exterior,mechanical_r2_routing
    return [('exterior',mechanical_r2_exterior),('routing',mechanical_r2_routing)]

def design(root):
    """Prepare frozen descriptor. No native modules or source STEP imports."""
    import csv
    root=Path(root)
    d=frame_design(root)
    d['comparator']=read(root/COMPARATOR)
    d['source_paths']=[LOCAL,BASE,SEL,COMPARATOR,COMP_LINKS,PLACEMENT,OBSERVATIONS,*OLD,
       'experiments/mechanical_r2_study.py','experiments/mechanical_r2_cad.py',
       'experiments/mechanical_r2_system_cad.py','experiments/mechanical_r2_loads.py','experiments/mechanical_r2_ligaments.py','experiments/mechanical_r2_boolean.py']
    d['source_paths']+=[SHEET_STOCK,*[(Path(SHEET_STOCK).parent/n).as_posix() for n in d['sheet_stock']['raw_paths']]]
    d['source_paths']+=d['docking']['source_paths']+d['comparator'].get('source_paths',[])
    if (root/ROUTING_POSES).exists():d['source_paths'].append(ROUTING_POSES)
    if d['comparator'].get('path'):d['source_paths'].append(d['comparator']['path'])
    d['product_links']=read(root/COMP_LINKS)['items']
    with (root/PLACEMENT).open() as f:d['links']={r['reference']:r for r in csv.DictReader(f)}
    observations=read(root/OBSERVATIONS)['records']
    d['manuals']={r['mpn']:r['source']['url'] for r in observations if isinstance(r.get('source'),dict) and r['source'].get('url') and 'mpn' in r}
    for name,module in helpers():
        module.prepare(root,d)
        d['source_paths']+=['experiments/mechanical_r2_'+name+'.py',*d[name].get('source_paths',[])]
    d['source_paths']+=['configs/mechanical-r2/system-placement-freeze.json',pop.POPULATION,pop.WIRE_SOURCE,'experiments/mechanical_r2_population.py','experiments/mechanical_r2_features.py','experiments/mechanical_r2_checkpoints.py']
    for m in d['mounts']:
        m['tool_od_mm']=m.pop('tool')['size'][0]
        m['tool_reach']='Head to 5 mm beyond remaining exterior at each release.'
    pop.apply_materials(root,d)
    d['source_paths']=sorted(set(d['source_paths']))
    d['cases']=CASES
    d['required_native']=sorted(set(d['required_native'])|set(d['instances']))
    for key,p in d['instances'].items():
        if p['id']!=key:raise ValueError(key)
    d['inventory']=inventory(d)
    d['descriptor_coverage']=runtime_coverage(root,d,d['inventory'],d['instances'])
    return d

def build_system(design):
    from experiments import mechanical_r2_system_cad as nc
    return nc.build_system(design)

def export_system(result,path):
    from experiments import mechanical_r2_system_cad as nc
    return nc.export_system(result,path)


RETIRED={'MECH3','MECH4','MECH5','MECH6','MECH7','MECH8','MECH14','MECH16','MECH18'}
EXTERIOR={'PV1':['exterior/panel','exterior/pv-internal','exterior/pv-lead'],'J1101':['exterior/pv-plug'],
          'J1102':['exterior/pv-jack'],'AE1':['exterior/antenna'],'W1201':['exterior/coax'],
          'W1301':['exterior/fpc'],'MOD4':['exterior/camera'],'MECH17':['exterior/keeper-tether'],
          'MECH1':['exterior/chassis',*['exterior/wheel-'+q for q in ('00','01','10','11')]],
          'MECH2':['frame/base','frame/lid','frame/deck-0','frame/deck-1','frame/deck-2']}

def runtime_coverage(root,d,rows,shapes):
    """Independent of candidate expectation lists, BOM and layout enumeration."""
    from collections import Counter
    baseline={r['reference']:r for r in read(Path(root)/BASE)}
    original=read(Path(root)/LOCAL)
    required={k+'/'+name for k,u in original['stations'].items() for name in u['instances']}
    belongs=defaultdict(list)
    for ref,row in original['crosswalk'].items():
        belongs[ref]=[k+'/'+p for k,p in row['instances']]
    for ref,keys in EXTERIOR.items():belongs[ref]+=keys;required.update(keys)
    for station,u in original['stations'].items():
        for index,e in enumerate(u['endpoints'],1):
            if station.startswith('PCB') and 'drill_mm' in e:
                required.update(f'dock/{station}-{index}-{kind}' for kind in ('pin','socket','stub'))
    required.update(d['instances'])
    evidence=coverage(dict(d,required_refs=list(baseline),required_native=sorted(required)),rows,shapes)
    del evidence['pass']
    quantity={};parent=[];identity=[];placement={}
    r=d.get('routing',{})
    wire=defaultdict(float)
    cuts=r.get('cut_schedule',[])
    for v in [*cuts,*[s for s in r.get('supplementary_cuts',[]) if not s.get('included_in')]]:
        wire[v['piece']]+=v['required_cut_mm']
    expected={**dict.fromkeys(RETIRED,0),'MECH13':2,'MECH19':len(r.get('sleeves',[])),**wire}
    for ref,src in baseline.items():
        if ref not in rows:continue
        row=rows[ref]
        q=expected.get(ref,src['quantity'])
        if not math.isclose(q,row.get('quantity',-1),abs_tol=1e-7):quantity[ref]=dict(actual=row.get('quantity'),required=q)
        if row.get('reference')!=ref or row.get('baseline_mpn')!=src['mpn']:identity.append(ref)
        if row.get('included_in')!=src.get('included_in') or src.get('included_in') and row.get('procurement_quantity')!=0:parent.append(ref)
        absent=[key for key in belongs[ref] if key not in shapes or key not in row['instances'] or ref not in refs(d['instances'].get(key,{}))]
        if absent:placement[ref]=absent
    def shape_id(s):return s.get('id') if isinstance(s,dict) else s.label
    bad_labels=[k for k,v in shapes.items() if k!=shape_id(v)]
    published=Counter((w['segment_id'],w['piece'],w['from_pin'],w['to_pin']) for w in original['wire_schedule'])
    current=Counter((w['segment_id'],w['piece'],w['from_pin'],w['to_pin']) for w in cuts)
    wire_links=[w['segment_id']for w in cuts if w['native_id'] not in shapes or w['native_id'] not in rows.get(w['piece'],{}).get('instances',[])]
    bypart=defaultdict(list)
    for k,p in d['instances'].items():
        if 'mpn' in p and p['role'] in ('fastener','contact') and not p.get('parent') and not refs(p):
            bypart[p['mpn']].append(k)
    counts=[]
    for part,keys in bypart.items():
        row=rows.get('custom/'+part,{})
        if set(row.get('instances',[]))!=set(keys) or row.get('quantity')!=len(keys):counts.append(part)
    evidence.update(quantity_errors=quantity,parent_errors=parent,identity_errors=identity,placement_errors=placement,
                    bad_labels=bad_labels,cut_errors=wire_links,missing_cuts=sorted((published-current).elements()),
                    extra_cuts=sorted((current-published).elements()),hardware_count_errors=counts,
                    unexpected_rows=sorted(k for k in set(rows)-set(baseline) if not k.startswith(('custom/','stock/'))))
    evidence['functional_errors']=pop.functional_errors(root,d,rows,shapes)
    evidence['pass']=len(baseline)==520 and not any(evidence.values())
    evidence.update(baseline_population=len(baseline),original_native_count=sum(len(u['instances'])for u in original['stations'].values()),
                    required_count=len(required),actual_shapes=len(shapes),cut_count=len(cuts))
    return evidence
