"""053 passive harness ribs and conditional, gravity-loaded wire clearance."""
import json
import math
from collections import defaultdict

from experiments import mechanical_r2_routing as r
from experiments.mechanical_r2_routing import arc, arc_point

PLAN='configs/mechanical-r2/routing-retention-053.json'
PDF='research/sources/mechanical-r2-routing-053/routing-epotek-301.pdf'
MATERIALS='research/sources/mechanical-r2-routing-053/routing-materials.json'
MODULE='experiments/mechanical_r2_routing_support.py'
MANUAL='https://products.meridianadhesives.com/storage/downloads/bjmbyotbrbkyg8dpbwqlggzjq4v5i0tw/301.pdf'
VENDOR='https://www.hisco.com/Product/301-8OZ-17997'
COPPER='https://alloys.copper.org/alloy/C11000'
DENSITY=25/(20/1.15+5/.87)
MPN='301/8OZ'
STOCK='custom/'+MPN
ROOT_BUDGET=.012
RELIEF=.82
RELIEF_FINISH=.10
INCIDENTAL_MARGIN=.50
EYE_HALF_LENGTH=8.
BORE_HALF_LENGTH=5.
WALL=.50

def split_guide(d):
    from experiments import mechanical_r2_study as st
    ins=d['instances']
    region=st.cad.primitive
    z=21.43403325088777
    deck=ins['frame/deck-0']
    floor=ins['frame/base']
    for part,sign,reach in [(deck,1,63-z),(floor,-1,z-2)]:
        st.union(part,region([178.3,137,z+3.8 if sign>0 else 2],[3.4,3,reach-3.8]))
        st.union(part,region([178.3,132.8,z if sign>0 else z-3.8],[3.4,11.9,3.8]))
        for y in [136.25,141.25]:
            st.cut(part,region([178.2,y-1.875,z-1.875],[3.6,3.75,3.75]))
    sites={}
    permissions=[]
    for i in range(2):
        k=f'harness/pack/main/{i}'
        path=ins[k]['path']
        at=0.
        for seg in map(arc,path):
            at+=seg['length_mm']
            if abs(seg['b'][0]-180)<1e-5:break
        else:raise ValueError('Main lead misses split guide')
        sites[k]=[[at,'split battery guide']]
        for anchor in [deck['id'],floor['id']]:
            permissions.append(dict(pair=[anchor,k],region=region([178.25,132.7,z-3.8],[3.5,12,7.6])))
    volume_mm3=3.4*(3*(61-7.6)+11.9*7.6-2*3.75**2)
    return dict(analytic_added_mm3=volume_mm3,halves=[floor['id'],deck['id']],sites=sites,permissions=permissions,
                section_mm=[3.75,3.75],engagement_mm=3.4,radial_gap_mm=.125*math.sqrt(2),
                release='The lower guide leaves with the floor. The leads can drop away from the upper half while unplugging. Verify floor seating, OD, lateral wear and guide strain.')

EYE=.080
LENGTH=1.25
PETG='research/sources/mechanical-r2-2026-12-05/raw/prusament-petg-tds.pdf'

def prepare(root,d):
    from experiments import mechanical_r2_study as st
    h=d['routing'];ins=d['instances']
    cfg=json.loads((root/PLAN).read_text())
    import hashlib
    if hashlib.sha256((root/r.PATHS).read_bytes()).hexdigest()!=cfg['provenance']['fixed_path_sha256']:
        raise ValueError('Guide plan wire path digest mismatch')
    if set(cfg['sites'])-{rt['shape'] for rt in h['routes'].values()}:
        raise ValueError('Unknown wire in support plan')
    h['source_paths'].extend([PLAN,PDF,PETG,MATERIALS,MODULE])
    split=split_guide(d)
    groups=defaultdict(list);mapping={}
    for part in cfg['blocks']:
        groups[part['tree']].append(part)
        mapping[part['id']]=part['tree']
    held=defaultdict(list)
    bonds=[];spans={};gross=0;max_volume=0
    for rt in h['routes'].values():
        k=rt['shape']
        length=rt['check']['length_mm']
        sites=[[0.,'terminal A']]
        for i,(at,bid) in enumerate(cfg['sites'].get(k,[])):
            t=mapping[bid]
            label='tack/'+k.removeprefix('harness/')+'-'+str(i)
            held[t].append(dict(wire=k,at=at,bond=label,branch=bid))
            sites.append([at,t])
            bonds.append(label)
            od=ins[k]['od_mm']
            band=r.subpath(ins[k]['path'],at-LENGTH/2,at+LENGTH/2)
            patch=r.tube_descriptor(d,label,dict(od_mm=od+EYE*2,source=MANUAL,reference=None),band,od)
            patch.update(kind='tack',role='adhesive',mpn=MPN,retainer=t,wire=k)
            min_od=od-.1016 if rt['spec'].get('awg') in (20,22) else od
            max_volume+=math.pi*LENGTH*((od/2+EYE+.010)**2-(min_od/2)**2)
            gross+=math.pi*LENGTH*((od/2+EYE)**2-(od/2)**2)
        sites.extend(split['sites'].get(k,[]))
        sites.append([length,'terminal B'])
        stiff,mass,limit=stiffness_spec(rt)
        spans[k]=dict(sites=sites,limit_mm=limit,max_span_mm=max(b[0]-a[0]for a,b in zip(sites,sites[1:])),
                      stiffness_n_mm2=stiff,line_mass_g_mm=mass)
    trees={}
    for t,branches in groups.items():
        base=branches[0]['base']
        rec=dict(id=t,blocks=branches,anchor=base,wire_seats=held[t],radial_relief_mm=RELIEF)
        rec['bores']=[]
        for k,i,delta,*extent in cfg.get('bores',{}).get(t,[]):
            rec['bores'].append(dict(wire=k,section=i,diameter_mm=ins[k]['od_mm']+2*delta,
                                     extent=extent,source_segment=ins[k]['path'][i]))
        trees[t]=rec
        ins[base].setdefault('integral_guides',[]).append(rec)
    kit=8*28.349523125
    h['inventory_overrides'][STOCK]=dict(mpn=MPN,quantity=len(bonds),quantity_unit='bonded tack band',
        description='EPO-TEK 301 metered into retained wire eyes after threading',
        procurement_quantity=1,procurement_unit='8 oz two-component kit',
        package_mass_g=kit,gross_volume_mm3=gross,alpha_tolerance_max_tack_mm3=max_volume,gross_mass_g=gross*DENSITY/1000,density_g_cm3=DENSITY,
        manual_url=MANUAL,vendor_url=VENDOR,source=MANUAL,unit_price_usd=93.22,
        price_basis=dict(source=VENDOR,observed_date='2026-12-05',basis='USD per 8 oz kit. Verify fill by mass.'),
        mass=dict(source='Volume of fitted bands × estimated cured density. Additive volumes of A:B at 20:5 by mass, SG 1.15/0.87. Measure cure shrinkage, spreading and actual density.'),
        process='Supplier limits mixed batches to 25 g. Verify pot life, cure and surface adhesion. Nominal tack volume excludes wicking. Measure actual dispensed mass.')
    h['retention']=dict(trees=trees,split=split,spans=spans,bonds=bonds,
        printed=dict(parent_ids=sorted(set(v['anchor']for v in trees.values())),
                     gross_added_volume_mm3=sum(math.prod(r.sub(b['high'],b['low']))for b in cfg['blocks']),
                     manual=PETG,density_g_cm3=1.27,procurement='Integral to existing printed parents. Count final native parent volumes only.'),
        eyes=dict(minimum_wall_mm=WALL,aperture_half_length_mm=BORE_HALF_LENGTH,bearing_half_length_mm=EYE_HALF_LENGTH,tack_length_mm=LENGTH,radial_gap_mm=EYE,bore_diameter_allowance_mm=.02,
                  alpha3051_od_mm=[1.524,1.6256],alpha3053_od_mm=[1.7018,1.8034],
                  alpha3051_bore_mm=[1.7656,1.8056],alpha3053_bore_mm=[1.9434,1.9834],
                  free_center_play_mm=[.07,.1408],bonded_play_proof_mm=.010,
                  other_crossings='Unrelated bore diameter is 1.64 mm larger than the maximum jacket diameter. Allow 0.10 mm radial finishing error. Require at least 0.50 mm remaining after both 1g motions. An intended aperture extends at most 5 mm in either direction from its assigned tack. A further 3 mm transition on each side remains inside the local bearing region. Verify a 0.50 mm continuous PETG wall over the entire bonded length and a 0.50 mm connected ligament to the substrate. Demonstrate print resolution after finish on sectioned coupons.'),
        procedure='Print the integral skeleton and finish the curved guides with flexible abrasive cord and diameter gauges. Assemble the empty rack. Thread jacketed, unterminated ends through marked guides in route order with a draw cord. For J1102 draw the split, tinned ends before soldering. Stage a temporary draw line through each guide sequence while stacking the empty decks, and leave flexible dispensing access before fitting crowded neighbors. Verify bore finish and stock OD at each guide. Fixture all paths and inspect bends and continuity. Meter capillary tack bands into assigned eyes from an accessible guide mouth. The nominal band represents a minimum engagement within the bore. Actual resin may wick along the channel. Verify delivered mass and wetting on sectioned coupons and each installed band by optical inspection. Respect resin working time and product handling instructions. Cure before terminating or installing boards, battery and moving leads. Check assembly and dispensing access on the physical rack.',
        service='Closed eyes retain the wire mechanically. The tack must arrest axial slip and rotation. Replace the passive rack as a unit for field service. Bench wire replacement needs terminal extraction, cutting old leads, removal of cured bonds, bore requalification and rethreading. Split battery support opens with the underside. Receiver and donor leads are free of permanent rack bonds.',
        load_basis=dict(acceleration_g=1.,axis='arbitrary static direction',root_motion_budget_mm=ROOT_BUDGET,
                        source=COPPER,elastic_modulus_ksi=17000,rigidity_modulus_ksi=6400,
                        source_scope='Reference C11000. Actual tinned wire alloy, strand lay and effective stiffness require coupon testing.',
                        strand_mm=.254,strand_count=[7,10],bending_formula='n E π d⁴ / 64',torsion_formula='n G π d⁴ / 32',
                        alpha_criteria='Use isotropic bending/torsional rigidity below the independent straight-strand sums. No jacket stiffness credit. Scenario values 100/145 N mm² and mass 6/8 g/m require fitted measurements and recalculation.',
                        oem_criteria='Factory wire stiffness and mass are scenario inputs to verify on coupons. Verify terminal stiffness, residual bending stress, creep and delivered shape. The calculated envelope covers 1g at rest. Shock, vibration and handling require separate bench tests.'))
    h['retention']['load_basis'].update(
        scenario='One deterministic set of isotropic effective properties. Coupling redistributes reaction and displacement as stiffness changes. No certification over a property interval. Fit and rerun using measured stiffness, mass, section and joint response.',
        reference='Incremental gravity from stress-free preformed curved stock of exact installed length. No curvature mismatch, cure shrinkage, prestress stiffness, terminal preload or residual stress. Measure released shape, springback, retained forces and couples at zero gravity. Require negligible initial demand and mismatch relative to the verified budget or solve an initially stressed contact model. Test combined measured preload and gravity proof on formed assemblies.',
        boundary='Six fixed translation and rotation coordinates at both lead ends and each rib root. Requires verified strain relief at each crimp and OEM exit, rigid donor termination beyond the proxy and positive clamping at parked AUX. Provisional boundary positions do not establish such restraint. For a straight span the pinned bending deflection can be five times the fixed-end value. Measure restraint rotation, compliance and differential movement.',
        displacement_budget='0.012 mm root/terminal and 0.010 mm residual play must bound their contributions everywhere along each path, including rotations and differential motion. Requires installed measurement or coupled frame analysis.',
        ligaments='Net volume is a stiffness proxy only. A nearly severed local ligament may control bending and torsion. Gross square section for axial/shear and mass. Test minimum ligaments, branches and roots under combined force and couple. Correlate the complete assembly.',
        reactions='Forces and couples applied by network to external restraints, at xyz_mm in world coordinates. Rows are XYZ components and columns are +XYZ unit gravity cases. Gross rib, lead and 0.0015 g per band gravity included. Avoid counting these loads again. Split reactions assume zero transverse offset and omit unilateral contact and load sharing between halves.',
        surface='Surface allowance adds section radius times rotation magnitude to centerline translation. Independent maxima are conservative at each discrete point. Mesh comparisons are engineering estimates with no continuous error bound.')
    h['retention']['coverage']=coverage(d,ins)

