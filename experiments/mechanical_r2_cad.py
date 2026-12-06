"""Stage 051. Deterministic station-local design in mm, native execution opt-in.

No project cases at import. All rectangular descriptors use the minimum corner.
Cut and union primitive coordinates are offsets from the base primitive minimum.
"""
from collections import defaultdict, Counter
from copy import deepcopy
import csv
import hashlib
import itertools
import json
import math
from pathlib import Path
import re

SRC = Path("research/sources/mechanical-r2-2026-12-05")
CFG = Path("configs/mechanical-r2")
CUTS = Path("results/junction-carrier/run-05/harness/wire-cut-list.csv")
EPS = 1e-6
ASSUMED = "engineering envelope, supplier maximum unresolved"
PRINT = "custom R2 PETG, solid extrusion model; print and material qualification pending"


def footprint(text):
    """Read pads and Fab/CrtYd features in the frozen KiCad files."""
    stack=[[]]
    for t in re.findall(r'"(?:\\.|[^"\\])*"|[()]|[^\s()"]+',text):
        if t=='(':
            child=[]
            stack[-1].append(child)
            stack.append(child)
        elif t==')':
            stack.pop()
        else:
            stack[-1].append(t.strip('"'))
    if len(stack)!=1:
        raise ValueError("unbalanced footprint")
    points=defaultdict(list)
    lands=[]
    for f in stack[0][0]:
        if not isinstance(f,list):continue
        attrs={v[0]:v[1:] for v in f[1:] if isinstance(v,list)}
        layer=attrs.get('layer',[''])[0]
        xy=lambda k: tuple(map(float, attrs[k][:2]))
        if f[0]=='pad':
            x,y=xy('at')
            a=math.radians(float(attrs['at'][2]) if len(attrs['at'])>2 else 0)
            w,h=xy("size")
            dx=(abs(w*math.cos(a))+abs(h*math.sin(a)))/2
            dy=(abs(w*math.sin(a))+abs(h*math.cos(a)))/2
            points['pads'] += [(x-dx,y-dy),(x+dx,y+dy)]
            lands.append(dict(number=f[1],type=f[2],shape=f[3],xy=[x,y],size=[w,h],
                              rotation_deg=math.degrees(a),drill=attrs.get('drill',[])))
            if f[3]=='custom':
                lands[-1]['primitives']=attrs['primitives']
                for poly in attrs['primitives']:
                    if poly[0]!='gr_poly': raise ValueError(poly[0])
                    fields={t[0]:t[1:] for t in poly[1:] if isinstance(t,list)}
                    r=float(fields.get('width',[0])[0])/2
                    for _,px,py in fields['pts']:
                        cx=x+float(px)*math.cos(a)+float(py)*math.sin(a)
                        cy=y-float(px)*math.sin(a)+float(py)*math.cos(a)
                        points["pads"] += [(cx-r,cy-r),(cx+r,cy+r)]
        elif layer in ("F.CrtYd","F.Fab","B.CrtYd","B.Fab"):
            if f[0] in ("fp_line","fp_rect"):
                points[layer] += [xy('start'),xy('end')]
            elif f[0]=="fp_poly":
                points[layer].extend(tuple(map(float,p[1:])) for p in attrs['pts'])
            elif f[0] in ("fp_circle","fp_arc"):
                if f[0]=='fp_circle':
                    x,y=xy('center')
                    r=math.dist((x,y),xy('end'))
                else:
                    # Full circumscribed circle bounds the arc conservatively.
                    p,q,t=xy('start'),xy('mid'),xy('end')
                    u,v=q[0]-p[0],q[1]-p[1]
                    s,h=t[0]-p[0],t[1]-p[1]
                    den=2*(u*h-v*s)
                    x=p[0]+((u*u+v*v)*h-(s*s+h*h)*v)/den
                    y=p[1]+((s*s+h*h)*u-(u*u+v*v)*s)/den
                    r=math.dist((x,y),p)
                points[layer] += [(x-r,y-r),(x+r,y+r)]
    if not lands: raise ValueError("footprint without lands")
    def bounds(p):
        x,y=zip(*p)
        return [min(x),min(y),max(x),max(y)]
    return dict(lands=lands,bounds=bounds(sum(points.values(),[])),
                layers={k:bounds(p) for k,p in points.items()})


def library(root):
    manifest=json.loads((root/SRC/'footprint-source-manifest.json').read_text())
    result={}
    for record in manifest['files']:
        data=(root/record['path']).read_bytes()
        if hashlib.sha256(data).hexdigest()!=record['sha256']:
            raise ValueError(record['path'])
        fp=footprint(data.decode())
        result[record['footprint_id']]=dict(fp,sha256=record['sha256'],path=record['path'])
    return result


def shelf(sizes, width, margin, gap):
    """First-fit decreasing-height shelves with an inter-part routing aisle."""
    xy={}
    rows=[]
    y=margin
    width=max(width,max((a+margin*2 for a,b in sizes.values()),default=0))
    for k,(a,b) in sorted(sizes.items(),key=lambda p:(-p[1][1],-p[1][0],p[0])):
        row=next((row for row in rows if row[0]+a<=width-margin),None)
        if row is None:
            row=[margin,y]
            rows.append(row)
            y+=b+gap
        xy[k]=row.copy()
        row[0]+=a+gap
    return [math.ceil(width),math.ceil(y-gap+margin)],xy


def terminations(wires,stations):
    result=defaultdict(list)
    for w in wires:
        for key in ['from_pin','to_pin']:
            ref=w[key].split('.')[0]
            if ref in stations:
                result[stations[ref]].append(dict(pin=w[key],end=key,segment_id=w['segment_id'],
                                                  awg=w['awg'],net=w.get('net')))
    return result


def station(name,group):
    return dict(id=name,group=group,instances={},mounts=[],contacts=[],sweeps=[],
                endpoints=[],interfaces=[],limitations=[])


def primitive(xyz,size,kind="box",**kw):
    if len(size)!=3 or len(xyz)!=3 or min(size)<=0 or not all(math.isfinite(v) for v in [*size,*xyz]):
        raise ValueError((xyz,size))
    return dict(xyz=list(xyz),size=list(size),kind=kind,**kw)


def round_at(x,y,z,d,h,kind="cylinder"):
    return primitive([x-d/2,y-d/2,z],[d,d,h],kind)


def add(u,key,xyz,size,reference=None,role="component",source=ASSUMED,**kw):
    if key in u['instances']:raise ValueError(key)
    p=primitive(xyz,size,id=key,reference=reference,role=role,source=PRINT if role=='printed' else source,**kw)
    u['instances'][key]=p
    return p


def insert(u,key,p,**kw):
    return add(u,key,**p,**kw)


def contact(u,a,b,xyz,size,reason):
    u['contacts'].append(dict(pair=[a,b],region=primitive(xyz,size),reason=reason))


def access(u,name,xyz,size,removed=(),operation="static keepout"):
    u['sweeps'].append(dict(name=name,region=primitive(xyz,size),removed=list(removed),operation=operation))


def coverage(units,required,refs):
    names=[p['reference'] for u in units.values() for p in u['instances'].values() if p['reference']]
    missing=sorted(set(required)-set(units))
    absent=sorted(set(refs)-set(names))
    return {'pass':not (missing or absent),'missing_stations':missing,'absent_references':absent}


def corners(l,w,m=3.5,d=2.9):
    return [[x,y,d] for x in [m,l-m] for y in [m,w-m]]


# ISO nominal hardware proxies. Nut and shank use a clearance bore in lieu
# of helical threads. The engagement check uses actual axial overlap.
def bolt(u,x,y,seat,nut_z,key,length=10):
    shank=round_at(x,y,seat-length,2.5,length)
    shank['union']=[round_at(1.25,1.25,length,4.5,2.5)]
    screw=key+'-screw'
    nut=key+'-nut'
    insert(u,screw,shank,role='fastener',mpn=f'SSCF-M2.5-{length}-A2')
    n=round_at(x,y,nut_z,5/math.cos(math.pi/6),2,'hex')
    n['holes']=[[n['size'][0]/2,n['size'][1]/2,2.5]]
    insert(u,nut,n,role='fastener',mpn='HPN-M2.5-A2')
    contact(u,screw,nut,[x-1.25,y-1.25,nut_z],[2.5,2.5,2],"thread interface represented by cylinders")
    engagement=max(0,min(2,nut_z+2-seat+length))
    u['mounts'].append(dict(axis_mm=[x,y],seat_mm=seat,tip_mm=seat-length,nut_bottom_mm=nut_z,
                            engagement_mm=engagement,minimum_mm=2,pass_engagement=engagement>=2-EPS,
                            screw=screw,nut=nut,tip_projection_mm=nut_z-(seat-length)))
    access(u,screw+'-driver',[x-2,y-2,seat+2.5],[4,4,30],operation="axial driver approach")
    return screw,nut


def mount(u,board,size,axes,thickness=1.6,source="custom FR4 capacity board, unrouted"):
    l,w=size
    z=10-thickness
    tray=u['id']+'-tray'
    # Extended end flanges for subsequent attachment; external bolts in 049.
    base=add(u,tray,[-9,-2,0],[l+18,w+4,3],role='printed',union=[],cuts=[])
    pcb=add(u,board,[0,0,z],[l,w,thickness],role='board',reference=board,holes=deepcopy(axes),source=source)
    for i,(x,y,d) in enumerate(axes):
        a,b=x+9,y+2
        base['union'].append(round_at(a,b,3,6,z-3))
        base['cuts'] += [round_at(a,b,-.1,3.6,z+.2),round_at(a,b,-.1,5.2/math.cos(math.pi/6),2.5,'hex')]
        s,n=bolt(u,x,y,10,.4,tray+str(i))
        contact(u,s,board,[x-2.25,y-2.25,9.99],[4.5,4.5,.02],"head seats on board")
        contact(u,n,tray,[x-3,y-3,2.39],[6,6,.02],"nut bears against recessed ceiling")
        contact(u,tray,board,[x-3,y-3,z-.01],[6,6,.02],"boss bearing at copper-free mounting ring")
    for x in [-5,l+5]:
        base['cuts'].append(round_at(x+9,w/2+2,-.1,4.2,3.2))
        u['interfaces'].append(dict(name="frame mount",axis_mm=[x,w/2],bore_mm=4.2,seat_mm=3))
    return z


def cradle(nominal,tolerance):
    """Padded stopped carrier. Bridges through-bolt to short outboard ears."""
    u=station("battery","battery-cradle")
    dims=[a+b for a,b in zip(nominal,tolerance)]
    l,w,h=dims
    u.update(pocket_mm=[l+4,w+4,h+4],nominal_mm=nominal,tolerance_mm=tolerance)
    body=add(u,'BT1',[5,5,5],dims,reference='BT1',source="supplier nominal plus axis tolerance")
    floor=add(u,'battery-tray',[0,0,0],[l+10,w+10,3],role="printed",union=[],cuts=[])
    bearing=add(u,'battery-pad',[5,5,3],[l,w,2],role="padding",source="die-cut insulating foam 2 mm installed allowance")
    for y in (0,w+7):
        floor['union'].append(primitive([0,y,3],[l+10,3,h+4]))
    for x in (0,l+7):
        floor['union'].append(primitive([x,3,3],[3,w+4,4]))
    for name,xyz,size in [('left',[5,3,5],[l,2,h]),('right',[5,w+5,5],[l,2,h]),
                          ('front',[3,5,5],[2,w,2]),('rear',[l+5,5,5],[2,w,2])]:
        add(u,name+'-pad',xyz,size,role="padding")
    removed=['BT1']
    for i,x in enumerate((5+l/4,5+3*l/4)):
        key='battery-bridge'+str(i)
        lid=add(u,key,[x-5,-9,h+7],[10,w+28,3],role='printed',holes=[])
        add(u,key+'-pad',[x-5,5,h+5],[10,w,2],role='padding')
        removed.extend([key,key+'-pad'])
        for j,y in enumerate((-4.5,w+14.5)):
            floor['union'].append(primitive([x-5,y-4.5,h+1],[10,9,6]))
            floor['cuts'] += [round_at(x,y,h+.9,3.6,6.2),round_at(x,y,h+.9,5.2/math.cos(math.pi/6),2.5,'hex')]
            lid['holes'].append([5,y+9,3.6])
            s,n=bolt(u,x,y,h+10,h+1.4,key+str(j))
            removed.append(s)
    for x in (-5,l+15):
        floor['union'].append(primitive([x-5,w/2,0],[10,10,3]))
        floor['cuts'].append(round_at(x,w/2+5,-.1,4.2,3.2))
        u['interfaces'].append(dict(name="frame mount",axis_mm=[x,w/2+5],bore_mm=4.2,seat_mm=3))
    access(u,"pack extraction",body['xyz'],[l,w,2*h+25],removed,"detach plugs and both bridges, lift vertically")
    u['limitations'].append("Foam must be fitted to delivered dimensions. Compression, swelling, lead exit and latch geometry unresolved.")
    return u


