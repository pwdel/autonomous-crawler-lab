"""Native audits for assembled mechanical R2. Inputs in millimetres."""
from collections import defaultdict
from copy import deepcopy
import itertools
import math
from pathlib import Path
from experiments import mechanical_r2_boolean as bo, mechanical_r2_cad as cad
from experiments import mechanical_r2_study as st
from experiments import mechanical_r2_loads as loads, mechanical_r2_ligaments as lg
from experiments import mechanical_r2_checkpoints as cp

from experiments.mechanical_r2_features import features,feature_html,raw_fastener,raw_stacks

EPS=1e-6

def bounds(s):
    # Bound analytic geometry with its existing entity tolerances. This avoids
    # triangulation/Clean mutation and frame-dependent AddOptimal defaults.
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    box=Bnd_Box()
    if not s:return [[0.,0.,0.],[0.,0.,0.]]
    wrapped=s.wrapped
    if wrapped is not None and not wrapped.IsNull():
        BRepBndLib.AddOptimal_s(wrapped,box,False,True)
    if box.IsVoid():return [[0.,0.,0.],[0.,0.,0.]]
    result=[list(box.CornerMin().Coord()),list(box.CornerMax().Coord())]
    if not all(math.isfinite(v)for corner in result for v in corner)or any(
            lo>hi for lo,hi in zip(*result)):
        raise ValueError('Invalid native bounds')
    return result

def properties(s):
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    prop=GProp_GProps()
    BRepGProp.VolumeProperties_s(s.wrapped,prop)
    mat=prop.MatrixOfInertia()
    point=prop.CentreOfMass()
    return dict(volume_mm3=prop.Mass(),com_mm=[point.X(),point.Y(),point.Z()],
                central_inertia_mm5=[[mat.Value(i,j) for j in (1,2,3)] for i in (1,2,3)],
                bounds_mm=bounds(s),valid=s.is_valid)

def candidates(boxes):
    active=[]
    for key in sorted(boxes,key=lambda k:boxes[k][0][0]):
        b=boxes[key]
        active=[j for j in active if boxes[j][1][0]>b[0][0]+1e-9]
        for j in active:
            if cad.intersects(boxes[j],b):yield j,key
        active.append(key)

def flatten(shapes):
    return {(k,i):v for k,s in shapes.items() for i,v in enumerate(s.solids())}

def pair_window(bb):
    """An aligned window containing the entire other solid's bounding box."""
    a,b=bb
    side=32
    while any(y-x>side for x,y in zip(a,b)):side*=2
    mid=[math.floor((x+y)*.5/side)*side for x,y in zip(a,b)]
    return (tuple(x-.5*side for x in mid),tuple(x+1.5*side for x in mid))

def heavy_ids(shapes,clip):
    return {k for k,v in shapes.items()if hasattr(v,'retention_ribs')} if clip else set()

def limited(volume,cap):
    if not math.isfinite(cap) or cap<0 or not 0<=volume<=cap+EPS:
        raise ValueError(f"Volume {volume} outside physical bounds [0,{cap}] mm3")
    return volume

def solid_pairs(solids,contacts,intrinsic=(),filter_pair=None,*,clip_ids=()):
    regs=defaultdict(list)
    for c in contacts:regs[frozenset(c['pair'])].append(c['region'])
    boxes={k:bounds(s) for k,s in solids.items()}
    sizes={k:float(s.volume)for k,s in solids.items()}
    windows={k:{} for k in solids if k[0] in clip_ids}
    stats=dict(enabled=bool(windows),built=0,reused=0,fallback=0,pad_mm=.01,max_per_parent=64)
    def operand(key,other):
        parent=solids[key]
        if key not in windows:return parent
        width=pair_window(other)
        # Larger operands use the original solid. Bounded cache, insertion order.
        if width[1][0]-width[0][0]>128:return parent
        cache=windows[key]
        if width in cache:
            stats['reused']+=1
            return cache[width]
        local=clip_to_sweep(parent,width)
        stats['built']+=1
        if local is parent:stats['fallback']+=1
        if len(cache)>=64:del cache[next(iter(cache))]
        cache[width]=local
        return local
    hits=[];results=[];errors=[];supplier=[]
    for i,j in candidates(boxes):
        if filter_pair and not filter_pair(i[0],j[0]):continue
        row=dict(pair=[i,j])
        cp.pair_started(i,j)
        query_error=False
        try:
            intersection=bo.common(operand(i,boxes[j]),operand(j,boxes[i]))
            volume=limited(intersection.volume,min(sizes[i],sizes[j]))
            row['gross_mm3']=float(volume)
            if volume>EPS:
                if i[0]==j[0] and i[0] in intrinsic:
                    supplier.append(row.copy())
                else:
                    allowed=regs[frozenset((i[0],j[0]))]
                    if allowed:intersection=bo.cut(intersection,*(cad.native(v) for v in allowed))
                    volume=limited(intersection.volume,volume)
                    if volume>EPS:hits.append(dict(row,outside_mm3=float(volume)))
            results.append(row)
        except Exception as e:
            errors.append(dict(row,error=str(e)))
            query_error=True
        cp.pair_ended(i,j,query_error)
    bad=[k for k,s in solids.items() if not s.is_valid or not math.isfinite(sizes[k]) or sizes[k]<EPS]
    return {'pass':bool(solids) and not(hits or bad or errors),'solid_count':len(solids),
            'invalid':bad,'collisions':hits,'errors':errors,'intrinsic_supplier_overlaps':supplier,
            'candidate_count':len(results)+len(errors),'native_pairs':results,'windows':stats}

def pairs(shapes,contacts,intrinsic=(),filter_pair=None,*,clip_heavy=True):
    dangling=[c['pair'] for c in contacts if set(c['pair'])-shapes.keys()]
    empty=[k for k,s in shapes.items() if not s.solids()]
    r=solid_pairs(flatten(shapes),contacts,intrinsic,filter_pair,clip_ids=heavy_ids(shapes,clip_heavy))
    r.update(dangling_contacts=dangling,empty_objects=empty)
    r['pass']=r['pass'] and not dangling and not empty
    return r

