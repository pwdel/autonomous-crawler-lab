"""Independent retained population and fabrication procurement records."""
from collections import defaultdict
from pathlib import Path
import hashlib
import json
import math
from experiments import mechanical_r2_material_plan as mfg

SOLDER='research/sources/mechanical-r2-materials-2026-12-05/solder-stock.json'
POPULATION='configs/mechanical-r2/retention-population.json'
MATERIALS='research/sources/mechanical-r2-materials-2026-12-05/materials.json'

def read(path):
    return json.loads(Path(path).read_text())

def stock_groups(plan):
    grouped=defaultdict(list)
    for label,spec in plan['parts'].items():
        code=spec['stock']
        if code not in plan['stocks']:raise ValueError('Unknown source material '+code)
        grouped[code].append(label)
    if set(grouped)!=set(plan['stocks']):raise ValueError('Unused stock selection')
    return grouped

def apply_materials(root,d):
    path=Path(root)/MATERIALS
    plan=mfg.finished_plan(read(path))
    solder=read(Path(root)/SOLDER)
    d['solder_stock']=solder['items']['MAT046']
    d['source_paths'].extend(solder['source_paths'])
    for p in d['instances'].values():
        if p.get('parent')=='MAT046':
            p['reference']='MAT046'
    mfg.splice_revision(d)
    stock_groups(plan)
    d['materials']=plan
    d['source_paths'].extend([mfg.MODULE,MATERIALS,*plan['sources']])
    for key,p in plan['parts'].items():
        r=d['instances'][key]
        q=plan['stocks'][p['stock']]
        r.update(stock_part=p,stock_ref='stock/'+p['stock'],
                 source_geometry=r['source'],source='053 fabrication candidate from '+q['material']+'. Inspect dimensions in the installed cut schedule.')

def apply_inventory(plan,rows):
    grouped=stock_groups(plan)
    for key,row in rows.items():
        members=set(row['instances'])
        selected=members & plan['parts'].keys()
        if not selected:continue
        if members!=selected:raise ValueError('Mixed material in physical row '+key)
        codes={plan['parts'][k]['stock'] for k in members}
        if len(codes)!=1:raise ValueError('Mixed material in physical row '+key)
        code=codes.pop()
        stock=plan['stocks'][code]
        row.update(stock_ref='stock/'+code,material=stock['material'],stock_mpn=stock['mpn'],
                   vendor_url=stock['vendor_url'],manual_url=stock['manual_url'],
                   density_g_cm3=stock.get('density_g_cm3'),quantity_unit='finished part',
                   procurement_quantity=0,procurement_unit='covered by stock',cost=None,price_basis=None,
                   reason='Purchase grouped stock for mechanical prototypes. Fabrication process and production cost remain open.',
                   source='053 stock selection, '+stock['manual_url'],physical_qualification=False)
    for code,labels in grouped.items():
        v=plan['stocks'][code];ref='stock/'+code
        rows[ref]=dict(v,reference=ref,quantity=0,quantity_unit='separately installed blanks',
                       instances=[],supplies=sorted(labels),description=v['material'],source=v['manual_url'],
                       disposition='stock for fabrication',mass=None,installed_mass_g=0,
                       reason='Used in the listed cuts. Unused material stays off vehicle.')

GUIDES='configs/mechanical-r2/routing-retention-053.json'
TACK='custom/301/8OZ'

def tack_sites(plan):
    for wire,sites in plan['sites'].items():
        for index,(at,branch) in enumerate(sites):
            k=f"tack/{wire.removeprefix('harness/')}-{index}"
            yield k,wire,at,branch

def tack_row(plan):
    labels=[k for k,*_ in tack_sites(plan)]
    return dict(mpn='301/8OZ',quantity=len(labels),quantity_unit='bonded tack band',
                procurement_quantity=1,procurement_unit='8 oz two-component kit',instances=labels)

def exact(a,b):
    """Typed equality of JSON source values, including signed binary64 zero."""
    if type(a) is not type(b):return False
    if type(a) is float:return math.isfinite(a) and a.hex()==b.hex()
    if type(a) is list:return len(a)==len(b) and all(exact(x,y)for x,y in zip(a,b))
    if type(a) is dict:return a.keys()==b.keys() and all(exact(a[k],b[k])for k in a)
    return a==b

WIRE_SOURCE='configs/mechanical-r2/system-placement-053-freeze.json'
WIRE_SOURCE_SHA='c4e41202aa75f5488d0c18f2550fe996ceeb68bafc417c605751cf057f2114de'

