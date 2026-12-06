"""Reaction identities and local load transfer from the conditional wire calculation."""
import math

MODULE='experiments/mechanical_r2_loads.py'
FILE='wire-loads.json'
GROUPS=('frame_reactions','terminal_reactions','split_reactions')

def position(path,at):
    from experiments.mechanical_r2_routing import arc,arc_point
    if not math.isfinite(at) or at<0:raise ValueError('Invalid support station')
    for p in map(arc,path):
        length=p['length_mm']
        if at<=length+1e-9:return arc_point(p,min(at,length))
        at-=length
    raise ValueError('Support station beyond conductor')

def targets(d):
    """Independent restraint coordinates from source paths, roots and split sites."""
    h=d['routing']['retention']
    roots={};terminals={};splits={}
    for key,tree in h['trees'].items():
        b=tree['blocks'][0]
        point=[(a+c)/2 for a,c in zip(b['low'],b['high'])]
        axis=b['axis']
        point[axis]=b['high' if b['sign']>0 else 'low'][axis]
        roots[key]=dict(xyz_mm=point,parent=tree['anchor'])
    for route,v in d['routing']['routes'].items():
        k=v['shape']
        if k in terminals:raise ValueError('Duplicate terminal route '+k)
        path=d['instances'][k]['path'];spec=v['spec']
        terminals[k]={end:dict(xyz_mm=xyz,route=route,station=spec.get(side+'_station'),dock=spec.get(side+'_dock'))
                      for end,side,xyz in [('A','start',path[0][0]),('B','end',path[-1][2])]}
    for k,sites in h['split']['sites'].items():
        path=d['instances'][k]['path']
        splits[k]=[dict(xyz_mm=position(path,at),at_mm=at,parents=h['split']['halves'])for at,_ in sites]
    return dict(zip(GROUPS,(roots,terminals,splits)))

def flatten(groups):
    out={}
    for index,name in enumerate(GROUPS):
        rows=groups.get(name,{})
        if not isinstance(rows,dict):
            out[(name,)]=None
            continue
        for key,v in rows.items():
            if index==0:out[(name,key)]=v
            elif index==1 and isinstance(v,dict) and v:
                for side,item in v.items():out[(name,key,side)]=item
            elif index==2 and isinstance(v,list) and v:
                for i,item in enumerate(v):out[(name,key,str(i))]=item
            else:out[(name,key)]=None
    return out

def vector(v):
    return (isinstance(v,(list,tuple)) and len(v)==3 and
            all(type(q) in (int,float) and math.isfinite(q)for q in v))

def matrix(v):
    return isinstance(v,(list,tuple)) and len(v)==3 and all(vector(w)for w in v)

def coverage(d,gravity):
    expected=flatten(targets(d))
    actual=flatten(gravity or {})
    missing=sorted(expected.keys()-actual.keys())
    extra=sorted(actual.keys()-expected.keys())
    misplaced=[];malformed=[]
    for key,v in expected.items():
        if key not in actual:continue
        r=actual[key]
        if not isinstance(r,dict):
            malformed.append(key)
            continue
        if not vector(r.get('xyz_mm')) or math.dist(v['xyz_mm'],r['xyz_mm'])>1e-6:misplaced.append(key)
        if not matrix(r.get('force_matrix_n')) or not matrix(r.get('moment_matrix_n_mm')):malformed.append(key)
    return {'pass':bool(expected) and not any((missing,extra,misplaced,malformed)),
            'required':len(expected),'observed':len(actual),'missing':missing,'extra':extra,
            'misplaced':misplaced,'malformed':malformed,'position_tolerance_mm':1e-6,
            'scope':'Source restraint identities, points and finite force and couple matrices. Equilibrium and refinement are evaluated by the solver.'}