def native(record):
    import build123d as b
    l,w,h=record['size']
    kind=record.get('kind','box')
    if kind=="cylinder":
        p=b.Solid.make_cylinder(l/2,h).translate((l/2,l/2,0))
    elif kind=="hex":
        p=b.extrude(b.RegularPolygon(l/2,6),amount=h).translate((l/2,l/2,0))
    elif kind=="box":
        p=b.Solid.make_box(l,w,h)
    else:
        raise ValueError(kind)
    unions=[native(v) for v in record.get('union',[])]
    if unions:p=p.fuse(*unions)
    cuts=[native(round_at(a,c,-.1,d,h+.2)) for a,c,d in record.get('holes',[])]
    cuts.extend(native(v) for v in record.get('cuts',[]))
    if cuts:p=p.cut(*cuts)
    if len(p.solids())!=1:raise ValueError("Expected one connected solid for "+str(record.get("id")))
    p=p.solids()[0].translate(tuple(record['xyz']))
    p.label=record.get('id','')
    rgb=dict(printed=(.18,.43,.67),board=(.12,.52,.4),fastener=(.65,.68,.72),
             padding=(.42,.4,.43),cell=(.18,.22,.27),connector=(.82,.55,.19),bus=(.82,.40,.16))
    p.color=b.Color(*rgb.get(record.get('role'),(.29,.32,.37)))
    return p


def intersection(a,b):
    c=a & b
    return 0.0 if c is None else float(c.volume)


def bounds(p):
    lo=p['xyz']
    hi=[x+d for x,d in zip(lo,p['size'])]
    sub=[bounds(q) for q in p.get('union',[])]
    return [[min([lo[i]]+[s[0][i]+lo[i] for s in sub]) for i in range(3)],
            [max([hi[i]]+[s[1][i]+lo[i] for s in sub]) for i in range(3)]]


def travel_bounds(border,travel):
    """Exact union AABB of the start and end of a straight translation."""
    return [[x+min(d,0) for x,d in zip(border[0],travel)],
            [x+max(d,0) for x,d in zip(border[1],travel)]]


def envelope(u,service=False):
    by_id={k:bounds(p) for k,p in u['instances'].items()}
    bb=list(by_id.values())
    if service:
        bb.extend(bounds(s['region']) for s in u['sweeps'])
        by_id.update({k:bounds(p) for k,p in u.get('service_tools',{}).items()})
        for step in u.get('motions',[]):
            # Missing instances are reported by check_motions as failed stages.
            bb.extend(travel_bounds(by_id[k],step['travel_mm'])
                      for k in step['moving'] if k in by_id)
    return [[min(b[0][i] for b in bb) for i in range(3)],
            [max(b[1][i] for b in bb) for i in range(3)]]


def intersects(a,b):
    return all(min(a[1][i],b[1][i])-max(a[0][i],b[0][i])>1e-9 for i in range(3))


def inspect(u):
    import build123d as b
    shapes={k:native(v) for k,v in u['instances'].items()}
    bb={k:bounds(v) for k,v in u['instances'].items()}
    invalid=[k for k,s in shapes.items() if not s.is_valid or s.volume<=EPS]
    allowed=defaultdict(list)
    for c in u['contacts']:
        if not set(c['pair'])<=shapes.keys():raise ValueError(c)
        allowed[frozenset(c['pair'])].append(c['region'])
    collisions=[]
    intentional=[]
    tested=0
    for i,j in itertools.combinations(shapes,2):
        if not intersects(bb[i],bb[j]):continue
        tested+=1
        common=shapes[i] & shapes[j]
        if common is None or common.volume<=EPS:continue
        regs=allowed[frozenset((i,j))]
        if regs:
            intentional.append(dict(pair=[i,j],gross_mm3=float(common.volume)))
            common=common.cut(*(native(r) for r in regs))
        if common is not None and common.volume>EPS:
            collisions.append(dict(pair=[i,j],outside_mm3=float(common.volume)))
    checks=[]
    for sweep in u['sweeps']:
        region=sweep['region']
        sweep_shape=native(region)
        failures=[]
        for k,p in shapes.items():
            if k in sweep['removed'] or not intersects(bb[k],bounds(region)):continue
            v=intersection(p,sweep_shape)
            if v>EPS:failures.append(dict(id=k,volume_mm3=v))
        checks.append(dict(name=sweep['name'],obstacles=failures))
    net={k:dict(volume_mm3=float(p.volume),com_mm=list(p.center()),bounds_mm=bb[k]) for k,p in shapes.items()}
    bearings=test_bearings(u,shapes)
    probes={k:native(p) for k,p in u.get('service_tools',{}).items()}
    motions=check_motions(u,dict(shapes,**probes),dict(bb,**{k:bounds(v) for k,v in u.get('service_tools',{}).items()}))
    report=dict(bearings=bearings,bearing_pass=all(v['pass'] for v in bearings),
                motions=motions,motion_pass=all(v['pass'] for v in motions),station=u['id'],pair_count=len(shapes)*(len(shapes)-1)//2,native_pair_count=tested,
                solids=net,invalid=invalid,collisions=collisions,allowed= intentional,
                local_intersection_pass=not invalid and not collisions,
                service=checks,service_pass=all(not c['obstacles'] for c in checks) and all(m['pass'] for m in motions),
                fasteners_pass=all(m['pass_engagement'] for m in u['mounts']),
                bounds_mm=envelope(u),service_bounds_mm=envelope(u,True),
                physical_acceptance=False,limitations=u['limitations'])
    # Delay hierarchy attachment until all solid translations finish.
    assembly=b.Compound(children=list(shapes.values()))
    assembly.label=u['id']
    return dict(shapes=shapes,assembly=assembly,report=report)


def build_subassemblies(design):
    units={k:inspect(u) for k,u in design['stations'].items()}
    return dict(design=design,units=units)


def encode_mesh(payload):
    """Stable gzip header and JSON field order under the pinned runtime."""
    import gzip
    import io
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", filename="", mtime=0, compresslevel=6) as file:
        file.write(json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())
    return buf.getvalue()


def station_mesh(station, shapes):
    """Tessellate each mounted solid in station coordinates before glTF conversion."""
    objects = []
    for key in sorted(shapes):
        shape = shapes[key]
        record = station["instances"][key]
        bounds = shape.bounding_box()
        vertices, faces = shape.tessellate(.12, .35)
        if not vertices or not faces:
            raise ValueError("Empty mesh for " + key)
        objects.append(dict(
            id=key, role=record["role"], reference=record["reference"], source=record["source"],
            bounds_mm=[list(bounds.min), list(bounds.max)],
            vertices=[list(v) for v in vertices], triangles=[list(map(int, f)) for f in faces],
        ))
    return dict(schema_version=1, station=station["id"], units="mm", up="+Z",
                frame="station-local CAD", linear_deflection_mm=.12, angular_deflection_rad=.35,
                objects=objects)


def export_subassemblies(result,path):
    import build123d as b
    path=Path(path)
    path.mkdir(parents=True,exist_ok=False)
    def dump(p,data):p.write_text(json.dumps(data,separators=(',',':'),allow_nan=False)+'\n')
    dump(path/'design.json',result['design'])
    reports={}
    for name,unit in result['units'].items():
        u=result['design']['stations'][name]
        dest=path/name
        dest.mkdir()
        if not b.export_step(unit['assembly'],dest/'assembly.step'):raise ValueError(name)
        r=unit['report']
        loaded=b.import_step(dest/'assembly.step')
        expected=sum(s.volume for s in unit['shapes'].values())
        r['roundtrip']=dict(valid=loaded.is_valid,solid_count=len(loaded.solids()),volume_mm3=loaded.volume,
                            expected_count=len(unit['shapes']),expected_volume_mm3=expected)
        r['roundtrip_pass']=bool(loaded.is_valid and len(loaded.solids())==len(unit['shapes'])
                                 and math.isclose(loaded.volume,expected,rel_tol=1e-7))
        for k,shape in unit['shapes'].items():
            if u['instances'][k]['role'] in ('printed','board'):
                s=deepcopy(shape)
                s.parent=None
                if not b.export_step(s,dest/f'{k}.step'):raise ValueError(k)
                if u['instances'][k]['role']=='printed':
                    if not b.export_stl(s,dest/f'{k}.stl',tolerance=.12,angular_tolerance=.35):raise ValueError(k)
        mesh=station_mesh(u,unit['shapes'])
        (dest/'mesh.json.gz').write_bytes(encode_mesh(mesh))
        if not b.export_gltf(unit['assembly'],dest/'assembly.glb',binary=True,
                             linear_deflection=.12,angular_deflection=.35):raise ValueError(name)
        (dest/'plan.svg').write_text(projected_plan(u,mesh))
        dump(dest/'report.json',r)
        reports[name]={k:v for k,v in r.items() if k not in ('solids','service')}
    coverage_report=dict(result['design'].get('coverage') or {})
    if 'runtime_coverage' in result:
        coverage_report.update(result['runtime_coverage'])
    report=dict(stations=reports,coverage=coverage_report,
                station_screen_pass=bool(reports and (coverage_report or {}).get('pass') and
                    all(all(r[key] for key in ('roundtrip_pass','local_intersection_pass','service_pass','fasteners_pass','bearing_pass','motion_pass')) for r in reports.values())),
                limitations=result['design'].get('limitations',[]),physical_acceptance=False)
    dump(path/'report.json',report)
    return report


def fp_dims(fp):
    x,y,a,b=fp['bounds']
    return [a-x,b-y]


def lands_at(fp,x,y,transpose=False):
    """Place with native footprint +y mapped down in plan. Transpose for mating arrays."""
    x0,y0=fp['bounds'][:2]
    for land in fp['lands']:
        dx,dy=land['xy'][0]-x0,land['xy'][1]-y0
        yield land,[x+(dy if transpose else dx),y+(dx if transpose else dy)]


def drills(u,board,ref,fp,x,y,transpose=False,tails=2):
    pcb=u['instances'][board]
    bx,by,z=pcb['xyz']
    for i,(land,(a,b)) in enumerate(lands_at(fp,x,y,transpose)):
        if not land['drill']:continue
        d=float(land['drill'][0])
        pcb['holes'].append([a-bx,b-by,d])
        if tails>0:
            insert(u,f'{ref}-pin-{i+1}',round_at(a,b,z-tails,d*.8,tails+pcb['size'][2]),
                   source="equivalent pin envelope inside drilled land",parent=ref)