def wire_diameters(root,d):
    """Bind round-wire OD to the approved 053 design scenario for unchanged hardware."""
    try:
        raw=(Path(root)/WIRE_SOURCE).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=WIRE_SOURCE_SHA:
            raise ValueError('Reference SHA-256 differs from the registered 053 input')
        prior=json.loads(raw)
        approved={k:z['shape'] for k,z in prior['routing']['routes'].items()}
        sizes={k:p['od_mm'] for k,p in prior['instances'].items() if p['kind']=='routing'}
        if (not sizes or len(sizes)!=len(approved) or set(sizes)!=set(approved.values()) or
            any(type(v) not in (int,float) or not math.isfinite(v) or v<=0 for v in sizes.values())):
            raise ValueError('Invalid source wire population')
    except (OSError,ValueError,KeyError,TypeError) as e:
        return [dict(error='invalid_wire_source',source=WIRE_SOURCE,reason=str(e))]
    routes=d.get('routing',{}).get('routes',{})
    parts=d['instances']
    issues=[]
    if set(routes)!=set(approved) or {k for k,p in parts.items() if p.get('kind')=='routing'}!=set(sizes):
        issues.append(dict(error='wrong_round_wire_population'))
    for key,wire in approved.items():
        candidate=routes.get(key,{})
        if (candidate.get('shape')!=wire or not exact(candidate.get('spec',{}).get('od_mm'),sizes[wire])
                or not exact(parts.get(wire,{}).get('od_mm'),sizes[wire])):
            issues.append(dict(error='wrong_wire_diameter',wire=wire))
    return issues

def guide_sources(root,plan,parts):
    """Independently bind each cutter's parent wire to the released route."""
    import csv
    from experiments import mechanical_r2_routing as route
    paths=read(Path(root)/route.PATHS)
    with (Path(root)/route.RAW).open() as f:
        cuts={f'harness/cut-{i:03}':row['segment_id'] for i,row in enumerate(csv.DictReader(f),1)}
    errors=[]
    for wire in sorted({b[0] for seq in plan['bores'].values() for b in seq}):
        key=cuts.get(wire,wire.removeprefix('harness/'))
        item=parts.get(wire,{})
        if (key not in paths or not exact(item.get('path'),paths[key]) or
            (wire in cuts and item.get('segment_id')!=key)):
            errors.append(dict(error='wrong_guide_wire_source',wire=wire))
    return errors

def guide_errors(plan,parts,shapes):
    """Compare the sites and rooted branches against the separate support plan.

    Native parts are accompanied by the actual bored ribs used in their union.
    This is an identity check. Topology and bearing require native evaluation.
    """
    groups=defaultdict(list)
    branch={}
    for b in plan['blocks']:
        if b['id'] in branch:raise ValueError('Duplicate source branch '+b['id'])
        groups[b['tree']].append(b)
        branch[b['id']]=b['tree']
    errors=[]
    seats=defaultdict(list)
    native=defaultdict(set)
    for key,wire,at,bid in tack_sites(plan):
        tree=branch[bid]
        seats[tree].append(dict(wire=wire,at=at,branch=bid,bond=key))
        p=parts.get(key,{})
        if (key not in shapes or wire not in shapes or p.get('kind')!='tack' or
            p.get('role')!='adhesive' or p.get('wire')!=wire or p.get('retainer')!=tree):
            errors.append(dict(error='wrong_tack_identity',id=key,wire=wire,tree=tree))
    from experiments.mechanical_r2_routing import arc
    bores=defaultdict(list)
    for key,seq in plan.get('bores',{}).items():
        for wire,section,relief,*extent in seq:
            try:
                if type(section) is not int or section<0:raise ValueError('Invalid section')
                segment=parts[wire]['path'][section]
                length=arc(segment)['length_mm']
                if extent and not (len(extent)==2 and 0<=extent[0]<extent[1]<=length+1e-8):raise ValueError('Invalid interval')
                diameter=parts[wire]['od_mm']+2*relief
            except (IndexError,KeyError,TypeError,ValueError):
                errors.append(dict(error='missing_bore_reference',id=key,wire=wire,section=section))
                continue
            bores[key].append(dict(wire=wire,section=section,extent=extent,diameter_mm=diameter,source_segment=segment))
    seen=set()
    def ordered(seq):return sorted(seq,key=lambda e:e['bond'])
    for parent,p in parts.items():
        for tree in p.get('integral_guides',[]):
            key=tree['id']
            if (key in seen or key not in groups or groups[key][0]['base']!=parent or
                tree.get('anchor')!=parent or not exact(tree.get('blocks'),groups[key]) or
                not exact(ordered(tree.get('wire_seats',[])),ordered(seats[key]))):
                errors.append(dict(error='wrong_integral_guide',id=key,parent=parent))
            if not exact(tree.get('bores',[]),bores[key]):
                errors.append(dict(error='wrong_bore_schedule',id=key,parent=parent))
            seen.add(key)
    for key,blocks in groups.items():
        parent=blocks[0]['base']
        native[parent].add(key)
        if key not in seen:errors.append(dict(error='missing_integral_guide',id=key,parent=parent))
    for parent,shape in shapes.items():
        if isinstance(shape,dict):continue
        ribs=set(getattr(shape,'retention_ribs',{}))
        if ribs!=native.get(parent,set()):
            errors.append(dict(error='wrong_native_ribs',parent=parent,
                               missing=sorted(native.get(parent,set())-ribs),
                               extra=sorted(ribs-native.get(parent,set()))))
    return errors