def reimport(path,shapes,contacts,intrinsic,*,clip_heavy=True):
    """Match imported solids to original by geometry without relying on STEP order."""
    import build123d as b
    loaded=b.import_step(path)
    original=flatten(shapes)
    spare=defaultdict(list)
    def bucket(p):return tuple(math.floor(x) for x in p['com_mm'])
    def close(p,q):
        return (math.dist(p['com_mm'],q['com_mm'])<1e-4
            and all(math.dist(a,c)<.002 for a,c in zip(p['bounds_mm'],q['bounds_mm']))
            and math.isclose(p['volume_mm3'],q['volume_mm3'],abs_tol=1e-6,rel_tol=2e-6))
    for v in loaded.solids():
        prop=properties(v)
        spare[bucket(prop)].append((prop,v))
    mapped={};missing=[]
    for k,v in original.items():
        p=properties(v);xyz=bucket(p)
        for offset in itertools.product([0,-1,1],repeat=3):
            matches=spare.get(tuple(st.plus(xyz,offset)),[])
            found=next((i for i,(prop,s) in enumerate(matches) if close(prop,p)),None)
            if found is not None:
                mapped[k]=matches.pop(found)[1]
                break
        if k not in mapped:missing.append(k)
    extra=[prop for matches in spare.values() for prop,s in matches]
    checked=solid_pairs(mapped,contacts,intrinsic,clip_ids=heavy_ids(shapes,clip_heavy))
    return {'pass':loaded.is_valid and checked['pass'] and not(missing or extra),'valid':loaded.is_valid,
            'missing':missing,'extra':extra,'matched':len(mapped),'pair_report':checked}

def seats(d,shapes):
    checks=[]
    for m in d['mounts']:
        checks0=[]
        for moving,anchor,delta in [('screw','seat',-.02),('nut','support',.02),('seat','support',-.02)]:
            # Bound bearing test to this individual screw's annular seat.
            probe=cad.round_at(*m['axis_mm'],m['seat_z_mm']-(8 if m.get('axis_sign',1)>0 else 1),6.4,9)
            primary=bo.common(shapes[m[moving]],cad.native(probe))
            v=0 if primary is None else bo.volume(primary.translate((0,0,delta*m.get('axis_sign',1))),shapes[m[anchor]])
            checks0.append(dict(width_mm=.02,volume_mm3=v,moving=m[moving],anchor=m[anchor]))
        checks.append(dict(m,probes=checks0,passed=m['engagement_mm']>=2.4-1e-6 and m['projection_mm']>.01 and all(c['volume_mm3']>EPS for c in checks0)))
    return {'pass':bool(checks) and all(c['passed'] for c in checks),'joints':checks}

def sweep_window(bb):
    """Bounds containing the entire translation, with a 0.01 mm exterior pad."""
    a,b=bb
    return cad.primitive([x-.01 for x in a],[y-x+.02 for x,y in zip(a,b)])

def clip_to_sweep(shape,bb):
    try:part=bo.common(shape,cad.native(sweep_window(bb)))
    except bo.InvalidResult:return shape
    # Empty or invalid auxiliary clips do not exclude a candidate.
    if part is None or not part.solids():return shape
    return part

def travel(shapes,moving,fixed,distance,bb=None,axis=2,*,clip_heavy=True,trace=None):
    """Continuous broad phase; narrow phase sampled only over candidate interval along one axis."""
    if axis not in (0,1,2):raise ValueError('Invalid axis')
    def vec(value):return [value if i==axis else 0 for i in range(3)]
    if distance==0:raise ValueError('nonzero lift required')
    bb=bb or {k:bounds(v) for k,v in shapes.items()}
    if not moving:raise ValueError('Empty moving population')
    group=[[fn(bb[k][side][i] for k in moving) for i in range(3)] for side,fn in enumerate((min,max))]
    group_swept=cad.travel_bounds(group,vec(distance))
    def block(border):
        return cad.native(cad.primitive(border[0], [b-a for a,b in zip(*border)]))
    gauge=block(group_swept)
    fixed=list(fixed)
    selected={}
    heavy=set()
    for k in fixed:
        if not cad.intersects(group_swept,bb[k]):continue
        s=shapes[k]
        if clip_heavy and hasattr(s,'retention_ribs'):
            heavy.add(k)
            s=clip_to_sweep(s,group_swept)
        if s is not None and bo.volume(gauge,s)>EPS:selected[k]=s
    obstacles=[];n=0
    for i in moving:
        a=bb[i]
        swept=cad.travel_bounds(a,vec(distance))
        for j in selected:
            b=bb[j]
            if not cad.intersects(swept,b):continue
            target=selected[j]
            if j in heavy and len(moving)>1:target=clip_to_sweep(target,swept)
            if target is None or bo.volume(block(swept),target)<=EPS:continue
            t0=max(min(0,distance),b[0][axis]-a[1][axis])
            t1=min(max(0,distance),b[1][axis]-a[0][axis])
            count=max(2,math.ceil((t1-t0)/.5))
            if distance<0:t1,t0=t0,t1
            for f in range(count+1):
                t=t0+(t1-t0)*f/count
                v=bo.volume(shapes[i].translate(tuple(vec(t))),target);n+=1
                if trace is not None:trace.append((i,j,t,v))
                if v>EPS:
                    obstacles.append(dict(pair=[i,j],travel_mm=t,outside_mm3=v))
                    break
    return {'pass':not obstacles,'travel_mm':distance,'axis':'xyz'[axis],'obstacles':obstacles,'samples':n,'max_step_mm':.5,'clipped_fixed_count':len(heavy),'clip_pad_mm':.01}

def exit_path(stations,distance):
    if stations==['PCB9']:
        if distance<=28:raise ValueError('Incomplete Pi lift')
        # Rear socket assembly stays in its recessed frame. Lift clear of
        # it first, then pass west of the fixed isolation switch.
        return [[0,0,28],[-6,0,0],[0,0,distance-28]]
    return [[0,0,distance]]