def coverage(d,shapes):
    h=d['routing']['retention']
    expected=set(h['bonds'])
    present={k for k in shapes if k.startswith('tack/')}
    guide_ids=[x['id'] for k in shapes if k in d['instances']for x in d['instances'][k].get('integral_guides',[])]
    missing=set(h['trees'])-set(guide_ids)
    from collections import Counter
    failures=[]
    seats=Counter((v['wire'],v['at'],t)for t,tree in h['trees'].items()for v in tree['wire_seats'])
    bonds=Counter(v['bond']for tree in h['trees'].values()for v in tree['wire_seats'])
    seats.update((k,at,t)for k,ps in h['split']['sites'].items()for at,t in ps)
    required=Counter((k,at,t)for k,row in h['spans'].items()for at,t in row['sites'][1:-1])
    if seats!=required or bonds!=Counter(expected) or len(expected)!=len(h['bonds']):failures.append('site coverage')
    if set(h['spans'])!={rt['shape']for rt in d['routing']['routes'].values()}:failures.append('route coverage')
    for k,p in h['spans'].items():
        if k not in shapes:failures.append(k);continue
        sites=p['sites']
        length=sum(arc(v)['length_mm']for v in d['instances'][k]['path'])
        if (len(sites)<2 or sites[0][0]!=0 or abs(length-sites[-1][0])>1e-5
            or not all(math.isfinite(x)for x,_ in sites)
            or not all(math.isfinite(x)and x>0 for x in (length,p['limit_mm'],p['stiffness_n_mm2'],p['line_mass_g_mm'],d['instances'][k]['od_mm']))):
            failures.append(k)
        for a,b in zip(sites,sites[1:]):
            if b[0]<=a[0] or b[0]-a[0]>p['limit_mm']+1e-5:failures.append(k)
        for at,t in sites[1:-1]:
            if t=='split battery guide':
                if set(h['split']['halves'])-set(shapes):failures.append(t)
                continue
            if t not in h['trees']:failures.append(t);continue
            rec=h['trees'][t]
            if rec['anchor'] not in shapes:failures.append(t)
    return {'pass':expected==present and not (failures or missing) and len(guide_ids)==len(h['trees']),
            'missing':sorted(expected-present),'extra':sorted(present-expected),'missing_features':sorted(missing),
            'broken':failures,'feature_count':len(guide_ids),'tack_count':len(expected)}
def positive(*values):
    if any(not math.isfinite(v) or v<=0 for v in values):
        raise ValueError('Expected positive finite section or integration parameters')

def reaction_record(x,f,m):
    import numpy as np
    return dict(xyz_mm=list(map(float,x)),force_matrix_n=f.tolist(),moment_matrix_n_mm=m.tolist(),
                force_n=float(np.linalg.norm(f,ord=2)),moment_n_mm=float(np.linalg.norm(m,ord=2)))

def clamped_response(path,stiffness,line_mass,step_mm=1.):
    """Linear 3D elastic rod at 1g. Terminal reaction enforces six fixed end coordinates."""
    import numpy as np
    positive(step_mm,stiffness,line_mass)
    seg=list(map(arc,path))
    pos=[];width=[]
    for p in seg:
        n=max(1,math.ceil(p['length_mm']/step_mm))
        h=p['length_mm']/n
        for i in range(n):
            pos.append(arc_point(p,(i+.5)*h))
            width.append(h)
    x=np.array(pos)-seg[0]['a']
    h=np.array(width)[:,None,None]
    def skew(v):
        m=np.zeros((len(v),3,3))
        m[:,0,1]=-v[:,2];m[:,1,0]=v[:,2]
        m[:,0,2]=v[:,1];m[:,2,0]=-v[:,1]
        m[:,1,2]=-v[:,0];m[:,2,1]=v[:,0]
        return m
    def integrate(a):return np.cumsum(a,axis=0)-.5*a
    cross_x=skew(x)
    i3=np.tile(np.eye(3),(len(x),1,1))
    remainder=h.sum()-integrate(h)
    q=line_mass*.00980665
    f=remainder*i3*q
    moment=(np.sum(h*cross_x,axis=0)-integrate(h*cross_x)-cross_x*remainder)*q
    # Six unknown terminal force and couple components. Minimize complementary
    # energy, including isotropic axial/shear stiffness (N) and bending/twist (N mm²).
    axial=1000.
    end=np.array(seg[-1]['b'])-seg[0]['a']
    a=np.concatenate([skew(end-x),i3],axis=2)
    b=np.concatenate([i3,0*i3],axis=2)
    ta=a.transpose(0,2,1)*h/stiffness;tb=b.transpose(0,2,1)*h/axial
    reaction=-np.linalg.solve(np.sum(ta@a+tb@b,axis=0),np.sum(ta@moment+tb@f,axis=0))
    rotation=(moment+a@reaction)*h/stiffness
    u=integrate((f+b@reaction)*h/axial+cross_x@rotation)-cross_x@integrate(rotation)
    delta=np.linalg.svd(u,compute_uv=False)[:,0].max()
    forces=[reaction[:3]+np.eye(3)*q*h.sum(),reaction[:3]]
    moments=[q*np.sum(h*cross_x,axis=0)+skew(end[None,:])[0]@reaction[:3]+reaction[3:],reaction[3:]]
    return dict(deflection_mm=float(delta),load_n=float(q*h.sum()),
                reactions_n=[float(np.linalg.norm(v,ord=2)) for v in forces],
                moments_n_mm=[float(np.linalg.norm(v,ord=2)) for v in moments])

def stiffness_spec(route):
    key=route['shape']
    if '/pack/main' in key:return 400.,.033,65.
    if '/pack/balance' in key:return 45.,.007,65.
    if '/donor-servo' in key:return 35.,.006,30.
    if '/receiver' in key:return 35.,.006,75.
    if '/pigtail' in key:return 130.,.014,70.
    return (145.,.008,70.) if route['spec']['awg']==20 else (100.,.006,70.)