def contract(root):
    # Frozen prior labels and independently approved associations. The caller
    # supplies only its actual inventory and geometry, never a required list.
    root=Path(root)
    prior=read(root/POPULATION)
    rows=prior['inventory']
    rows['MAT046'].update(read(root/SOLDER)['items']['MAT046'])
    rows['MAT046']['instances']=[k for k,p in prior['parents'].items()if p=='MAT046']
    rows[TACK]=tack_row(read(root/GUIDES))
    material=root/MATERIALS
    apply_inventory(mfg.finished_plan(read(material)),rows)
    return prior['parents'],rows

def functional_errors(root,d,rows,shapes):
    parents,expected=contract(root)
    labels=set(parents)
    plan=read(Path(root)/GUIDES)
    issues=guide_errors(plan,d['instances'],shapes)
    issues+=guide_sources(root,plan,d['instances'])
    issues+=wire_diameters(root,d)
    execution=d.get('routing',{}).get('retention',{}).get('trees',{})
    intended={t['id']:t for p in d['instances'].values() for t in p.get('integral_guides',[])}
    for key in sorted(set(execution)|set(intended)):
        if not exact(execution.get(key),intended.get(key)):
            issues.append(dict(error='wrong_execution_tree',id=key))
    required_plan=mfg.finished_plan(read(Path(root)/MATERIALS))
    if required_plan!=d.get('materials'):issues.append(dict(error='wrong_material_plan'))
    for label,material in required_plan['parts'].items():
        key='stock/'+material['stock']
        p=d['instances'].get(label,{})
        if p.get('stock_ref')!=key or p.get('stock_part')!=material:
            issues.append(dict(error='wrong_material_cut',part=label,required=key))
    physical=defaultdict(set)
    associated=set()
    for ref,required in expected.items():
        items=required['instances']
        labels.update(items)
        if not ref.startswith(('custom/','stock/')):
            for k in items:physical[k].add(ref)
        actual=rows.get(ref)
        if actual is None:
            issues.append(dict(error='missing_row',ref=ref,members=items))
            continue
        extra_fields=['stock_mpn','mass','vendor_url','manual_url','source_paths'] if ref=='MAT046' else []
        for field in extra_fields+['quantity','quantity_unit','procurement_quantity','procurement_unit','mpn','included_in','instances','stock_ref','supplies']:
            value=required.get(field)
            v=actual.get(field)
            # Original nominal quantities for wire stock are independently
            # reconciled against the complete segment multiset in the caller.
            if isinstance(value,(float,int)) and isinstance(v,(float,int)):ok=math.isclose(v,value,rel_tol=0,abs_tol=1e-7)
            elif isinstance(value,list) and isinstance(v,list):ok=sorted(v)==sorted(value)
            else:ok=value==v
            if not ok:issues.append(dict(error='wrong_'+field,ref=ref,expected=value,actual=v))
        associated.update(actual['instances'])
    parts=d['instances']
    for k,p in parts.items():
        refs=set(p.get('references',[]))
        if p.get('reference'):refs.add(p['reference'])
        if refs!=physical[k]:issues.append(dict(error='wrong_physical_identity',id=k,actual=sorted(refs),expected=sorted(physical[k])))
    for ref in sorted(rows.keys()-expected.keys()):issues.append(dict(error='unregistered_row',ref=ref))
    for key in sorted(labels-(parts.keys()&shapes.keys())):issues.append(dict(error='missing_part',id=key))
    for key in sorted((parts.keys()|shapes.keys())-labels):issues.append(dict(error='unexpected_part',id=key))
    for key,par in parents.items():
        if parts.get(key,{}).get('parent')!=par:issues.append(dict(error='parent_mismatch',id=key,parent=par))
    routes=d.get('routing',{}).get('routes',{})
    def accountable(k,chain):
        if k in associated:return True
        if k not in parts or k in chain:return False
        p=parts[k].get('parent')
        if p is None:return False
        if p in rows:return rows[p]['quantity']>0
        if p in routes:p=routes[p]['shape']
        if p not in parts:p=k.split('/')[0]+'/'+p
        return accountable(p,chain|{k})
    for key in sorted(parts.keys()-associated):
        if not accountable(key,set()):issues.append(dict(error='unowned_part',id=key))
    return issues