def translation_path(shapes,moving,fixed,path,bb):
    if not path:raise ValueError('Missing path')
    state=dict(shapes);bounds_now=dict(bb)
    stages=[]
    offset=[0,0,0]
    for i,delta in enumerate(path):
        axis,=[n for n,t in enumerate(delta) if t]
        r=travel(state,moving,fixed,delta[axis],bounds_now,axis)
        stages.append(dict(r,start_offset_mm=offset,delta_mm=delta))
        offset=st.plus(offset,delta)
        if i+1<len(path):
            for k in moving:
                state[k]=shapes[k].translate(tuple(offset))
                bounds_now[k]=[st.plus(p,offset)for p in bb[k]]
    hits=[dict(v,stage=i+1)for i,q in enumerate(stages)for v in q['obstacles']]
    return {'pass':all(s['pass'] for s in stages),'stages':stages,
            'travel_mm':offset[2],'final_offset_mm':offset,'samples':sum(s['samples'] for s in stages),
            'obstacles':hits,'max_step_mm':.5}

def separation_z(moving,fixed,bb,nominal):
    if nominal>0:
        delta=max(bb[k][1][2]for k in fixed)+5-min(bb[k][0][2]for k in moving)
        return max(nominal,delta)
    delta=min(bb[k][0][2]for k in fixed)-5-max(bb[k][1][2]for k in moving)
    return min(nominal,delta)

def region_check(name,region,shapes,bb,fixed):
    obs=[];s=cad.native(region);a=cad.bounds(region)
    for j in fixed:
        if not cad.intersects(a,bb[j]):continue
        v=bo.volume(s,shapes[j])
        if v>EPS:obs.append(dict(id=j,volume_mm3=v))
    return {'pass':not obs,'name':name,'region':region,'obstacles':obs}

def release_screw(shapes,remaining,screw,sign,bb=None,tool_od=4):
    """Check a full coaxial approach, followed by axial release of the actual fastener."""
    bb=bb or {k:bounds(s)for k,s in shapes.items()}
    live=set(remaining)
    if sign not in (-1,1) or screw not in live:raise ValueError('Invalid screw release')
    a,b=bb[screw]
    x,y=[(a[j]+b[j])/2 for j in (0,1)]
    if sign==1:
        outside=max(bb[k][1][2] for k in live)+5.
        start,end=b[2],outside
        travel_mm=outside-a[2]
    else:
        outside=min(bb[k][0][2] for k in live)-5.
        start,end=outside,a[2]
        travel_mm=outside-b[2]
    tool=cad.round_at(x,y,start,tool_od,end-start)
    fixed=sorted(live-{screw})
    driver=region_check('complete driver approach',tool,shapes,bb,fixed)
    removal=travel(shapes,[screw],fixed,travel_mm,bb)
    return dict(name=screw+' release',screw=screw,axis_sign=sign,axis_mm=[x,y],
                exterior_plane_z_mm=outside,driver=driver,withdrawal=removal,
                scope='Continuous cylinder for the driver shaft, sampled travel for head and shank until the tip clears the occupied exterior by 5 mm. Thread motion represented by axial release. Verify tool handle and manipulation separately.',
                **{'pass':driver['pass'] and removal['pass']})


def bench_fasteners(u,results,parts,bb,sign):
    byname={}
    temporary=set(u.get('service_tools',{}))
    for op in results:
        spec=next(v for v in u['motions'] if v['name']==op['name'])
        live=set(parts)-temporary-(set(op['removed'])-set(spec['removed']))
        checks=[]
        for k in spec['removed']:
            if k.endswith('-screw') and k in live:
                checks.append(release_screw(parts,live,k,sign,bb))
            live.discard(k)
        op['fastener_releases']=checks
        missing=[k for k in spec['prerequisites'] if not byname.get(k)]
        if missing:op['prerequisites_failed']=missing
        op['pass']=op['pass'] and not missing and all(r['pass'] for r in checks)
        byname[op['name']]=op['pass']


FIELD_TRAYS=['battery','ESC','GNSS',*('PCB'+str(n) for n in range(1,12))]

def carried(rec,available,stations):
    return sorted(k for k in available if rec[k]['group'] in stations or rec[k].get('travels_with') in stations)

def wire_boundaries(d,available,moving,stations):
    # A stationary wire end on a moving device requires an explicit docking
    # contact. Conversely, an attached wire cannot leave its other end behind.
    issues=[]
    for key,r in d['routing']['routes'].items():
        wire=r['shape']
        if wire not in available:continue
        for kind,side in [('start','from_pin'),('end','to_pin')]:
            station=r['spec'].get(kind+'_station')
            contact=d['dock_endpoints'].get(key,{}).get(side)
            if contact:
                target=contact['id'] in moving
            else:
                target=station in stations
            if (wire in moving)!=target:
                issues.append(dict(route=key,end=side,station=station,contact=contact))
    return issues

def equipment_lift(d,shapes,remaining,stations,bb):
    rec=d['instances']
    side=d['layers'][stations[0]]
    assert side in (0,2)
    assert all(d['layers'][s]==side for s in stations)
    tools=[];fixed=set(remaining);removed=[]
    for m in d['mounts']:
        if m['station'] not in stations:continue
        tools.append(release_screw(shapes,fixed,m['screw'],m.get('axis_sign',1),bb))
        fixed.remove(m['screw']);removed.append(m['screw'])
    moving=carried(rec,fixed,stations)
    issues=wire_boundaries(d,fixed,set(moving),stations)
    obstacles=sorted(fixed-set(moving))
    distance=separation_z(moving,obstacles,bb,-80 if side==0 else 95)
    result=translation_path(shapes,moving,obstacles,exit_path(stations,distance),bb)
    result.update(name=' + '.join(stations)+' wired removal',stations=stations,tools=tools,moving=moving,removed=removed,
                  connection_errors=issues,from_side='underside' if side==0 else 'roof')
    result['pass'] &= not issues and all(r['pass'] for r in tools)
    return result

