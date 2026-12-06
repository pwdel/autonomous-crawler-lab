"""053 retained harness. Frozen tangent arcs in world millimetres, no native work at import."""
from collections import Counter, defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path

RAW='results/junction-carrier/run-05/harness/wire-cut-list.csv'
SRC='research/sources/mechanical-r2-2026-12-05/signal-wire-candidate.json'
PATHS='configs/mechanical-r2/routing-paths.json'
PROVENANCE='configs/mechanical-r2/routing-planning-provenance.json'
POWER_MANUAL='research/sources/mechanical-r2-integration-2026-12-05/raw/alpha-3053.pdf'
TOL=1e-5

def add(a,b):return [x+y for x,y in zip(a,b)]
def sub(a,b):return [x-y for x,y in zip(a,b)]
def scale(a,s):return [x*s for x in a]
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def norm(a):return math.sqrt(dot(a,a))
def unit(a):
    m=norm(a)
    if m<1e-9:raise ValueError("degenerate tangent or chord")
    return scale(a,1/m)

def arc(data):
    a,t,b=data
    if any(len(v)!=3 or not all(map(math.isfinite,v)) for v in data):raise ValueError("invalid coordinate")
    t=unit(t)
    chord=sub(b,a)
    u=unit(chord)
    c=dot(u,t)
    perp=sub(u,scale(t,c))
    s=norm(perp)
    if s<1e-8:
        if c<0:raise ValueError("reversed arc")
        return dict(a=a,b=b,t=t,exit=u,mid=scale(add(a,b),.5),radius_mm=None,length_mm=norm(chord))
    r=norm(chord)/(2*s)
    n=unit(perp)
    half=math.atan2(s,c)
    mid=add(a,add(scale(t,r*s),scale(n,2*r*math.sin(half/2)**2)))
    return dict(a=a,t=t,b=b,n=n,mid=mid,exit=sub(scale(u,2*c),t),radius_mm=r,length_mm=2*r*half)

def inspect(spec,path):
    segs=[arc(x) for x in path]
    if not segs:return dict(faults=['missing'],**{'pass':False})
    faults=[]
    for k,v,w in [('start',segs[0]['a'],spec['start']),('start tangent',segs[0]['t'],spec['start_t']),
                  ('end',segs[-1]['b'],spec['end']),('end tangent',segs[-1]['exit'],scale(spec['end_t'],-1))]:
        if math.dist(v,w)>TOL:faults.append(k)
    for p,q in zip(segs,segs[1:]):
        if math.dist(p['b'],q['a'])>TOL or math.dist(p['exit'],q['t'])>TOL:faults.append('discontinuity')
    rad=min((p['radius_mm'] for p in segs if p['radius_mm'] is not None),default=None)
    if rad is not None and rad+TOL<spec['min_radius_mm']:faults.append('bend')
    for side,edge in [('start',segs[0]),('end',segs[-1])]:
        free=spec.get(side+'_free_mm',0)
        if free and (edge['radius_mm'] is not None or edge['length_mm']+TOL<free):faults.append(side+' lead dressing')
    length=sum(p['length_mm'] for p in segs)
    if spec.get('fixed_mm') and abs(length-spec['fixed_mm'])>TOL:faults.append('fixed length')
    return {'pass':not faults,'faults':faults,'length_mm':length,'minimum_radius_mm':rad,
            'chord_excess_mm':length-math.dist(spec['start'],spec['end'])}

def coverage(required,rows,native,deferred=()):
    def ids(rows):return Counter(x['segment_id'] for x in rows)
    def ends(rows):return Counter((x['segment_id'],k,x[k]) for x in rows for k in ('from_pin','to_pin'))
    expected=ids(required)-Counter(deferred)
    issues=dict(missing=list((ids(required)-ids(rows)).elements()),extra=list((ids(rows)-ids(required)).elements()),
                missing_ends=list((ends(required)-ends(rows)).elements()),extra_ends=list((ends(rows)-ends(required)).elements()),
                missing_native=list((expected-Counter(native)).elements()),extra_native=list((Counter(native)-expected).elements()))
    return dict(issues,required_cuts=len(required),required_endpoints=2*len(required),**{'pass':not any(issues.values())})

def cut(route,internal,termination):
    required=route+internal+termination
    return dict(external_mm=route,sensor_internal_mm=internal,termination_mm=termination,
                required_cut_mm=required,blank_mm=math.ceil(required),trim_mm=math.ceil(required)-required)

def spools(lengths,available):
    bins=[]
    for n in sorted(lengths,reverse=True):
        if not 0<n<=available:raise ValueError('invalid blank')
        idx=next((i for i,v in enumerate(bins) if v>=n),len(bins))
        if idx==len(bins):bins.append(available)
        bins[idx]-=n
    return len(bins)

def bundle(count,od,length):
    # Explicitly realizable ring packing, all equal circles.
    d=od if count==1 else od*(1+1/math.sin(math.pi/count))
    return dict(conductor_count=count,wire_od_mm=od,packing_fraction=count*(od/d)**2,envelope_od_mm=d,
                conductors_volume_mm3=count*math.pi*(od/2)**2*length,envelope_volume_mm3=math.pi*(d/2)**2*length)

POWER='https://www.alphawire.com/en/products/wire/hook-up-wire/premium/3053'
DEFERRED=('wire:MECH11:J1113.A>J1114.A','wire:MECH11:J1113.B>J1114.B')

def donor_end(s,index):
    return dict(s,end=[147+4*index,100,-10],end_t=[0,0,1],end_station='donor',
                end_free_mm=35 if index<2 else 20,donor_pending=True,external_route=True)

def wire_spec(placements,w,d=None):
    from experiments import mechanical_r2_study as st
    power=str(w['awg'])=='20'
    od=1.8034 if power else 1.6256
    s=dict(awg=20 if power else 22,reference=w['piece'],od_mm=od,min_radius_mm=od*10,
           mpn='3053 BK005' if power else '3051 BK005',source=POWER if power else SRC,internal_mm=0,termination_mm=0)
    for side,name in [('from_pin','start'),('to_pin','end')]:
        e=w['local_endpoints'][side]
        if not e:
            if w['segment_id'] not in DEFERRED:raise ValueError('missing '+side)
            s=donor_end(s,DEFERRED.index(w['segment_id']))
            continue
        point=list(e['xyz'])
        pin=w.get(side,'')
        if pin.startswith('J1104.'):
            point[2]=8
        s[name]=st.transform_point(d,e['station'],point) if d else add(point,placements[e['station']])
        s[name+'_t']=st.transform_direction(d,e['station'],e['direction']) if d else e['direction']
        s[name+'_free_mm']=17 if e['station'].startswith('J15') else 3
        if pin.startswith(('J1111.','J1113.')):
            s[name+'_free_mm']=12
            s['splice_side']=name
        if pin.startswith('J1104.'):s[name+'_free_mm']=5
        s[name+'_station']=e['station']
        n=e['internal_cut_allowance_mm']
        s['internal_mm']+=n
        # 051 board solder reservation includes 1.6 mm board + 2 mm fillet.
        # Connector termination insertion allowance provisional pending delivered depths.
        extension=0 if n else (3.6 if e['station'].startswith('PCB') else 4.)
        if e['station'].startswith('J15'):
            # Estimate from the rear face to the assigned 051 contact envelope,
            # plus 1.5 mm insulation grip and 2.73 mm strip midpoint.
            rear=4 if e['direction'][0]<0 else .77
            extension=rear+1.5+2.73
        s[name+'_insertion_mm']=extension
        s['termination_mm']+=extension
    return s

RECEIVER='https://www.injora.com/products/injora-mb100-g2-waterproof-brushed-esc-40a-for-1-24-1-18-rc-crawler-scx24-ax24-trx4m'
MOLEX='https://www.molex.com/content/dam/molex/molex-dot-com/products/automated/en-us/applicationspecificationspdf/430/43045/430450001-AS-000.pdf'