def pin_response(path,sites,stiffness,line_mass,play,step_mm=1.,radius=0.,detail=False):
    """3D rod pinned transversely at each guide, free to rotate and slide axially."""
    import numpy as np
    positive(step_mm,stiffness,line_mass)
    if len(play)!=len(sites) or any(not math.isfinite(v) or v<0 for v in [radius,*play]):
        raise ValueError('Invalid pin play or wire radius')
    bases=[]
    length=sum(v['length_mm']for v in map(arc,path))
    pos=[];width=[];bands=[];pins=[];directions=[]
    for i,(a,b)in enumerate(zip([0,*sites],[*sites,length])):
        positive(b-a)
        seg=list(map(arc,r.subpath(path,a,b)))
        for p in seg:
            n=max(1,math.ceil(p['length_mm']/step_mm))
            h=p['length_mm']/n
            for j in range(n):
                pos.append(arc_point(p,(j+.5)*h));width.append(h);bands.append(i)
        pins.append(p['b']);directions.append(p['exit'])
    x=np.array(pos)-path[0][0]
    pins=np.array(pins)-path[0][0]
    h=np.array(width)[:,None,None];bands=np.array(bands)
    def skew(v):
        m=np.zeros((len(v),3,3))
        m[:,0,1]=-v[:,2];m[:,1,0]=v[:,2]
        m[:,0,2]=v[:,1];m[:,2,0]=-v[:,1]
        m[:,1,2]=-v[:,0];m[:,2,1]=v[:,0]
        return m
    def integrate(a):return np.cumsum(a,axis=0)-.5*a
    cross_x=skew(x)
    i3=np.tile(np.eye(3),(len(x),1,1))
    remainder=h.sum()-integrate(h)
    q=line_mass*.00980665
    f=remainder*i3*q
    moment=(np.sum(h*cross_x,axis=0)-integrate(h*cross_x)-cross_x*remainder)*q
    axial=1000.
    ma=[skew(pins[-1]-x),i3];mb=[i3,0*i3]
    for i,pt in enumerate(pins[:-1]):
        t=directions[i]
        n=r.unit(r.cross(t,[0,1,0]if abs(t[1])<.8 else [1,0,0]))
        b=np.array([n,r.cross(t,n)]).T
        bases.append(b)
        active=(bands<=i)[:,None,None]
        ma.append((skew(pt-x)@b)*active)
        mb.append(b*active)
    a=np.concatenate(ma,axis=2);b=np.concatenate(mb,axis=2)
    ta=a.transpose(0,2,1)*h/stiffness;tb=b.transpose(0,2,1)*h/axial
    K=np.sum(ta@a+tb@b,axis=0)
    gap=np.eye(6+2*len(sites))[:,6:]*np.repeat(play,2)
    rhs=np.concatenate([-np.sum(ta@moment+tb@f,axis=0),gap],axis=1)
    reaction=np.linalg.solve(K,rhs)
    rot=a@reaction;rot[:,:,:3]+=moment
    rot*=h/stiffness
    force=b@reaction;force[:,:,:3]+=f
    u=integrate(force*h/axial+cross_x@rot)-cross_x@integrate(rot)
    def mag(m):return np.linalg.svd(m,compute_uv=False)[...,0]
    theta=integrate(rot)
    gravity=mag(u[:,:,:3])+radius*mag(theta[:,:,:3])
    offset=np.zeros(len(u))
    for i in range(len(sites)):offset+=mag(u[:,:,3+i*2:5+i*2])+radius*mag(theta[:,:,3+i*2:5+i*2])
    reactions=[float(mag(reaction[6+i*2:8+i*2,:3]))for i in range(len(sites))]
    if detail:
        # End A is recovered by statics. Equilibrium constructed this way
        # cannot validate the solve, so gate compatibility independently.
        residual=K@reaction-rhs
        translation=np.r_[0:3,6:len(rhs)]
        err=float(np.abs(residual[translation]).max())
        ang=float(np.abs(residual[3:6]).max())
        valid=np.isfinite(reaction).all() and err<=1e-9 and ang<=1e-10
        origin=np.asarray(path[0][0])
        Bf,Bm=reaction[:3,:3],reaction[3:6,:3]
        Af=q*h.sum()*np.eye(3)+Bf
        Am=q*np.sum(h*cross_x,axis=0)+skew(pins[-1:])[0]@Bf+Bm
        posts=[]
        for i,basis in enumerate(bases):
            f=basis@reaction[6+2*i:8+2*i,:3]
            Af+=f;Am+=skew(pins[i:i+1])[0]@f
            posts.append(reaction_record(origin+pins[i],-f,np.zeros((3,3))))
        return dict(load_peak_mm=float(gravity.max()),play_peak_mm=float(offset.max()),
                    combined_mm=float((gravity+offset).max()),reactions_n=reactions,
                    compatibility=dict(translation_mm=err,rotation_rad=ang,valid=bool(valid)),
                    terminals=dict(A=reaction_record(origin,Af,Am),B=reaction_record(origin+pins[-1],-Bf,-Bm)),posts=posts)
    return gravity,offset,np.cumsum(width)-np.array(width)*.5,reactions
def elastic_network(d,step_mm=3.,measurements=None):
    """Condensed shear-flexible isotropic 3D beam elements, solved at all free nodes."""
    import numpy as np
    from scipy.sparse import coo_matrix
    from scipy.sparse.linalg import spsolve
    h=d['routing']['retention']
    xyz=[];mass=[];fixed=set();elements=[];ties=[];seatnodes={}
    def node(p):
        xyz.append(np.array(p,dtype=float));mass.append(0.)
        return len(xyz)-1
    def beam(i,j,K,G,grams):
        elements.append((i,j,K,G))
        mass[i]+=grams*.5;mass[j]+=grams*.5
    def skew(v):
        x,y,z=v
        return np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
    positive(step_mm)
    terminals={};radii={}
    ends={};sections={}
    for k,span in h['spans'].items():
        positive(span['stiffness_n_mm2'],span['line_mass_g_mm'])
        if '/pack/main/' in k:continue
        path=d['instances'][k]['path']
        at=0.;last=node(path[0][0]);fixed.add(last)
        first=last
        pmap={}
        zones=[]
        sites=[a for a,b in span['sites'][1:-1]]
        for v in map(arc,path):
            l=v['length_mm'];ids=[last]
            bounds=[0]+[x-at for x in sites if at+1e-6<x<at+l-1e-6]+[l]
            for u,t in zip(bounds,bounds[1:]):
                n=max(1,math.ceil((t-u)/step_mm))
                for i in range(1,n+1):
                    j=node(arc_point(v,u+(t-u)*i/n))
                    beam(last,j,span['stiffness_n_mm2'],1000.,span['line_mass_g_mm']*(t-u)/n)
                    last=j;ids.append(j)
                for x in sites:
                    if abs(at+t-x)<1e-6:pmap[x]=last
            zones.append(ids);at+=l
        fixed.add(last)
        terminals[k]=dict(A=first,B=last)
        if 'od_mm' in d['instances'][k]:
            positive(d['instances'][k]['od_mm'])
            radii.update({n:d['instances'][k]['od_mm']/2 for n in range(first,last+1)})
        ends[k]=pmap;sections[k]=zones
    roots={};Rgroup=defaultdict(list)
    for tree,rec in h['trees'].items():
        blocks=rec['blocks'];local={};ports=defaultdict(dict)
        for b in blocks:
            a=np.array(b['low']);z=np.array(b['high']);axis=b['axis']
            loc=(a+z)/2;loc[axis]=z[axis] if b['sign']>0 else a[axis]
            direction=np.eye(3)[axis]*-b['sign'];length=z[axis]-a[axis]
            positive(*(z-a))
            w=min(z[x]-a[x]for x in range(3)if x!=axis)
            local[b['id']]=(loc,direction,length,w)
        def socket(b,p):
            loc,t,l,w=local[b];u=max(0.,min(l,float((p-loc)@t)))
            for pos,idx in ports[b].items():
                if abs(pos-u)<.05:return idx
            j=node(loc+t*u);ports[b][u]=j
            Rgroup[tree].append(j)
            return j
        for b in blocks:
            q=b['id'];loc,t,l,w=local[q];base=socket(q,loc)
            socket(q,loc+t*l)
            if b['base'] in local:
                parent=socket(b['base'],loc)
                ties.append((parent,base,1000.,10000.,None))
            else:fixed.add(base);roots[tree]=base
        for pad in rec['wire_seats']:
            i=ends[pad['wire']][pad['at']]
            j=socket(pad['branch'],xyz[i])
            ties.append((j,i,5.,100.,pad['bond']))
            mass[j]+=.0015
        for block in blocks:
            q=block['id'];loc,t,l,w=local[q]
            ratio=(measurements or {}).get('retained_volume_fraction',{}).get(tree,1.)
            positive(ratio)
            K=min(.40,.6*ratio)*1400*w**4/12
            nodes=sorted(ports[q].items())
            radius=.5*math.hypot(*(block['high'][k]-block['low'][k]for k in range(3)if k!=block['axis']))
            for (a,i),(b,j) in zip(nodes,nodes[1:]):
                n=max(1,math.ceil((b-a)/step_mm))
                radii[i]=radius
                for v in range(1,n+1):
                    end=j if v==n else node(loc+t*(a+(b-a)*v/n))
                    if v<n:Rgroup[tree].append(end)
                    radii[end]=radius
                    beam(i,end,K,500*w*w,(b-a)*w*w*.00127/n)
                    i=end
    ii=[];jj=[];values=[];special={}
    I=np.eye(3);I6=np.eye(6)
    def prepare(i,j):
        v=xyz[j]-xyz[i]
        mat=np.zeros((6,12))
        mat[:,:6]=-I6;mat[:,6:]=I6
        mat[:3,3:6]=skew(v)
        ids=np.r_[np.arange(i*6,i*6+6),np.arange(j*6,j*6+6)]
        return v,mat,ids
    def stamp(mat,ids):
        ii.append(np.repeat(ids,12));jj.append(np.tile(ids,12));values.append(mat.ravel())
    for i,j,K,GA in elements:
        v,B,ids=prepare(i,j);l=np.linalg.norm(v)
        C=np.zeros((6,6))
        C[:3,:3]=l*(I/GA+(I*l*l-np.outer(v,v))/(3*K))
        C[3:,3:]=I*l/K
        C[:3,3:]=-l*skew(v)/(2*K);C[3:,:3]=C[:3,3:].T
        stamp(B.T@np.linalg.solve(C,B),ids)
    for i,j,k1,k2,label in ties:
        v,B,ids=prepare(i,j)
        q=np.diag([k1]*3+[k2]*3)@B
        if label:special[label]=(q,ids)
        stamp(B.T@q,ids)
    n=len(xyz)*6
    K=coo_matrix((np.concatenate(values),(np.concatenate(ii),np.concatenate(jj))),shape=(n,n)).tocsr()
    free=np.repeat([j not in fixed for j in range(len(xyz))],6)
    result=np.zeros((n,3));load=np.zeros((len(xyz),6,3))
    load[:,:3,:]=np.array(mass)[:,None,None]*.00980665*I
    load=load.reshape(n,3)
    result[free]=spsolve(K[free,:][:,free].tocsc(),load[free])
    if not np.all(np.isfinite(result)):raise ValueError('Elastic model singular')
    delta=result.reshape(-1,6,3)
    x=delta[:,:3,:]
    mag=lambda a:np.linalg.svd(a,compute_uv=False)[...,0]
    center=mag(x)
    rotation=mag(delta[:,3:,:])
    rotational_sweep=rotation*np.array([radii.get(i,0.)for i in range(len(x))])
    peak=center+rotational_sweep
    stresses={}
    for label,(q,ids) in special.items():
        fm=q@result[ids]
        f=float(mag(fm[:3]));m=float(mag(fm[3:]))
        stresses[label]=dict(force_n=f,moment_n_mm=m,slip_mm=f/5,rotation_rad=m/100,
                              force_matrix=fm[:3].tolist(),moment_matrix=fm[3:].tolist(),
                              proof_force_n=max(.03,3*f),proof_moment_n_mm=max(.1,3*m))
    residual=(K@result-load).reshape(-1,6,3)
    load=load.reshape(-1,6,3)
    # Constrained reactions ON network only. Sum moment about world origin.
    total=load.copy()
    idx=sorted(fixed)
    total[idx]+=residual[idx]
    lever=np.array([skew(p)for p in xyz])
    fr=residual[free[::6]]
    norm=lambda a:float(mag(a).max(initial=0.))
    eq=dict(force_balance_n=norm(total[:,:3].sum(axis=0)),
            moment_balance_n_mm=norm((lever@total[:,:3]+total[:,3:]).sum(axis=0)),
            free_force_n=norm(fr[:,:3]),free_moment_n_mm=norm(fr[:,3:]))
    fs=float(sum(mass)*.00980665)
    ms=float(mag(lever@load[:,:3]).sum())
    local=norm(load[:,:3])
    limits=dict(force_balance_n=1e-8+fs*1e-6,moment_balance_n_mm=1e-6+ms*1e-6,
                free_force_n=1e-9+local*1e-6,free_moment_n_mm=1e-8+step_mm*local*1e-6)
    eq.update(limits=limits,**{'pass':all(eq[k]<=v for k,v in limits.items())})
    def restraint(i):return reaction_record(xyz[i],-residual[i,:3],-residual[i,3:])
    return dict(count=len(xyz),mesh_step_mm=step_mm,force_balance_n=eq['force_balance_n'],residual_n=eq['free_force_n'],equilibrium=eq,
        tack=stresses,sections={k:[float(peak[g].max())for g in z]for k,z in sections.items()},
        support={k:float(peak[g].max())for k,g in Rgroup.items()},
        section_rotation_sweep={k:[float(rotational_sweep[g].max())for g in z]for k,z in sections.items()},
        support_rotation_sweep={k:float(rotational_sweep[g].max())for k,g in Rgroup.items()},
        support_center={k:float(center[g].max())for k,g in Rgroup.items()},
        support_rotation={k:float(rotation[g].max())for k,g in Rgroup.items()},
        terminals={k:{end:restraint(i)for end,i in pair.items()}for k,pair in terminals.items()},
        anchors={k:dict(restraint(i),parent=h['trees'][k].get('anchor'))for k,i in roots.items()})