def local_checks(d,shapes):
    # Actual revised cassette shapes after individual removal, using 051's
    # unchanged operation definitions. Include board-mounted docking pins.
    out={}
    for station,original in d['local']['stations'].items():
        u=deepcopy(original)
        prefix=station+'/'
        local={k.removeprefix(prefix):s for k,s in shapes.items() if d['instances'][k]['group']==station}
        if not local:raise ValueError(station)
        for k,t in u.get('service_tools',{}).items():
            local[k]=cad.native(st.transform_region(d,station,t))
        for rule in u.get('bearings',[]):rule['direction']=st.transform_direction(d,station,rule['direction'])
        for rule in u.get('motions',[]):
            rule['travel_mm']=st.transform_direction(d,station,rule['travel_mm'])
            for part in d['docking']['contacts']:
                target=part['board'].removeprefix(prefix)
                for field in ('moving','removed'):
                    if target in rule[field] and part['pin'] in local:rule[field].append(part['pin'])
        bearing=cad.test_bearings(u,local,measure=bo.volume)
        bb={k:bounds(s)for k,s in local.items()}
        moves=cad.check_motions(u,local,bb,intersect=bo.common,measure=bo.volume)
        bench_fasteners(u,moves,local,bb,-1 if d['layers'][station]==0 else 1)
        out[station]=dict(bearings=bearing,motions=moves)
    return {'pass':all(r['pass']for q in out.values()for r in q['bearings']+q['motions']),
            'bearing_pass':all(r['pass']for q in out.values()for r in q['bearings']),
            'bench_motion_pass':all(r['pass']for q in out.values()for r in q['motions']),
            'scope':'Directional bearings and isolated local maintenance replayed on the revised cassette. Wired operations evaluated separately.',
            'stations':out}

def service(d,shapes):
    rec=d['instances'];checks=[]
    bb={k:bounds(v) for k,v in shapes.items()}
    # Separate in-operation volumes from maintenance after harness isolation.
    assembled=[]
    maintenance=[]
    for k,u in d['local']['stations'].items():
        for s in u['sweeps']:
            if s['operation']=='static keepout' and any(t in s['name'] for t in
                    ('vent','antenna in air','thermal','actuator reach','toggle actuation')):
                fixed=shapes.keys()-{k+'/'+v for v in s['removed']}
                result=region_check(k+'/'+s['name'],st.transform_region(d,k,s['region']),shapes,bb,sorted(fixed))
                assembled.append(result)
            # Record any additional neighbors blocking maintenance, including mounted routes.
            # In-place failure means this operation requires extraction or a dedicated sequence.
            region=st.transform_region(d,k,s['region'])
            fixed=[j for j in shapes if rec[j]['group']!=k]
            result=region_check(k+'/'+s['name'],region,shapes,bb,fixed)
            maintenance.append(result)
    checks.extend(assembled)
    # Pack access: release floor/chassis independently, keep wiring in place except
    # actual unplugged supplier leads. The routing helper checks mating operations.
    spec=d['routing'].get('pack_service',{})
    remaining=set(shapes)-set(spec.get('floor_disconnect',[]))
    for m in d['mounts']:
        if m['station']=='band-base':
            checks.append(release_screw(shapes,remaining,m['screw'],m.get('axis_sign',1),bb))
            remaining.remove(m['screw'])
    floor=sorted(k for k in remaining if rec[k]['layer']==-1)
    remaining-=set(floor)
    checks.append(dict(travel(shapes,floor,sorted(remaining),-110,bb),name='release underside with chassis',moving=floor))
    remaining-=set(spec.get('removed',[]))
    for u in d['local']['stations']['battery']['sweeps']:
        if 'bridge' in u['name']:
            checks.append(region_check(u['name']+' tool',st.transform_region(d,'battery',u['region']),shapes,bb,sorted(remaining)))
    for i in (0,1):
        k='battery/battery-bridge'+str(i)
        for screw in (k+'0-screw',k+'1-screw'):
            checks.append(release_screw(shapes,remaining,screw,-1,bb))
            remaining.remove(screw)
        moving=[k,k+'-pad']
        remaining-=set(moving)
        checks.append(dict(travel(shapes,moving,sorted(remaining),-70,bb),name=k+' removal'))
    from experiments import mechanical_r2_routing as routing
    pack_release=routing.pack_service(d,shapes)
    checks.append(dict(pack_release,name='disconnect pack and remove with both factory leads'))

    removed_pack=d['routing'].get('pack_removed',[])
    remaining-=set(removed_pack)
    # After pack isolation remove roof. Both the controls and solar jack
    # remain on the stationary console. Do not remove internal loom.
    from experiments import mechanical_r2_exterior as ext
    state={k:shapes[k]for k in remaining}
    unplug,displaced=ext.lid_release(d,state)
    checks.append(dict(unplug,name='roof unplug'))
    remaining-=set(unplug.get('removed',[]))
    state.update(displaced)
    box2={k:bounds(v)for k,v in state.items()}
    for m in d['mounts']:
        if m['station']=='band-3':
            checks.append(release_screw(state,remaining,m['screw'],m.get('axis_sign',1),box2))
            remaining.remove(m['screw'])
    lid=sorted(k for k in remaining if rec[k]['layer'] in (3,4) and not rec[k].get('lid_stationary'))
    remaining-=set(lid)
    checks.append(dict(travel(state,lid,sorted(remaining),120,box2),name='roof assembly removal',moving=lid))
    groups=d['routing'].get('paired_stations',[])
    receiver=routing.receiver_service(d,state,remaining)
    checks.append(receiver)
    remaining-=set(receiver['moving'])
    lifts=[]
    finished=set()
    for station in FIELD_TRAYS:
        if station in finished:continue
        units=next((g for g in groups if station in g),[station])
        lifts.append(equipment_lift(d,state,remaining,units,box2))
        finished.update(units)
    removed={k for row in lifts for k in row['moving']+row['removed']}
    passive=sorted(remaining-removed)
    checks.extend(lifts)
    pack_missing='battery/BT1' not in removed_pack
    checks.append({'pass':not pack_missing,'name':'pack removal transitions to open rack',
                   'missing_removal_record':pack_missing})
    checks.append({'pass':finished==set(FIELD_TRAYS),'name':'independent service population',
                   'missing':sorted(set(FIELD_TRAYS)-finished)})
    return {'pass':all(x['pass'] for x in checks),'checks':checks,'local_access_with_neighbors':maintenance,
            'passive_core':passive,'field_trays':FIELD_TRAYS,'removed_pack':removed_pack,
            'scope':'Floor-to-rack separation releases all five donor contacts while retaining every internal conductor. Then exchange pack, detach roof, and release each populated cassette at its fixed wire-side contacts. The passive interconnect rack, including connector holders and controls, is one service unit. Separate holder replacement requires bench depinning, direct lead access and inspection.'}