def specs(d):
    from experiments import mechanical_r2_study as st
    result={w['segment_id']:wire_spec(d['placements'],w,d) for w in d['local']['wire_schedule']}
    def interface(name,station,offset):
        a=next(p for p in d['local']['stations'][station]['interfaces'] if p['name']==name)
        v=add(a['xyz'],offset)
        t=a['access_direction']
        if station=='battery':
            v[0]+=111
            t=[1,0,0]
        return st.transform_point(d,station,v),st.transform_direction(d,station,t),a.get('length_mm')
    for typ,station,ct,od,bend,spacing in [('main','J1103',2,3.5,14,5),('balance','PCB2',3,1.7,7,2.5)]:
        name='factory-'+typ
        for i in range(ct):
            off=[0,(i-(ct-1)/2)*spacing,0]
            pos,t,length=interface(name,'battery',off)
            target,direction,_=interface(name,station,off)
            result[f'pack/{typ}/{i}']=dict(start=pos,start_t=t,end=target,end_t=direction,
                    od_mm=od,min_radius_mm=bend,fixed_mm=length,reference='BT1',
                    start_station='battery',end_station=station,
                    source='battery-options.json length. Exit, OD, radius and pitch are design allowances, inspect delivered pack.')
    for i in range(3):
        a,t,_=interface('J1118','PCB10',[0,(i-1)*2.54,0])
        result[f'servo/{i}']=donor_end(dict(start=a,start_t=t,start_station='PCB10',od_mm=1.6,min_radius_mm=8.,
            reference='J1118',source='Donor lead. OD, bend and cable reach required, measure donor.'),i+2)
        a,t,_=interface('W1115','ESC',[(i-1)*1.85,0,0])
        b,v,_=interface('W1115','PCB10',[0,(i-1)*2.54,0])
        result[f'receiver/{i}']=dict(start=a,start_t=t,end=b,end_t=v,start_station='ESC',end_station='PCB10',
                od_mm=1.45,min_radius_mm=7.25,reference='W1115',source=RECEIVER)
    a,t,_=interface('W1115','ESC',[0,1.8,0])
    result['receiver/aux']=dict(start=a,start_t=t,end=st.transform_point(d,'PCB10',[36,4,17]),end_t=[0,0,-1],
            start_station='ESC',end_station='PCB10',od_mm=1.45,min_radius_mm=7.25,reference='W1115',source=RECEIVER)
    result.update({k:dict(v) for k,v in d.get('pigtail_specs',{}).items()})
    if d.get('branch_details'):
        for entry in d['branch_details']['local_pieces']:
            s=result[entry['main_segment']]
            if entry['sensor_internal_mm']:s['internal_mm']=0
            if entry.get('included_in')=='ESC1':s.pop('splice_side',None)
        for i in range(3):
            result[f'servo/{i}'].update(reference='W1824',od_mm=1.6256,min_radius_mm=16.256,source=SRC,awg=22,mpn='3051 BK005')
    apply_docks(result,{k:v for k,v in d.get('dock_endpoints',{}).items() if k in result})
    return result

def arc_point(p,length):
    if not p['radius_mm']:return add(p['a'],scale(p['t'],length))
    radius=p['radius_mm']; h=length/radius
    return add(add(p['a'],scale(p['t'],radius*math.sin(h))),scale(p['n'],2*radius*math.sin(h/2)**2))

def sample(path,step):
    yield path[0][0]
    for seg in map(arc,path):
        n=math.ceil(seg['length_mm']/step)
        for i in range(1,n+1):yield arc_point(seg,i/n*seg['length_mm'])

def parallel_biarc(a,b):
    m=scale(add(a,b),.5)
    left=[a,[1,0,0],m]
    return [left,[m,arc(left)['exit'],b]]

def pack_path(spec,kind):
    a,b=spec['start'],spec['end']
    def curve(h):
        if kind=='main':
            mid=add(scale(add(a,b),.5),[0,0,-h])
            return parallel_biarc(a,mid)+parallel_biarc(mid,b)
        r=7.1
        x=sub(b,[r,0,h+r]);y=sub(b,[0,0,h])
        return [*parallel_biarc(a,x),[x,[1,0,0],y],[y,[0,0,1],b]]
    l,u=.0001,80.
    for _ in range(48):
        m=(l+u)/2
        if sum(arc(p)['length_mm'] for p in curve(m))<spec['fixed_mm']:l=m
        else:u=m
    return curve((l+u)/2)

def unplug(s,k,f):
    move=([-12*f,0,0] if k.startswith('pack/main') else [0,0,-10*f])
    return dict(s,end=add(s['end'],move))

def fixtures(d,specs):
    from experiments import mechanical_r2_study as st
    box=st.cad.primitive
    ins=d['instances']
    # Blind, insulated recess for the unused AUX connector, provisional 4×4×14.
    region=lambda a,b:st.transform_region(d,'PCB10',box(a,b))
    tray=ins['PCB10/PCB10-tray']
    st.union(tray,region([32.5,.5,2],[7,7,10]))
    st.cut(tray,region([33.9,1.9,3],[4.2,4.2,9.2]))
    st.place(d,'PCB10/parked-aux',region([34,2,3],[4,4,14]),'PCB10',0,'connector','W1115',
             'Insulated AUX plug envelope in integral blind recess, inspect supplied size and retention.')
    # Transfer retaining lip to removable bridge, leaving an axial path.
    world=lambda a,b: st.transform_region(d,'J1103',box(a,b))
    st.cut(ins['J1103/J1103-tray'],world([-2.1,-.01,3],[2.1,17.02,2.1]))
    cap=ins['J1103/J1103-clip']
    st.union(cap,world([-2,0,13],[17,17,3]))
    for y in (0,14.5):st.union(cap,world([-2,y,10],[2,2.5,3]))
    # Captive slit guides beyond free straight exits, fused into cassette floors.
    groups=defaultdict(list)
    for k,s in specs.items():
        for side in ('start','end'):
            station=s.get(side+'_station','')
            if station.startswith('J15'):
                groups[(station,s[side+'_t'][0])].append((k,s[side]))
    combs=[]
    for (station,sign),rows in sorted(groups.items()):
        tray=ins[station+'/'+station+'-tray']
        face=rows[0][1][0]
        # Housing centre from station interface, including partially populated plugs.
        housing=ins[station+'/'+(station if sign<0 else 'J'+str(int(station[1:])+1))]
        y=housing['xyz'][1]+housing['size'][1]/2
        floor,up=d['placements'][station][2],st.transform_direction(d,station,[0,0,1])[2]
        xx=face+(13 if sign>0 else -16)
        h=max(up*(pt[2]-floor) for _,pt in rows)+1.8
        st.union(tray,box([face+(8 if sign>0 else -16),y-4,min(floor,floor+up*3)],[8,8,3]))
        st.union(tray,box([xx,y-4,min(floor,floor+up*h)],[3,8,h]))
        for k,pt in rows:
            _,cy,cz=pt
            st.cut(tray,box([xx-.1,cy-.84,cz-.84],[3.2,1.68,1.68]))
            st.cut(tray,box([xx-.1,cy if cy>y else cy-4,cz-.7],[3.2,4,1.4]))
        combs.append(dict(anchor=tray['id'],x_interval_mm=[xx,xx+3],free_exit_mm=13,minimum_mm=12.7,
                          wires=[k for k,_ in rows],packing=guide_packing([v[1:] for k,v in rows],1.6256,17),section_mm=[1.68,1.68],throat_mm=1.4,source=MOLEX,
                          scope='Lateral split guide. Finish slots and test insertion/release force, axial slip and insulation damage.'))
    donor_docked=all(specs[k].get('end_dock') for k in DEFERRED)
    glands=[] if donor_docked else gland_pair(d)
    for w in d['local']['wire_schedule']:
        for t,n in [('from_pin','start'),('to_pin','end')]:
            if w[t].startswith('J1104.'):d['endpoints'][w[t]]['xyz']=specs[w['segment_id']][n]
    receiver_mate(d)
    d['instances']['ESC/ESC-rx-mate'].update(reference='W1115',source=RECEIVER)
    motions=d['local']['stations']['PCB9']['motions']
    release=next(m for m in motions if 'J1303' in m['moving'])
    release.update(moving=['J1303','wing/J1303-power-wing','wing/J1303-power-tail-0','wing/J1303-power-tail-1'],
                   removed=['wing/J1303-board-lock-0-screw','wing/J1303-board-lock-1-screw'],
                   scope='Isolated cassette on bench after docking pins disengage and both retaining screws are removed. Slide the soldered wing, pins, leads and plug together. No independent plug withdrawal.')
    return dict(combs=combs,glands=glands,endpoint_changes={'BT1':'Oriented exits toward +X in symmetric pocket. Confirm delivered geometry.',
            'J1104':'Exit centres raised 1.5 mm to local Z8. Confirm with connector drawing.',
            'donor':'Conditional boundary at proxy body top, true motor and servo terminals remain deferred.'})