def bore_schedule(d):
    """Broad phase. Center samples <1 mm apart, plus half the sample gap."""
    import numpy as np
    from scipy.spatial import cKDTree
    allp=[];sec=[];names=[];radii=[]
    for k in d['routing']['retention']['spans']:
        p=d['instances'][k]
        if k.startswith(('harness/pack/','harness/receiver/','harness/donor-servo/')):continue
        for i,segment in enumerate(p['path']):
            pts=list(r.sample([segment],.8))
            sec.extend([len(names)]*len(pts));allp.extend(pts)
            names.append((k,i));radii.append(p['od_mm']/2)
    if not allp:return {t:[] for t in d['routing']['retention']['trees']}
    pts=np.array(allp);idx=cKDTree(pts)
    sections=np.array(sec);rad=np.array(radii)
    result={}
    for tree,rec in d['routing']['retention']['trees'].items():
        cut=set()
        held={p['wire'] for p in rec['wire_seats']}
        for block in rec['blocks']:
            a,b=np.array(block['low']),np.array(block['high'])
            picked=np.array(idx.query_ball_point((a+b)*.5,np.linalg.norm(a-b)*.5+3),dtype=int)
            delta=np.maximum(0,np.maximum(a-pts[picked],pts[picked]-b))
            mask=np.sum(delta**2,axis=1) <= (rad[sections[picked]]+RELIEF+.405)**2
            cut.update(sections[picked[mask]])
        rows=[]
        for k,i in (names[n] for n in sorted(cut)):
            if k not in held:
                rows.append((k,i,RELIEF))
                continue
            wire=d['instances'][k]
            sites=[p['at']for p in rec['wire_seats']if p['wire']==k]
            origin=sum(arc(v)['length_mm']for v in wire['path'][:i])
            path=[wire['path'][i]]
            length=arc(path[0])['length_mm']
            stops={q-origin+h for q in sites for h in (-BORE_HALF_LENGTH,BORE_HALF_LENGTH)}
            marks=[0]+sorted(x for x in stops if 1e-5<x<length-1e-5)+[length]
            for a,b in zip(marks,marks[1:]):
                midpoint=origin+.5*(a+b)
                gap=EYE if min(abs(p-midpoint)for p in sites)<BORE_HALF_LENGTH else RELIEF
                if len(marks)==2:
                    rows.append((k,i,gap))
                    continue
                ps=np.array(list(r.sample(r.subpath(path,a,b),.8)))
                if any(np.linalg.norm(np.maximum(0,np.maximum(np.array(v['low'])-ps,ps-v['high'])),axis=1).min()
                       <=wire['od_mm']/2+gap+.405 for v in rec['blocks']):
                    rows.append((k,i,gap,round(a,9),round(b,9)))
        result[tree]=rows
    return result

def cast(blocks,cutters):
    """One continuous printed feature after every scheduled bore."""
    import build123d as b
    boxes=[b.Solid.make_box(*r.sub(p['high'],p['low'])).translate(tuple(p['low'])) for p in blocks]
    from experiments import mechanical_r2_boolean as bo
    base=bo.fuse(boxes[0],*boxes[1:]) if len(boxes)>1 else boxes[0]
    cut=bo.cut(base,*cutters) if cutters else base
    solids=list(cut.solids()) if cut is not None else []
    if len(solids)!=1 or not solids[0].is_valid or solids[0].volume<=1e-6:
        ids=[b.get('id',str(i))for i,b in enumerate(blocks)]
        volumes={str(i):float(v.volume)for i,v in enumerate(solids)}
        boxes={str(i):[list(v.bounding_box().min),list(v.bounding_box().max)]for i,v in enumerate(solids)}
        raise ValueError(f'Expected one valid connected guide {ids}, volumes_mm3={volumes}, boxes_mm={boxes}')
    return solids[0]

def integrated(base,posts):
    from experiments import mechanical_r2_boolean as bo
    shapes=bo.fuse(base,*posts)
    if len(shapes.solids())!=1:raise ValueError('Disconnected integral guides: '+base.label)
    core=shapes.solids()[0]
    if not core.is_valid:raise ValueError('Invalid integrated parent: '+base.label)
    core.label=base.label
    if base.color:core.color=base.color
    return core

VOLUME_TOL=1e-7
ZERO=(0.,0.,0.)

def interval_parts(path,start,stop,*,indexed=False):
    """Split at parent segment boundaries without reconstructing a short arc."""
    if not math.isfinite(start) or not math.isfinite(stop) or start<0 or stop<=start:
        raise ValueError('Invalid interval')
    origin=0.
    intervals=[]
    for index,v in enumerate(map(arc,path)):
        length=v['length_mm']
        a,b=max(start-origin,0.),min(stop-origin,length)
        if b-a>1e-10:intervals.append((index,v,a,b)if indexed else (v,a,b))
        origin+=length
    if stop>origin+1e-10 or not intervals:raise ValueError('Interval exceeds parent')
    return intervals

def interval_solid(v,start,stop,od,inner=0.,offset=ZERO):
    """Keep radius, axis and initial profile of the physical source segment."""
    import build123d as b
    positive(stop-start,od)
    if not (0<=start<stop<=v['length_mm']+1e-8 and 0<=inner<od):
        raise ValueError('Invalid solid interval')
    a=r.sub(v['a'],offset)
    radius=v['radius_mm']
    if radius is None:
        return r.segment_solid(dict(v,a=r.add(a,r.scale(v['t'],start)),
                                     b=r.add(a,r.scale(v['t'],stop))),od,inner)
    partial=r.segment_solid(dict(v,a=a,length_mm=stop-start),od,inner)
    if start==0:return partial
    center=r.add(a,r.scale(v['n'],radius))
    axis=b.Axis(tuple(center),tuple(r.cross(v['t'],v['n'])))
    return partial.rotate(axis,math.degrees(start/radius))

def bore_solid(row,offset=ZERO):
    source=arc(row['source_segment'])
    start,stop=row['extent'] or (0.,source['length_mm'])
    return interval_solid(source,start,stop,row['diameter_mm'],offset=offset)

def band_parts(wire,at):return interval_parts(wire['path'],at-LENGTH/2,at+LENGTH/2)

def tack_solid(wire,at,offset=ZERO):
    import build123d as b
    od=wire['od_mm']
    parts=[interval_solid(*v,od+2*EYE,od,offset)for v in band_parts(wire,at)]
    from experiments import mechanical_r2_boolean as bo
    solid=bo.fuse(parts[0],*parts[1:])if len(parts)>1 else parts[0]
    if len(solid.solids())!=1 or not solid.solids()[0].is_valid:raise ValueError('Invalid tack')
    part=solid.solids()[0]
    part.color=b.Color(.13,.18,.25)
    return part

def annular_deficit(outer,inner,outer_common,inner_common):
    # For nested I ⊂ O, (O ∖ I) ∩ P has measure |O ∩ P| − |I ∩ P|.
    positive(outer,inner,outer-inner)
    if not (math.isfinite(outer_common) and math.isfinite(inner_common)
            and 0<=outer_common<=outer+VOLUME_TOL and 0<=inner_common<=inner+VOLUME_TOL
            and inner_common<=outer_common+VOLUME_TOL):
        raise ValueError('Invalid or nonmonotone common volumes')
    deficit=(outer-inner)-(outer_common-inner_common)
    if deficit < -VOLUME_TOL or deficit>outer-inner+VOLUME_TOL:
        raise ValueError('Common annulus exceeds analytical volume')
    return max(0.,deficit)

def checked_volume(wrapped):
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer
    if wrapped.IsNull()or not BRepCheck_Analyzer(wrapped).IsValid():
        raise ValueError('Invalid native volume operand or result')
    explorer=TopExp_Explorer(wrapped,TopAbs_SOLID)
    result=0.
    while explorer.More():
        p=GProp_GProps()
        BRepGProp.VolumeProperties_s(explorer.Current(),p,1e-11,True,False)
        v=p.Mass()
        positive(v)
        result+=v
        explorer.Next()
    return result

def boolean_volume(a,b,operation):
    from experiments import mechanical_r2_boolean as bo
    return checked_volume(bo.raw(operation,a,b))