def tolerance(d):
    gap=st.installation_gaps(d,3)
    checks=raw_stacks(d,.5)
    bore=[q['screw']for q in checks if not q['bore_pass']]
    pocket=[q['screw']for q in checks if q['pocket_pass'] is False]
    def minimum(field):return min((q[field] for q in checks if q[field] is not None),default=None)
    return {'pass':bool(checks) and not(gap or bore or pocket),'assembly_spacing_failures':gap,
            'fasteners':checks,'pocket_failures':pocket,'bore_failures':bore,
            'raw_min_pocket_af_mm':minimum('raw_pocket_af_mm'),'raw_min_bore_mm':minimum('raw_bore_mm'),
            'face_allowance_mm':.5,'unit_gap_mm':2,
            'scope':'Limited raw-print analysis of opposed 0.5mm faces, actual printed bores and nut traps at vertical mounting axes, and 3mm separation between station envelopes. Missing feature identification fails the corresponding check. Horizontal hinge, electrical docking precision, material shrinkage and supplier dimensions require separate qualification.'}

def outside(b,limit):
    return [max(0,c-x,y-e) for x,y,c,e in zip(b[0],b[1],limit[0],limit[1])]

def containment(d,shapes,limit):
    tested=[]
    for k,p in d['instances'].items():
        if p['layer'] in (0,1,2) and not k.startswith('frame/') or p['layer']==5 and not p.get('external_route'):
            ext=outside(bounds(shapes[k]),limit)
            tested.append(dict(id=k,overhang_mm=ext))
    fail=[v for v in tested if max(v['overhang_mm'])>1e-5]
    return {'pass':bool(tested) and not fail,'limit_mm':limit,'tested':len(tested),'failures':fail}


def comparator(d,kind):
    """Place the original or purchased obstructed enclosure below the same population."""
    import build123d as b
    if kind=='old':
        # 028 CAD origin at lower rear corner of 190 x 130 x 100 housing.
        shift=((st.L-190)/2,(st.W-130)/2,0)
        parts={'comparison/'+Path(p).stem:b.import_step(p).translate(shift) for p in st.OLD}
        return parts,[st.plus(shift,[2,2,2]),st.plus(shift,[188,128,98])],st.OLD
    spec=d['comparator']
    shift=[(st.L-240)/2,(st.W-160)/2,0]
    if spec.get('path'):
        s=b.import_step(spec['path'])
        for axis,angle in zip([b.Axis.X,b.Axis.Y,b.Axis.Z],spec['rotate_xyz_deg']):
            if angle:s=s.rotate(axis,angle)
        low,high=bounds(s)
        l,w,h=[y-x for x,y in zip(low,high)]
        if any(abs(x-y)>3 for x,y in zip([l,w,h],[240,160,120])):
            raise ValueError('Hammond orientation/dimensions mismatch '+str(bounds(s)))
        move=tuple(a-x for a,x in zip(shift,low))
        parts={'comparison/1554VB2GY':s.translate(move)}
    else:
        if len(spec.get('blockers',{}))<4:raise ValueError('Missing obstructed comparator cavity')
        parts={'comparison/'+k:cad.native(st.moved(rec,shift)) for k,rec in spec['blockers'].items()}
    cavity=spec.get('cavity_mm',[[4.88,6.88,3],[235.12,153.12,116.3]])
    return parts,[st.plus(shift,p) for p in cavity],spec

def comparison_record(d,case):
    if case!='larger-pack-adverse':
        return dict(role='comparison',group='comparison',layer=6,reference=None,source=case)
    item=d['selection']['adverse_battery_comparison']
    key='comparison/'+item['mpn']
    return dict(id=key,role='comparison',group='comparison',layer=6,reference='adverse pack',
                source=item['manufacturer_product_url'],mpn=item['mpn'],manual_url=item['manual_url'],
                vendor_url=item['vendor_url'],comparison_step='cases/'+case+'.step.gz',
                evidence='Adverse body proxy only. Supplier upper envelope at selected battery centre. Connector-family check separate. Other installed geometry unchanged.')

def outside_sizes(d,props):
    def frame(keys):
        keys=sorted(keys)
        if not keys:return None
        bb=[[fn(props[k]['bounds_mm'][side][i] for k in keys)for i in range(3)]for side,fn in enumerate([min,max])]
        return dict(count=len(keys),bounds_mm=bb,size_mm=[y-x for x,y in zip(*bb)])
    shell={k for k in props if d['instances'][k].get('reference')=='MECH2'}
    attached={m[side]for m in d['mounts'] if shell.intersection((m['support'],m['seat'])) for side in ('screw','nut') if m[side] in props}
    return dict(body_nominal_mm=d['shell_mm'],case_solid=frame(shell),
                case_with_fasteners=frame(shell|attached),complete=frame(props),
                scope='Native case walls, floor and lid with integral features. Second envelope adds their directly attached fasteners. Complete installed envelope includes donor, wheels, deployed mast and panel.')

def has_drawing(p):
    return p['role'] in ('printed','board','carbon','padding','insulator','insulation','adhesive') or bool(p.get('cut_id') or p.get('stock_ref'))

def enclosure_control(d,shapes,kind):
    blockers,limit,src=comparator(d,kind)
    population={k:v for k,v in shapes.items() if not k.startswith('frame/')
                and d['instances'][k]['layer'] in (0,1,2,5)}
    bounds_report=containment(d,shapes,limit)
    contact=pairs(dict(population,**blockers),[],filter_pair=lambda x,y:(x in blockers)!=(y in blockers))
    l,w,h={'old':(190,130,100),'commercial':(240,160,120)}[kind]
    a,b=(st.L-l)/2,(st.W-w)/2
    gross=containment(d,shapes,[[a,b,0],[a+l,b+w,h]])
    checks={'gross_exterior_envelope':gross,'pass':bounds_report['pass'] and contact['pass'],'containment':bounds_report,
            'obstructions':contact,'source':src,'obstruction_ids':sorted(blockers),
            'scope':'Same station positions and wiring, centered on comparator floor. No new internal frame in comparator. Failure rejects this configuration without testing all possible packings.'}
    return checks,blockers