def gland_pair(d):
    from experiments import mechanical_r2_study as st
    box=st.cad.primitive
    ins=d['instances']
    # Reversible custom split bushing. Work in reflected frame for existing M3 stack.
    floor=ins['frame/base']
    st.cut(floor,box([142,94,-.1],[26,12,2.2]))
    inv=lambda p:st.invert(p,(200,0))
    plate=inv(floor)
    start=len(d['mounts']); first=len(d['contacts'])
    added=[];glands=[]
    for side in (-1,1):
        key=f'passage/donor-{side}'
        p=st.place(d,key,box([133,100 if side>0 else 90,0],[44,10,3]),'floor bushing',-1)
        for i in range(5):
            st.cut(p,st.cad.round_at(147+i*4,100,-.1,1.9 if i<2 else 1.7,3.2))
        for x in (137.5,172.5):
            y=100+5*side
            st.union(plate,box([x-4.5,y-4.5,-8],[9,9,6]))
            st.cut(p,st.cad.round_at(x,y,-.1,3.5,3.2))
            stem=f'{key}-at{x}'
            st.fasten(d,stem,'floor bushing',-1,[x,y],0,3,p,plate)
            added += [stem+'-screw',stem+'-nut']
        added.append(key);glands.append(key)
    ins['frame/base']=inv(plate)
    for k in added:ins[k]=inv(ins[k])
    for m in d['mounts'][start:]:
        m['axis_sign']=-1;m['tool']=inv(m['tool']);m['axis_mm'][1]=200-m['axis_mm'][1]
        for k in ('seat_z_mm','tip_mm','nut_bottom_mm'):m[k]=-m[k]
    for c in d['contacts'][first:]:c['region']=inv(c['region'])
    return glands

def subpath(path,begin,end):
    parts=[]
    traversed=0.
    for seg in map(arc,path):
        length=seg['length_mm']
        l=max(0,begin-traversed)
        u=min(length,end-traversed)
        if l+1e-8<u:
            t=seg['t']
            if seg['radius_mm']:
                h=l/seg['radius_mm']
                t=add(scale(t,math.cos(h)),scale(seg['n'],math.sin(h)))
            parts.append([arc_point(seg,l),t,arc_point(seg,u)])
        traversed+=length
    if begin<0 or end>traversed+TOL or not parts:raise ValueError('sleeve outside path')
    return parts

def mass(signal,length):
    strands,core,nominal=(7,.762,1.5748) if signal else (10,.9398,1.7526)
    copper=strands*math.pi*(.254/2)**2*8.96
    values={}
    for name,d,pvc in [('low',nominal-.0508,1.2),('nominal',nominal,1.4),('high',nominal+.0508,1.6)]:
        values[name]=(copper+math.pi/4*(d*d-core*core)*pvc)*.001
    return dict(unit_mass_g=values,installed_quantity=length,installed_mass_g={k:v*length for k,v in values.items()},
                provenance=dict(source_kind='calculation',source=SRC if signal else POWER,
                rationale=f'{strands} strands of AWG30 (0.254 mm), copper 8.96 and PVC 1.2/1.4/1.6 g/cm³. Jacket area from OD tolerance and nominal stranded core OD. Strip, tin coating, lay and void variation unresolved.'))

def purchasing(d,cuts,signal):
    byref=defaultdict(list);bympn=defaultdict(list);changes={}
    baseline={x['reference']:x for x in d['baseline']}
    for row in cuts:
        byref[row['piece']].append(row)
        bympn[row['mpn']].append(row)
    for ref,rows in byref.items():
        mpn=rows[0]['mpn']
        length=math.fsum(x['required_cut_mm'] for x in rows)
        old=baseline[ref]
        new=mpn==signal['mpn']
        price=signal['observed_spool_usd']/signal['spool_length_mm'] if new else old['cost']['nominal']
        vendor=signal['vendor_url'] if new else old['price_basis']['source']
        manual=signal['manual_url'] if new else POWER
        changes[ref]=dict(mpn=mpn,quantity=length,quantity_unit='mm of installed insulated wire',
            old_mpn=old['mpn'],old_quantity_mm=old['quantity'],
            procurement_quantity=sum(x['blank_mm'] for x in rows),procurement_unit='mm of blanks, pool by MPN',
            description=f"{len(rows)} separately scheduled {rows[0]['awg']} AWG conductors. Donor cuts provisional if flagged.",
            manual_url=manual,vendor_url=vendor,source=manual,mass=mass(new,length),
            cost={k:price for k in ('low','nominal','high')},price_basis=dict(source_kind='distributor_observation',source=vendor,
            observed_date=signal['observed_date'] if new else old['price_basis']['observed_date'],basis='USD per mm from 100 ft spool'),
            installed_cost_usd=price*length)
    purchase=[]
    for mpn,rows in bympn.items():
        q=changes[rows[0]['piece']]
        unit_price=q['cost']['nominal']*30480
        blanks=[x['blank_mm'] for x in rows]
        n=spools(blanks,30480)
        purchase.append(dict(mpn=mpn,unit='100 ft spool',quantity=n,usd_each=unit_price,usd_total=n*unit_price,
            required_mm=math.fsum(x['required_cut_mm'] for x in rows),blank_total_mm=sum(blanks),
            uncut_mm=n*30480-sum(blanks),vendor_url=q['vendor_url'],packing='first-fit decreasing full blanks',
            pending_donor_cuts=[x['segment_id'] for x in rows if x.get('donor_pending')]))
    for ref in ('MECH3','MECH4'):
        changes[ref]=dict(quantity=0,procurement_quantity=0,disposition='replaced',
            replacement='Integrated split cable combs on 14 cassettes and contact strips for donor and branch leads',
            cost=None,mass=None)
    return changes,purchase

def tube_descriptor(d,key,s,path,inner=0):
    from experiments import mechanical_r2_study as st
    # Conservative bounds. Every centre sample within <=1 mm of next point.
    pts=list(sample(path,2))
    pad=s['od_mm']/2+1
    xyz=[min(x)-pad for x in zip(*pts)]
    size=[max(x)+pad-a for a,x in zip(xyz,zip(*pts))]
    return st.place(d,key,dict(kind='routing',xyz=xyz,size=size,path=path,od_mm=s['od_mm'],
                    inner_mm=inner,external_route=s.get('external_route',False)),
                    'harness',5,'wire',s['reference'],s['source'])