def nested_coverage(material,wire,at,inner,outer,offset=ZERO,direct=False,*,_source_material=None):
    """Filled sweeps avoid coincident inner faces in the decisive outer common.

    The optional source materials are actual direct children, indexed by the
    independent full source path. Each source sector has exactly one operand;
    errors never select a neighbor or fall back to the whole Compound.
    """
    if not material.is_valid:raise ValueError('Invalid coverage material')
    expected=math.pi*LENGTH*(outer**2-inner**2)/4
    retained=hole=missing=prior=total=0.
    errors=[];diagnostics=[];sectors=[]
    for source_index,v,a,b in interval_parts(wire['path'],at-LENGTH/2,at+LENGTH/2,indexed=True):
        operand=material if _source_material is None else _source_material[source_index]
        O=interval_solid(v,a,b,outer,offset=offset)
        I=interval_solid(v,a,b,inner,offset=offset)
        # OCCT freezes fully reused inner inputs. Initialize only this fresh
        # owned jacket probe as read-only before its strict state baseline.
        if _source_material is not None:I.wrapped.Free(False)
        vo,vi=(math.pi*(b-a)*x*x/4 for x in (outer,inner))
        total+=vo-vi
        co=ci=deficit=None
        saved=None if _source_material is None else [state(q)for q in (operand,O,I)]
        try:
            if v['radius_mm'] is not None and v['radius_mm']<=outer/2:
                raise ValueError('Invalid tube curvature')
            # The identical centerline, profile frame, and angle imply I ⊂ O.
            if abs(checked_volume(O.wrapped)-vo)>VOLUME_TOL or abs(checked_volume(I.wrapped)-vi)>VOLUME_TOL:
                raise ValueError('Native filled sweep differs from analytic volume')
            co=boolean_volume(O,operand,'common')
            ci=boolean_volume(I,operand,'common')
            deficit=annular_deficit(vo,vi,co,ci)
            missing+=deficit
            retained+=co;hole+=ci
        except Exception as exc:
            errors.append(dict(reason=str(exc),source_index=source_index,start_mm=a,stop_mm=b,outer=vo,inner=vi,outer_common=co,inner_common=ci))
        finally:
            if saved is not None and [state(q)for q in (operand,O,I)]!=saved:
                errors.append(dict(reason='Native source child or filled probe changed',source_index=source_index))
        if direct:
            shell=None;saved_shell=None
            try:
                shell=interval_solid(v,a,b,outer,inner,offset)
                if _source_material is not None:saved_shell=state(shell)
                prior+=boolean_volume(shell,operand,'cut')
            except Exception as exc:diagnostics.append(str(exc))
            finally:
                if saved is not None and ([state(q)for q in (operand,O,I)]!=saved or
                        (saved_shell is not None and state(shell)!=saved_shell)):
                    errors.append(dict(reason='Native source child or annular probe changed',source_index=source_index))
        if _source_material is not None:
            sectors.append(dict(source_index=source_index,start_mm=a,stop_mm=b,
                outer_mm3=vo,inner_mm3=vi,outer_common_mm3=co,inner_common_mm3=ci,missing_mm3=deficit))
    if abs(total-expected)>VOLUME_TOL:errors.append(dict(reason='Incomplete length'))
    result={'pass':not errors and missing<=VOLUME_TOL, 'errors':errors,
            'missing_mm3':None if errors else missing, 'expected_mm3':expected,
            'outer_common_mm3':retained,'inner_common_mm3':hole,'length_mm':LENGTH,
            'thickness_mm':(outer-inner)/2,'volume_tolerance_mm3':VOLUME_TOL,
            'method':'Filled nested sweeps with shared source radius, axis and interval. Gate validity, analytic volumes, bounds and monotonicity. Sum positive deficits across each segment.'}
    if _source_material is not None:result['source_sectors']=sectors
    if direct:
        result.update(direct_cut_mm3=None if diagnostics else prior,direct_diagnostic_errors=diagnostics,
                      direct_agrees=not (diagnostics or errors) and abs(prior-missing)<=VOLUME_TOL)
    return result

def section_retained(post,wire,at,offset=ZERO):
    inner=wire['od_mm']+2*EYE
    return nested_coverage(post,wire,at,inner,inner+2*WALL,offset,direct=True)

def band_analytic(wire,at):
    """Area and first moment of the annular tube, using the source interval."""
    od=wire['od_mm']+2*EYE
    inner=wire['od_mm']
    cross=math.pi*(od*od-inner*inner)/4
    centre=[0.,0.,0.];length=0.
    for v,start,stop in band_parts(wire,at):
        if v['radius_mm'] and v['radius_mm']<=od/2:raise ValueError('Self-overlapping annular section')
        mid=r.arc_point(v,(start+stop)*.5)
        segment=dict(v,mid=mid,length_mm=stop-start)
        q=r.properties(segment,od,inner)
        centre=r.add(centre,r.scale(q['centre_mm'],(stop-start)/LENGTH))
        length+=stop-start
    if abs(length-LENGTH)>1e-9:raise ValueError('Incomplete canonical band')
    return dict(volume_mm3=LENGTH*cross,area_mm2=math.pi*(od+inner)*LENGTH+2*cross,centre_mm=centre)

def band_flags(wrapped,root=True):
    from OCP.TopoDS import TopoDS_Iterator
    names=('Modified','Checked','Orientable','Closed','Infinite','Convex','Locked')
    from OCP.TopAbs import TopAbs_VERTEX,TopAbs_EDGE,TopAbs_FACE
    values=tuple(getattr(wrapped,k)()for k in (names if root else names+('Free',)))
    # The native writer serializes effective vertex tolerance, floored at
    # Precision::Confusion by BRep_Tool. Check the underlying value separately.
    if wrapped.ShapeType() in (TopAbs_VERTEX,TopAbs_EDGE,TopAbs_FACE):
        raw=float(wrapped.TShape().Tolerance())
        if not math.isfinite(raw) or raw<0:raise ValueError('Invalid raw boundary tolerance')
        values+=(raw.hex(),)
    yield values
    it=TopoDS_Iterator(wrapped)
    while it.More():
        yield from band_flags(it.Value(),False)
        it.Next()

def band_membership(wrapped,wire,at):
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    from OCP.TopAbs import TopAbs_IN,TopAbs_OUT
    from OCP.gp import gp_Pnt
    classifier=BRepClass3d_SolidClassifier(wrapped)
    classifier.PerformInfinitePoint(1e-7)
    if classifier.State()!=TopAbs_OUT:return False
    for v,a,b in band_parts(wire,at):
        s=(a+b)*.5
        center=r.arc_point(v,s)
        t=v['t']
        if v['radius_mm']:
            angle=s/v['radius_mm']
            t=r.add(r.scale(t,math.cos(angle)),r.scale(v['n'],math.sin(angle)))
        n=r.unit(r.cross(t,[1,0,0]if abs(t[0])<.8 else [0,1,0]))
        for direction in (n,r.cross(t,n)):
            for side in (-1,1):
                for frac,expect in ((-.5,TopAbs_OUT),(.5,TopAbs_IN),(1.5,TopAbs_OUT)):
                    radius=wire['od_mm']*.5+frac*EYE
                    xyz=r.add(center,r.scale(direction,side*radius))
                    classifier.Perform(gp_Pnt(*xyz),1e-7)
                    if classifier.State()!=expect:return False
    return True

def band_properties(shape):
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.TopAbs import TopAbs_SOLID
    if shape.ShapeType()!=TopAbs_SOLID:raise ValueError('Resin must be exactly one solid')
    V=checked_volume(shape)
    positive(V)
    v=GProp_GProps();a=GProp_GProps()
    BRepGProp.VolumeProperties_s(shape,v,1e-11,True,False)
    BRepGProp.SurfaceProperties_s(shape,a,1e-11,False)
    positive(a.Mass())
    c=v.CentreOfMass()
    xyz=[c.X(),c.Y(),c.Z()]
    if not all(map(math.isfinite,xyz)):raise ValueError('Invalid resin centroid')
    return dict(volume_mm3=V,area_mm2=a.Mass(),centre_mm=xyz)

def band_identity(band,wire,at,offset=None):
    """Exact equality to the canonical resin BRep plus independent analytic properties.

    OCCT TShape Free records whether the object is frozen against editing.
    https://occt3d.com/dev/doc/refman/html/class_topo_d_s___t_shape.html
    https://github.com/Open-Cascade-SAS/OCCT/blob/V8_0_1/src/ModelingData/TKBRep/BinTools/BinTools_ShapeSet.cxx
    Compare pristine serializations too, guarding against round-trip drift.
    Only a fresh reference or an independent copied root is ever modified.
    """
    import hashlib
    from build123d.persistence import serialize_shape,deserialize_shape
    report={'pass':False,'byte_equal':False,'method':'Exact canonical resin solid',
            'normalized_flag':'Free on root only','tolerance_comparison':'Exact raw vertex, edge and face values','limits':dict(volume_mm3=VOLUME_TOL,area_mm2=1e-6,centre_mm=1e-6)}
    def encode(t):
        saved=serialize_shape(t)
        if not saved:raise ValueError('Empty resin serialization')
        return saved
    try:
        actual=band.wrapped
        saved=encode(actual)
        ref=(tack_solid(wire,at) if offset is None else move(tack_solid(wire,at,offset),pose(offset))).wrapped
        report["parent_datum_mm"]=offset
        # Each source reference is newly reconstructed. Matching this one flag
        # BEFORE reads proves equality on the original bytes as well as copies.
        ref.Free(actual.Free())
        pristine=encode(ref)
        same_flags=list(band_flags(ref))==list(band_flags(actual))
        x=deserialize_shape(saved);y=deserialize_shape(pristine)
        x.Free(False);y.Free(False)
        a,b=encode(x),encode(y)
        report.update(byte_equal=(a==b),original_equal=(saved==pristine),flags_equal=same_flags,
                      installed_sha256=hashlib.sha256(a).hexdigest(),reference_sha256=hashlib.sha256(b).hexdigest())
        if saved!=pristine or a!=b or not same_flags:
            report['reason']='Canonical BRep differs'
            return report
        source=band_analytic(wire,at)
        ox=band_properties(actual);oy=band_properties(ref)
        residual={}
        for key,v in source.items():
            residual[key]=max(math.dist(q[key],v) if key=='centre_mm' else abs(q[key]-v) for q in (ox,oy))
        report.update(analytic=source,installed=ox,reference=oy,residual=residual,
                      radial_classification=band_membership(x,wire,at),
                      source_unchanged=(saved==encode(actual)))
        report['pass']=report['source_unchanged'] and report['radial_classification'] and all(
            v<=report['limits'][k] for k,v in residual.items())
        return report
    except Exception as exc:
        report['error']=repr(exc)
        return report