def landing(u,board,e,x,y,rules):
    pcb=u['instances'][board]
    bx,by,z=pcb['xyz']
    pcb['holes'].append([x-bx,y-by,rules['land_drill_mm']])
    u['endpoints'].append(dict(e,xyz=[x,y,z+pcb['size'][2]],land_diameter_mm=rules['land_diameter_mm'],
                               access_direction=[0,0,1],drill_mm=rules['land_drill_mm']))


    # Conductor end and underside fillet have finite extent. They are
    # deliberately outside the copper/board proxy, counted within MAT046.
    d=rules['land_diameter_mm']*.78
    rec=round_at(x,y,z-2,d,2)
    rec['union']=[round_at(d/2,d/2,2,rules['land_drill_mm']*.8,pcb['size'][2])]
    insert(u,u['id']+'-solder-'+str(len(u['endpoints'])),rec,role='solder',parent="MAT046",
           source="local deposited-solder and stripped-wire allowance, mass only from distributed ledger")


def raw_lands(ends,start):
    columns=[2,6]
    counts=[0,0]
    for e in ends:
        group=0 if e['net'] in ('PACK_THERM','CELL_N','CELL_P') else 1
        n=counts[group]
        counts[group]+=1
        yield [([9,23][group]+n%columns[group]*4),start+2+n//columns[group]*4]


def check_layout(size,rects,margin,gap):
    fails=[]
    l,w=size
    for k,(x,y,a,b) in rects.items():
        if min(x,y,l-x-a,w-y-b)<margin-EPS:fails.append([k,"edge or mounting perimeter"])
    for (i,(x,y,a,b)),(j,(p,q,c,d)) in itertools.combinations(rects.items(),2):
        if max(p-x-a,x-p-c,q-y-b,y-q-d)<gap-EPS:fails.append([i,j])
    return fails


def equipment(name,group,width,parts,lib,ends,rules,provisional):
    u=station(name,group)
    sizes={}
    details={}
    for k,p in parts.items():
        f=p['footprint']
        extra=rules['thermal_extra_per_side_mm'] if re.search(rules['thermal_regex'],k+' '+f) else 0
        if f:
            a,b=fp_dims(lib[f])
            h=next((v for key,v in rules['body_height_mm'].items() if key in f),rules['body_height_mm']['default'])
        else:a,b,h=provisional[k]
        sizes[k]=[a+2*extra,b+2*extra]
        details[k]=[a,b,h,extra]
    margin=rules['mount_keepin_mm']
    gap=rules['gap_mm']
    size,xy=shelf(sizes,width,margin,gap)
    pitch=rules['termination_pitch_mm']
    cols=max(1,int((size[0]-2*margin)/pitch))
    start=size[1]-margin+rules['route_aisle_mm']
    if ends:size[1]+=rules['route_aisle_mm']+math.ceil(len(ends)/cols)*pitch
    mount(u,name,size,corners(*size))
    rects={k:[*xy[k],*sizes[k]] for k in xy}
    for k,(a,b,h,extra) in details.items():
        f=parts[k]['footprint']
        x,y=[v+extra for v in xy[k]]
        add(u,k,[x,y,10],[a,b,h],reference=k,footprint=f,thermal_extra_mm=extra,
            source="archived footprint extents with assumed height" if f else ASSUMED)
        if f:drills(u,name,k,lib[f],x,y)
        contact(u,name,k,[x,y,9.99],[a,b,.02],"soldered body at board face")
        if k.startswith(('F','SW','J')):
            access(u,k+' service',[x,y,10+h],[a,b,22],operation='axial tool or plug approach, isolated cassette')
    positions=[(margin+(i%cols+.5)*pitch,start+(i//cols+.5)*pitch) for i in range(len(ends))]
    if name=='PCB2':
        positions=list(raw_lands(ends,start))
        # Fin passes through a copper-free slot with 1.1 mm clearance
        # on both faces. No fastener crosses the raw termination region.
        u['instances'][name+'-tray']['union'].append(primitive([26,start+2,3],[2,8,16]))
        u['instances'][name]['cuts']=[primitive([15.9,start-1.1,-.1],[4.2,10.2,1.8])]
        u['interfaces'].append(dict(name="raw terminal insulation",barrier_x_mm=[17,19],raw_nets=["PACK_THERM","CELL_N","CELL_P"],
                                    scope="local lands, copper-free slot. Remote trace routing remains unresolved."))
    for i,(e,(x,y)) in enumerate(zip(ends,positions)):
        landing(u,name,e,x,y,rules)
        d=rules['land_diameter_mm']
        rects['wire'+str(i)]=[x-d/2,y-d/2,d,d]
    fails=check_layout(size,rects,margin,gap)
    u['layout']=dict(size_mm=size,reservations=rects,failures=fails,capacity_pass=not fails,
                     routed=False,thermal_qualified=False,margin_mm=margin,gap_mm=gap)
    return u


def assignments(parts):
    byref={'J1105':'PCB2','J1301':'PCB9','J1302':'PCB9','J1410':'PCB11','J1411':'PCB11'}
    result={}
    for ref,p in parts.items():
        if ref in byref:result[ref]=byref[ref]
        elif ref.startswith('PCB'):result[ref]=ref
        else:
            st=p.get('physical_station') or ''
            st={'BANK':'PCB8','BANK_SENSOR':'PCB7','SPLIT':'PCB10'}.get(st,st)
            if st.startswith('PCB'):result[ref]=st
    return result


def inputs(root):
    root=Path(root)
    load=lambda f:json.loads((root/f).read_text())
    config=load(CFG/'assemblies.json')
    selection=load(CFG/'selection.json')
    baseline=load(SRC/'baseline-harness-bom.json')
    model=load('configs/interconnect/model.json')
    in_bom={p['reference'] for p in baseline}
    parts={p['reference']:p for p in model['components'] if p['reference'] in in_bom}
    with (root/CUTS).open() as f:wires=list(csv.DictReader(f))
    assigned=assignments(parts)
    ends=terminations(wires,assigned)
    lib=library(root)
    return config,selection,baseline,parts,wires,assigned,ends,lib


def tower(u,key,x,y,top,seat,base_name=None):
    """Integral upright with a side-inserted hex nut in a horizontal slot."""
    base=u['instances'][base_name or u['id']+'-tray']
    bx,by,bz=base['xyz']
    a,b=x-bx,y-by
    base.setdefault('union',[]).append(primitive([a-4,b-4,3],[8,8,top-bz-3]))
    n=seat-9
    if n+2>top-1: raise ValueError("insufficient wall above nut")
    base.setdefault('cuts',[]).extend([round_at(a,b,seat-bz-11,3.6,12),
                                        primitive([a-4.1,b-2.6,n-bz-.3],[7.2,5.2,2.3])])
    return bolt(u,x,y,seat,n,key)


def bridge(u,key,x,width,w,top,base_name=None):
    """Captive crossbar bearing only on indicated bearing surfaces."""
    base=u['instances'][base_name or u['id']+'-tray']
    bx,by,_=base['xyz']
    # extend base footprint beneath towers
    for y in [-5,w+5]:
        base.setdefault('union',[]).append(primitive([x-4-bx,y-4-by,0],[8,8,3]))
    plate=add(u,key,[x-width/2,-9,top],[width,w+18,3],role='printed',holes=[])
    screws=[]
    for i,y in enumerate([-5,w+5]):
        plate['holes'].append([width/2,9+y,3.6])
        s,n=tower(u,key+str(i),x,y,top,top+3,base['id'])
        screws.append(s)
    return plate,screws


def attach_ends(u,ends,fn):
    for i,e in enumerate(ends):
        xyz,direction=fn(e['pin'],i)
        u['endpoints'].append(dict(e,xyz=xyz,access_direction=direction))


def numbered(u,k,fp,ends,x,y,transpose):
    by_pin={pad['number']:(pad,a,b) for pad,(a,b) in lands_at(fp,x,y,transpose)}
    for e in ends:
        pad,a,b=by_pin[e['pin'].split('.')[1]]
        landing(u,k,e,a,b,dict(land_drill_mm=float(pad['drill'][0]),land_diameter_mm=pad['size'][0]))


def pi(fps,ends,power,rules):
    u=station("PCB9","compute")
    mount(u,"MOD3",[65,30],corners(65,30,d=2.75),source="RP-008358-DS-1 XY and centres; bore 2.75 and thickness 1.6 assumed")
    # 2x20 2.54 pitch, centered at (32.5,26.5). Male pins enter
    # the socket. The underside shanks and the 12.19 REF tails are explicit.
    male=2.64
    socket=11.25
    z=10+male+socket
    add(u,"J1302",[32.5-51.3/2,26.5-5.28/2,10],[51.3,5.28,male],reference="J1302",role="connector",source="Harwin M20-976 maximum body")
    add(u,"J1301",[32.5-51.76/2,26.5-5.2/2,10+male],[51.76,5.2,socket],reference="J1301",role="connector",source="Harwin M20-610 maximum housing")
    board=add(u,"PCB9",[-9,21.5,z],[83,21,1.6],reference="PCB9",role="board",holes=[])
    tail=23.44-10.85
    for i in range(40):
        x=32.5+(i//2-9.5)*2.54
        y=26.5+(-1 if i%2==0 else 1)*1.27
        u["instances"]["MOD3"]["holes"].append([x,y,1.0])
        board["holes"].append([x+9,y-21.5,1.0])
        add(u,f"J1302-shank{i+1}",[x-.32,y-.32,10-3.35],[.64,.64,3.35],parent="J1302")
        key=f"J1302-mate{i+1}"
        add(u,key,[x-.32,y-.32,10+male],[.64,.64,6.05],parent="J1302")
        contact(u,key,"J1301",[x-.32,y-.32,10+male],[.64,.64,6.05],"male insertion in allocated socket cavity, supplier limit 6.50")
        add(u,f"J1301-tail{i+1}",[x-.32,y-.32,z],[.64,.64,tail],parent="J1301",
            source="12.19 REF, bounding length from independent housing and overall tolerances")
    for i,e in enumerate(ends):landing(u,"PCB9",e,16+i*4,38,rules)
    guard=add(u,'tail-shroud',[-9,21.5,z+1.6],[83,10,3],role='printed',cuts=[primitive([12,1.5,-.1],[59,7,3.2])],
              union=[primitive([12,0,3],[59,1.5,10]),primitive([12,8.5,3],[59,1.5,10]),primitive([12,0,13],[59,10,1.5])],holes=[])
    # Enclose the ends of the terminal tunnel.
    for a in [10.5,71]:guard["union"].append(primitive([a,0,3],[1.5,10,11.5]))
    removable=["PCB9","tail-shroud","J1301"]+[f"J1301-tail{i+1}" for i in range(40)]
    for i,x in enumerate([-5,70]):
        s,_=tower(u,"fanout"+str(i),x,26.5,z,z+4.6)
        removable.append(s)
        for p,d in [(board,2.9),(guard,3.6)]:p['holes'].append([x+9,5,d])
    for sweep in u["sweeps"][:4]:
        sweep["removed"]=removable.copy()
        sweep["operation"]="remove fanout and shroud before Pi screws"
    add(u,"pi-soc",[19,8,10],[31,13,5],parent="MOD3")
    add(u,"sd-holder",[0,8,10],[15,14,2.7],parent="MOD3")
    add(u,"SD1",[-2,9,10.5],[15,11,1],reference="SD1")
    contact(u,"sd-holder","SD1",[0,9,10.5],[13,11,1],"inserted card inside socket")
    access(u,"microSD",[-20,9,10.5],[18,11,1],operation="card withdrawal")
    add(u,"mini-HDMI",[6.9,-1,10],[11,8,4],parent="MOD3")
    for key,x in [("J1403",41.4),("pi-power-port",54)]:
        add(u,key,[x-4,-1,10],[8,6,3.2],reference=key if key=="J1403" else None,parent="MOD3",role="connector")
    add(u,"J1303",[49,-17,10],[10,16,5],reference="J1303",role="connector")
    access(u,"power unplug",[49,-37,10],[10,20,5])
    attach_ends(u,power,lambda pin,i:([53+i*2,-17,12],[0,-1,0]))
    add(u,"CSI-port",[61,6,10],[4,18,4],parent="MOD3",role="connector")
    access(u,"CSI latch",[65,6,10],[20,15,6])
    u['interfaces'].append(dict(name="W1301",xyz=[65,15,12],access_direction=[1,0,0],length_mm=500))
    motion(u,"unplug Pi power",["J1303"],[0,-24,0])
    motion(u,"remove tail guard",["tail-shroud"],[0,0,22],["fanout0-screw","fanout1-screw"],["unplug Pi power"])
    fanout=[k for k in u["instances"] if k=="PCB9" or k.startswith(("J1301","PCB9-solder"))]
    motion(u,"lift Pi fanout",fanout,[0,0,20],prereq=["remove tail guard"],
           allowed=[["J1301",f"J1302-mate{i+1}"] for i in range(40)])
    # Virtual tool exists for this operation only, not an installed accessory.
    u['service_tools']={'USB-service-plug':primitive([36.4,-17,10],[10,16,5])}
    motion(u,"withdraw service plug",["USB-service-plug"],[0,-22,0],prereq=["lift Pi fanout"])
    access(u,"J1403 USB service",[36.4,-39,10],[10,38,5],['J1303'],operation="isolated Pi, after removing PWR IN, CSI and fanout")
    access(u,"thermal headroom",[19,8,15],[31,13,5])
    u['layout']=dict(size_mm=board['size'][:2],header_footprints={k:fps[k]['bounds'] for k in ('J1301','J1302')},
                      pitch_mm=2.54,tail_max_mm=tail,routed=False)
    u['limitations'].append("Pi mounting bore and socket heights assumed except Harwin. Fanout support heights depend on actual seated connector stack. Finish with fitted shims. CSI and card withdrawal checked in isolation.")
    return u


def esp(fps,ends):
    u=station("PCB11","control")
    mount(u,"PCB11",[68,47],corners(68,47))
    # First header 1.27 mm from antenna end, last 8.13 mm from USB end.
    board=add(u,"MOD1",[6.86,8,21.4],[62.74,25.4,1.6],reference="MOD1",role="board",
              source="Espressif v1.1 20220429 nominal XY, board thickness assumed")
    for key,y in [("J1410",9.27),("J1411",32.13)]:
        add(u,key,[6.07,y-1.55,10],[57.2,3.1,8.8],reference=key,role="connector",
            source="Samtec SSW drawing 56.39±.25 x2.41 REF x8.51±.13, additional bow/flash allowance")
        add(u,key+"-male",[6.17,y-1.27,18.8],[57,2.54,2.6],parent="MOD1")
        for i in range(22):
            x=8.13+i*2.54
            u['instances']['PCB11']['holes'].append([x,y,1.0])
            add(u,key+f"-pin{i}",[x-.32,y-.32,7.23],[.64,.64,2.77],parent=key)
            pin=f"MOD1-mate-{key}-{i}"
            add(u,pin,[x-.32,y-.32,13],[.64,.64,5.8],parent="MOD1",socket=key)
            contact(u,pin,key,[x-.32,y-.32,13],[.64,.64,5.8],"ESP header engagement, assumed insertion length")
    # 42 lands run alongside the ESP, not under the radio or its mating pins.
    numbered(u,"PCB11",fps['PCB11'],ends,10,35,True)
    add(u,"antenna",[-1.14,12,23],[8,18,3],parent="MOD1")
    add(u,"RF-module",[6.86,12,23],[20,18,4],parent="MOD1")
    add(u,"esp-logic",[28,13,23],[20,14,4],parent="MOD1")
    for i,key in enumerate(["J1401","J1402"]):
        y=11+i*11
        add(u,key,[63.8,y,23],[7.5,8,4],reference=key,role='connector')
        access(u,key+" unplug",[71.3,y,23],[25,8,5],operation="isolated service after detaching ESP")
    for y in [9,28]:
        add(u,"button"+str(y),[47,y,23],[5,4,4],parent="MOD1")
        access(u,"button"+str(y),[47,y,27],[5,4,14])
    plate,screws=bridge(u,'esp-retainer',61,8,47,29)
    for sweep in u['sweeps'][:4]:
        sweep['removed']=['esp-retainer',*screws]
        sweep['operation']='unclamp ESP before removing base screws'
    # Foam pads press header-backed edges, leaving space above the logic.
    for y in [8,31.4]:
        add(u,'esp-pad'+str(y),[59,y,23],[4,2,6],role='padding')
    motion(u,"remove ESP bridge",['esp-retainer','esp-pad8','esp-pad31.4'],[0,0,21],screws)
    esp_parts=[k for k,v in u['instances'].items() if v.get('parent')=='MOD1' or k in ('MOD1','J1401','J1402')]
    mates=[[k,v['socket']] for k,v in u['instances'].items() if 'socket' in v]
    motion(u,'lift ESP',esp_parts,[0,0,19],prereq=['remove ESP bridge'],allowed=mates)
    access(u,"antenna in air",[-16.14,0,21.4],[15,42,15])
    u['layout']=dict(size_mm=[68,47],lead_footprint=fps['PCB11']['bounds'],routed=False,
                     antenna_keepout="No copper/metal under antenna extension, ensure 15 mm outside at integration")
    u['limitations'].append("Antenna extension, module/header seat, bow, USB and button heights, component coordinates and RF clearance are envelopes. Copper-free region required on module end. Verify delivered v1.1 geometry.")
    return u


def gnss(source,ends):
    u=station("GNSS","control")
    axes=[[*r['xy_mm'],r['drill_mm']] for r in source['mounting_holes']]
    mount(u,"MOD2",source['board_nominal_xy_mm'],axes,source="SparkFun GPS-18037 native Eagle v1.0")
    p=u['instances']['MOD2']
    p['cuts']=[primitive([36.576,10.922,-.1],[1.6,8.636,1.8])]
    add(u,"J1201",[36.576,11,6],[7.62,8.48,8.5],reference="J1201",role="connector",
        source="Eagle notch and approximate SMA extent, Z assumed")
    add(u,"SMA-lands",[29,11,10],[7.576,8.48,3],parent="J1201")
    add(u,"receiver",[13,9,10],[14,13,4],parent="MOD2")
    for y in [0,24.48]:add(u,"Qwiic"+str(y),[6,y,10],[8,6,5],parent="MOD2")
    access(u,"SMA withdrawal",[44.196,9.24,4],[25,12,12])
    u['interfaces'].append(dict(name="W1201",xyz=[44.196,15.24,10],access_direction=[1,0,0],length_mm=200))
    positions={"3V3":[1.27,21.59],"G":[22.86,29.21],"TX":[1.27,16.51],"RX":[1.27,13.97],"PPS":[1.27,11.43]}
    def get(pin,i):
        name=pin.split('.')[1]
        x,y=positions[name]
        if name=="G":positions["G"]=[29.21,1.27]
        p['holes'].append([x,y,1.0])
        return [x,y,10],[0,0,1]
    attach_ends(u,ends,get)
    u['limitations'].append("J5 signal pins and two G pads J3.1/J1.6 from Eagle. Connector vertical profiles and head clearance remain assumed.")
    return u


def bank(fps,ends,therm,rules):
    u=station("PCB8","reserve")
    mount(u,"PCB8",[96,54],corners(96,54))
    pcb=u['instances']['PCB8']
    bed=add(u,'cell-bed',[7,7,10],[56,28,2],role='printed',holes=[])
    low=add(u,'lower-collar',[7,7,12],[56,28,5],role='printed',holes=[])
    high=add(u,'upper-collar',[7,7,39],[56,28,6.5],role='printed',holes=[],cuts=[],union=[])
    # Integral bed with collar below, cheek rails at sides keep them located.
    for i in range(8):
        x,y=14+(i%4)*14,14+(i//4)*14
        ref='C'+str(301+i)
        insert(u,ref,round_at(x,y,12,10.5,31.5),role='cell',reference=ref,source="Eaton HV1030 diameter and height maxima")
        low['holes'].append([x-7,y-7,11.5])
        high['cuts'].append(round_at(x-7,y-7,-.1,11.5,4.6))
        high['holes'].append([x-7,y-7,8.8])
        contact(u,'upper-collar',ref,[x-5.25,y-5.25,43.49],[10.5,10.5,.02],"bearing rim outboard of central vent aperture")
        for sign in [-1,1]:
            a=x+2.5*sign
            pcb['holes'].append([a,y,1.0])
            bed['holes'].append([a-7,y-7,1.9])
            insert(u,ref+'lead'+str(sign),round_at(a,y,6.4,.7,5.6),parent=ref)
        access(u,ref+' vent',[x-3,y-3,45.5],[6,6,8])
    # Side tongues fasten the collar stack positively, away from terminals.
    # Bed and lower collar are a single joined part captured by outer cheeks.
    del u['instances']['lower-collar']
    bed['union']=[primitive([0,0,2],[56,28,5],holes=low['holes'])]
    for i,x in enumerate([11,59]):
        for j,y in enumerate([-5,59]):
            base=u['instances']['PCB8-tray']
            base['union'].append(primitive([x+5,y-2,0],[8,8,3]))
            tower(u,f"bank-cap{i}{j}",x,y,42.5,45.5)
            y0,y1=(-9,7) if j==0 else (35,63)
            tab=primitive([x-11,y0-7,3.5],[8,y1-y0,3],holes=[[4,y-y0,3.6]])
            high['union'].append(tab)
    for y in (5,35):
        # Cheeks capture the lower holder and top cap as one assembly.
        high['union'].append(primitive([0,y-7,-29],[56,2,32.5]))
    for x in (5,63):
        high['union'].append(primitive([x-7,0,-29],[2,28,32.5]))
    # Foam liners take up body tolerance. Individual rings are removable.
    for i in range(8):
        x,y=14+(i%4)*14,14+(i//4)*14
        insert(u,f"cell-sleeve{i}",round_at(x,y,12,11.5,5),holes=[[5.75,5.75,10.5]],role="padding")
    high['cuts'].append(primitive([28-7-4.25,-2.1,20-39-.25],[8.5,2.2,6.9]))
    thermistor_pod(u,"TH301",28,8.75,22,"C302",therm)
    motion(u,'lift bank collar',['upper-collar'],[0,0,40],
           [f'bank-cap{i}{j}-screw' for i in range(2) for j in range(2)],
           prereq=['TH301 pod withdrawal'])
    for i,ref in enumerate(['R310','R311','R312','R501','R503','R506']):
        a,b=fp_dims(fps[ref])
        add(u,ref,[69+(i//3)*14,9+(i%3)*10,10],[a,b,3],reference=ref,thermal_extra_mm=1.5)
    for i,e in enumerate(ends):landing(u,'PCB8',e,16+i*4,47,rules)
    # Three independent 80 mm strips on dielectric backing under PCB8.
    film=add(u,'MECH9',[8,10,3],[80,29,.5],reference='MECH9',role='insulator')
    for i,y in enumerate([12,22,32]):
        add(u,'bus'+str(i),[8,y,3.5],[80,5,.5],reference='MECH10',role='bus',
            source='released MECH10 C110 strip stock, 80 × 5 × 0.5 mm')
    guard=add(u,'bus-shield',[7,9,3],[82,31,2.5],role='printed',cuts=[primitive([1,1,-.1],[80,29,.6])])
    for y in (12,22,32):
        guard['cuts'].append(primitive([1,y-9,.5],[80,5,.5]))
        for x in (14,81):guard['cuts'].append(round_at(x-7,y-9+2.5,1,2.5,1.6))
    guard['union']=[primitive([0,0,2.5],[1,31,2.9]),primitive([81,0,2.5],[1,31,2.9])]
    tray=u['instances']['PCB8-tray']
    for x,y,a,b in [(6,9,1,31),(89,9,1,31),(7,8,82,1),(7,40,82,1)]:
        tray['union'].append(primitive([x+9,y+2,3],[a,b,2.5]))
    u['layout']=dict(size_mm=[96,54],cell_pitch_mm=14,terminal_pitch_mm=5,routed=False,
                     bus_taps="insulated shield ports, tab routing to PCB unresolved")
    u['limitations'].append("8.8 mm central vent aperture and 8 mm above cap. Supplier vent scoring location, axial load, body sleeve fit, insulated feedthrough and finished bus-to-land paths unresolved.")
    return u


def splitter(fps,ends):
    u=station("PCB10","drive")
    mount(u,"PCB10",[32,26],corners(32,26))
    for ref,x in [('J1116',8),('J1117',20)]:
        a,b=fp_dims(fps[ref])
        add(u,ref,[x,7,10],[a,b,10],reference=ref,role='connector')
        drills(u,'PCB10',ref,fps[ref],x,7)
        name=ref+'-mate'
        parent="W1115" if ref=='J1116' else "J1118"
        add(u,name,[x-.23,6.8,13],[4,9,14],reference=parent,role="connector")
        contact(u,name,ref,[x,7,13],[a,b,7],"JR plug cavity encloses header pins")
        access(u,name+' withdrawal',[x-.23,6.8,27],[4,9,20])
        u["interfaces"].append(dict(name=parent,xyz=[x+1.77,11.3,27],access_direction=[0,0,1]))
    numbered(u,"PCB10",fps['PCB10'],ends,13,18,False)
    u['layout']=dict(size_mm=[32,26],lead_footprint=fps['PCB10']['bounds'],routed=False)
    return u


def carrier(name,group,l,w):
    u=station(name,group)
    p=add(u,name+'-tray',[-9,-2,0],[l+18,w+4,3],role="printed",union=[],cuts=[])
    for x in (-5,l+5):
        p['cuts'].append(round_at(x+9,w/2+2,-.1,4.2,3.2))
        u['interfaces'].append(dict(name="frame mount",axis_mm=[x,w/2],bore_mm=4.2,seat_mm=3))
    return u


def walls(u,l,w,h):
    tray=u['instances'][u['id']+'-tray']
    # Short shoulders at both ends locate longitudinally below lead exits.
    for x,y,a,b,c in [(-2,0,2,w,2),(l,0,2,w,2),(0,-2,l,2,h),(0,w,l,2,h)]:
        tray["union"].append(primitive([x+9,y+2,3],[a,b,c]))


def junction(name,second,group,half,ends):
    l,w,h=half
    u=carrier(name,group,2*l,w)
    walls(u,2*l,w,3)
    # Removable bridge across the two bodies. Withdrawal after lifting pair.
    ret,s=bridge(u,name+'-clip',l,8,w,3+h)
    for i,k in enumerate((name,second)):
        add(u,k,[i*l,0,3],half,reference=k,role="connector")
        direction=-1 if i==0 else 1
        x=0 if i==0 else 2*l
        def endpoint(pin,j):
            n=pin.split('.')[1]
            col=int(n)-1 if n.isdigit() else j
            return [x,w/2-1.5+(col%2)*3,h/2+1.5+(col//2)*3],[direction,0,0]
        attach_ends(u,ends[k],endpoint)
    access(u,name+' pair extraction',[0,0,3],[l*2,w,h+22],[ret['id'],*s,name,second],
           'remove bridge, lift mated pair above shoulder, separate out of cassette')
    access(u,name+' unplug',[-20,0,h+25],[l*2+40,w,h], [ret['id'],*s],"separate raised pair")
    u['limitations'].append("Mated plug split datum, actual latch, crimp cavity orientation and mate dimensions require confirmation. Inspect wire bend relief and service slack during integration.")
    return u


def panel(name,group,l,w,hole):
    u=station(name,group)
    p=add(u,name+'-panel',[-l/2,-w/2,0],[l,w,2],role='printed',holes=[[l/2,w/2,hole]])
    for x in [-l/2+4,l/2-4]:
        p['holes'].append([x+l/2,w/2,4.2])
        u['interfaces'].append(dict(name="frame mount",axis_mm=[x,0],bore_mm=4.2,seat_mm=2))
    return u


def stop(ends):
    u=panel('stop','service',60,45,22.5)
    u['instances']['stop-panel']['cuts']=[primitive([28.35,32.5,-.1],[3.3,3.05,2.2])]
    u['interfaces'].append(dict(name='A22E keyed opening',diameter_mm=22.5,width_mm=3.3,overall_mm=24.3,finish='22.3–22.7 bore, 3.2–3.4 slot, 24.1–24.5 overall, inspect supplied ring against key'))
    # Panel front z2. Catalog depth references the panel surface.
    insert(u,'SW701',round_at(0,0,2,40.8,32.8),reference='SW701',source="A22E-M separated contact assembly envelope")
    insert(u,'stop-neck',round_at(0,0,-5,22,7),parent='SW701')
    insert(u,'stop-lockring',round_at(0,0,-5,30,5),union=[primitive([13.5,26,5],[3,1.8,1.5])],holes=[[15,15,22]],parent='SW701')
    add(u,'stop-latch',[-17.4,-17.4,-22],[34.8,34.8,17],parent='SW701')
    for ref,side,k in [('SW701',-1,'A22-01'),('SW704',1,'SW704')]:
        x=side*8
        add(u,k,[x-6,-17.4,-53.5],[12,34.8,31.5],reference='SW704' if side>0 else None,parent='SW701' if side<0 else None)
        attach_ends(u,ends[ref],lambda pin,i:([x,(-1 if pin.endswith("1") else 1)*11,-53.5],[0,0,-1]))
        for y in (-11,11):access(u,k+str(y)+' terminal driver',[x-3,y-3,-83.5],[6,6,30])
    access(u,'actuator reach',[-22,-22,34.8],[44,44,35])
    u['limitations'].append("Panel lock hardware, antirotation key, terminal coordinates and individual block seating provisional. Panel to rear 54.7+0.8 and front 32+0.8. Treat separately from one-piece suffix.")
    return u


def switch(ends):
    u=panel('pv-switch','service',32,25,6.35)
    u['instances']['pv-switch-panel']['holes'].append([9.9,12.5,2.39])
    add(u,'SW1101',[-6.75,-6,-11.5],[13.5,12,9.5],reference='SW1101',
        source="C&K 7201SYZQE 12.7 × 11.43 × 8.89 nominal, design envelope")
    for x in [-2.5,2.5]:
        for y in [-4,0,4]:
            add(u,f'pv-lug-{x}-{y}',[x-.6,y-.8,-15.44],[1.2,1.6,3.94],parent='SW1101')
    insert(u,'pv-neck',round_at(0,0,-2,6.35,8.89),parent='SW1101',source="Y bushing 1/4-40 UNS-2A")
    for i,z in enumerate([-2,2.5]):
        insert(u,'pv-nut'+str(i),round_at(0,0,z,11,1.5,'hex'),holes=[[5.5,5.5,6.35]],parent='SW1101',
               source="included 1/4-40 UNS nut, assumed envelope")
    insert(u,'pv-lockwasher',round_at(0,0,2,11,.5),holes=[[5.5,5.5,6.35]],parent='SW1101')
    insert(u,'pv-lockring',round_at(0,0,-.5,14,.5),holes=[[7,7,6.35]],
           union=[round_at(.9,7,.5,1.6,1.2)],parent='SW1101')
    insert(u,'pv-lever',round_at(0,0,6.89,2.92,10.67),parent='SW1101')
    attach_ends(u,ends,lambda pin,i:([-2.5,0,-15.44],[0,0,-1]))
    u["interfaces"].append(dict(name="J1102",xyz=[-2.5,-4,-15.44],access_direction=[0,0,-1]))
    access(u,'toggle actuation',[-10,-7,6.89],[20,14,23],['pv-lever'])
    u['limitations'].append("C&K 7000 p6 1/4 inch panel bore 6.35 with 2.39 locking-ring hole at 6.10 pitch. Finish to part, verify bushing clearance, accessory thickness and lever travel. Access envelope bounds 25 degree tilt.")
    return u


def crimps(u,housing,ref,count,reverse):
    h=u['instances'][housing]
    l,w,t=h['size']
    # Use actual populated cavity numbers from the cut schedule, including
    # sparse pairs. Leave unused cavity positions empty.
    pins=sorted({int(e['pin'].split('.')[1]) for e in u['endpoints'] if e['pin'].startswith(housing+'.')})
    if not pins:pins=list(range(1,count+1))
    if len(pins)!=count:raise ValueError((housing,pins,count))
    for n in pins:
        y=w/2-1.5+((n-1)%2)*3
        z=t/2+1.5+((n-1)//2)*3
        x=h['xyz'][0]+(0 if reverse else l-10)
        k=ref+'-'+str(n)
        r=add(u,k,[x,y-.7,z-.7],[10,1.4,1.4],reference=ref,role='contact',parent=housing,cavity=n)
        contact(u,housing,k,r['xyz'],r['size'],"populated contact in named housing cavity")
        for sweep in u['sweeps']:
            if housing in sweep['removed']:sweep['removed'].append(k)


def crosswalk(baseline,units):
    placed=defaultdict(list)
    for station_id,u in units.items():
        for k,p in u['instances'].items():
            if p['reference']:placed[p['reference']].append([station_id,k])
    replacements={
        'MECH6':'new Accu cassette fastener schedule',
        'MECH7':'integral PETG bosses and captive nuts',
        'MECH8':'positive pack bridges and bolted cell holder',
        'MECH14':'screw-locked individual connector carriers'}
    deferred={'PV1','J1102','AE1','W1201','MOD4','W1301','MECH1','MECH2','MECH3','MECH4','MECH5',
              'MECH11','MECH13','MECH16','MECH17','MECH18','MECH19','W1820','W1824'}
    out={}
    for item in baseline:
        ref=item['reference']
        if ref in out:raise ValueError("duplicate "+ref)
        parent=item.get('included_in')
        instances=sorted(placed[ref])
        status='unresolved'
        if instances:status='native'
        elif parent:status='included-child'
        elif ref in replacements:status='replaced'
        elif ref in deferred or ref.startswith(('W15','W16')):status='049-integration'
        elif ref=='MAT046':status='distributed-solder'
        out[ref]=dict(status=status,baseline_mpn=item['mpn'],quantity=item['quantity'],
                      included_in=parent,instances=instances)
        if ref in replacements:out[ref]['replacement']=replacements[ref]
        if ref=='BT1':out[ref]['replacement']='GEA352S60X6GT'
        if ref.startswith('PCB'):out[ref]['replacement']='R2-B-'+ref
        if ref=='W1115':out[ref]['boundary']='receiver mate at PCB10 only, cable route in 049'
    return out


def local_cases(cfg,selection,baseline,parts,wires,assigned,ends,lib,gnss_src):
    r=cfg["layout"]
    provisional=cfg['provisional_mm']
    outside=terminations(wires,{k:k for k in parts if k not in assigned})
    fp={k:lib[p['footprint']] for k,p in parts.items() if p['footprint']}
    units={}
    for i in range(1,8):
        k='PCB'+str(i)
        group,width=cfg['stations'][k]
        members={j:parts[j] for j,board in assigned.items() if board==k and j!=k}
        units[k]=equipment(k,group,width,members,lib,ends[k],r,provisional)
    regulator(units['PCB6'])
    units['PCB6']['layout']['capacity_pass'] &= regulator_audit(units['PCB6'])['pass']
    for ref,h in [('L401',4),('L601',2.1)]:
        units[assigned[ref]]['instances'][ref]['supplier_max_height_mm']=h
    units['PCB8']=bank(fp,ends['PCB8'],outside['TH301'],r)
    units['PCB9']=pi(fp,ends['PCB9'],outside['J1303'],r)
    units['PCB10']=splitter(fp,ends['PCB10'])
    units['PCB11']=esp(fp,ends['PCB11'])
    for name in ('PCB8','PCB9','PCB10','PCB11'):
        units[name]['layout'].update(special_layout(units[name],fp))
    units['GNSS']=gnss(gnss_src,outside['MOD2'])
    units['ESC']=esc(outside,provisional['ESC1'])
    units['stop']=stop(outside)
    units['pv-switch']=switch(outside['SW1101'])
    battery=selection['battery']['manufacturer_specification']
    u=cradle(battery['nominal_body_lwh_mm'],battery['body_tolerance_plus_minus_lwh_mm'])
    units["battery"]=u
    pad_sensor(u,"TH101",17,outside['TH101'])
    pad_sensor(u,"TH201",48,outside['TH201'])
    for name,y,n in [("factory-main",15,battery['main_factory_lead_length_mm']),
                      ("factory-balance",29,battery['balance_factory_lead_length_mm'])]:
        u['interfaces'].append(dict(name=name,xyz=[5,y,18],access_direction=[-1,0,0],
                                    length_mm=n,source="length manufacturer, exit assumption"))
    plug=junction("J1103","J1104","battery-cradle",[19,17,10],outside)
    plug['interfaces'].append(dict(name='factory-main',xyz=[0,8.5,8],access_direction=[-1,0,0],length_mm=120))
    units['J1103']=plug
    v=units['PCB2']
    p=v['instances']['J1105']
    a,b,h=p['size']
    x,y,z=p['xyz']
    add(v,'factory-balance',[x,y,z+h],[a,b,8],parent='BT1',role='connector')
    for s in v['sweeps']:
        if s['name']=='J1105 service':s['removed'].append('factory-balance')
    v['interfaces'].append(dict(name='factory-balance',xyz=[x+a/2,y+b/2,z+h+8],access_direction=[0,0,1],length_mm=65))
    v['limitations'].append("G-Tech 3P mating to J1105 is provisional. Copper-free mounting rings, insulating tray, dedicated raw leads. CELL_N to GND and metal clearances need routed design.")
    for i in range(14):
        a='J'+str(1500+3*i)
        b='J'+str(1501+3*i)
        v=microfit(a,b,"harness-spine" if i<13 else "isolated-pack-sense",outside)
        for j,k in enumerate((a,b)):
            ref='CR'+str(1500+2*i+j)
            micro_crimps(v,k,ref,int(parts[ref]['quantity']),bool(j))
        units[a]=v
    return units


def wirepoints(units):
    index={}
    for k,u in units.items():
        for e in u['endpoints']:
            key=(e['segment_id'],e['end'])
            if key in index:raise ValueError("duplicate endpoint "+str(key))
            index[key]=dict(station=k,xyz=e['xyz'],direction=e['access_direction'], internal_cut_allowance_mm=e.get('internal_cut_allowance_mm',0))
    return index


def schedule(units,observations):
    stock=Counter()
    customs=[]
    details={s['mpn']:s for s in observations['records']}
    for name,u in units.items():
        for k,p in u['instances'].items():
            if p['role']=='fastener':
                stock[p['mpn']]+=1
                p['source']='mechanical-followup-observations.json'
            if p['role'] in ('board','printed','padding','bus','insulator') and k not in ['MOD1','MOD2','MOD3']:
                customs.append(dict(station=name,id=k,revision="R2-B",role=p['role'],count=1,geometry=f"stations/{name}/instances/{k}",
                                    material=dict(board="FR4",printed="Prusament PETG",padding="insulating foam",bus="C110",insulator="insulating sheet")[p['role']]))
    return dict(custom=customs,hardware=[dict(details[k],quantity=v) for k,v in stock.items()],
                material=details['Prusament PETG'])


def design(root,case='nominal-selected'):
    """Stage 051 selects one maximum-pack, nominal-print station study.

    049 adverse cases insert replacement bodies into these fixed trays.
    The cavity design itself must stay invariant across integration cases.
    """
    if case!='nominal-selected':raise ValueError("051 case unknown: "+case)
    root=Path(root)
    data=inputs(root)
    cfg,selection,baseline,parts,wires,assigned,ends,lib=data
    load=lambda path:json.loads((root/SRC/path).read_text())
    units=local_cases(*data,load("sparkfun-native-mechanical-evidence.json"))
    ledger=crosswalk(baseline,units)
    stock=schedule(units,load('mechanical-followup-observations.json'))
    stock['finishing']=cfg['finishing']
    stock['nut_fit']=nut_fit(5.2,.05,.5,4.82,5)
    index=wirepoints(units)
    missing=[]
    cable=[]
    for w in wires:
        endpoints={t:index.get((w['segment_id'],t)) for t in ('from_pin','to_pin')}
        cable.append(dict(w,local_endpoints=endpoints))
        for t,p in endpoints.items():
            if p is None:missing.append(dict(segment_id=w['segment_id'],pin=w[t]))
    required=[*cfg['stations'],*cfg['additional_stations']]
    reqrefs=set(assigned)|set(cfg['required_refs'])
    audit=coverage(units,required,reqrefs)
    audit.update(reference_count=len(ledger),statuses=dict(Counter(x['status'] for x in ledger.values())),
                 active_endpoint_count=len(index),wire_count=len(wires),deferred_endpoints=missing,
                 unresolved=[k for k,v in ledger.items() if v['status']=='unresolved'],
                 quantity_errors=[k for k,v in ledger.items() if v['status']=='native' and len(v['instances'])!=v["quantity"]])
    audit['pass'] &= len(ledger)==520 and not audit['unresolved'] and not audit['quantity_errors'] and all(v['pin'].startswith('J1114.') for v in missing)
    for u in units.values():
        u['bounds_mm']=envelope(u)
        for k,p in u['instances'].items():
            ref=p['reference']
            if ref and parts.get(ref,{}).get('footprint'):p['footprint']=parts[ref]['footprint']
        if 'layout' in u and not u['layout'].get('capacity_pass',True):audit['pass']=False
    return dict(case=case,revision=cfg['revision'],stations=units,coverage=audit,crosswalk=ledger,
                wire_schedule=cable,footprints=lib,cut_schedule=stock,limitations=cfg['remaining'])


def nut_fit(pocket,finish,raw,nut_min,nut_max):
    """Opposed flats block a complete turn if narrower than the nut corners."""
    across_min=nut_min/math.cos(math.pi/6)
    return dict(raw_clearance_mm=pocket-2*raw-nut_max,
                as_printed_pass=pocket-2*raw>nut_max and pocket+2*raw<across_min,
                finished_clearance_mm=pocket-finish-nut_max,
                minimum_nut_corner_span_mm=across_min,
                finished_pass=pocket-finish>nut_max and pocket+finish<across_min,
                limits="Sharp hex assumption. Gauge actual nut and reject spinning or rocking pockets. Chamfer, wear and torque untested.")


def special_layout(u,fp):
    """Audit the bank, fanout and splitter top-face land placement."""
    board=u['id']
    pcb=u['instances'][board]
    bx,by,_=pcb['xyz']
    size=pcb['size'][:2]
    rects={}
    lands={}
    faults=[]
    for ref,p in u['instances'].items():
        if ref not in fp or ref in (board,"J1302"):continue
        f=fp[ref]
        a,b=fp_dims(f)
        x,y,_=p['xyz']
        if ref=='J1301':
            mapping=lambda a,b:(8.37+b,25.23-a)
        elif ref in ('J1410','J1411'):
            mapping=lambda a,b:(8.13+b,(9.27 if ref=='J1410' else 32.13)-a)
        else:
            cx=x+p['size'][0]/2
            cy=y+p['size'][1]/2
            x0,y0,x1,y1=f['bounds']
            mapping=lambda a,b,mx=(x0+x1)/2,my=(y0+y1)/2:(cx+a-mx,cy+b-my)
        lands[ref]=[]
        for pad in f['lands']:
            x,y=mapping(*pad['xy'])
            lands[ref].append([x,y])
            if pad['drill']:
                expected=[x-bx,y-by,float(pad['drill'][0])]
                if not any(math.dist(expected,t)<1e-5 for t in pcb.get('holes',[])):
                    faults.append([ref,pad['number'],'missing bore'])
        x0,y0=mapping(*f['bounds'][:2])
        x1,y1=mapping(*f['bounds'][2:])
        t=p.get('thermal_extra_mm',0)
        rects[ref]=[min(x0,x1)-bx-t,min(y0,y1)-by-t,abs(x1-x0)+2*t,abs(y1-y0)+2*t]
    for i,e in enumerate(u['endpoints']):
        if 'land_diameter_mm' not in e:continue
        x,y,_=e['xyz']
        d=e['land_diameter_mm']
        rects[f'wire{i}']=[x-bx-d/2,y-by-d/2,d,d]
    for i,(x,y,d) in enumerate(pcb.get('holes',[])):
        if d>=2.75:rects[f'mount{i}']=[x-2.25,y-2.25,4.5,4.5]
    faults+=check_layout(size,rects,1,.5)
    return dict(reservations=rects,lands=lands,failures=faults,margin_mm=1,gap_mm=.5,
                capacity_pass=not faults,thermal_qualified=False,routed=False)


def bearing(u, name, moving, anchor, direction, probe=.05, max_gap=1e-6):
    """Require a named stop to oppose a small outward translation."""
    u.setdefault('bearings',[]).append(dict(name=name, moving=moving, anchor=anchor,
                                           direction=list(direction),probe_mm=probe,max_gap_mm=max_gap))


def test_bearings(u, shapes, *, measure=intersection):
    results=[]
    for spec in u.get('bearings',[]):
        a,b=spec['moving'],spec['anchor']
        missing=[k for k in (a,b) if k not in shapes]
        record=dict(spec,missing=missing)
        if missing:
            record['pass']=False
        else:
            v=[x*spec['probe_mm'] for x in spec['direction']]
            gap=float(shapes[a].distance_to(shapes[b]))
            penetration=measure(shapes[a].translate(tuple(v)),shapes[b])
            record.update(gap_mm=gap,obstruction_volume_mm3=penetration)
            record['pass']=gap<=spec.get('max_gap_mm',1e-6) and penetration>EPS
        results.append(record)
    return results


def motion(u, name, moving, travel, removed=(), prereq=(), allowed=()):
    u.setdefault('motions',[]).append(dict(name=name,moving=list(moving),travel_mm=list(travel),
        removed=list(removed),prerequisites=list(prereq),initial_mating_pairs=[list(x) for x in allowed],
        max_step_mm=.5))


def shifted(bb, v):
    return [[a+b for a,b in zip(pt,v)] for pt in bb]


def check_motions(u, shapes, bb, *, intersect=None, measure=intersection):
    """Staged, sampled translations with a continuous AABB broad phase.

    Only named initial mating intersections are subtracted, bounded to
    their actual initial common volume. A failed prerequisite fails its
    successors even if their individual paths are clear.
    """
    if intersect is None:
        from operator import and_ as intersect
    results={}
    for step in u.get('motions',[]):
        removed=set(step['removed'])
        unmet=[]
        for prev in step['prerequisites']:
            prev_result=results.get(prev)
            if prev_result is None or not prev_result['pass']:
                unmet.append(prev)
            if prev_result:
                removed.update(prev_result['removed'])
                removed.update(prev_result['moving'])
        moving=step['moving']
        missing=sorted((set(moving)|removed)-shapes.keys())
        failures=[]
        allowed={tuple(pair) for pair in step['initial_mating_pairs']}
        travel=step['travel_mm']
        distance=math.hypot(*travel)
        n=math.ceil(distance/step['max_step_mm'])
        if not moving or n<=0 or set(moving)&removed: raise ValueError(step)
        offsets=[[x*j/n for x in travel] for j in range(n+1)]
        candidates=0
        for key in moving:
            if key not in shapes: continue
            shifted_cache={0:shapes[key]}
            border=bb[key]
            sweep=travel_bounds(border,travel)
            for obstacle,static in shapes.items():
                if obstacle in removed or obstacle in moving or not intersects(sweep,bb[obstacle]):continue
                candidates+=1
                start=None
                if (key,obstacle) in allowed:
                    start=intersect(shapes[key],static)
                for index,delta in enumerate(offsets):
                    if not intersects(shifted(border,delta),bb[obstacle]):continue
                    if index not in shifted_cache:
                        shifted_cache[index]=shapes[key].translate(tuple(delta))
                    common=intersect(shifted_cache[index],static)
                    if common is None or common.volume<=EPS:continue
                    outside=float(common.volume)
                    if start is not None and index<n:
                        outside-=measure(common,start)
                    if outside>EPS:
                        failures.append(dict(moving=key,obstacle=obstacle,offset_mm=delta,outside_mm3=outside))
                        break
        record=dict(name=step['name'],moving=moving,removed=sorted(removed),travel_mm=travel,
                    pose_count=n+1,step_mm=distance/n,candidate_pairs=candidates,
                    missing=missing,prerequisites_failed=unmet,failures=failures)
        record['pass']=not (missing or unmet or failures)
        results[step['name']]=record
    return list(results.values())


def projected_plan(u, mesh):
    """Draw visible upward-facing triangles of the native tessellation in plan."""
    from xml.sax.saxutils import escape
    lo,hi=envelope(u)
    l,w,h=[b-a for a,b in zip(lo,hi)]
    name=escape(u['id'])
    title=f'{name}  /  {l:.2f} × {w:.2f} × {h:.2f} mm'
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{lo[0]-6} {-hi[1]-18} {max(110,l+12)} {w+26}" role="img">',
         f'<title>{title}</title><rect x="{lo[0]-6}" y="{-hi[1]-18}" width="100%" height="100%" fill="#f4f2ec"/>',
         f'<g font-family="sans-serif" fill="#112438"><text x="{lo[0]}" y="{-hi[1]-11}" font-size="4">{title}</text>',
         f'<text x="{lo[0]}" y="{-hi[1]-5}" font-size="2.2">Native mesh · view from +Z · X right · Y up · crosses mark frame axes</text></g>']
    paths=defaultdict(list)
    for obj in mesh['objects']:
        for tri in obj['triangles']:
            a,b,c=(obj['vertices'][i] for i in tri)
            if (b[0]-a[0])*(c[1]-a[1])-(c[0]-a[0])*(b[1]-a[1])<=1e-9:continue
            z=round((a[2]+b[2]+c[2])/3,4)
            paths[z,obj['id'],obj['role']].append('M'+' '.join(f'{p[0]:.2f},{-p[1]:.2f}' for p in (a,b,c))+'Z')
    for (z,k,role),path in sorted(paths.items()):
        fill=dict(printed='#6089af',board='#418a77',fastener='#c4c5cf',connector='#d79c50',padding='#71777c').get(role,'#233343')
        out.append(f'<path fill="{fill}" d="{"".join(path)}"><title>{escape(k)}</title></path>')
    for i in u['interfaces']:
        if i['name']!='frame mount': continue
        x,y=i['axis_mm']
        out.append(f'<path d="M{x-3},{-y}h6M{x},{-y-3}v6" stroke="#dc4a37" stroke-width=".24"><title>Frame axis ({x:.2f}, {y:.2f}) bore {i["bore_mm"]:.2f} mm</title></path>')
    return ''.join(out)+'</svg>'


def thermistor_pod(u,ref,x,face,z,target,ends,measured=None):
    """103AT-2 tip toward +Y. A keyed sleeve is captured behind a throat.

    Insert the thermistor through the face, feed leads through the paired
    channels, then join the outer wires in the open receptacles. A bolted
    common lid closes both splice pockets. Remove the whole pod for service.
    """
    base=u['instances'][u['id']+'-tray']
    bx,by,_=base['xyz']
    width,length,thickness=dims=measured or [3.7,4,2.4]
    if not (3.44<width<=3.7 and 0<length<=4 and .9<thickness<=2.4):
        raise ValueError("Sensor geometry outside this pocket/lead-channel design, redesign required")
    drop=(2.4-thickness)/2
    body=add(u,ref,[x-width/2,face-length,z+drop],dims,reference=ref,
             source="Semitec 103AT-2 Fig. 2, head maximum, total 17 ±1.5, pitch 2.54 ±.25",
             supplier_nominal_mm=None,supplier_min_mm=None,supplier_max_mm=[3.7,4,2.4],
             head_basis='custom fit input' if measured else 'supplier maxima',
             solder_from_head_min_mm=14-length,lead_trim_mm=0,lead_bend=False,
             lead_pitch_mm=2.54,lead_pitch_tolerance_mm=.25,axial_overall_mm=[15.5,17,18.5])
    before=set(u['instances'])-{ref}
    name=ref+'-pod'
    pod=add(u,name,[x-4,face-24,z-2],[8,23.75,6.4],role='printed',
            cuts=[primitive([4-width/2,19,2+drop],[width,5.1,thickness])],
            union=[primitive([8,1,3.4],[8.5,8,3])])
    # Recessed nose: only thermistor body touches pack wrap or cell.
    back=add(u,ref+'-backing',[x-width/2,face-5,z+drop],[width,5-length,thickness],role='padding',cuts=[],
             source="fitted resilient dielectric backing, 5 mm minus head length, face sized to actual head")
    lid=add(u,ref+'-cap',[x-4,face-24,z+4.4],[16.5,11,2],role='printed',union=[],holes=[[12.5,5,3.6]])
    for i,dx in enumerate([-1.27,1.27]):
        a=4+dx
        # First 9.5 mm includes resin. Preserve the full 18.5 mm lead tip envelope.
        pod['cuts'].append(primitive([a-.525,9,2.675],[1.05,10.1,1.05]))
        back['cuts'].append(primitive([width/2+dx-.50,-.1,thickness/2-.5],[1.0,5.2-length,1.0]))
        stem=ref+'-stem'+str(i)
        add(u,stem,[x+dx-.35,face-9.5,z+.85],[.7,9.5-length,.7],parent=ref)
        wire=ref+'-lead'+str(i)
        add(u,wire,[x+dx-.25,face-18.5,z+.95],[.5,9,.5],parent=ref)
        # The soldered and insulated sleeve is wider than the cable throat.
        pod['cuts'] += [primitive([a-1,3,2.2],[2,7,4.3]),
                        primitive([a-.85,-.1,2.35],[1.7,3.1,4.15])]
        splice=ref+'-joint'+str(i)
        add(u,splice,[x+dx-1,face-21,z+.2],[2,7,2],role='insulator',
            source="insulated splice sleeve, measured fit required, nominal 2 × 2 section",
            cuts=[primitive([.75,2.5,.75],[.5,4.6,.5])])
        add(u,ref+'-tail'+str(i),[x+dx-.81,face-24,z+.39],[1.62,3,1.62],
            role='wire',parent=ref,source="local insulated wire allowance, 3 mm beyond splice")
        lid['union'].append(primitive([a-.85,3,-2.2],[1.7,7,2.2]))
        bearing(u,splice+' throat',splice,name,[0,-1,0])
        bearing(u,splice+' cap',splice,lid['id'],[0,0,1])
    xx,yy=x+8.5,face-19
    pod['cuts'].append(round_at(12.5,5,3.3,2.6,3.2))
    base.setdefault('union',[]).append(primitive([xx-4-bx,yy-4-by,0],[8,by-(yy-4)+1,3]))
    s,n=tower(u,ref+'-pod-lock',xx,yy,z+1.4,z+6.4)
    bearing(u,ref+' sensing face',ref,target,[0,1,0])
    bearing(u,ref+' rear pad',ref,back['id'],[0,-1,0])
    bearing(u,ref+' closed back',back['id'],name,[0,-1,0])
    for axis,d in [('left',[-1,0,0]),('right',[1,0,0]),('roof',[0,0,1]),('floor',[0,0,-1])]:
        bearing(u,ref+' '+axis,ref,name,d)
    bearing(u,ref+' keeper travel stop',name,s,[0,-1,0],probe=.15,max_gap=.10)
    bearing(u,ref+' pod seat',name,base['id'],[0,0,-1])
    bearing(u,ref+' pod clamp',name,lid['id'],[0,0,1])
    bearing(u,ref+' cap lock',lid['id'],s,[0,0,1])
    attach_ends(u,ends,lambda pin,i:([x+(-1 if i==0 else 1)*1.27,face-24,z+1.2],[0,-1,0]))
    for e in u['endpoints']:
        if e['pin'].startswith(ref+'.'):
            e.update(internal_cut_allowance_mm=10,
                     allowance_basis="cable exit to start of insulated splice, 1.5 mm overlap with shortest lead")
    moving=[k for k in u['instances'] if k not in before and k not in (s,n)]
    motion(u,ref+' pod withdrawal',moving,[0,-28,0],[s])
    u['limitations'].append(ref+" uses a fitted head socket and compliant backing. Gauge actual head/lead profile, minimum body unresolved. Finish pod retaining hole to 2.6 mm, nominal radial play 0.05. Preload must survive that play. Refit head pocket and backing to delivered dimensions. Verify actual pitch, coating, splice OD and throat. Verify strain transfer, contact pressure, sensing response and electrical insulation. Pod withdrawal assumes cable slack and released screw.")


def pad_sensor(u,ref,x,ends,measured=None):
    z=13.5
    pad=u['instances']['left-pad']
    pad.setdefault('cuts',[]).append(primitive([x-9.25,-.1,z-7.25],[8.5,2.2,6.9]))
    u['instances']['battery-tray']['cuts'].append(primitive([x-4.25,-.1,z-2.25],[8.5,3.2,6.9]))
    thermistor_pod(u,ref,x,5,z,'BT1',ends,measured)


def regulator(u):
    p=u['instances']['U706']
    x,y,z=p['xyz']
    a,b=x+9,y+2
    nominal=[17.78,17.78,8.89]
    p.update(xyz=[a,b,z+2.54],size=nominal,supplier_nominal_mm=nominal,
             supplier_limits_mm=None,allocation_mm=[37,23,15],
             source="Pololu 2850, nominal outline and height excluding included headers",
             holes=[],cuts=[])
    # PCB edge clamping with a 2.54 mm riser, avoiding load on capacitors.
    # Thermal envelope and edge shoulder dimensions require physical review.
    frame=add(u,'regulator-frame',[x,y,z],[36.8,22.8,12],role='printed',
              cuts=[primitive([9,2,-.1],[17.78,17.78,12.2])])
    for i,dx in enumerate([0,17.08]):
        p['cuts'].append(primitive([dx-.01,6,1.6],[.72,6,7.4]))
        foot=add(u,'U706-foot'+str(i),[a+dx,b+6,z],[.7,6,2.54],role='insulator')
        lip=primitive([9+dx,8,5.14],[.7,6,2])
        # Place the lip after the central void cut, not within its volume.
        lip['xyz'][0]+=(-1 if i==0 else 0)
        lip['size'][0]+=1
        lip['xyz']=[v-off for v,off in zip(lip['xyz'],[9,2,-.1])]
        frame['cuts'][0].setdefault('cuts',[]).append(lip)
        pad=add(u,'U706-pad'+str(i),[a+dx,b+6,z+4.14],[.7,6,1],role='padding')
        bearing(u,'U706 foot '+str(i),'U706',foot['id'],[0,0,-1])
        bearing(u,'U706 lip '+str(i),'U706',pad['id'],[0,0,1])
        bearing(u,'U706 backing '+str(i),pad['id'],frame['id'],[0,0,1])
    for i,cx in enumerate([x+4,x+32.8]):
        frame['cuts'].append(round_at(cx-x,11,-.1,3.6,12.2))
        u["instances"]["PCB6"]["holes"].append([cx,y+11,2.9])
        bolt(u,cx,y+11,z+12,6.4,'regulator'+str(i),16)
    # Open upper edge containing the five plated holes, identified in the
    # supplier photo. Terminals are soldered to host and module.
    p['cuts'].append(primitive([4.4,-.1,1.6],[12.8,2.75,7.4]))
    header=add(u,'U706-header',[a+4.445,b,z],[12.7,2.54,2.54],parent='U706',
               role='connector',source="included Pololu 965 straight 5×1 strip, body height and pin span assumed",holes=[])
    terminals=[]
    for i,name in enumerate(['EN','VIN','GND','GND','VOUT']):
        dx,dy=5.715+i*2.54,1.27
        cx,cy=a+dx,b+dy
        p['holes'].append([dx,dy,1.1])
        header['holes'].append([dx-4.445,dy,1.0])
        u['instances']['PCB6']['holes'].append([cx,cy,1.1])
        pin=add(u,'U706-terminal'+str(i),[cx-.32,cy-.32,z-3],[.64,.64,11.54],parent='U706')
        terminals.append(dict(name=name,net=['NC','SYS_LOGIC','GND','GND','5V_AON'][i],pin=pin['id'],xy_mm=[cx,cy],bore_mm=1.1,land_diameter_mm=1.9,
                              circuit='unconnected enable' if i==0 else 'route '+name+' to PCB6 copper'))
    u['regulator_landing']=dict(terminals=terminals,header='Pololu 965 supplied with 2850',
                                  pitch_mm=2.54,first_offset_mm=[5.715,1.27],
                                  origin_basis='Approximation from scaled product photograph, verify origin on board',
                                  routed=False)
    u['regulator_landing']['audit']=regulator_audit(u)
    u['limitations'].append("Regulator nominal body, five terminal sequence and 2.54 mm pitch from product page/photo. First pin origin, pin diameter, stand-off, exposed PCB edges and operating temperature require verification. EN unconnected. Soldered header and two screwed edge lips retain the module.")


def regulator_audit(u):
    terms=u.get('regulator_landing',{}).get('terminals',[])
    body=u.get('instances',{}).get('U706')
    pcb=u.get('instances',{}).get('PCB6')
    header=u.get('instances',{}).get('U706-header')
    faults=[]
    if [t['name'] for t in terms]!=['EN','VIN','GND','GND','VOUT'] or not all([body,pcb,header]):
        return {'pass':False,'faults':['missing terminals, body or header']}
    for i,t in enumerate(terms):
        x,y=t['xy_mm']
        pin=u['instances'].get(t['pin'])
        if not pin or math.dist([x,y],[pin['xyz'][k]+pin['size'][k]/2 for k in (0,1)])>EPS:
            faults.append([i,'pin axis'])
        elif pin['xyz'][2]>=pcb['xyz'][2] or pin['xyz'][2]+pin['size'][2]<=body['xyz'][2]+1.6:
            faults.append([i,'lead length'])
        if i:
            d=math.dist([x,y],terms[i-1]['xy_mm'])
            if abs(d-2.54)>EPS or d-t['land_diameter_mm']<.5:faults.append([i,'pitch or land spacing'])
        for board in (body,pcb,header):
            a,b=x-board['xyz'][0],y-board['xyz'][1]
            if not any(math.dist([a,b],q[:2])<EPS and q[2]>=1 for q in board.get('holes',[])):
                faults.append([i,board['id'],'bore'])
            if min(a,b,board['size'][0]-a,board['size'][1]-b)<t['land_diameter_mm']/2+.2:
                faults.append([i,board['id'],'land edge'])
    return {'pass':not faults,'faults':faults}


def esc(ends,body):
    l,w,h=body
    dx,dy=(l-25.2)/2,(w-18.3)/2
    u=carrier("ESC","drive",l,w)
    walls(u,l,w,4)
    dims=[25.2,18.3,14]
    add(u,'ESC1',[dx,dy,3],dims,reference='ESC1',source='INJORA MB100-G2 nominal',
        supplier_nominal_mm=dims,supplier_limits_mm=None,allocation_mm=body)
    plate,s=bridge(u,'esc-bridge',l*.5,8,w,3+h)
    for key,pt,size,vector in [
        ('front',[0,dy,3],[dx,18.3,2],[-1,0,0]),('rear',[l-dx,dy,3],[dx,18.3,2],[1,0,0]),
        ('side-a',[dx,0,3],[25.2,dy,4],[0,-1,0]),('side-b',[dx,w-dy,3],[25.2,dy,4],[0,1,0]),
        ('lid',[l*.5-4,dy,17],[8,18.3,h-14],[0,0,1])]:
        pad=add(u,'esc-pad-'+key,pt,size,role='padding')
        bearing(u,'ESC '+key,'ESC1',pad['id'],vector)
        bearing(u,'ESC '+key+' backing',pad['id'],'esc-bridge' if key=='lid' else 'ESC-tray',vector)
    bearing(u,'ESC floor','ESC1','ESC-tray',[0,0,-1])
    for i,(port,mate) in enumerate([('J1110','J1111'),('J1112','J1113'),('J1115','ESC-rx-mate')]):
        y=dy+.25+i*6.25
        add(u,port,[dx,y,17],[6,5,3],reference=port,role="connector")
        add(u,mate,[dx,y,20],[6,5,8],reference=mate if i<2 else None,role='connector')
        if i<2:attach_ends(u,ends[mate],lambda pin,j:([dx+1+j*3,y+2.5,28],[0,0,1]))
        else:u['interfaces'].append(dict(name="W1115",xyz=[dx+3,y+2.5,28],access_direction=[0,0,1]))
        access(u,port+' unplug',[dx,y,28],[6,5,16])
    u['limitations'].append("ESC nominal installed against fitted end, side and top pads. Measure and adjust actual thickness and pressure. Ports, permissible bearing surfaces and heat sink cooling unverified.")
    return u


def microfit(name,second,group,ends):
    """43025-0400 × 43020-0400, drawing axial datums and fitted cable-end saddles."""
    L=24.77
    W=22
    depth=6.86  # 2003 front-face nominal used at rear band, gauge required
    plug_depth=6.85
    dz=(depth-plug_depth)/2
    width=6.85
    u=carrier(name,group,L,W)
    base=u['instances'][name+'-tray']
    y=(W-width)/2
    z=9
    cy=W/2
    cut=L-16.89
    rec=add(u,name,[0,y,z],[cut,width,depth],reference=name,role='connector',union=[],
            source="Molex 430250000-SD, 14 mm axial, 6.85 datum A, section and posts approximate",
            supplier_nominal_mm=[14,6.85,6.86],supplier_width_bounds_mm=[6.60,7.20])
    plug=add(u,second,[cut,y,z+dz],[16.89,width,plug_depth],reference=second,role='connector',cuts=[],
             source="SDA-43020 family G4, 16.89 mm reference length, datum A 6.85, section approximate",
             supplier_axial_ref_mm=16.89,supplier_nominal_mm=[None,6.85,6.85])
    for dy,oz in itertools.product([-1.5,1.5],repeat=2):
        rec['union'].append(primitive([cut,width/2+dy-1.05,depth/2+oz-1.05],[14-cut,2.1,2.1]))
        plug['cuts'].append(primitive([-.1,width/2+dy-1.1,plug_depth/2+oz-1.1],[14-cut+.2,2.2,2.2]))
    for rev,key in enumerate((name,second)):
        def pin(p,i):
            col=int(p.split('.')[1])-1
            return [L if rev else 0,cy-1.5+(col%2)*3,z+depth/2-1.5+(col//2)*3],[1 if rev else -1,0,0]
        attach_ends(u,ends[key],pin)
    # One removable yoke with two bearing lands. Leave the middle open
    # around ears and latch, which are explicitly separate clearance proxies.
    cap,s=bridge(u,name+'-clip',L/2,8,W,z+depth+6)
    cap['union']=[primitive([-(L/2-4),cy+5,0],[L,8,3])]
    removable=[cap['id'],*s]
    for i,(ref,x) in enumerate([(name,1),(second,L-3.0)]):
        offset=i*dz
        # 2-mm axial band at the housing cable face. Interchangeable pads
        # are cut to the measured local section rather than the free envelope.
        tag=ref+'-seat'
        stopx=-2 if i==0 else L
        base['union'].extend([primitive([x+9,2+y-2,3],[2,width+4,5]),
                              primitive([stopx+9,2+y,3],[2,width,6.7])])
        for side,low in enumerate([y-2,y+width+1]):
            base['union'].append(primitive([x+9,2+low,8],[2,1,4]))
        for yy in (cy-3.3,cy+2.2):
            cap['union'].append(primitive([x-cap['xyz'][0],yy+9,-5],[2,1.1,5]))
        for key,p,d,v in [
            ("top",[x,cy-3.3,z+depth-offset],[2,1.1,1+offset],[0,0,1]),
            ("top-r",[x,cy+2.2,z+depth-offset],[2,1.1,1+offset],[0,0,1]),
            ("base",[x,y,z-1],[2,width,1+offset],[0,0,-1]),
            ("side0",[x,y-1,z],[2,1,3],[0,-1,0]),
            ("side1",[x,y+width,z],[2,1,3],[0,1,0])]:
            pad=add(u,tag+key,p,d,role='padding',source='fitted liner, 1 mm installed thickness at housing cable-end band')
            bearing(u,ref+' '+key,ref,pad['id'],v)
            bearing(u,ref+' '+key+' backing',pad['id'],cap['id'] if key.startswith('top') else base['id'],v)
            if key.startswith('top'):removable.append(pad['id'])
        bearing(u,ref+' end',ref,base['id'],[-1 if i==0 else 1,0,0])
    bearing(u,'housing shoulders',name,second,[1,0,0])
    # Outside the saddle bands, reserve an 18 mm span and a further
    # 4 mm above/below for flexible features, without bearing on those proxies.
    moving=[name,second]
    for i,low in enumerate([cy-9,y+width]):
        key=second+'-ear'+str(i)
        add(u,key,[12,low,z+1],[8,9-width/2,depth-2],parent=second,role='connector',
            source='panel ear clearance reservation, uncompressed span unresolved')
        moving.append(key)
    key=name+'-latch'
    add(u,key,[0,cy-1.8,z+depth],[14,3.6,4],parent=name,role='connector',
        source="latch clearance reservation")
    moving.append(key)
    motion(u,'remove yoke',[k for k in removable if k not in s],[0,0,25],s)
    motion(u,'lift mated pair',moving,[0,0,26],prereq=['remove yoke'])
    access(u,name+' unplug',[-20,cy-9,z+26],[L+40,18,depth+4],removable,
           'unlatch and separate pair in air after 26 mm lift')
    u['connector_datums']=dict(mated_length_mm=L,receptacle_length_mm=14,plug_reference_length_mm=16.89,
        derived_insertion_mm=14-cut,exits_x_mm=[0,L],section_assumption_mm=[width,depth],
        ear_reservation_span_mm=18,ear_maximum_mm=None,backing_band_axial_mm=2,lip_setback_mm=1,liner_mm=1,
        old_leaflet_face_heights_mm=[6.86,6.85],old_leaflet_plug_axial_mm=16.9,
        rear_section_basis="Fit saddle 1–3 mm in from cable ends. 2003 nominal face heights assumed at these bands. Forked upper pads leave the central latch clear. Verify actual profiles and fit liners.")
    u['limitations'].append("Manufacturer mated/end planes determine wire exits. Datum A is local. Latch, exposed rear bearing faces, uncompressed ears and contact section require measurement. Fit 2 mm saddle bands to actual cable-end surfaces. Verify clamp and wire exit clearance, latch release and bend radius.")
    return u


def micro_crimps(u,ref,mpn_ref,count,reverse):
    # Equivalent crimp bodies bounded by each populated cavity. Actual
    # electrical insertion and contact resistance remain unqualified.
    locations={e['pin'].split('.')[1]:e['xyz'] for e in u['endpoints'] if e['pin'].startswith(ref+'.')}
    if len(locations)!=count:raise ValueError((ref,count,locations))
    for n,(_,y,z) in locations.items():
        k=mpn_ref+'-'+n
        p=add(u,k,[14 if reverse else 4,y-.7,z-.7],[10,1.4,1.4],reference=mpn_ref,
              role='contact',parent=ref,cavity=n,source='assigned occupied crimp envelope')
        contact(u,k,ref,p['xyz'],p['size'],'inserted crimp in specified housing')
        next(m for m in u['motions'] if m['name']=='lift mated pair')['moving'].append(k)