def identity_check(d,shapes):
    m=d['routing']
    native=[d['instances'][k]['segment_id'] for k in shapes if d['instances'][k].get('segment_id')]
    result=coverage(m['required_cuts'],m['cut_schedule'],native)
    result['missing_objects']=sorted(set(m['required_native'])-set(shapes))
    for row in m['cut_schedule']:
        rec=d['instances'].get(row['native_id'],{})
        if rec.get('segment_id')!=row['segment_id'] or rec.get('reference')!=row['piece']:
            result['missing_objects'].append(row['native_id'])
    # Reconstruct required local branch identities from the released pin schedule.
    devices={'TH101','TH201','TH301','MOD2','J1303','J1111','J1113'}
    expected=Counter(row['segment_id']+'/local' for row in m['required_cuts']
                     for side in ('from_pin','to_pin') if row[side].split('.')[0] in devices)
    expected.update('servo/'+str(i) for i in range(3))
    actual=Counter(row['segment_id'] for row in m['supplementary_cuts'])
    attached=Counter(d['instances'][k]['supplementary_id'] for k in shapes
                     if d['instances'][k].get('supplementary_id'))
    for row in m['supplementary_cuts']:
        if d['instances'].get(row['native_id'],{}).get('supplementary_id')!=row['segment_id']:
            result['missing_objects'].append(row['native_id'])
    result['supplementary']=dict(required=sum(expected.values()),scheduled=sum(actual.values()),
                                 attached=sum(attached.values()),missing_rows=dict(expected-actual),
                                 missing_shapes=dict(expected-attached),extra_rows=dict(actual-expected),
                                 extra_shapes=dict(attached-expected))
    result['pass'] &= not result['missing_objects'] and actual==expected==attached
    return result

def prepare(root,d):
    root=Path(root)
    with (root/RAW).open() as fh:required=list(csv.DictReader(fh))
    if len(required)!=159:raise ValueError('independent cut schedule changed')
    coords=(root/PATHS).read_bytes()
    provenance=json.loads((root/PROVENANCE).read_text())
    if hashlib.sha256(coords).hexdigest()!=provenance['routes_sha256']:
        raise ValueError('coordinate hash differs from route planning provenance')
    paths=json.loads(coords)
    candidate=json.loads((root/SRC).read_text())
    items=specs(d)
    for k,s in items.items():
        if k.startswith('pack/'):paths[k]=pack_path(s,k.split('/')[1])
    for i,a in enumerate(d.get('donor_dock',{}).get('servo_mate_exits_mm',[])):
        b=d['donor_dock']['positions_mm'][i+2]
        key=f'donor-servo/{i}'
        items[key]=donor_spec(a,b)
        paths[key]=servo_tail(a,b)
    if set(paths)!=set(items):raise ValueError('path coverage differs: '+repr(set(paths)^set(items)))
    m=d['routing']=fixtures(d,items)
    m.update(planning_provenance=provenance,source_paths=[RAW,SRC,PATHS,PROVENANCE,POWER_MANUAL,'configs/mechanical-r2/routing-molex-application.json',candidate['manual_file'],candidate['manufacturer_page_file']],
             required_cuts=[{t:x[t] for t in ('segment_id','from_pin','to_pin')} for x in required],
             cut_schedule=[],sleeves=[],routes={},required_native=[],pack_service=dict(floor_disconnect=[]))
    raw={r['segment_id']:r for r in required}
    keys={r['segment_id']:f'harness/cut-{i+1:03}' for i,r in enumerate(required)}
    errors={}
    for k,s in items.items():
        path=paths[k]
        result=inspect(s,path)
        if not result['pass']:errors[k]=result
        length=result['length_mm']
        key=keys.get(k,'harness/'+k)
        build=tube_descriptor(d,key,s,path)
        if k.startswith('donor-servo/'):
            build.update(layer=-1,group='donor')
        m['routes'][k]=dict(spec=s,shape=key,check=result,sections=len(path),packing=bundle(1,s['od_mm'],length))
        m['required_native'].append(key)
        if k not in raw:continue
        build['segment_id']=k
        # Conductor at each splice includes 3 mm overlap within factory stub.
        stubs={}
        side=s.get('splice_side')
        if side:stubs[side]=(0,6)
        if s.get('donor_pending') and not s.get('end_dock'):stubs['end']=(13,20)
        term=s['termination_mm']-sum(s.get(side+'_insertion_mm',0) for side in stubs)
        supplied=sum(v[1] for v in stubs.values())
        row=dict(raw[k],baseline_length_mm=float(raw[k]['length_mm']),baseline_awg=int(raw[k]['awg']),
                 awg=s['awg'],mpn=s['mpn'],route_length_mm=length,od_mm=s['od_mm'],min_radius_mm=s['min_radius_mm'],
                 source=s['source'],native_id=key,donor_pending=s.get('donor_pending',False),deducted_oem_mm=supplied,
                 **cut(length-supplied,s['internal_mm'],term))
        row['length_mm']=row['required_cut_mm']
        row['prior_termination']=row['termination']
        row['prior_sleeve_endpoints']=row['sleeve_endpoints']
        row['sleeve_endpoints']=' '.join(row[k] for side,k in [('start','from_pin'),('end','to_pin')] if side in stubs)
        row['terminals']={k:terminal_record(d,row,s,k,n,n in stubs) for k,n in [('from_pin','start'),('to_pin','end')]}
        row['termination']=' to '.join(t['type'] for t in row['terminals'].values())
        row['blank_decision']='provisional, measure donor before cutting' if row['donor_pending'] else 'round up to 1mm blank, trim to fitted route'
        m['cut_schedule'].append(row)
        for side,(distance,stub) in stubs.items():
            x=distance if side=='start' else length-distance-20
            shrink='harness/sleeve-'+str(len(m['sleeves'])+1)
            spec=dict(reference='MECH19',source='TE RNF-100-1/8-0-SP, 20 mm cut. OD 2.7 fitted reservation, inspect shrink and solder joint.',od_mm=2.7)
            tube_descriptor(d,shrink,spec,subpath(path,x,x+20),s['od_mm'])
            m['sleeves'].append(dict(native_id=shrink,segment_id=k,side=side,offset_mm=distance,length_mm=20,
                retained_stub_mm=stub+3,overlap_mm=3,material_scope='OEM wire through splice. Inspect supplied wire OD, slack and splice coverage.'))
            m['required_native'].append(shrink)
    m['supplementary_cuts']=extra_cuts(d,m)
    for row in m['supplementary_cuts']:
        d['instances'][row['native_id']]['supplementary_id']=row['segment_id']
    m['pack_removed']=pack_removed_ids()
    m['receiver_removed']=receiver_ids()
    m['paired_stations']=[]
    purchased=[*m['cut_schedule'],*(p for p in m['supplementary_cuts']if not p.get('included_in'))]
    m['inventory_overrides'],m['purchases']=purchasing(d,purchased,candidate)
    m['inventory_overrides']['MECH19']=dict(quantity=len(m['sleeves']),procurement_quantity=20*len(m['sleeves']),
        procurement_unit='millimetres of shrink tubing',baseline_pieces=6,
        disposition_detail='Supplied donor stubs terminate into detachable contacts when docked.',
        mass=dict(source='new fitted annular volume, requires density or weighing'))
    if not m['sleeves']:
        m['inventory_overrides']['MECH19'].update(disposition='replaced',cost=None,mass=None,
            replacement='OEM adapters and donor wires terminate separately on detachable strips. No inline splice.')
    m['geometry_check']={'pass':not errors,'errors':errors}
    m['descriptor_coverage']=identity_check(d,d['instances'])
    m['fixed_and_oem']=factory_ledger(m)
    m['derivation']='Exact 3D line and circle arcs with separate site-specific terminal and splice allowances. Each wire represented individually. Sensor internal wire remains in the 051 pod. Round up blank then trim to actual parts.'
    m['gates']=['Measure terminal insertion, OD, splice and exposed length datums before cutting. Validate tool, pull, continuity, insulation and thermal performance.',
        'Sensor lead remains in pod until splice. 10 mm wire allowance is counted once per affected conductor.',
        'Micro-Fit guide and crimp together limit lateral movement. Slot insertion and axial slip need delivered tests. The 12.7 mm exit is a manufacturer recommendation.',
        'Retained receiver lead, AUX and servo lengths/OD are conditional minimum reach requirements. Measure actual cables, flex and retention. Vendor pin ordering unresolved.',
        'The five donor contacts end at the chassis surface. Verify chassis routing, exact motor and servo hardware and cable travel separately.',
        'All paths represent nominal static geometry. Position fixation, flex during motion and heat dissipation require bench validation.',
        'Power off and disconnect pack before maintenance. Charging inhibited, JP201 open.']
    from experiments import mechanical_r2_routing_support as rs
    rs.prepare(root,d)
    return m