def transfer_totals(gravity):
    """Resultant loads on external restraints about the enclosure origin."""
    loads=flatten(gravity)
    def resultant(group):
        force=[];moment=[]
        for row in range(3):
            jr=(row+1)%3;kr=(row+2)%3
            force.append([math.fsum(p['force_matrix_n'][row][j] for p in group)for j in range(3)])
            moment.append([math.fsum(p['moment_matrix_n_mm'][row][j]
                                     +p['xyz_mm'][jr]*p['force_matrix_n'][kr][j]
                                     -p['xyz_mm'][kr]*p['force_matrix_n'][jr][j]
                                     for p in group)for j in range(3)])
        return dict(force_matrix_n=force,moment_matrix_n_mm=moment)
    out={name:resultant([v for k,v in loads.items() if k[0]==name])for name in GROUPS}
    out['all']=resultant(loads.values())
    out['origin_mm']=[0,0,0]
    return out

def report(d,nominal,full,bases):
    h=d['routing'].get('retention')
    if h is None:
        return dict(stage=d['stage'],available=False,reason='Fixture has no wire support network.')
    anchors={t['anchor'] for t in h['trees'].values()}
    if set(bases)!=anchors or anchors-full.keys():raise ValueError('Missing or unexpected printed base properties')
    v=nominal.get('routing',{}).get('retention',{})
    gravity=v.get('gravity')
    check=coverage(d,gravity)
    core=nominal.get('printed_ligaments',{}).get('pass',False)
    return dict(stage=d['stage'],source='cases/nominal-selected.json',schedule='wire-schedule.json',
                solver='experiments/mechanical_r2_routing_support.py',plan='configs/mechanical-r2/routing-retention-053.json',
                environment_and_hashes='manifest.json',solver_metadata='gravity includes the producer’s numerical scenario, refinement, equilibrium and proof results.',
                resultant=transfer_totals(gravity)if check['pass'] else None,
                native_properties='native-properties.json',available=gravity is not None,
                selected_static_pass=nominal.get('pass',False),
                printed_ligaments_pass=core,conditional_retention_pass=v.get('pass',False) and check['pass'] and core,physical_validation=False,
                units=dict(xyz='mm',force='N',moment='N mm',volume='mm³',volume_inertia='mm⁵'),
                axes='Installed enclosure XYZ. xyz_mm is the force application point and origin of the associated free couple.',
                gravity_axes='Matrix columns represent loads under unit gravity toward +X, +Y, +Z respectively. Rows are components in enclosure XYZ. Multiply by a unit direction for a specific 1g orientation.',
                reaction_sign='Matrices give the load exerted by the modeled network on the external restraint. Negate these force and moment vectors for the reactions acting on the network.',
                shift_moment='At point o the moment equals the given couple plus (xyz_mm − o) crossed with the force. Use lengths in mm.',
                families=dict(coupled='Conductor weight, assumed bonded resin weight and gross printed branch weight. The sites redistribute the load throughout their connected network.',
                              split='Split guide calculations cover the corresponding main lead. The zero-offset transverse restraint is a sensitivity scenario. Contact offset, unilateral engagement and load sharing between floor and deck require measurement.'),
                bookkeeping=dict(vehicle='Use net fused parent properties, actual conductor lengths and estimated retained adhesive mass once for whole-vehicle mass and inertia. Reaction matrices represent internal transfer.',
                     local='For local frame analysis applying all network loads, use the base properties below for direct parent weight. The removed guides, modeled wire segments and tack bands already contribute gravity through those loads. The split guide support bodies remain part of the base and floor. Apply terminal and root loads at their stated sites.',
                     mass_basis='The solver uses gross unbored branch sections and separate mass assumptions for wire and tacks. These are scenario weights. Reconcile with net installed masses before applying a measured vehicle model. Do not add reaction loads to the direct gravity of the same members.'),
                parents={k:dict(fused=full[k],base=bases[k])for k in sorted(anchors)},
                sites=targets(d),tack_labels=h['bonds'],load_basis=h['load_basis'],
                qualification='Incremental gravity around the assumed stress-free reference. Preload, slip, creep, impact, terminal compliance and parent flexibility require independent assessment. Mesh refinement describes a numerical comparison.',
                coverage=check,gravity=gravity)