def larger(d,shapes):
    key='battery/BT1'
    item=d['selection']['adverse_battery_comparison']
    spec=item['manufacturer_specification']
    size=st.plus(spec['nominal_body_lwh_mm'],spec['body_tolerance_plus_minus_lwh_mm'])
    rec=d['instances'][key]
    offset=[(a-b)/2 for a,b in zip(rec['size'],size)]
    rep=cad.native(cad.primitive(st.plus(rec['xyz'],offset),size))
    others=dict(shapes);del others[key]
    product=comparison_record(d,'larger-pack-adverse')
    key=product['id']
    rep.label=key
    others[key]=rep
    result=pairs(others,[],filter_pair=lambda i,j:key in (i,j))
    mismatch=spec['main_connector']!=d['selection']['battery']['manufacturer_specification']['main_connector']
    result.update(comparison_product=product,candidate=item['mpn'],candidate_body_mm=size,shape_center_rule='same pack centre',
                  main_connector=spec['main_connector'],mating_mismatch=mismatch,
                  lead_mm=spec['main_factory_lead_length_mm'],balance_mm=spec['balance_factory_lead_length_mm'],
                  connector_geometry='unknown, mating check at connector family level',
                  withdrawal=travel(others,[key],[k for k in others if k.startswith('battery/') and k!=key
                                   and not k.startswith('battery/battery-bridge')],-60))
    result['pass']=result['pass'] and not mismatch and result['withdrawal']['pass']
    return result,{key:rep}

def intrinsic(d):
    return [k for k,p in d['instances'].items() if p.get('source_intrinsic') and p.get('reference')=='PV1']

def native_shapes(d):
    import build123d as b
    shapes={}
    for name,module in st.helpers():
        for k,s in cp.measured('helper-build/'+name,module.build,d).items():
            if k in shapes or k not in d['instances']:raise ValueError('Unexpected native '+k)
            shapes[k]=s
    for k,p in d['instances'].items():
        if k not in shapes:shapes[k]=cad.native(p)
        shapes[k].label=k
    return shapes

def clearance(d,shapes,margin=2):
    """Minimum air gap between distinct local cassettes. Check frame / accessories separately."""
    def station(k):return d['instances'][k]['group']
    boxes={}
    for k,s in shapes.items():
        if station(k) in d['placements']:
            lo,hi=bounds(s)
            boxes[k]=[[x-margin/2 for x in lo],[x+margin/2 for x in hi]]
    bad=[];tests=[]
    for i,j in candidates(boxes):
        if station(i)==station(j):continue
        g=shapes[i].distance_to(shapes[j])
        result=dict(pair=[i,j],distance_mm=g)
        tests.append(result)
        if g<margin-EPS:bad.append(result)
    return {'pass':not bad,'failures':bad,'limit_mm':margin,'distance_tests':tests,
            'scope':'Distinct station groups in installed pose. Assembly internals assessed in 051. Boundary to wall is also checked conservatively by station AABB.'}

def build_system(d):
    print('Building registered native assembly',flush=True)
    shapes=cp.measured('native_shapes',native_shapes,d)
    cases={}
    extra={}
    helpers={name:cp.measured('helper/'+name,module.audit,d,shapes,save=True) for name,module in st.helpers()}
    print('Checking selected per-solid interference and supports',flush=True)
    from experiments import mechanical_r2_docking as docking
    from experiments import mechanical_r2_material_plan as mfg
    with cp.phase('nominal/materials'):
        sizes={k:[y-x for x,y in zip(*bounds(shapes[k]))]for k in d['materials']['parts']}
        materials=mfg.audit(d['materials'],sizes)
        cp.snapshot('nominal/materials',materials)
    nominal=dict(
        materials=materials,
        docking=cp.measured('nominal/docking',docking.audit,d,shapes,save=True),
        local_retention=cp.measured('nominal/local_retention',local_checks,d,shapes,save=True),
        coverage=cp.measured('nominal/coverage',st.runtime_coverage,Path.cwd(),d,d['inventory'],shapes,save=True),
        pairs=cp.measured('nominal/pairs',pairs,shapes,d['contacts'],intrinsic(d),save=True),
        containment=cp.measured('nominal/containment',containment,d,shapes,[[2,2,2],[st.L-2,st.W-2,st.H-2]],save=True),
        clearance=cp.measured('nominal/clearance',clearance,d,shapes,save=True),
        seating=cp.measured('nominal/seating',seats,d,shapes,save=True),**helpers)
    response=nominal['routing'].get('retention',{}).get('gravity')
    nominal['printed_ligaments']=cp.measured('nominal/printed_ligaments',lg.audit,d,shapes,save=True)
    nominal['reaction_coverage']=cp.measured('nominal/reaction_coverage',loads.coverage,d,response,save=True)
    nominal['pass']=all(v['pass'] for v in nominal.values())
    cases['nominal-selected']=nominal
    cp.snapshot('case/nominal-selected',nominal)
    cases['worst-supplier-print-tolerance']=cp.measured('case/worst-supplier-print-tolerance',tolerance,d,save=True)
    print('Checking removal procedure and control enclosures',flush=True)
    cases['service-extraction']=cp.measured('case/service-extraction',service,d,shapes,save=True)
    for key,kind in [('old-box-negative-control','old'),('commercial-comparator','commercial')]:
        with cp.phase('case/'+key):
            cases[key],extra[key]=enclosure_control(d,shapes,kind)
            cp.snapshot('case/'+key,cases[key])
    key='larger-pack-adverse'
    with cp.phase('case/'+key):
        cases[key],extra[key]=larger(d,shapes)
        cp.snapshot('case/'+key,cases[key])
    return dict(design=d,cases=cases,shapes=shapes,extra=extra)


def assembly(shapes,stage="R2"):
    import build123d as b
    c=b.Compound(children=list(shapes.values()))
    c.label=stage+' assembled rover'
    return c

def mesh(shapes,records,stage="R2"):
    data=cad.station_mesh(dict(id=stage,instances=records),shapes)
    data['frame']='enclosure, +X forward, +Y left, +Z up'
    for p in data['objects']:
        rec=records[p['id']]
        p.update(group=rec['group'],layer=rec['layer'],mpn=rec.get('mpn'),
                 evidence=('Supplier STEP with integrated modifications' if rec.get('source_intrinsic') else
                           'Proposed fabrication geometry' if rec['role'] in ('board','printed','carbon','adhesive') else
                           'Reconstructed envelope or path. See item source.'))
        for key in ('vendor_url','manual_url','comparison_step','evidence'):
            if key in rec:p[key]=rec[key]
    return data