def cross(a,b):
    return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]

def segment_solid(p,od,inner=0):
    import build123d as b
    # Exact analytical tube about an arbitrary straight or circular axis.
    plane=b.Plane(origin=tuple(p['a']),z_dir=tuple(p['t']))
    outer=b.Wire.make_circle(od/2,plane)
    holes=[b.Wire.make_circle(inner/2,plane)] if inner else []
    if not p['radius_mm']:
        return b.Solid.extrude(b.Face(outer,holes),tuple(sub(p['b'],p['a'])))
    center=add(p['a'],scale(p['n'],p['radius_mm']))
    axis=b.Axis(tuple(center),tuple(cross(p['t'],p['n'])))
    return b.Solid.revolve(b.Face(outer,holes),math.degrees(p['length_mm']/p['radius_mm']),axis)

def tube(record):
    import build123d as b
    pieces=[segment_solid(q,record['od_mm'],record.get('inner_mm',0)) for q in map(arc,record['path'])]
    shape=b.Compound(children=pieces)
    shape.label=record.get('id','tube')
    rgb=(.13,.18,.25)
    if '/pack/main/' in shape.label:rgb=(.78,.21,.13) if shape.label.endswith('/0') else (.14,.15,.18)
    if 'balance' in shape.label:rgb=(.9,.65,.23)
    if 'pigtail' in shape.label:rgb=(.75,.24,.12) if shape.label.endswith('positive') else (.13,.15,.17)
    shape.color=b.Color(*rgb)
    return shape

def build(d):
    from experiments import mechanical_r2_routing_support as rs
    shapes={k:tube(v) for k,v in d['instances'].items() if v.get('kind')=='routing'}
    if 'retention' in d.get('routing',{}):shapes.update(rs.build(d))
    return shapes

def properties(seg,od,inner):
    volume=math.pi*(od**2-inner**2)*.25*seg['length_mm']
    centre=seg['mid']
    if seg['radius_mm']:
        r=seg['radius_mm']
        axis=add(seg['a'],scale(seg['n'],r))
        h=seg['length_mm']/(2*r)
        f=(1+(od*od+inner*inner)/(16*r*r))*math.sin(h)/h
        centre=add(axis,scale(sub(centre,axis),f))
    return dict(volume_mm3=volume,centre_mm=centre)

def native_check(record,shape):
    import build123d as b
    expected=[properties(p,record['od_mm'],record.get('inner_mm',0)) for p in map(arc,record['path'])]
    actual=[dict(volume_mm3=s.volume,centre_mm=list(s.center(b.CenterOf.MASS))) for s in shape.solids()]
    errors=[]
    for q in expected:
        for i,v in enumerate(actual):
            if abs(q['volume_mm3']-v['volume_mm3'])<=max(1e-4,1e-6*q['volume_mm3']) and math.dist(q['centre_mm'],v['centre_mm'])<=1e-4:
                actual.pop(i)
                break
        else:errors.append(q)
    return {'pass':not errors and not actual,'expected_sections':len(expected),'unmatched_expected':errors,'unmatched_actual':actual}

def audit(d,shapes):
    m=d['routing']
    cov=identity_check(d,shapes)
    checks={};faults={}
    for k,shape in shapes.items():
        rec=d['instances'][k]
        if rec.get('kind')=='routing':checks[k]=native_check(rec,shape)
    items=specs(d)
    for i,a in enumerate(d.get('donor_dock',{}).get('servo_mate_exits_mm',[])):
        items[f'donor-servo/{i}']=donor_spec(a,d['donor_dock']['positions_mm'][i+2])
    for k,entry in m['routes'].items():
        if entry['shape'] not in d['instances']:
            faults[k]='missing descriptor'
            continue
        rec=d['instances'][entry['shape']]
        v=inspect(items[k],rec['path'])
        if not v['pass'] or rec['od_mm']!=items[k]['od_mm']:faults[k]=v
    if set(items)!=set(m['routes']):faults['identity']=sorted(set(items)^set(m['routes']))
    from experiments import mechanical_r2_routing_support as rs
    retention=rs.audit(d,shapes)
    return {'pass':retention['pass'] and cov['pass'] and not faults and all(q['pass'] for q in checks.values()),'retention':retention,
            'identity':cov,'geometry_failures':faults,'native_volume_and_centroid':checks,
            'endpoint_and_length_tolerance_mm':TOL,'normalized_tangent_tolerance':TOL,
            'volume_abs_tol_mm3':1e-4,'volume_rel_tol':1e-6,'com_tol_mm':1e-4,
            'scope':'Static paths to source datums or declared reservations. Native global per-solid pairs check all conductors, sleeves and other parts. OEM length/OD and donor reach conditional.'}

def pack_states():
    yield 0.,0.
    for j in range(1,21):yield 0.,j/20
    for j in range(1,25):yield j/24,1.

def pack_service(d,shapes):
    """Sequential terminal release after removing floor and bridges. Probe moving leads at every state."""
    from experiments import mechanical_r2_system_cad as nc, mechanical_r2_study as st
    ins=d['instances']
    wires={k:v for k,v in d['routing']['routes'].items() if k.startswith('pack/')}
    plug='J1103/J1103'
    balance='PCB2/factory-balance'
    clip='J1103/J1103-clip'
    fasteners=[clip+'0-screw',clip+'1-screw']
    removed=[k for k,v in ins.items() if v['layer']==-1 or (k.startswith('battery/battery-bridge') and not k.endswith('-nut'))]
    remain={k:s for k,s in shapes.items() if k not in removed}
    bb={k:nc.bounds(s) for k,s in remain.items()}
    checks=[]
    for k in fasteners:
        checks.append(nc.release_screw(remain,set(remain),k,-1,bb))
        remain.pop(k)
    cap=[clip]
    checks.append(dict(nc.travel(remain,cap,sorted(set(remain)-set(cap)),-75,bb),name='remove XT60 keeper'))
    for k in cap:remain.pop(k)
    moving=[plug,balance,*[v['shape'] for v in wires.values()]]
    fixed={k:shapes[k] for k in remain if k not in moving}
    states=[];updates={}
    for main_frac,bal_frac in pack_states():
        faults=[]
        updates={plug:shapes[plug].translate((-12*main_frac,0,0)),
                 balance:shapes[balance].translate((0,0,-10*bal_frac))}
        for k,v in wires.items():
            key=v['shape']
            main=k.startswith('pack/main')
            s=unplug(v['spec'],k,main_frac if main else bal_frac)
            path=pack_path(s,'main' if main else 'balance')
            report=inspect(s,path)
            if not report['pass']:faults.append(dict(key=key,report=report))
            updates[key]=tube(dict(ins[key],path=path))
        mb={k:nc.bounds(s) for k,s in updates.items()}
        local={k:s for k,s in fixed.items() if any(st.cad.intersects(r,bb[k]) for r in mb.values())}
        collision=nc.pairs({**local,**updates},[],filter_pair=lambda i,j:i in updates or j in updates)
        states.append(dict(main_unplug_mm=12*main_frac,balance_unplug_mm=10*bal_frac,
                           geometry_failures=faults,collisions=collision['collisions'],errors=collision['errors'],
                           candidate_count=collision['candidate_count'],**{'pass':collision['pass'] and not faults}))
    remain.update(updates)
    moving.append('battery/BT1')
    checks.append(dict(nc.travel(remain,moving,sorted(set(remain)-set(moving)),-75),name='withdraw pack and released leads'))
    return {'pass':all(s['pass'] for s in [*states,*checks]),'checks':checks,'samples':states,
            'prerequisite_removed':removed,'moving':moving,'maximum_terminal_step_mm':.5,
            'scope':'Floor accessible after chassis separation, bridges released. Exact-length leads flex through 10 mm balance and 12 mm axial main withdrawal, then 75 mm downward rigid withdrawal. Insertion depths, grip, cable material, force and continuous motion between poses require measurement.'}