def band_nested_diagnostic(band,wire,at):
    """Historical coincident Boolean measurement on an independent copy."""
    import build123d as b
    from build123d.persistence import serialize_shape,deserialize_shape
    try:
        copy=b.Compound.cast(deserialize_shape(serialize_shape(band.wrapped)))
        return nested_coverage(copy,wire,at,wire['od_mm'],wire['od_mm']+2*EYE,direct=True)
    except Exception as exc:
        return {'pass':False,'error':repr(exc)}

def band_engaged(band,wire,at,detail=False,*,offset=None):
    check=band_identity(band,wire,at,offset)
    if detail:
        check['nested_diagnostic']=band_nested_diagnostic(band,wire,at)
        return check
    return check['pass']

def _jacket_children(installed,count):
    """Actual ordered native children; no replacement or reference geometry.

    tube() constructs one direct solid per complete source path segment, in
    path order. CumOri/CumLoc retain the actual Compound placement. Requiring
    per-index IsEqual to its actual solid traversal proves native membership;
    it is not a claim of geometric identity with a reconstructed source solid.
    """
    import build123d as b
    from OCP.TopAbs import TopAbs_COMPOUND,TopAbs_SOLID
    from OCP.TopoDS import TopoDS_Iterator
    if installed.wrapped.ShapeType()!=TopAbs_COMPOUND:
        raise ValueError('Installed wire must be its native source Compound')
    iterator=TopoDS_Iterator(installed.wrapped,True,True)
    children=[]
    while iterator.More():
        raw=iterator.Value()
        if raw.ShapeType()!=TopAbs_SOLID:raise ValueError('Source Compound child is not a solid')
        children.append(b.Compound.cast(raw))
        iterator.Next()
    actual=list(installed.solids())
    if len(children)!=count or len(actual)!=count:
        raise ValueError('Source Compound child count differs from source path')
    for index,(child,member)in enumerate(zip(children,actual,strict=True)):
        if not child.wrapped.IsEqual(member.wrapped):
            raise ValueError(f'Source child {index} differs from ordered actual Compound member')
        if not child.is_valid or len(child.solids())!=1:
            raise ValueError(f'Invalid actual source child {index}')
        positive(checked_volume(child.wrapped))
    return children


def jacket_engaged(installed,wire,at,detail=False):
    """Cover each independent source annular sector with its actual own child.

    A direct native child is a subset of the actual Compound. Covering each
    sector with that child therefore proves coverage by installed material;
    adding the nonnegative sector deficits gives the original full-band bound.
    The native whole-Compound Boolean is unreliable at some adjacent seams.
    No alternative child, rebuilt carrier, or error fallback is permitted.
    """
    before=state(installed);children=[];saved=[]
    ownership=dict(child_count=0,source_sections=len(wire['path']),sectors=[],source_unchanged=False)
    try:
        children=_jacket_children(installed,len(wire['path']))
        saved=[state(child)for child in children]
        ownership['child_count']=len(children)
        v=nested_coverage(installed,wire,at,wire['od_mm']-.10,wire['od_mm'],direct=True,
                          _source_material=children)
        ownership['sectors']=v.pop('source_sectors')
    except Exception as exc:
        v={'pass':False,'errors':[dict(reason=str(exc))],'missing_mm3':None,
           'volume_tolerance_mm3':VOLUME_TOL,'thickness_mm':.05}
    finally:
        ownership['source_unchanged']=state(installed)==before
        ownership['children_unchanged']=all(state(child)==prior for child,prior in zip(children,saved,strict=False))
    if not ownership['source_unchanged']or not ownership['children_unchanged']:
        v['pass']=False
        v['errors'].append(dict(reason='Installed source Compound or child changed'))
    v['ownership']=ownership
    return v if detail else v['pass']

def bond_test(post,base,block):
    p=[(a+b)/2 for a,b in zip(block['low'],block['high'])]
    axis=block['axis'];sign=block['sign']
    p[axis]=block['high' if sign>0 else 'low'][axis]
    v=[.02*sign if k==axis else 0. for k in range(3)]
    good=post.is_inside(tuple(r.sub(p,v))) and base.is_inside(tuple(r.add(p,v)))
    return {'pass':bool(good),'root_xyz':p}

def pose(offset):
    import build123d as b
    if len(offset)!=3 or not all(math.isfinite(v)for v in offset):raise ValueError('Invalid parent datum')
    return b.Location(tuple(offset)).wrapped

def move(local,loc):
    # Reuse the original TShape and orientation without transforming the surfaces.
    # https://occt3d.com/dev/doc/refman/html/class_topo_d_s___shape.html
    import build123d as b
    target=b.Compound.cast(local.wrapped.Moved(loc))
    target.label=local.label
    if local.color:target.color=local.color
    return target

def state(shape):
    import hashlib
    from build123d.persistence import serialize_shape
    payload=serialize_shape(shape.wrapped)
    if not payload:raise ValueError('Empty native part')
    return (hashlib.sha256(payload).hexdigest(),tuple(band_flags(shape.wrapped)))

class MissingNativeMaterial(ValueError):
    """The actual fused printed body does not provably cover a source member."""


def native_material_coverage(fused,members,parent):
    """Check full source-minus-fused differences at the stable parent datum.

    Query the native operands directly: serialization round trips can clamp raw
    vertex tolerances. Non-destructive Booleans must leave both original byte
    streams and raw topology flags/tolerances unchanged, including on failure.
    """
    from experiments import mechanical_r2_boolean as bo
    records={}
    for key,source in members.items():
        try:
            before_source,before_fused=state(source),state(fused)
            try:
                for q in (source,fused):
                    volume=float(q.volume)
                    solids=list(q.solids())
                    if not (q.is_valid and len(solids)==1 and solids[0].is_valid
                            and math.isfinite(volume) and volume>0):
                        raise ValueError('invalid native operand')
                missing=bo.cut(source,fused)
                volume=float(missing.volume)
                if not missing.is_valid or not math.isfinite(volume) or volume<0:
                    raise ValueError(f'invalid missing volume {volume}')
            finally:
                if (state(source),state(fused))!=(before_source,before_fused):
                    raise ValueError('native query inputs changed')
            if volume>VOLUME_TOL:
                raise ValueError(f'missing volume {volume} mm3 exceeds {VOLUME_TOL} mm3')
            records[key]=dict(missing_mm3=volume,volume_tolerance_mm3=VOLUME_TOL,
                              source_unchanged=True,fused_unchanged=True,**{'pass':True})
        except Exception as exc:
            raise MissingNativeMaterial(f'Missing native material in parent {parent}, member {key}: {exc}')from exc
    return records


def placement_check(local,world,loc,offset):
    from experiments.mechanical_r2_system_cad import properties
    t=loc.Transformation()
    requested=all(t.Value(i,j)==(offset[i-1]if j==4 else int(i==j))
                  for i in range(1,4)for j in range(1,5))
    shared=world.wrapped.IsPartner(local.wrapped)
    inverse=world.wrapped.Moved(loc.Inverted()).IsEqual(local.wrapped)
    a,b=properties(local),properties(world)
    finite=lambda seq:all(math.isfinite(v)for v in seq)
    flatten=lambda q:[v for row in q['central_inertia_mm5']for v in row]
    def good(q):
        return q['valid'] and q['volume_mm3']>0 and finite([q['volume_mm3'],*q['com_mm'],
                *q['bounds_mm'][0],*q['bounds_mm'][1],*flatten(q)])
    residual=dict(volume_mm3=abs(a['volume_mm3']-b['volume_mm3']),
                  centre_mm=math.dist(r.add(a['com_mm'],offset),b['com_mm']),
                  bounds_mm=max(math.dist(r.add(u,offset),v)for u,v in zip(a['bounds_mm'],b['bounds_mm'])),
                  inertia_mm5=math.dist(flatten(a),flatten(b)))
    limits=dict(volume_mm3=1e-7,centre_mm=1e-6,bounds_mm=1e-6,
                inertia_mm5=1e-7+1e-9*math.hypot(*flatten(a)))
    valid=good(a) and good(b) and len(world.solids())==len(local.solids())==1
    return dict(datum_mm=offset,requested_translation=requested,shared_topology=shared,exact_inverse=inverse,
                residual=residual,limits=limits,valid=valid,
                **{'pass':requested and shared and inverse and valid and all(v<=limits[k]for k,v in residual.items())})

def locate(local,loc,offset):
    saved=state(local)
    world=move(local,loc)
    result=placement_check(local,world,loc,offset)
    result['input_unchanged']=saved==state(local)
    result['pass'] &= result['input_unchanged']
    if not result['pass']:raise ValueError(f'Failed native placement: {result}')
    return world,result

def placed_tack(wire,at,offset):
    return locate(tack_solid(wire,at,offset),pose(offset),offset)

def construct_parent(parent,instances):
    """Build one printed unit about its datum. Locate individually without re-cutting."""
    name=parent['id']
    if not parent.get('integral_guides'):raise ValueError('Missing guide records: '+name)
    local=local_parent(parent)
    delta=parent['xyz']
    loc=pose(delta)
    placement={};eyes={};tacks={}
    def position(key,part):
        try:
            result,placement[key]=locate(part,loc,delta)
        except Exception as exc:
            raise ValueError(f'Parent {name}, member {key}, datum {delta}: {exc}')from exc
        return result
    world=position(name,local)
    world.retention_coverage=local.retention_coverage
    world.retention_base=position('base/'+name,local.retention_base)
    world.retention_ribs={}
    for rec in parent['integral_guides']:
        key=rec['id']
        post=position(key,local.retention_ribs[key])
        world.retention_ribs[key]=post
        eyes[key]={}
        for seat in rec['wire_seats']:
            wire=instances[seat['wire']]
            at=seat['at'];label=seat['bond']
            try:
                eyes[key][label]=section_retained(post,wire,at)
                tacks[label]=position(label,tack_solid(wire,at,delta))
            except Exception as exc:
                raise ValueError(f'Parent {name}, guide {key}, site {label}, datum {delta}: {exc}')from exc
    return dict(world=world,eyes=eyes,tacks=tacks,placement=placement,native_coverage=local.retention_coverage)