def file_groups(d):
    """Partition installed native objects by service unit for standalone STEP files."""
    r=d['routing']
    unit={m['screw']:m['station'] for m in d['mounts'] if m['station'] in FIELD_TRAYS}
    unit.update({k:'battery' for k in r.get('pack_removed',[]) if not k.startswith('J1103/J1103-clip')})
    unit.update({k:'receiver' for k in r.get('receiver_removed',[])})
    groups=defaultdict(list)
    for k,p in sorted(d['instances'].items()):
        item=p.get('travels_with') or p['group']
        name=unit.get(k)
        if not name:
            if item in FIELD_TRAYS:name=item
            elif p['layer']==-1:name='chassis'
            elif p['layer'] in (3,4) and not p.get('lid_stationary'):name='roof'
            else:name='interconnect'
        groups[name].append(k)
    return dict(groups)

def dimensions(svg,box,title):
    from re import sub
    (x,y,_),(right,top,_)=box
    w,h=right-x,top-y
    y,top=-y,-top
    width=max(115,w+35,2.65*(len(title)+36))
    svg=sub(r'viewBox="[^"]+"',f'viewBox="{x-6} {top-18} {width} {h+37}"',svg)
    line=(f'M{x} {y+3}v6 M{right} {y+3}v6 M{x} {y+6}h{w} '
          f'M{right+3} {y}h6 M{right+3} {top}h6 M{right+6} {y}v{-h}')
    note=(f'<g id="dimensions" font-family="sans-serif" font-size="2.6" fill="#174c77">'
          f'<path fill="none" stroke="#174c77" stroke-width=".22" d="{line}"/>'
          f'<text x="{x+max(5,w/2)}" y="{y+13}" text-anchor="middle">{w:.2f} mm</text>'
          f'<text x="{right+10}" y="{(y+top)/2+1}">{h:.2f} mm</text></g>')
    return svg.removesuffix('</svg>')+note+'</svg>'

def drawings(parts,name,datum=None):
    """Native triangle projections for plan and side elevation."""
    def project(v,plan):
        return v if plan else [v[0],v[2],-v[1]]
    for kind in ('plan','elevation'):
        u=dict(id=name,instances={},interfaces=[])
        objs=[]
        for p in parts:
            vert=[project(v,kind=='plan') for v in p['vertices']]
            a,b=[[fn(v[i] for v in vert) for i in range(3)] for fn in (min,max)]
            u['instances'][p['id']]=cad.primitive(a,[max(y-x,1e-6) for x,y in zip(a,b)])
            objs.append(dict(p,vertices=vert))
        if not objs:continue
        text=cad.projected_plan(u,dict(objects=objs)).replace(' · crosses mark frame axes','')
        if kind=='elevation':text=text.replace('view from +Z · X right · Y up','view from −Y · X right · Z up')
        if datum is not None:
            x,y=datum[0],-datum[1 if kind=='plan' else 2]
            mark=(f'<g transform="translate({x},{y})"><title>Feature datum D</title>'
                  '<path d="M-2 0h4 M0 -2v4" stroke="#c14031" stroke-width=".35"/>'
                  '<text x="-4.5" y="-1" font-family="sans-serif" font-size="2.6" fill="#c14031">D</text></g>')
            text=text.removesuffix('</svg>')+mark+'</svg>'
        yield kind,dimensions(text,cad.envelope(u),name)

def summary(cases):
    rows={}
    for k,v in cases.items():
        row={'pass':v['pass'],'report':'cases/'+k+'.json'}
        row['checks']={key:sub['pass'] for key,sub in v.items() if isinstance(sub,dict) and 'pass' in sub}
        if k=='nominal-selected':
            row.update(collisions=len(v['pairs']['collisions']),invalid=len(v['pairs']['invalid']),
                       solid_count=v['pairs']['solid_count'],native_pairs=v['pairs']['candidate_count'])
        elif k=='service-extraction':
            row.update(operation_count=len(v['checks']),obstructions=sum(not x['pass'] for x in v['checks']))
        if 'containment' in v:row['outside']=len(v['containment']['failures'])
        if 'obstructions' in v:row['collisions']=len(v['obstructions']['collisions'])
        if k=='larger-pack-adverse':row['collisions']=len(v['collisions'])
        if k=='worst-supplier-print-tolerance':row['raw_min_pocket_af_mm']=v['raw_min_pocket_af_mm']
        rows[k]=row
    return rows