def apply_docks(items,docks):
    for k,ends in docks.items():
        s=items[k]
        for name,contact in ends.items():
            n={'from_pin':'start','to_pin':'end'}[name]
            s[n+'_dock']=contact['id']
            s[n+'_prior_xyz']=s[n]
            s[n+'_prior_t']=s[n+'_t']
            s[n]=contact['xyz']
            s[n+'_t']=contact['direction']
            s[n+'_free_mm']=0.
            hidden=contact['insertion_mm']+contact['insulated_mm']
            delta=hidden-s.get(n+'_insertion_mm',0)
            s['termination_mm']=s.get('termination_mm',0)+delta
            s[n+'_insertion_mm']=hidden
            if 'fixed_mm' in s:
                s.setdefault('manufacturer_datum_mm',s['fixed_mm'])
                s['fixed_mm']-=hidden
            if k in DEFERRED or k.startswith('servo/'):s['external_route']=False

def guide_packing(yz,od,length):
    envelope=[max(v)-min(v)+od for v in zip(*yz)]
    volume=math.prod(envelope)*length
    conductors=len(yz)*math.pi*(od/2)**2*length
    return dict(conductor_count=len(yz),wire_od_mm=od,run_length_mm=length,rectangular_section_mm=envelope,
                envelope_volume_mm3=volume,conductors_volume_mm3=conductors,packing_fraction=conductors/volume)

TOOL='https://www.molex.com/content/dam/molex/molex-dot-com/products/automated/en-us/applicationtoolingspecificationpdf/640/64016/ATS-640160201-001.pdf'

def terminal_record(d,row,spec,side,n,splice):
    station=spec.get(n+'_station')
    pin=row[side]
    info=dict(station=station,pin=pin,xyz=spec[n],direction=spec[n+'_t'],insertion_mm=0 if splice else spec.get(n+'_insertion_mm',0),
              type='terminal',basis='Assumed prepared end, inspect physical grip, solder wetting and insulation.')
    dock=d.get('dock_endpoints',{}).get(row['segment_id'],{}).get(side)
    if dock:
        info.update(type='detachable socket',socket=dock['id'],stub=dock['tail'],
                    cup_insertion_mm=dock['insertion_mm'],insulated_run_mm=dock['insulated_mm'],
                    original_xyz=spec[n+'_prior_xyz'],basis='Stationary socket and custom strip. Verify bare wire in cup, alignment, force, cycle and temperature.')
    elif station and station.startswith('J15'):
        housing,cavity=pin.split('.')
        crimp=next(p for p in d['local']['stations'][station]['instances'].values() if p.get('parent')==housing and str(p.get('cavity'))==cavity)
        info.update(type='Micro-Fit crimp',housing=housing,crimp=crimp['reference'],contact_native=station+'/'+crimp['id'],
                    strip_mm=[2.54,2.92],strip_source=TOOL,exit_source=MOLEX,free_mm=13,
                    basis='Rear housing to 051 contact envelope + 1.5 mm insulation grip assumption + nominal 2.73 mm strip. Gauge actual barrel position and adjust final cut.')
    elif splice:info.update(type='sleeved OEM splice',basis='3 mm conductor overlap beyond retained OEM stub. Measure adapter OD and splice after shrinking.')
    elif pin.startswith('TH'):info.update(type='sensor pod splice',basis='10 mm local wire inside pod included separately in sensor_internal_mm.')
    elif pin.startswith('J1303.'):info.update(type='Pi power plug terminal')
    elif station=='GNSS':info.update(type='GNSS header terminal')
    elif station=='stop':info.update(type='stop block terminal')
    elif station=='pv-switch':info.update(type='PV switch lug')
    elif station=='J1103':info.update(type='XT60 mating terminal')
    return info

def factory_ledger(m):
    rows={}
    for name,rec in m['routes'].items():
        if name.startswith(('wire:','servo/')):continue
        spec=rec['spec']
        path=rec['check']['length_mm']
        hidden=spec.get('termination_mm',0)
        row=rows[name]=dict(reference=spec['reference'],native_id=rec['shape'],exposed_path_mm=path,
                           hidden_mm=hidden,required_length_mm=path+hidden,source=spec['source'],
                           od_mm=spec['od_mm'],min_bend_mm=spec['min_radius_mm'],procurement='included in parent',
                           manufacturer_length_mm=spec.get('manufacturer_datum_mm',spec.get('fixed_mm')),
                           allowance='OD, radius and endpoint datums require delivered inspection.')
        if name.startswith('pigtail/'):
            row.update(mating_face_to_tip_mm=[305,305,355],molded_mm=[29.1,30.1,31.1],external_mm=[273.9,274.9,325.9],
                procurement='one shared Tensility 10-02875 jack and supplied zip cord',
                allowance='Nominal 274.9 mm zip cord split into two paths. Confirm intact insulation and ability to split. Delivered +51/−1 mm relative to nominal may require a new path. No tolerance fit asserted.')
        if name.startswith('pack/'):
            row.update(procurement='included in single BT1. Assign no additional installed mass or cost.',
                       allowance='Manufacturer nominal wire lengths. Exact OD, exits, pitch, length datum, radius, XT60 polarity and G-Tech/XH interface pending.')
        if 'manufacturer_length_mm' in row and row['manufacturer_length_mm'] is None:
            row['allowance']='Required reach to reserved terminals. Supplied length, bend, OD and pin order unmeasured.'
    return rows