def build(d):
    from experiments import mechanical_r2_study as st
    h=d['routing']['retention'];ins=d['instances']
    cuts=bore_schedule(d)
    fractions={}
    pieces={};witnesses={};placement={};native_coverage={}
    for name,rec in h['trees'].items():
        expected=[(v['wire'],v['section'],v['diameter_mm'],*v['extent'])for v in rec['bores']]
        actual=[(k,i,ins[k]['od_mm']+2*x,*ext)for k,i,x,*ext in cuts[name]]
        if len(expected)!=len(actual) or any(a[:2]!=b[:2] or len(a)!=len(b) or math.dist(a[2:],b[2:])>1e-7
                                              for a,b in zip(expected,actual)):
            raise ValueError('Frozen bore schedule mismatch: '+name)
    volume=0
    for name in dict.fromkeys(v['anchor']for v in h['trees'].values()):
        result=construct_parent(ins[name],ins)
        p=result['world']
        pieces[name]=p
        pieces.update(result['tacks'])
        witnesses.update(result['eyes'])
        placement.update(result['placement'])
        native_coverage[name]=result['native_coverage']
        volume+=p.volume-p.retention_base.volume
        for key,post in p.retention_ribs.items():
            gross=sum(math.prod(r.sub(q['high'],q['low'])) for q in h['trees'][key]['blocks'])
            fractions[key]=post.volume/gross
    pieces['frame/deck-1'].native_construction=dict(placement=placement,native_coverage=native_coverage,eyes=witnesses,retained_volume_fraction=fractions,bore_sections=cuts,added_petg_volume_mm3=volume,
        added_petg_mass_g=volume*1.27/1000,tack_volume_mm3=sum(pieces[k].volume for k in h['bonds']))
    return pieces

def motion_pairs(shapes,expanded,exclusions,contacts,possible=None):
    from experiments import mechanical_r2_system_cad as nc
    check=nc.pairs(dict(shapes,**expanded),contacts,filter_pair=lambda a,b:
                   (a in expanded or b in expanded) and frozenset((a,b)) not in exclusions
                   and (possible is None or a not in expanded or b not in expanded or frozenset((a,b)) in possible))
    check.pop('native_pairs',None)
    return check


def displacement(d,measurements=None):
    """Conditional 1g installed envelope with a sliding counterexample."""
    import numpy as np
    fine=elastic_network(d,2.,measurements)
    coarse=elastic_network(d,4.,measurements)
    h=d['routing']['retention']
    allowances={};sliding={};change=0.;split_change={};modeled={}
    terminals=fine['terminals'];split_loads={}
    failures=[]
    for label,run in [('fine',fine),('coarse',coarse)]:
        if not run['equilibrium']['pass']:failures.append([label,'equilibrium'])
    for k,row in h['spans'].items():
        site=[p[0]for p in row['sites'][1:-1]]
        path=d['instances'][k]['path']
        split=k in h['split']['sites']
        if site:
            play=h['split']['radial_gap_mm'] if split else .1408
            def sliding_run(step):
                return pin_response(path,site,row['stiffness_n_mm2'],row['line_mass_g_mm'],[play]*len(site),
                                    step,d['instances'][k]['od_mm']/2,detail=True)
            g,g0=sliding_run(.5),sliding_run(1.)
            diff_peak=max(abs(g[key]-g0[key])for key in ('combined_mm','load_peak_mm','play_peak_mm'))
            valid=g['compatibility']['valid'] and g0['compatibility']['valid']
            sliding[k]={key:g[key]for key in ('combined_mm','load_peak_mm','play_peak_mm','reactions_n','compatibility')}
            sliding[k].update(mesh_change_mm=diff_peak,coarse_compatibility=g0['compatibility'])
            if not valid:failures.append([k,'pin compatibility'])
        if split:
            terminals[k]=g['terminals']
            split_loads[k]=[dict(v,parents=h['split']['halves'])for v in g['posts']]
            split_change[k]=diff_peak
            v=[g['combined_mm']]*len(path)
            diff=[diff_peak]*len(path)
        else:
            v=fine['sections'][k]
            diff=[max(abs(a-b),abs(c-e))for a,b,c,e in zip(v,coarse['sections'][k],
                    fine['section_rotation_sweep'][k],coarse['section_rotation_sweep'][k])]
        modeled[k]=max(v)
        change=max(change,max(diff))
        allowances[k]=[1.05*(a+2*b)+ROOT_BUDGET+.010 for a,b in zip(v,diff)]
    margin={};post_change={}
    for t,v in fine['support'].items():
        err=max(abs(v-coarse['support'][t]),abs(fine['support_rotation_sweep'][t]-coarse['support_rotation_sweep'][t]))
        post_change[t]=err
        change=max(change,err)
        margin[t]=ROOT_BUDGET+1.05*(v+2*err)
    if change>=.01:failures.append(['refinement',change])
    for label,v in fine['tack'].items():
        for name,units,floor in [('force','n',.03),('moment','n_mm',.1)]:
            key=name+'_'+units
            field=name+'_matrix'
            err=max(abs(v[key]-coarse['tack'][label][key]),
                    float(np.linalg.norm(np.asarray(v.pop(field))-coarse['tack'][label][field],ord=2)))
            v[name+'_change_'+units]=err
            # Gate refinement against the unpadded proof scale.
            if 3*err>.1*max(floor,3*v[key]):failures.append([label,key,err])
            v['proof_'+key]=max(floor,3*1.05*(v[key]+2*err))
        diameter=d['instances'][label]['inner_mm']
        area=math.pi*diameter*LENGTH
        v.update(nominal_contact_mm2=area,direct_shear_mpa=v['proof_force_n']/area,
                 couple_shear_scale_mpa=2*v['proof_moment_n_mm']/(area*diameter),
                 strain_scope='Force per cylindrical surface area and torsional shear scale. Test peel and bending separately. Rotation and slip limits cover the complete bonded assembly, including the jacket.')
        v.update(proof_slip_limit_mm=v['proof_force_n']/5,
                 proof_rotation_limit_rad=v['proof_moment_n_mm']/100)
    return dict(conditional=True,step_mm=2,comparison_step_mm=4,mesh_nodes=fine['count'],
        mesh_peak_change_mm=change,free_residual_n=fine['residual_n'],
        modeled_peaks_mm=modeled,split_change_mm=split_change,support_change_mm=post_change,
        split_steps_mm=[1.,.5],support_center_mm=fine['support_center'],support_rotation_rad=fine['support_rotation'],
        numerics_pass=not failures,numerics_failures=failures,equilibrium=dict(fine=fine['equilibrium'],coarse=coarse['equilibrium']),
        terminal_reactions=terminals,split_reactions=split_loads,load_basis=h.get('load_basis',{}),
        support_peaks_mm=fine['support'],jacket_allowance_mm=allowances,rib_allowance_mm=margin,
        tack_proof=fine['tack'],frame_reactions=fine['anchors'],unbonded_sliding=sliding,
        negative_sliding_exceeds_design=sum(v['combined_mm']>max(allowances[k]) for k,v in sliding.items()),
        force_balance_n=fine['force_balance_n'],qualification_3g='Task 5 remains pending. Native envelopes use 1g. A factor of three sets local coupon proof loads only.',
        materials=dict(tack_gravity_mass_g=.0015,branch_shear_n_mm=1000.,branch_moment_n_mm_rad=10000.,petg_modulus_mpa=1400,net_inertia_fraction=.40,axial_shear_mpa=500,
                       source=PETG,wire_axial_shear_n=1000,adhesive_shear_n_mm=5,adhesive_moment_n_mm_rad=100),
        scope='3D isotropic shear-flexible beams on arc chords, coupled to printed ribs via translation and rotation springs. Three unit gravity solutions combine by largest singular value at each node. Mesh each wire and post between ports. Use surface translation plus radius times rotation for the whole native arc, plus twice the refinement change, 5% and 0.022 mm for frame positioning and residual junction play. Full PETG blanks contribute gravity. 40% of square section inertia is a scenario estimate after boring and layer anisotropy. The fraction used is the lesser of 0.40 and 0.60 times the retained volume ratio. Two meshes give an engineering allowance without a continuous error bound. Gate surface changes below 0.01 mm and three times the demand change within 10% of the unpadded proof load. Sliding pin solutions compare 1 and 0.5 mm integration steps. Local ligament and root stiffness require measurement. The split pack guide uses a transverse sliding pin with ±0.125 mm per-axis clearance. The unbonded comparison allows axial slip and free rotation at each guide.',
        proof='Test retained jackets in the actual apertures at each tabulated force and moment separately and in combination. Measure spring response against 5 N/mm and 100 N mm/rad and rerun with actual parameters. Verify residual play ≤0.010 mm and frame/terminal movement contribution ≤0.012 mm. The loaded ladder, neighboring equipment and attachment rotation are outside the local network. Task 5 must assess whether the frame can actually meet this bound. Repeat under dwell, temperature, humidity and vibration. The manufacturer storage modulus cannot establish adhesion, slip, creep or perforated rib stiffness. Add manufacturing alignment and joint rotation effects to the measured installed excursion and verify it remains inside every stated envelope.')

def local_contact_allowances(d):
    from experiments import mechanical_r2_study as st
    h=d['routing']
    perms=list(h['retention']['split']['permissions'])
    for comb in h['combs']:
        lo,hi=comb['x_interval_mm']
        for segment in comb['wires']:
            v=h['routes'][segment];k=v['shape'];spec=v['spec']
            side='start' if comb['anchor'].startswith(spec.get('start_station','?')+'/')else 'end'
            x,y,z=spec[side]
            perms.append(dict(pair=[comb['anchor'],k],region=st.cad.primitive([lo-.001,y-1,z-1],[hi-lo+.002,2,2])))
    return perms