def export_system(result,path):
    import build123d as b
    import gzip,json,shutil
    path=Path(path);path.mkdir(parents=True,exist_ok=False)
    def dump(name,content):
        target=path/name
        target.parent.mkdir(exist_ok=True,parents=True)
        if isinstance(content,bytes):target.write_bytes(content)
        else:target.write_text(json.dumps(content,separators=(',',':'),allow_nan=False)+'\n')
    def zip_file(name):
        p=path/name
        with p.open('rb') as src, gzip.GzipFile(str(p)+'.gz','wb',mtime=0) as dest:shutil.copyfileobj(src,dest)
        p.unlink()
    def step(s,target):
        if not b.export_step(s,target):raise ValueError('STEP export '+str(target))
    d=result['design'];records=d['instances'];shapes=result['shapes'];cases=result['cases']
    stage=d['stage'].rsplit('-',1)[-1]
    with cp.phase('descriptor-and-case-copies'):
        dump('design.json',d)
        dump('inventory.json',d['inventory'])
        dump('wire-schedule.json',d['routing'])
        dump('exterior.json',d['exterior'])
        dump('fastener-schedule.json',dict(integrated=d['mounts'],hinge=d['exterior'].get('hinge_fasteners',[]),
             station_local={k:u['mounts'] for k,u in d['local']['stations'].items()},
             purchased=[r for r in d['inventory'].values() if r.get('description')=='fastener']))
        for k,v in cases.items():dump('cases/'+k+'.json',v)
    with cp.phase('properties-and-loads'):
        props={k:dict(properties(s),group=records[k]['group'],role=records[k]['role'],
                      references=sorted(st.refs(records[k])),parent=records[k].get('parent'),stock_ref=records[k].get('stock_ref')) for k,s in shapes.items()}
        bases={k:properties(s.retention_base) for k,s in shapes.items() if hasattr(s,'retention_base')}
        dump(loads.FILE,loads.report(d,cases['nominal-selected'],props,bases))
        outer=outside_sizes(d,props)
        dump('native-properties.json',dict(outside_envelopes=outer,frame=stage+' enclosure',chassis_origin_mm=d['chassis_origin_mm'],
            tensor='central volume inertia in mm⁵, axes of enclosure. Multiply by mass in g / volume in mm³ for g mm². Proxy shapes need independent mass assignment.',instances=props))
    print('Exporting installed native geometry',flush=True)
    with cp.phase('installed-mesh'):
        data=mesh(shapes,records,stage)
        dump('mesh.json.gz',cad.encode_mesh(data))
        by_key={p['id']:p for p in data['objects']}
    with cp.phase('manufacturing'):
        schedule={}
        for k,p in records.items():
            if not has_drawing(p):continue
            # Encode slashes to avoid user-controlled paths.
            name=k.replace('/','--')
            if '..' in name or '\\' in name:raise ValueError(k)
            file='parts/'+name
            target=path/(file+'.step')
            target.parent.mkdir(exist_ok=True)
            s=shapes[k]
            step(s,target)
            schedule[k]=dict(source=p['source'],role=p['role'],geometry=props[k],step=file+'.step',descriptor=p,feature_table=features(p),features='features.html#'+name)
            if p['role']=='printed':
                if not b.export_stl(s,path/(file+'.stl'),tolerance=.12,angular_tolerance=.35):raise ValueError(k)
                schedule[k]['stl']=file+'.stl'
            for view,text in drawings([by_key[k]],k,p['xyz']):
                drawing=file+'-'+view+'.svg'
                (path/drawing).write_text(text)
                schedule[k][view]=drawing
        dump('cut-schedule.json',schedule)
        (path/'features.html').write_text(feature_html(schedule,stage))
        dump('stock-schedule.json',d.get('materials',{}))
    with cp.phase('assembly-drawings'):
        for group in ('all','0','1','2','3'):
            objs=[p for p in data['objects'] if group=='all' or str(p['layer'])==group]
            for view,text in drawings(objs,stage+' / '+group):
                name=f'{group}-{view}.svg'
                (path/name).write_text(text)
                zip_file(name)
    with cp.phase('comparison-geometry'):
        for key,more in result['extra'].items():
            product=comparison_record(d,key)
            rs={k:product for k in more}
            if 'comparison_step' in product:
                file=product['comparison_step'].removesuffix('.gz')
                step(more[product['id']],path/file)
                zip_file(file)
            dump(f'cases/{key}.mesh.json.gz',cad.encode_mesh(mesh(more,rs,stage)))
    with cp.phase('assembly-units'):
        units={}
        (path/'units').mkdir()
        for name,keys in file_groups(d).items():
            filename='units/'+name+'.step'
            unit_model=assembly({k:shapes[k] for k in keys},stage)
            unit_model.label=name
            step(unit_model,path/filename)
            zip_file(filename)
            units[name]={'members':keys,'step':filename+'.gz'}
        dump('unit-schedule.json',units)
    with cp.phase('assembly-step'):
        model=assembly(shapes,stage)
        step(model,path/'assembly.step')
    print('Matching STEP reimported solids and rechecking all candidate pairs',flush=True)
    with cp.phase('step-reimport'):
        check=reimport(path/'assembly.step',shapes,d['contacts'],intrinsic(d))
        cp.snapshot('export/step-reimport',check,scope='EXPORT/PARTIAL')
    with cp.phase('case-reimport-update-and-step-compression'):
        cases['nominal-selected']['reimport']=check
        cases['nominal-selected']['pass'] &= check['pass']
        dump('cases/nominal-selected.json',cases['nominal-selected'])
        zip_file('assembly.step')
    with cp.phase('assembly-glb'):
        if not b.export_gltf(model,path/'assembly.glb',binary=True,linear_deflection=.12,angular_deflection=.35):raise ValueError('GLB export')
    with cp.phase('report'):
        report=dict(outside_envelopes=outer,pv_mate=cases['nominal-selected'].get('exterior',{}).get('pv_mate_diagnostic'),stage=d['stage'],schema_version=1,units='mm',shell_mm=d['shell_mm'],cases=summary(cases),
                    selected_static_pass=cases['nominal-selected']['pass'],
                    wired_service_pass=cases['service-extraction']['pass'],
                    fitted_screen_pass=cases['nominal-selected']['pass'] and cases['service-extraction']['pass'],
                    physical_acceptance=False,charging_enabled=False,pack_count=1,reference_count=len(d['required_refs']),
                    station_count=len(d['placements']),parts=len(schedule),inventory_rows=len(d['inventory']),
                    limits=['Liner profiles, 0.5 mm annular walls, encapsulated splices and the three 2.9 mm inserts require trial workholding and fit verification. Fabrication readiness is open.',
                            'The 0.50 mm ligament and eye checks are nominal CAD criteria. Confirm print orientation, extrusion, finished thickness and perforated stiffness on representative parts.',
                            'The wire-load record covers incremental 1g about an assumed stress-free curved path and constrained terminals. Confirm preload and individual joint properties. Two meshes estimate numerical sensitivity.',
                            'Wire clearance under gravity depends on assumed conductor stiffness, mass, guide fixation and bonded joints. Verify assembly and resin access, slip, peel, creep and dynamic response on the bench.',
                            'The passive rack is a field unit. Individual bonded leads require dismantling, bond removal and rethreading on the bench.',
                            'Fitted parts require finished shoulders, pockets and bores.',
                            'The Pi tray stanchion has a 1.5 mm relief for the provisional 16 mm ribbon width. Verify width and remaining section strength.',
                            'PV barrel engagement uses a conditional 5 mm insertion depth. Verify recess, contact retention and continuity against delivered hardware.',
                            'Pack connector gender, pin order, pack care and charging limits require confirmation. JP201 stays open.',
                            'The donor geometry and mass remain provisional. Check payload stability and structural strength separately.',
                            'Only recorded geometric operations are tested. Service wiring and connector fatigue require bench work.',
                            'Board outlines and component capacity are modeled. Electrical layout and qualification remain open.'])
        dump('report.json',report)
    return report