class BranchDock:
    """Pre-inversion design helpers. Geometry is relative to the original station."""
    def __init__(self,d,shell,pin,station,tag):
        from experiments import mechanical_r2_study as st, mechanical_r2_docking as dc
        self.st,self.dc=st,dc
        self.d,self.pin,self.station=d,pin,station
        self.origin=d['placements'][station]
        self.layer=d['layers'][station]
        self.tag=tag
        self.prefix='wing/'+tag+'-'
        self.frame=shell[self.layer]
        self.tray=d['instances'][station+'/'+station+'-tray']
        self.box=st.cad.primitive
        self.cyl=st.cad.round_at
        self.info=d['branch_details']
    def world(self,p):return self.st.moved(p,self.origin)
    def item(self,key):return self.d['instances'][self.station+'/'+key]
    def place(self,key,p,role,fixed=False,source=None,**extra):
        name=self.prefix+key
        record=dict(self.world(p),**extra)
        if not fixed:record['travels_with']=self.station
        return self.st.place(self.d,name,record,'stationary contacts' if fixed else self.station,self.layer,role,
                             source=source or 'Custom service adapter, FR4 and printed support. Fit and electrical routing unvalidated.')
    def ub(self,part,pt,size):self.st.union(part,self.world(self.box(pt,size)))
    def cb(self,part,pt,size):self.st.cut(part,self.world(self.box(pt,size)))
    def bore(self,part,xy,z,d,h):self.st.cut(part,self.world(self.cyl(*xy,z,d,h)))
    def fixed_strip(self,zboard,positions,screws,relieve=False):
        self.z=zboard
        self.mouth=zboard-self.pin['post_mm']+self.dc.MATE
        z=self.mouth-.64-1.6
        bounds=[(x,y,1.7) for x,y in positions]+[(x,y,4.5) for x,y in screws]
        xa,ya=[min(pt[i]-pt[2] for pt in bounds) for i in range(2)]
        xb,yb=[max(pt[i]+pt[2] for pt in bounds) for i in range(2)]
        strip=self.place('socket-strip',self.box([xa,ya,z],[xb-xa,yb-ya,1.6]),'board',fixed=True)
        self.strip=strip
        self.d['docking']['plates'].append(strip['id'])
        if relieve:self.cb(self.tray,[xa-.4,ya-.4,-.1],[xb-xa+.8,yb-ya+.8,3.2])
        ys=[m['axis_mm'][1]-self.origin[1] for m in self.d['mounts'] if m['layer']==self.layer and m['station'] in self.d['placements']]
        for j,(x,y) in enumerate(screws):
            yy=min(ys,key=lambda k:abs(k-y))
            low=min(z-8,-8)
            self.ub(self.frame,[x-1.5,min(y,yy)-1,-8],[3,abs(y-yy)+2,3])
            self.ub(self.frame,[x-4.5,y-4.5,low],[9,9,z-low])
            self.bore(strip,[x,y],z-.1,3.5,1.8)
            self.st.fasten(self.d,self.prefix+f'fixed-{j}',self.prefix+'fixed',self.layer,
                add(self.origin[:2],[x,y]),z+self.origin[2],1.6,strip,self.frame)
            if low<z-8:
                self.st.cut(self.frame,self.world(self.cyl(x,y,low-.1,5.7/math.cos(math.pi/6),z-low-7.8,'hex')))
        return strip
    def moving_support(self,j,x,y,z):
        self.ub(self.tray,[x-4.5,y-4.5,0],[9,9,z])
        self.bore(self.board,[x,y],z-.1,3.5,1.8)
        key=self.prefix+f'board-lock-{j}'
        self.st.fasten(self.d,key,self.prefix+'moving',self.layer,add(self.origin[:2],[x,y]),z+self.origin[2],1.6,self.board,self.tray)
        for suf in ('-screw','-nut'):
            p=self.d['instances'][key+suf]
            p['group']=p['travels_with']=self.station
        if z>8:self.st.cut(self.tray,self.world(self.cyl(x,y,-.1,5.7/math.cos(math.pi/6),z-7.8,'hex')))
    def pair(self,index,point,e,start=None):
        x,y=point;z=self.z;mouth=self.mouth
        self.bore(self.board,[x,y],z-.1,1.0922,1.8)
        self.bore(self.strip,[x,y],mouth-2.34,1.549,1.8)
        socket=self.place(f'{index}-socket',self.dc.socket(x,y,mouth),'contact',fixed=True,mpn=self.dc.SOCKET,source=self.dc.SOURCE)
        pin=self.place(f'{index}-pin',self.dc.terminal(x,y,z,self.pin),'contact',mpn=self.pin['mpn'],source=self.pin['manual_url'])
        self.d['contacts'].append(dict(pair=[socket['id'],self.strip['id']],region=self.world(self.cyl(x,y,mouth-2.24,1.681,1.6)),
                                       reason='6116 NPTH interference fit'))
        power=str(e['awg'])=='20'
        od,bare=(1.8034,.94) if power else (1.6256,.76)
        cup=mouth-7.37
        if start is None:start=min(-8,cup-2)
        stem=self.cyl(x,y,start,od,cup-start)
        self.st.union(stem,self.cyl(x,y,cup,bare,self.dc.CUP))
        wire=self.place(f'{index}-stub',stem,'wire',fixed=True,parent=e['segment_id'],
                        source='Same purchased cut through socket cup. Check crimp or solder retention and insulation.')
        self.d['dock_endpoints'].setdefault(e['segment_id'],{})[e['end']]=dict(xyz=add([x,y,start],self.origin),
             direction=[0,0,-1],insertion_mm=self.dc.CUP,insulated_mm=cup-start,id=socket['id'],tail=wire['id'],
             branch=self.tag,station=self.station)
        info=dict(pin=pin['id'],socket=socket['id'],board=self.board['id'],plate=self.strip['id'],
                  segment_id=e['segment_id'],end=e['end'],mated_mm=self.dc.MATE,pitch_clearance_mm=2.54-1.83,
                  cup_fill_mm=self.dc.CUP,bare_diameter_reservation_mm=bare,requires_wire_acceptance=True)
        self.d['docking']['contacts'].append(info)
        self.info['contacts'].append(info)
        return pin
    def local(self,e,key,length,internal=0,included=None):
        row=dict(segment_id=e['segment_id']+'/local',main_segment=e['segment_id'],end=e['end'],native_id=key,station=self.station,
                 pin=e['pin'],awg=20 if str(e['awg'])=='20' else 22,required_cut_mm=length,blank_mm=math.ceil(length),
                 sensor_internal_mm=internal,included_in=included,decision='new local wire to removable adapter' if not included else 'retained OEM pigtail to removable adapter')
        self.info['local_pieces'].append(row)
        p=self.d['instances'][key]
        if not included:
            p['reference']=e['segment_id'].split(':')[1]
        if p['group']==self.station:p['travels_with']=self.station
    def eps(self):
        return self.d['local']['stations'][self.station]['endpoints']
    def sensor(self):
        ends=[e for e in self.eps() if e['pin'].startswith(self.tag+'.')]
        if len(ends)!=2:raise ValueError(self.tag)
        (x,y,c)=ends[0]['xyz'];cx=x+1.27
        z=c-.38-self.pin['tail_mm']
        pod=self.item(self.tag+'-pod')
        cap=self.item(self.tag+'-cap')
        self.board=self.place('pin-insert',self.box([cx-3.1,y,z],[6.2,2.9,1.6]),'board')
        self.cb(pod,[cx-3.15,y-.1,z],[6.3,3.15,c+3.3-z])
        # Two shaped openings below the insert. A removable front lip and three
        # ribs transfer retention into the existing sensor cap and screw.
        cap_z=c+3.2
        self.ub(cap,[cx-4,y-1.2,z],[8,1.2,cap_z+2-z])
        # Three wider cap fingers reach the encapsulated splice ends.
        # Open the pocket to the top so no pod material crosses a finger.
        for lo,hi in ((-3.,-1.92),(-.62,.62),(1.92,3.)):
            self.ub(cap,[cx+lo,y,z+1.6],[hi-lo,3.,cap_z-z-1.6])
        for check in self.d['local']['stations'][self.station]['bearings']:
            if check['name'] in (self.tag+'-joint0 throat',self.tag+'-joint1 throat'):
                check['anchor']=self.tag+'-cap'
                check['reason']='053 end stop formed by the two seated cap fingers beside the wire.'

        pts=[(e['xyz'][0],y+1.45) for e in ends]
        start_y=y-2.05 if self.station=='PCB8' else y+1.45
        self.fixed_strip(z,pts,[(cx-8.5,start_y),(cx-8.5,start_y+10)])
        for i,(pt,e) in enumerate(zip(pts,ends)):
            self.bore(pod,pt,c-4,1.9,2)
            self.pair(i,pt,e)
            tail=self.item(self.tag+'-tail'+str(i))
            # The original wire ends remain 10 mm from local splice to tip.
            tail.update(self.world(self.box([pt[0]-.38,y,c-.38],[.76,3,.76])),
                        source='Tinned final 3 mm of local sensor wire, tangent to 3111 tail, solder wetting unresolved.')
            self.local(e,tail['id'],10,internal=10)
        for rule in self.d['local']['stations'][self.station]['motions']:
            if self.tag+'-pod' in rule['moving']:
                rule['moving'].append(self.board['id'])
    def gnss(self):
        # Keep the six 1.0 mm OEM bores intact; the 1.016 mm swage tails sit
        # in a separate interposer. Bare 22 AWG jumpers traverse the original bores.
        tray=self.tray
        data=self.d['local']['stations']['GNSS']['instances']['MOD2']
        xy=data['size'][:2]
        self.board=self.place('interposer',self.box([0,0,4.8],[*xy,1.6]),'board')
        self.cb(self.board,[35,10.5,4.7],[4,9.5,2])
        self.cb(tray,[-.1,-.1,4.8],[38.3,30.68,3.7])
        for i,(x,y,_) in enumerate(data['holes'][:4]):
            self.bore(self.board,[x,y],4.7,3.1,1.8)
            self.place('spacer-'+str(i),self.dc.annulus(x,y,6.4,5,3.1,2.),'printed')
        pts=[(x,y) for x in (14,18,22) for y in (8,11)]
        self.fixed_strip(4.8,pts,[(8,9),(28,9)],relieve=True)
        self.cb(self.strip,[-1,4.4,-3.0],[39,1.35,3])  # 0.25 clearance from adjacent frame web
        for i,(pt,e) in enumerate(zip(pts,self.eps())):
            x,y,z=e['xyz']
            self.bore(self.board,[x,y],4.7,1.0,1.8)
            join=self.place('jumper-'+str(i),self.cyl(x,y,4.3,.762,6.2),'wire',parent=e['segment_id'],
                            source='6.2 mm tinned 22 AWG jumper to OEM 1.0 mm bore. Inspect coating and impedance.')
            self.pair(i,pt,e)
            self.local(e,join['id'],6.2)
    def power_plug(self):
        ends=[e for e in self.eps() if e['pin'].startswith('J1303.')]
        pts=[(51.5,-24),(56.5,-24)]
        z=12-.47-1.6
        self.board=self.place('power-wing',self.box([38,-26,z],[32,6,1.6]),'board')
        for i,x in enumerate([42.5,65.5]):
            self.ub(self.board,[x-4.5,-20,z],[9,11.5,1.6])
            self.ub(self.tray,[x-4.5,-17.5,0],[9,15.6,3])
            self.moving_support(i,x,-13,z)
        self.fixed_strip(z,pts,[(44,-24),(64,-24)])
        for i,(pt,e) in enumerate(zip(pts,ends)):
            self.pair(i,pt,e)
            x,y,c=e['xyz']
            jacket=self.place(f'power-tail-{i}',self.box([x-.9017,-20,c-.9017],[1.8034,3,1.8034]),'wire',parent=e['segment_id'])
            self.ub(jacket,[x-.47,-22.5,c-.47],[.94,2.5,.94])
            self.local(e,jacket['id'],5.5+4)
    def esc(self):
        z=33.
        pts=[(x,y) for x in (-16,-13) for y in (1,5)]
        self.board=self.place('plug-wing',self.box([-18,-6,z],[25,20,1.6]),'board')
        self.cb(self.board,[0,12.6,z-.1],[7.1,1.5,1.8])
        self.ub(self.board,[-9.5,14,z],[9,10,1.6])
        self.bore(self.board,[-5,10],z-.1,7,1.8)
        for i,y in enumerate((-1,19)):self.moving_support(i,-5,y,z)
        self.fixed_strip(z,pts,[(-22,1),(-22,11)])
        for i,(pt,e) in enumerate(zip(pts,self.eps())):
            self.pair(i,pt,e)
            x,y,c=e['xyz']
            self.bore(self.board,[x,y],z-.1,1.15,1.8)
            jacket=self.place(f'oem-{i}',self.cyl(x,y,c,1.8,z-c),'wire',parent='ESC1')
            self.st.union(jacket,self.world(self.cyl(x,y,z,.94,2.1)))
            self.local(e,jacket['id'],z-c+2.1,included='ESC1')
    def servo(self):
        self.board=self.item('PCB10')
        pts=[(x,18.95)for x in (19.03,21.57,24.11)]
        self.z=8.4
        self.mouth=self.z-self.pin['post_mm']+self.dc.MATE
        self.strip=self.d['instances']['dock/PCB10-strip']
        # Same strip, shifted spare holes in one 2.54 mm row beside the two
        # existing control wires. Avoid drilling through the adjacent M3 support.
        self.ub(self.strip,[23.0,16.7,self.mouth-2.24],[3.,4.5,1.6])
        self.cb(self.tray,[23.0,16.4,-.1],[3.3,5.1,3.2])
        for i,pt in enumerate(pts):
            e=dict(segment_id=f'servo/{i}',pin='J1117.'+str(i+1),end='from_pin',awg='22')
            self.pair(i,pt,e)