def nearby_sections(d,analysis):
    """Broad phase independent of the bore authoring schedule and wire class."""
    import numpy as np
    from scipy.spatial import cKDTree
    pts=[];reach=[];names=[]
    for k in d['routing']['retention']['spans']:
        p=d['instances'][k]
        for i,seg in enumerate(p['path']):
            ps=list(r.sample([seg],.8))
            names.extend([(k,i)]*len(ps));pts.extend(ps)
            radius=(p['od_mm']/2+analysis['jacket_allowance_mm'][k][i]+.401
                    +RELIEF_FINISH+INCIDENTAL_MARGIN)
            positive(radius)
            reach.extend([radius]*len(ps))
    pts=np.asarray(pts);idx=cKDTree(pts)
    reach=np.asarray(reach);largest=reach.max()
    found={}
    for t,rec in d['routing']['retention']['trees'].items():
        rows=set();allowance=analysis['rib_allowance_mm'][t]
        for b in rec['blocks']:
            lo,hi=np.array(b['low']),np.array(b['high'])
            pick=np.array(idx.query_ball_point(.5*(hi+lo),.5*np.linalg.norm(hi-lo)+largest+allowance),dtype=int)
            distance=np.maximum(0,np.maximum(lo-pts[pick],pts[pick]-hi))
            rows.update(names[j]for j in pick[np.linalg.norm(distance,axis=1)<=reach[pick]+allowance])
        found[t]=sorted(rows)
    return found

def bearing_intervals(path,index,at):
    origin=sum(arc(v)['length_mm']for v in path[:index])
    length=arc(path[index])['length_mm']
    marks={0.,length}
    for seat in at:
        for sign in (-1,1):
            x=seat-origin+sign*EYE_HALF_LENGTH
            if 1e-7<x<length-1e-7:marks.add(x)
    marks=sorted(marks)
    for a,b in zip(marks,marks[1:]):
        local=any(abs(origin+.5*(a+b)-x)<=EYE_HALF_LENGTH for x in at)
        yield a,b,local

def rib_clearance(d,posts,analysis):
    h=d['routing']['retention']
    failures=[];minimum=None;count=0;local_count=0;cache={}
    for t,sections in nearby_sections(d,analysis).items():
        seats=h['trees'][t]['wire_seats']
        for k,i in sections:
            at=[v['at']for v in seats if v['wire']==k]
            wire=d['instances'][k]
            need=analysis['jacket_allowance_mm'][k][i]+analysis['rib_allowance_mm'][t]+RELIEF_FINISH
            for start,stop,bearing in bearing_intervals(wire['path'],i,at):
                if bearing:
                    local_count+=1
                    continue
                key=k,i,start,stop
                if key not in cache:
                    seg=r.subpath([wire['path'][i]],start,stop)[0]
                    cache[key]=r.segment_solid(arc(seg),wire['od_mm'])
                # Euclidean distance to the actual solid includes cut ends,
                # shoulders, and unbored or unrelated exterior faces.
                gap=float(cache[key].distance_to(posts[t]))
                reserve=gap-need
                if not math.isfinite(reserve):raise ValueError('Undefined wire-to-rib distance')
                count+=1
                if minimum is None or reserve<minimum:minimum=reserve
                if reserve<INCIDENTAL_MARGIN:
                    failures.append(dict(tree=t,wire=k,section=i,start_mm=start,stop_mm=stop,gap_mm=gap,
                                         finish_and_motion_mm=need,reserve_mm=reserve))
    return {'pass':not failures,'failures':failures,'minimum_reserve_mm':minimum,'measured_intervals':count,
            'bearing_intervals':local_count,'bearing_half_length_mm':EYE_HALF_LENGTH,
            'scope':'All routed jackets including pack, donor and receiver. Broad phase samples ≤0.8 mm apart with 0.401 mm padding, maximum radius, two motion allowances, 0.10 mm finish and 0.50 mm required reserve. Minimum reported among narrow-phase intervals only. Only an assigned wire within ±8 mm arclength of its own seat may bear. The beam model omits extra bearing forces outside the 1.25 mm bond. Verify no load-bearing contact there during proof or rerun with unilateral contact. Split pin loads require independent verification.'}

def envelopes(d,shapes,analysis):
    import build123d as b
    h=d['routing']['retention']
    expanded={}
    for k,limits in analysis['jacket_allowance_mm'].items():
        p=d['instances'][k]
        solids=[r.segment_solid(arc(seg),p['od_mm']+2*v) for seg,v in zip(p['path'],limits)]
        expanded[k]=b.Compound(children=solids)
    static={k:getattr(s,'retention_base',s) for k,s in shapes.items()}
    matches={frozenset((k,d['instances'][k]['wire']))for k in h['bonds']}
    # The separately retained bore walls have an explicit relative-motion check below.
    check=motion_pairs(static,expanded,matches,local_contact_allowances(d),plausible_pairs(d,analysis))
    allowance=analysis['jacket_allowance_mm'];post=analysis['rib_allowance_mm']
    faults=[];unused=[]
    for t,cuts in shapes['frame/deck-1'].native_construction['bore_sections'].items():
        for k,i,rad,*unused_extent in cuts:
            if rad==EYE:continue
            available=rad-RELIEF_FINISH-post[t]-allowance[k][i]
            unused.append(available)
            if available<INCIDENTAL_MARGIN:faults.append([t,k,i,available])
    check.update(required_unassigned_reserve_mm=INCIDENTAL_MARGIN,radial_finish_allowance_mm=RELIEF_FINISH,unassigned_aperture_failures=faults,minimum_unassigned_aperture_reserve_mm=min(unused,default=None),
                 scope='Expanded sweeps against all other nominal parts, excluding the bearing surfaces of mating combs, split floor guide and matched tack. Integral bores checked separately by relative-motion allowance. Positive eye containment and tack proof are required at designated sites.')
    posts={t:shapes[tree['anchor']].retention_ribs[t]for t,tree in h['trees'].items()}
    check['rib_clearance']=rib_clearance(d,posts,analysis)
    check['pass'] &= not faults and check['rib_clearance']['pass']
    return check

def audit(d,shapes):
    h=d['routing']['retention']
    cov=coverage(d,shapes)
    if not cov['pass']:return {'pass':False,'coverage':cov}
    certificates={}
    eyes=shapes['frame/deck-1'].native_construction['eyes']
    failures=[(t,k) for t,v in eyes.items()for k,p in v.items()if not p['pass']]
    for t,tree in h['trees'].items():
        for seat in tree['wire_seats']:
            if not eyes.get(t,{}).get(seat['bond'],{}).get('pass',False):
                failures.append((t,seat['bond'],'missing full-length PETG engagement'))
            wire=d['instances'][seat['wire']]
            jacket=jacket_engaged(shapes[seat['wire']],wire,seat['at'],detail=True)
            band=band_engaged(shapes[seat['bond']],wire,seat['at'],detail=True,offset=d['instances'][tree['anchor']]['xyz'])
            certificates[seat['bond']]=band
            if not jacket['pass']:failures.append((t,seat['bond'],'incomplete jacket engagement',jacket))
            if not band['pass']:failures.append((t,seat['bond'],'incomplete bond engagement',band))
    import build123d as b
    for label in h['bonds']:
        tack=d['instances'][label]
        expected=[r.properties(x,tack['od_mm'],tack['inner_mm']) for x in map(arc,tack['path'])]
        vol=sum(v['volume_mm3']for v in expected)
        center=[sum(v['volume_mm3']*v['centre_mm'][i]for v in expected)/vol for i in range(3)]
        solid=shapes[label]
        if abs(vol-solid.volume)>1e-5 or math.dist(center,list(solid.center(b.CenterOf.MASS)))>1e-4:
            failures.append((tack['retainer'],label,'wrong installed bond geometry'))
    response=displacement(d,shapes['frame/deck-1'].native_construction)
    clearance=envelopes(d,shapes,response)
    return {'pass':not failures and clearance['pass'] and response['numerics_pass'],
            'qualification':'Conditional static 1g model. No physical retention or clearance established.',
            'coverage':cov,'band_certificates':certificates,'unretained_sections':failures,'manufactured':shapes['frame/deck-1'].native_construction,
            'gravity':response,'clearance':clearance}


def local_parent(parent):
    """One translated substrate and its own bored features, without the installed assembly."""
    from experiments import mechanical_r2_study as st
    delta=parent['xyz']
    base=st.cad.native(dict(parent,xyz=[0,0,0]))
    cache={};posts={}
    shift=lambda p:r.sub(p,delta)
    for x in parent['integral_guides']:
        blocks=[dict(id=b['id'],low=shift(b['low']),high=shift(b['high']))for b in x['blocks']]
        cuts=[]
        for b in x['bores']:
            key=b['wire'],b['section'],b['diameter_mm'],*b['extent']
            if key not in cache:
                cache[key]=bore_solid(b,delta)
            cuts.append(cache[key])
        try:posts[x['id']]=cast(blocks,cuts)
        except Exception as exc:
            ids=[(b['wire'],b['section'],b['diameter_mm'],b['extent'])for b in x['bores']]
            raise ValueError(f"Guide {x['id']} in {parent['id']} at {delta} with cutters {ids}: {exc}") from exc
    shape=integrated(base,list(posts.values()))
    shape.retention_coverage=native_material_coverage(shape,{'base/'+parent['id']:base,**posts},parent['id'])
    shape.retention_base=base;shape.retention_ribs=posts
    return shape


def isolated_parent_fixture(parent):
    return local_parent(parent)

def plausible_pairs(d,analysis):
    """Conservative center samples. Add 0.5 mm on each path for a ≤1 mm step."""
    import numpy as np
    from scipy.spatial import cKDTree
    radii=[];names=[];ids=[];points=[]
    a=analysis['jacket_allowance_mm']
    for k,limits in a.items():
        v=d['instances'][k]
        for s,gap in zip(v['path'],limits):
            ps=list(r.sample([s],1.))
            names.append(k)
            points.extend(ps);ids.extend([len(names)-1]*len(ps));radii.append(v['od_mm']/2+gap+.501)
    xyz=np.array(points);ids=np.array(ids);rad=np.array(radii)
    tree=cKDTree(xyz)
    possible=set()
    rows=tree.query_pairs(rad.max()*2,output_type='ndarray')
    idx=ids[rows]
    possible_contacts=np.sum((xyz[rows[:,0]]-xyz[rows[:,1]])**2,axis=1) <= (rad[idx[:,0]]+rad[idx[:,1]])**2
    for i,j in np.unique(idx[possible_contacts],axis=0):
        possible.add(frozenset((names[i],names[j])))
    return possible