def branch_docks(d,shell,pin):
    d['branch_details']=dict(contacts=[],local_pieces=[],qualification='Wing PCBs require nets and qualified fabrication. Inspect aperture clearances, alignment and mating forces.')
    for station,tag,action in [('battery','TH101','sensor'),('battery','TH201','sensor'),('PCB8','TH301','sensor'),
                               ('GNSS','GNSS','gnss'),('PCB9','J1303','power_plug'),('ESC','ESC','esc'),('PCB10','servo','servo')]:
        wing=BranchDock(d,shell,pin,station,tag)
        getattr(wing,action)()

def donor_spec(a,b):
    return dict(start=a,start_t=[0,0,-1],end=b,end_t=[0,-1,0],od_mm=1.6,min_radius_mm=6,
                reference='J1118',source='Retained OEM servo cable, actual length unknown. Boundary only.',
                external_route=True,donor_pending=True)

def servo_tail(a,b):
    p=[a[0],a[1],b[2]+6];q=[a[0],a[1]+6,b[2]]
    return [[a,[0,0,-1],p],[p,[0,0,-1],q],[q,[0,1,0],b]]

def receiver_ids():
    return ['ESC/ESC-rx-mate','PCB10/J1116-mate','PCB10/parked-aux',
            *['harness/receiver/'+v for v in ('0','1','2','aux')]]

def pack_removed_ids():
    ids=['battery/BT1','J1103/J1103','PCB2/factory-balance','J1103/J1103-clip',
         'J1103/J1103-clip0-screw','J1103/J1103-clip1-screw']
    for i in range(2):
        k='battery/battery-bridge'+str(i)
        ids.extend([k,k+'-pad',k+'0-screw',k+'1-screw'])
    for kind,count in [('main',2),('balance',3)]:
        ids.extend([f'harness/pack/{kind}/{i}' for i in range(count)])
    return ids

HARWIN='https://www.harwin.com/products/M20-9990346'

def receiver_mate(d):
    """6.1 mm square posts on the Harwin header instead of overlapping solid envelopes."""
    from experiments import mechanical_r2_study as st
    header=d['instances']['PCB10/J1116']
    mate=d['instances']['PCB10/J1116-mate']
    region=lambda a,b:st.transform_region(d,'PCB10',st.cad.primitive(a,b))
    header.update(region([8.5,7.5,10],[2.54,7.62,2.54]),source=HARWIN)
    for i in range(3):
        y=8.77+i*2.54
        st.union(header,region([9.45,y-.32,12.54],[.64,.64,6.1]))
        st.cut(mate,region([9.27,y-.5,12.9],[1,1,6.3]))

def receiver_service(d,shapes,remaining):
    from experiments import mechanical_r2_system_cad as nc
    moving=receiver_ids()
    result=nc.travel(shapes,moving,sorted(set(remaining)-set(moving)),-80)
    return dict(result,moving=moving,name='release both ends of receiver harness and parked AUX',
                scope='Rigid synchronous extraction from assumed parallel ports. Inspect actual port axes, latch travel, lead length and strain.')

def extra_cuts(d,m):
    parts=[]
    raw={row['segment_id']:row for row in m['cut_schedule']}
    for q in d.get('branch_details',{}).get('local_pieces',[]):
        parent=raw[q['main_segment']]
        p=dict(q,piece=parent['piece'],mpn=parent['mpn'] if not q.get('included_in') else 'OEM included',
               source=parent['source'] if not q.get('included_in') else RECEIVER)
        parts.append(p)
        parent.setdefault('local_pieces',[]).append(p['segment_id'])
    for i in range(3):
        k=f'servo/{i}';v=m['routes'][k];s=v['spec']
        if not s.get('start_dock'):continue
        parts.append(dict(segment_id=k,piece=s['reference'],mpn=s['mpn'],awg=s['awg'],native_id=v['shape'],source=SRC,
            decision='new internal jumper between floor and splitter docks, original OEM servo plug retained on donor',
            **cut(v['check']['length_mm'],0,s['termination_mm'])))
    return parts
