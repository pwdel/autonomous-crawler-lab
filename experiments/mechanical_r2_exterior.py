"""052 roof and donor interfaces. Descriptors are prepared without loading OCCT."""
from pathlib import Path
import math
import hashlib
from experiments import mechanical_r2_study as st
from experiments import mechanical_r2_cad as cad

PROTOCOL='configs/solar/revision-cad-protocol.json'
PV='research/sources/solar-2026-12-02/sources/P126_ds.pdf'
CAM=st.SRC+'raw/rpi-camera3-standard.pdf'
ANT='research/sources/solar-revision-2026-12-02/maxtena-100-00028-07.pdf'
OLD='results/solar-routed-clearance/revision-P126-camera100-upright/report.json'
JACK='https://www.ocean-components.kr/datasheet/16-10-02875.pdf'
SMA='https://www.siretta.com/products/antennas/pigtail-smam-smaf-blkhd-rg174/'
JACK_DRAW='https://www.ic-components.pl/files/69/54-00060.pdf'
INTEGRATION='research/sources/mechanical-r2-integration-2026-12-05/raw/'
JACK_PDF=INTEGRATION+'tensility-10-02875-revA.pdf'
FLANGE_PDF=INTEGRATION+'tensility-54-00060-revA2.pdf'
CARBON_PDF=INTEGRATION+'easycomposites-pultrusions.pdf'
PCN36='https://pip-assets.raspberrypi.com/categories/1267-pcn/documents/RP-009201-PC-1-15%20to%2022%20pin%20camera%20cables%20Rev%202.pdf'
CSI='https://www.adafruit.com/product/5820'
CF='CFPTUBE-4-3-1'
CF_URL='https://www.easycomposites.co.uk/4mm-pultruded-carbon-fibre-tube'
CF_TDS='https://media.easycomposites.co.uk/datasheets/EC-TDS-Carbon-Fibre-Pultrusions.pdf'
ADH='7100319970'
ADH_URL='https://www.3m.com/3M/en_US/p/dc/v101657054/'
ADH_TDS='https://multimedia.3m.com/mws/media/2365743O/3m-scotch-weld-epoxy-adhesive-dp420-black.pdf?fn=3M-Scotch-Weld-Epoxy-Adhesive-DP420-Black.pdf'
K='exterior/'
box=cad.primitive
cyl=cad.round_at
union=st.union
cut=st.cut

def length(points,r):
    """Exact rounded orthogonal polyline, rejecting short edges (no radius clipping)."""
    lengths=[math.dist(a,b) for a,b in zip(points,points[1:])]
    if len(lengths)<1 or r<=0:raise ValueError('invalid route')
    for i,v in enumerate(lengths):
        if v<=r*((i>0)+(i<len(lengths)-1)):raise ValueError('insufficient straight span')
    for a,b,c in zip(points,points[1:],points[2:]):
        if abs(sum((q-p)*(z-q) for p,q,z in zip(a,b,c)))>1e-7:raise ValueError('nonorthogonal corner')
    return sum(lengths)-(len(lengths)-1)*r*(2-math.pi/2)

def rod(a,b,od,inner=0):
    axis=next(i for i in range(3) if abs(a[i]-b[i])>1e-7)
    lo=[min(a[i],b[i]) if i==axis else a[i]-od/2 for i in range(3)]
    size=[abs(b[i]-a[i]) if i==axis else od for i in range(3)]
    return box(lo,size,'exterior',op='rod',axis=axis,diameter=od,inner=inner)

def add(d,name,p,role='printed',ref=None,source=None,layer=4):
    return st.place(d,K+name,p,'exterior',layer,role,ref,source)

def route(d,name,points,r,w,h,total,nonflex,ref,source,ends):
    actual=length(points,r)
    if abs(actual+nonflex-total)>1e-6:raise ValueError((name,actual,nonflex,total))
    pad=[h/2,w/2,h/2] if h else [w/2]*3
    low=[min(v)-a for v,a in zip(zip(*points),pad)]
    size=[max(v)-min(v)+2*a for v,a in zip(zip(*points),pad)]
    info=dict(points=points,radius_mm=r,width_mm=w,thickness_mm=h,total_mm=total,
              nonflex_mm=nonflex,external_mm=actual,ends=ends,source=source,
              qualification='Nominal length. Radius and termination interfaces need delivered checks.')
    d['exterior']['routes'][name]=info
    add(d,name,box(low,size,'exterior',op='sweep',route=name),'cable',ref,source)

def fit_path(make,seed,r,target,derivative):
    # Only one U-turn coordinate varies, its two straight runs change equally.
    x=seed+(target-length(make(seed),r))/derivative
    return make(x)

def mounted(d,name,xy,upper,lower,z=210,h=3):
    x,y=xy
    if lower['id']=='frame/lid':union(lower,box([x-4.5,y-4.5,202],[9,9,6]))
    cut(upper,cyl(x,y,z-.1,3.5,h+.2))
    st.fasten(d,K+name,'roof mount' if z>=208 else 'donor adapter',upper['layer'],xy,z,h,upper,lower)

def prepare(root,d):
    root=Path(root)
    src=st.read(root/PROTOCOL)
    case=next(c for c in src['cases'] if c['id']==src['physics_payload_case'])
    spec=case['panel_spec']
    if hashlib.sha256((root/spec['path']).read_bytes()).hexdigest()!=spec['sha256']:raise ValueError('P126 source changed')
    old=st.read(root/OLD)
    d['exterior']=m=dict(panel_spec=spec,panel_front_z_mm=224,panel_center_xy_mm=[102,60],
        pivot_mm=[165,169,246],moving=[],removed_for_fold=[K+'fpc',K+'keeper-tether'],
        wheels={},spring_mm=[-12,12],steer_deg=[-30,30],
        donor='Redcat candidate unconfirmed. 170 × 86 × 36 and tire/track/stroke from frozen simulation. Steering ±30 degrees and corner recesses are design requirements.',
        routes={},inventory_overrides={},source_paths=[PROTOCOL,OLD,JACK_PDF,FLANGE_PDF,CARBON_PDF,PV,spec['path'],CAM,ANT,'configs/solar/revision-inventory.json',
            'experiments/mechanics.py','experiments/solar_revision.py','experiments/solar_packaging.py','experiments/packaging_cad.py'],
        service=dict(fold='First isolate and remove roof by the wired release procedure. Then disconnect the camera ribbon, undo the draw jaws, unthread the guides and set ribbon aside. Remove both lock bolts, untie and stow lanyard. Rotate forward to park. No recording in parked state.',
            lid='Isolate pack and cover PV panel. Remove access hatch, release host latch, draw 14mm using captive slide and lock. Lift lid and PV plug axially. PV jack, both pigtails, stop, switch, antenna and its coax remain attached to stationary rack.',
            donor='Remove electronics and floor screws before lifting body off the two adapter rails. Actual donor hole locations unknown.'),
        gates=['PV output inhibited. JP201 open. No validated charging, ingress, structural, RF, optical or donor fit.',
               'Cable radii, FPC profile and terminations provisional. No connected fold cycle or fatigue qualification.',
               'Unconfirmed suspension and steering hardware. Proxy uprights illustrate telescoping paths.'])
    lid=d['instances']['frame/lid']
    bottom=old['native_source_checks'][0]['orientation']['junction_bottom_z_mm']+112
    add(d,'panel',box([34,4,bottom],[136,112,224-bottom],'exterior',op='panel',source_intrinsic=True,
                       source_sha256=spec['sha256']),'panel','PV1',spec['path'])
    # Four removable corner shoes. Separate nonpenetrating lips over panel border.
    for i,(x,sign) in enumerate([(34,-1),(170,1)]):
        for j,(y,side) in enumerate([(4,-1),(116,1)]):
            x0=x-14 if sign<0 else x-7
            y0=y-4 if side<0 else y-9
            name=f'panel-shoe-{i}{j}'
            p=add(d,name,box([x0,y0,210],[21,13,3]))
            xx=x-4 if sign<0 else x-7
            union(p,box([xx,y0,213],[11,13,7.89]))
            union(p,box([x-4 if sign<0 else x+1,y0,220.89],[3,13,5.81]))
            union(p,box([xx,y-4 if side<0 else y+1,220.89],[11,3,5.81]))
            union(p,box([x-4 if sign<0 else x-2.5,y0,224.7],[6.5,13,2]))
            mounted(d,name,[x+sign*9,y-side*3],p,lid)
    m['inventory_overrides']['MECH18']=dict(disposition='replaced',quantity=0,procurement_quantity=0,
        replacement='four M3 through bolts in custom frame hardware schedule',mass=None,cost=None)
    # Source 54-00060 rev A2. Flange above mounting panel, nut beneath.
    # Carrier remains on the stationary console as the roof lifts by +Z.
    x,y=d['console']['jack_axis']
    m['pv_mate']=dict(source=JACK_DRAW,panel_hole_mm=11.5,panel_thickness_mm=2,allowed_hole_mm=[11,12],
        allowed_thickness_mm=[1,4.5],thread='M11x1',washer='56-00001',nut='56-00000',
        bore_in_supplier_step_mm=1.6,bore_depth_in_step_mm=5,nominal_mating_bore_mm=1.1,
        assumed_pin_recess_mm=1.5,shaft_mm=9,engagement_mm=5,
        validated=False,scope='5mm overlap is a packaging reservation only. Source STEP bore dimension differs from catalog. Pin length from section view provisional. Full seated control retained separately.')
    m['gates'].append('PV mate unverified. The native plug models a 1.6mm bore 5mm deep, vs stated 1.1mm interface. Verify delivered insertion depth and live polarity before mating.')
    add(d,'pv-plug',box([x-5,y-5,211],[10,10,31.5],'exterior',op='plug',source_index=31),'connector','J1101',spec['path'])
    before=set(d['instances'])
    p=add(d,'pv-jack',cyl(x,y,185.9,10.8,19.8),'connector','J1102',JACK_DRAW)
    union(p,cyl(x,y,205.7,11,8.3));union(p,cyl(x,y,214,12.5,2))
    cut(p,cyl(x,y,205.5,3.7,11))
    add(d,'pv-contact',cyl(x,y,205.5,1,9),'connector','J1102',JACK_DRAW)
    nut=add(d,'pv-jack-nut',cyl(x,y,208,13/math.cos(math.pi/6),2.5,'hex'),'connector','J1102',JACK_DRAW)
    cut(nut,cyl(x,y,207.9,11,2.7))
    washer=add(d,'pv-jack-washer',cyl(x,y,210.5,14,1.5),'connector','J1102',JACK_DRAW)
    cut(washer,cyl(x,y,210.4,11.2,1.7))
    mount=add(d,'jack-carrier',box([122.5,112.5,201],[51,9,3]))
    union(mount,cyl(x,y,201,24,13))
    cut(mount,cyl(x,y,200.9,20,11.1))
    cut(mount,cyl(x,y,211.9,11.5,2.2))
    cut(lid,cyl(x,y,207.9,26,2.2))
    support=d['instances'][d['console']['support']]
    for i,(ax,ay,z) in enumerate(d['console']['jack_mounts']):
        cut(mount,cyl(ax,ay,z-.1,3.5,3.2))
        st.fasten(d,K+'jack-mount-'+str(i),'jack support',2,[ax,ay],z,3,mount,support)
    for k in set(d['instances'])-before:d['instances'][k]['lid_stationary']=True
    # Captive open fork engages both ends of the overmold, giving positive
    # axial release and insertion without applying force to the jacket.
    retainer=add(d,'pv-plug-fork',box([135,139,210],[24,9,3]))
    union(retainer,box([144,139,213],[8,4,31.5]))
    for z,diameter in [(218,4.1),(242.5,3.6)]:
        union(retainer,box([144.5,119,z],[7,22,2]))
        cut(retainer,cyl(x,y,z-.1,diameter,2.2))
        cut(retainer,box([x-diameter/2,118,z-.1],[diameter,y-118,2.2]))
    for i,ax in enumerate([139.5,154.5]):mounted(d,'fork-'+str(i),[ax,143.5],retainer,lid)
    start=st.plus(old['routes']['pv']['start_mm'],[7,-5,112])
    # Restore full precision at STEP #11868 (outer jacket centre) and #14065
    # (junction centre). The old text endpoint rounded these raw coordinates.
    raw_exit=[-8.87974099618831,5.11643874384463,25.4988272393159]
    dx,dy,dz=[p-q for p,q in zip(raw_exit,spec['exit_raw_mm'])]
    start=st.plus(start,[dz,-dx,-dy])
    lo=st.plus(start,[-10.65,-1.6,-1.6])
    embedded=add(d,'pv-internal',box(lo,[10.65,3.2,3.2],'exterior',op='pv-internal',source_index=28),'component','PV1',spec['path'])
    d['contacts'].append(dict(pair=[K+'panel',embedded['id']],region=box(lo,[10.65,3.2,3.2]),reason='Unmodified first 10.65mm of supplier jacket inside original junction'))
    make=lambda u:[start,[u,start[1],start[2]],[u,start[1],257],[u,y,257],[x,y,257],[x,y,242.5]]
    points=fit_path(make,188,10,249.35,2)
    route(d,'pv-lead',points,10,3.2,0,260,10.65,'PV1',spec['path'],[K+'pv-internal',K+'pv-plug'])
    # Clamp on straight +X portion just after panel. Slip-through channel for factory lead.
    z=start[2]
    p=add(d,'pv-guide',box([174,start[1]-4,210],[6,8,z-210+3]))
    cut(p,box([173,start[1]-1.8,z-1.8],[8,3.6,5]))
    union(p,box([174,start[1]-13,210],[8,9,3]))
    mounted(d,'pv-guide',[178,start[1]-9],p,lid)
    d['contacts'].append(dict(pair=[K+'pv-lead',K+'panel'],region=box(st.plus(start,[-.2,-1.7,-1.7]),[.5,3.4,3.4]),reason='source junction exit'))
    bx,by,bz=d['instances']['PCB1/PCB1']['xyz']
    ret=[bx+45,by+49,bz]
    docking=d.get('dock_endpoints',{}).get('pigtail/return')
    if docking:
        ret=docking['to_pin']['xyz']
    else:
        cut(d['instances']['PCB1/PCB1'],cyl(*ret[:2],bz-.1,1.3,1.8))
        add(d,'return-land',cyl(*ret[:2],bz+1.6,2.3,1.1),'solder','PCB1','Dedicated 18AWG return via to U201.27 GND, unrouted',0)
        d['instances'][K+'return-land']['group']='PCB1'
    sw=st.plus(d['placements']['pv-switch'],[-2.5,-4,-15.44])
    d['pigtail_specs']={'pigtail/'+k:dict(start=[x+off,y,185.9],start_t=[0,0,-1],end=e,end_t=[0,0,t],
        od_mm=2.2,min_radius_mm=11,fixed_mm=274.9,reference='J1102',source=JACK) for k,off,e,t in [('positive',1.25,sw,-1),('return',-1.25,ret,-1)]}
    if docking:d['pigtail_specs']['pigtail/return']['end_t']=docking['to_pin']['direction']
    mast(d,lid)
    cables(d,lid)
    chassis(d)
    m['bearings']=bearing_paths()
    m['required_native']=sorted(k for k in d['instances'] if k.startswith(K))
    d['required_native'].extend(m['required_native'])
    return d

def bearing_paths():
    probes=[]
    def check(a,b,delta):probes.append([[K+a,K+b],delta])
    for side in range(2):
        for j in range(2):
            check('panel',f'panel-shoe-{side}{j}',[0,0,-.05])
            check(f'tube-{side}',f'socket-bond-{side}-{j}',[.02,0,0])
            check(f'socket-bond-{side}-{j}',f'tongue-{side}' if j==0 else 'crossbar',[.02,0,0])
            bolt=f'bolt-{side}-{j}'
            check(bolt,f'post-{side}',[0,.02,0])
            check(bolt+'-nut',f'post-{side}',[0,-.02,0])
            check(f'tongue-{side}',bolt,[0,0,-.17])
        check('empty-rear-mount',f'rear-bond-{side}',[.02,0,0])
        check(f'rear-bond-{side}','crossbar',[.02,0,0])
    check('pv-plug-fork','pv-plug',[0,0,.02])
    check('pv-plug-fork','pv-plug',[0,0,-.02])
    check('draw-slide','fpc',[0,0,-.02])
    check('draw-jaw','fpc',[0,0,.02])
    check('pv-jack','jack-carrier',[0,0,-.02])
    check('pv-jack-washer','jack-carrier',[0,0,.02])
    check('pv-jack-nut','pv-jack-washer',[0,0,.02])
    check('camera','crossbar',[0,0,-.02])
    check('antenna','sma-nut',[0,0,-.02])
    return probes

def mast(d,lid):
    m=d['exterior']
    def moving(name,p,role='printed',ref=None,source=None):
        m['moving'].append(K+name)
        return add(d,name,p,role,ref,source)
    m['inventory_overrides']['custom/'+CF]=dict(description='Easy Composites 4/3 mm pultruded carbon fibre tube',source=CF_TDS,manual_url=CF_TDS,vendor_url=CF_URL,
        quantity_unit='cut piece',procurement_quantity=1,procurement_unit='1 m length',cut_lengths_mm=[52,52],stock_mm=1000,
        density_g_cm3=1.4,density_range_g_cm3=[1.30,1.50],density_basis='Typical family properties, not guaranteed extrema or design allowables. Nominal midpoint.',tolerance_mm={'OD':.1,'ID':.1})
    m['inventory_overrides']['custom/'+ADH]=dict(description='3M Scotch-Weld DP420 black bonded interfaces',source=ADH_TDS,manual_url=ADH_TDS,vendor_url=ADH_URL,
        quantity_unit='bond region',procurement_quantity=1,procurement_unit='50 mL Duo-Pak, availability unknown',
        density_g_cm3=1.12,density_basis='2:1 by volume of base 1.13 and accelerator 1.10. Uncured estimate, no allowance for residual fillets.')
    def bond(name,p):
        moving(name,dict(p,mpn=ADH),'adhesive',source=ADH_TDS)
    # Two 2 mm cheeks, 3.4 mm gap, 3 mm tongue. Removable second bolt sets upright pose.
    bar=moving('crossbar',box([161,138,307],[8,62,7]))
    for side,y in enumerate((142,196)):
        base=add(d,f'post-{side}',box([160,y-5,210],[20,10,3]))
        mounted(d,f'post-{side}',[176,y],base,lid)
        union(base,box([161,y-3.7,213],[8,7.4,19]))
        for a in [-3.7,1.7]:union(base,box([161,y+a,232],[8,2,18]))
        arm=moving(f'tongue-{side}',box([161,y-1.5,234],[8,3,23]))
        union(arm,box([161,y-4,257],[8,8,9]))
        cut(arm,cyl(165,y,260,4.2,6.1))
        cut(bar,cyl(165,y,306.9,4.2,5.1))
        tube=moving(f'tube-{side}',rod([165,y,260],[165,y,312],4,3),'carbon',source=CF_TDS)
        tube['mpn']=CF
        for j,(a,z) in enumerate([(260,266),(307,312)]):
            bond(f'socket-bond-{side}-{j}',rod([165,y,a],[165,y,z],4.2,4))
        tube['basis']='52 mm new cut of inherited 4/3 carbon stock. 0.1 mm radial bond target. Socket fit and adhesive qualification pending.'
        for index,z in enumerate((246,238)):
            # Drill after transforming base/arm as ordinary box descriptors.
            for p in (base,arm):p.setdefault('drill_y',[]).append([165,y,z,3.3,12])
            pin=f'bolt-{side}-{index}'
            s=add(d,pin,rod([165,y-3.7,z],[165,y+6.3,z],3),'fastener')
            s['head']=[165,y-6.7,z];s['mpn']=st.M3_SCREW
            n=add(d,pin+'-nut',rod([165,y+3.7,z],[165,y+6.1,z],6.35,3),'fastener')
            n['hex']=True;n['mpn']=st.M3_NUT
            m.setdefault('hinge_fasteners',[]).append(dict(screw=s['id'],nut=n['id'],axis=[0,1,0],seat_mm=[165,y-3.7,z],stack_mm=7.4,engagement_mm=2.4,projection_mm=.2,through=True,tool_side='-Y, before PV barrel connection'))
            if index:m['removed_for_fold'] += [s['id'],n['id']]
    m['inventory_overrides']['MECH16']=dict(disposition='replaced',quantity=0,procurement_quantity=0,mass=None,cost=None,replacement='two hinge bolts and two removable upright lock bolts under M3 frame schedule')
    # Secondary lanyard between post and rotating socket. Neck loops seated on integral eyes.
    p=d['instances'][K+'post-1']
    q=d['instances'][K+'tongue-1']
    for piece,z in [(p,224),(q,260)]:
        union(piece,box([162,199,z-1.5],[6,7,3]))
        cut(piece,cyl(165,203,z-1.6,1.8,3.2))
    pts=[[165,203,225.5],[165,203,219],[165,207.8,219],[165,207.8,267],[165,203,267],[165,203,258.5]]
    cord='https://atwoodrope.com/products/1-18mm-white'
    raw_length=length(pts,1.5)
    route(d,'keeper-tether',pts,1.5,1.18,0,raw_length,0,'MECH17',cord,[p['id'],q['id']])
    m['inventory_overrides']['MECH17']=dict(mpn='1-18mm-white',mpn_basis='manufacturer product handle, SKU unverified',description='Atwood Rope 1.18 mm Micro Cord white, polyester/nylon',
        quantity=1,procurement_quantity=1,procurement_unit='125 ft spool',vendor_url=cord,manual_url=cord,
        cut_mm=math.ceil(raw_length)+20,cut_basis='Free length plus assumed 10mm for each unqualified stopper knot. Verify and trim.',
        source=cord,mass=dict(source='51g approximate per 125ft cord scaled to cut, not measured',nominal_g=(math.ceil(raw_length)+20)*51/38100),cost=None,price_basis=None)
    for name,z in [('low',225.5),('high',255.5)]:
        p=add(d,'tether-stop-'+name,cyl(165,203,z,4,3),'component','MECH17', 'Assumed stopper-knot envelope, included with tether')
        m['removed_for_fold'].append(p['id'])
    # Mount outside the optical aperture. Two channel cheeks carry PCB edges and bottom ledges.
    for i,y in enumerate((153.4,179.6)):
        union(bar,box([169,y,307],[6,5,7]))
        union(bar,box([175,y,294],[5,5,28]))
        cut(bar,box([175.55,156.3,296],[1.5,25.4,27]))
        # Small inward snap bead above inserted board.
        union(bar,box([176.75,y,320.25],[1,5,1]))
    rear=moving('empty-rear-mount',box([156.85,154,302],[4,30,18]))
    cut(rear,box([156,159,305],[6,20,12]))
    for i,y in enumerate((154,179)):bond(f'rear-bond-{i}',box([160.85,y,307],[.15,5,7]))
    rear['basis']='Empty future camera backing, bonded against rear face of crossbar. No second camera.'
    # Camera drawing. +X view, horizontal 25mm dimension along +Y. Lens axis at z310.5.
    cam=moving('camera',box([173,156.5,296],[11.3,25,23.862],'exterior',op='camera'),'component','MOD4',CAM)
    cam.update(basis='Manufacturer board, depth, hole and sensor envelope. Square housing and simplified lens, connector retention provisional.',optical_axis=[1,0,0],optical_center_mm=[184.3,169,310.5])
    m['gates'].append('Camera edge latch flex, CF socket and empty rear bracket bonding, lock bolt projection and tether stress require fabrication checks.')

def cables(d,lid):
    m=d['exterior']
    port=d['instances']['PCB9/CSI-port']
    x,y,z=st.plus(port['xyz'],[1,9,2])
    if y!=169:raise ValueError('FPC plane changed')
    # Rectangular ribbon conservatively 16 mm wide throughout including narrow host end.
    make=lambda a:[[174.375,y,314.152],[174.375,y,238],[a,y,238],[a,y,216],[236,y,216],[236,y,z],[x,y,z]]
    points=fit_path(make,28,8,500,-2)
    route(d,'fpc',points,8,16,.2,500,0,'W1301',CSI,[K+'camera','PCB9/CSI-port'])
    m['routes']['fpc'].update(pcn36_exact_mpn_confirmed=False,comparison_url=PCN36,
        basis='Released Adafruit 5820, 16 mm full-width reservation. Raspberry Pi PCN36 describes an 11.5mm Rev2 body, but equivalence of delivered 5820 has not been demonstrated. Width, thickness and end stiffeners require measurement.')
    # 051's right fanout support starts at y176.5, 0.5mm into the conservative
    # ribbon footprint. Relieve 1.5mm of its 8mm thickness only at ribbon height.
    relief=box([207.9,176.4,148.5],[8.2,1.6,3])
    cut(d['instances']['PCB9/PCB9-tray'],relief)
    m['tray_relief']=dict(part='PCB9/PCB9-tray',source_stage='051',region=relief,
        depth_mm=1.5,residual_post_mm=6.5,margin_mm=1,qualification='Modified 052 part. Recheck strength and finish.')
    cut(lid,box([230,y-9,207.9],[9,18,2.2]))
    for x in [60,113]:
        p=add(d,'ribbon-guide-'+str(x),box([x-3,149,210],[8,30,3]),ref='MECH13')
        union(p,box([x-3,158,213],[6,22,27]))
        for z in [216,238]:cut(p,box([x-4,160,z-.55],[8,21,1.1]))
        mounted(d,'ribbon-guide-'+str(x),[x+1,153],p,lid)
    m['inventory_overrides']['MECH13']=dict(mpn='R2-C-RIBBON-GUIDE',description='Pair of printed two-level ribbon guides',quantity=2,procurement_quantity=0,mass={'source':'native volume × PETG density'},cost=None)
    fpc_release_parts(d,lid,port)
    port=d['instances']['GNSS/J1201']
    sx,sy,sz=st.plus(port['xyz'],[7.62,4.24,4.25])
    add(d,'sma-male',rod([sx,sy,sz],[sx+15,sy,sz],9.2),'connector','J1202',SMA)
    x,y=260,188
    # Provisional mating-plane to mating-plane 200mm budget.
    make=lambda a:[[sx+15,sy,sz],[306,sy,sz],[306,sy,180],[306,a,180],[x,a,180],[x,y,180],[x,y,196]]
    points=fit_path(make,141,15,164,-2)
    route(d,'coax',points,15,2.8,0,200,36,'W1201',SMA,[K+'sma-male',K+'sma-bulkhead'])
    m['routes']['coax']['radius_basis']='Similar RG174 A/U stock from HUBER+SUHNER states ≥15mm static minimum. Verify actual Siretta assembly before use.'
    m['routes']['coax']['comparison_url']='https://www.hubersuhner.com/Asset/eyJpZGVudGlmaWVyIjo3ODUxNywidHlwZSI6ImFzc2V0In0/igJoOEEyRVIg9ivi/H%2BS_RG_174_AU_EN.PDF'
    gy=points[3][1]
    guide=add(d,'coax-guide',box([279,gy-4,177],[8,8,31]))
    cut(guide,box([278,gy-1.6,176.9],[10,3.2,4.7]))
    union(guide,box([279,gy+4,200],[8,10,8]))
    mounted(d,'coax-guide',[283,gy+9],lid,guide,208,2)
    p=add(d,'sma-bulkhead',cyl(x,y,196,8,12),'connector','J1203',SMA)
    union(p,cyl(x,y,208,6.35,9))
    plate=add(d,'antenna-carrier',box([249,177,208],[22,22,2]))
    union(plate,box([249,197.5,201],[22,10,7]))
    union(plate,box([234,198.5,201],[52,9,3]))
    cut(plate,cyl(x,y,207.9,6.55,2.2))
    cut(lid,box([248,176,207.9],[24,24,2.2]))
    m['gnss_removal']=[]
    rear=d['instances']['frame/deck-2']
    for i,ax in enumerate([239,281]):
        key=K+'antenna-mount-'+str(i)
        union(rear,box([ax-4.5,198.5,193],[9,9.5,8]))
        cut(plate,cyl(ax,203,200.9,3.5,3.2))
        st.fasten(d,key,'GNSS',2,[ax,203],201,3,plate,rear)
        m['gnss_removal'].append(key+'-screw')
        for ext in ('-screw','-nut'):d['instances'][key+ext]['lid_stationary']=True
    nut=add(d,'sma-nut',cyl(x,y,210,9.2,2,'hex'),'connector','J1203',SMA)
    cut(nut,cyl(x,y,209.9,6.35,2.2))
    ant=add(d,'antenna',cyl(x,y,212,14.6,3.85),'component','AE1',ANT)
    union(ant,cyl(x,y,215.85,18.5,38))
    cut(ant,cyl(x,y,211.9,6.4,7.2))
    for name in ('antenna','sma-bulkhead','sma-male','coax','sma-nut','antenna-carrier'):
        d['instances'][K+name].update(lid_stationary=True,travels_with='GNSS')
    m['gates'].append('200mm ASMA020X174S11 assumes mating-plane datum including 15+21mm straight connectors, 2.8mm jacket and 15mm centerline radius. Verify exact connector drawing, datum, minimum bend and bulkhead thread.')
    m['inventory_overrides']['PV1']=dict(manual_url='https://voltaicsystems.com/content/P126_ds.pdf',vendor_url='https://voltaicsystems.com/2-watt-6-volt-solar-panel/')
    m['inventory_overrides']['MOD4']=dict(manual_url='https://pip-assets.raspberrypi.com/categories/1207-design-files/documents/RP-008153-DS-1-camera-module-3-standard-mechanical-drawing.pdf',vendor_url='https://www.adafruit.com/product/5657')
    for k,url in [('J1102',JACK),('W1301',CSI),('W1201',SMA)]:m['inventory_overrides'][k]=dict(manual_url=url)

def chassis(d):
    m=d['exterior']
    def donor(name,p):
        return add(d,name,p,'donor','MECH1','experiments/mechanics.py; donor interface design proxy',-1)
    floor=d['instances'].get('frame/base',d['instances']['frame/deck-0'])
    body=donor('chassis',box([70,62,-46],[170,86,36]))
    # Wheel wells are a required void in the unknown host. The unrecessed historical
    # rectangular chassis collides under steering. No assertion the donor has this relief.
    for x,width in [(69,43),(189,52)]:
        for y in [61,132]:
            cut(body,box([x,y,-46.1],[width,17,36.2]))
    m['wheel_sets']={}
    for row,x in enumerate([77.5,232.5]):
        for side,(y,inward) in enumerate([(50,1),(160,-1)]):
            tag=str(row)+str(side)
            key='wheel-'+tag
            wheel=donor(key,rod([x,y-10,-53],[x,y+10,-53],60))
            m['wheels'][wheel['id']]=[x,y,-53]
            # Steering axis at stub root, shaft rotates with tire. Suspension upright
            # enters oversized chassis bore with a sleeve and reserved upper travel.
            pivot=y+inward*30
            cut(body,cyl(x,pivot,-46.1,5.6,34.5))
            cut(body,box([x-9,min(pivot,pivot-6*inward)-3,-46.1],[18,12,10]))
            upright=donor('upright-'+tag,cyl(x,pivot,-56,5,30))
            axle=donor('stub-'+tag,rod([x,y+10*inward,-53],[x,pivot-2*inward,-53],4))
            d['contacts'].append(dict(pair=[upright['id'],axle['id']],region=box([x-2.2,pivot-2.6,-55.1],[4.4,5.2,4.2]),reason='effective axle/upright joint only, donor mechanics unmeasured'))
            m['wheel_sets'][wheel['id']]=dict(stub=axle['id'],upright=upright['id'],pivot=[x,pivot,-53],steers=row==1)
    for i,x in enumerate((125,185)):
        rail=add(d,'adapter-'+str(i),box([x-5,68,-10],[10,74,3]),layer=-1)
        union(rail,box([x-5,78,-7],[10,54,7]))
        for j,y in enumerate([73,137]):
            mounted(d,f'chassis-anchor-{i}{j}',[x,y],rail,body,-10,3)
            cut(body,cyl(x,y,-46.1,5.7/math.cos(math.pi/6),28.2,'hex'))
        for j,y in enumerate([85,125]):
            mounted(d,f'floor-anchor-{i}{j}',[x,y],floor,rail,0,2)
            cut(rail,cyl(x,y,-10.1,5.7/math.cos(math.pi/6),2.3,'hex'))
    m['boundary_terminals_mm']=d.get('donor_dock',{}).get('positions_mm') or [[x,100,-10] for x in (147,151,155,159,163)]
    m['boundary_basis']='Two motor and three servo tails on unconfirmed host surface. Final mating and extension lengths unknown.'
    m['inventory_overrides']['MECH1']=dict(description='Unconfirmed donor boundary represented by wheel, axle and chassis proxies. One base mass outside payload.')
    m['inventory_overrides']['MECH5']=dict(disposition='replaced',quantity=0,procurement_quantity=0,mass=None,cost=None,replacement='PV and SMA threaded feedthroughs and ribbon slit. Enclosure has no validated seal.')
    m['service']['donor']='Disconnect donor motor plug. Remove base and chassis as a unit for pack service. To remove adapter, first unbolt floor from rails then remove rails from donor. Hole pattern provisional.'
    m['gates'].append('J1102 305 +50/−0 mm overall, 30.1±1 mm body. Nominal 274.9 mm branches require separating zip cord after overmold. Validate intact insulation and termination polarity. Delivered excess needs separate slack/trim plan.')

def path(points,r):
    import build123d as b
    length(points,r)
    edges=[];current=points[0]
    for a,v,c in zip(points,points[1:],points[2:]):
        start=[q+r*(p-q)/math.dist(a,v) for p,q in zip(a,v)]
        end=[q+r*(p-q)/math.dist(c,v) for p,q in zip(c,v)]
        mid=[z+(x+y-2*z)*(1-1/math.sqrt(2)) for x,y,z in zip(start,end,v)]
        edges.extend([b.Line(tuple(current),tuple(start)),b.ThreePointArc(tuple(start),tuple(mid),tuple(end))])
        current=end
    edges.append(b.Line(tuple(current),tuple(points[-1])))
    return b.Wire(edges)

def sweep(points,r,w,h):
    import build123d as b
    wire=path(points,r)
    if h:
        plane=b.Plane(origin=wire.position_at(0),x_dir=(0,1,0),z_dir=wire.tangent_at(0))
        shape=plane*b.Rectangle(w,h)
    else:shape=b.Plane(origin=wire.position_at(0),z_dir=wire.tangent_at(0))*b.Circle(w/2)
    return b.sweep(shape,wire,is_frenet=False,transition=b.Transition.ROUND)

def camera_shape():
    from experiments.solar_revision import tube_between
    board=cad.native(box([175.75,156.5,296],[1.12,25,23.862]))
    # RP-008153-DS-1 lower edge to axes 2/14.5, 2mm inset from sides.
    for y in (158.5,179.5):
        for z in (298,310.5):
            board=board.cut(tube_between([175.6,y,z],[177,y,z],2.2,0))
    housing=cad.native(box([176.87,163.6,305.1],[3.11,10.8,10.8]))
    lens=tube_between([179.98,169,310.5],[184.3,169,310.5],5.75,0)
    connector=cad.native(box([173,159.195,314.152],[2.75,19.61,5.71]))
    return board.fuse(housing,lens,connector)

def build(d):
    import build123d as b
    from experiments import solar_revision as prior
    m=d['exterior'];out={}
    spec=m['panel_spec']
    result=prior.panel_body(spec,m['panel_front_z_mm'],m['panel_center_xy_mm'])
    raw=b.import_step(prior.ROOT/spec['path'])
    for key,p in d['instances'].items():
        if p.get('drill_y'):
            sh=cad.native(p)
            for x,y,z,diam,span in p['drill_y']:
                sh=sh.cut(prior.tube_between([x,y-span/2,z],[x,y+span/2,z],diam,0))
        elif p.get('kind')!='exterior':continue
        elif p['op']=='panel':sh=result['shape']
        elif p['op']=='pv-internal':
            sh=raw.solids()[28].rotate(b.Axis.X,-90).rotate(b.Axis.Z,-90)
            # Reuse the panel transform recorded by the supplier body import.
            q=result['junction_exit_mm']
            a,c,z=spec['exit_raw_mm']
            sh=sh.translate((q[0]-z,q[1]+a,q[2]+c))
            a,c,z=p['xyz']
            from experiments import mechanical_r2_boolean as bo
            sh=bo.common(sh,cad.native(box([a-.1,c-2,z-2],[10.75,8,8])))
        elif p['op']=='plug':
            sh=raw.solids()[p['source_index']].rotate(b.Axis.X,180)
            border=sh.bounding_box()
            x,y=d['console']['jack_axis']
            sh=sh.translate((x-(border.max.X+border.min.X)/2,y-(border.max.Y+border.min.Y)/2,242.5-border.max.Z))
        elif p['op']=='camera':sh=camera_shape()
        elif p['op']=='sweep':
            r=m['routes'][p['route']]
            sh=sweep(r['points'],r['radius_mm'],r['width_mm'],r['thickness_mm'])
        elif p['op']=='rod':
            i=p['axis'];a=st.plus(p['xyz'],[0 if j==i else n/2 for j,n in enumerate(p['size'])])
            end=list(a);end[i]+=p['size'][i]
            sh=prior.tube_between(a,end,p['diameter'],p['inner'])
            if 'head' in p:sh=sh.fuse(prior.tube_between(p['head'],a,5.5,0))
            if p.get('hex'):
                sh=cad.native(cyl(0,0,0,5.5/math.cos(math.pi/6),2.4,'hex'))
                sh=sh.cut(cad.native(cyl(0,0,-.1,3,2.6))).rotate(b.Axis.X,-90).translate(tuple(a))
        else:raise ValueError(key)
        sh.label=key
        out[key]=sh
    return out

def _collisions(moving,fixed,bb):
    from experiments import mechanical_r2_system_cad as nc
    from experiments.mechanical_r2_boolean import volume as intersection_volume
    rows=[]
    for i,shape in moving.items():
        border=nc.bounds(shape)
        for k,other in fixed.items():
            if cad.intersects(border,bb[k]):
                v=intersection_volume(shape,other)
                if v>1e-6:rows.append(dict(pair=[i,k],mm3=v))
    return rows

def fold_check(shapes,moving,removed,pivot):
    import build123d as b
    from experiments import mechanical_r2_system_cad as nc
    bounds={k:nc.bounds(v) for k,v in shapes.items()}
    axis=b.Axis(tuple(pivot),(0,1,0))
    fixed={k:v for k,v in shapes.items() if k not in moving and k not in removed}
    cases=[];hits=[]
    for angle in range(0,91,5):
        posed={k:shapes[k].rotate(axis,angle) for k in moving}
        bad=_collisions(posed,fixed,bounds)
        cases.append(dict(deg=angle,clear=not bad))
        hits.extend(dict(deg=angle,**q) for q in bad)
    return {'pass':bool(moving) and not hits,'samples':cases,'collisions':hits,'prerequisites':removed,
            'scope':'Disconnected camera, free lanyard, both attitude locks removed. 5 degree static increments only. No live flex or impact force validation.'}

def wheel_check(d,shapes):
    import build123d as b
    from experiments import mechanical_r2_system_cad as nc
    m=d['exterior']
    bb={k:nc.bounds(v) for k,v in shapes.items()}
    hits=[];cases=[]
    for k,v in m['wheel_sets'].items():
        axis=b.Axis(tuple(v['pivot']),(0,0,1))
        ids=[k,v['stub'],v['upright']]
        fixed={key:s for key,s in shapes.items() if key not in ids}
        for steer in (range(-30,31,5) if v['steers'] else [0]):
            for stroke in range(-12,13,3):
                posed={name:shapes[name].rotate(axis,steer).translate((0,0,stroke)) for name in ids}
                bad=_collisions(posed,fixed,bb)
                motion=dict(wheel=k,steer_deg=steer,stroke_mm=stroke)
                cases.append(dict(motion,clear=not bad))
                hits.extend(dict(motion,**q) for q in bad)
    return {'pass':len(m['wheels'])==4 and not hits,'poses':cases,'collisions':hits,
            'wheel_to_floor_vertical_lower_bound_mm':min(-(z+12+30) for x,y,z in m['wheels'].values()),
            'scope':'Proxy front steering about upright axis, sampled every 5 degrees and 3 mm stroke. Envelope needs wheel-well cutbacks in donor. Actual linkage geometry, clearance and travel unknown.'}

def service_check(d,shapes):
    from experiments import mechanical_r2_system_cad as nc
    bb={k:nc.bounds(s) for k,s in shapes.items()}
    checks=[]
    fixed={k:s for k,s in shapes.items() if k.startswith(K)}
    # Include both rigid reach spaces in the fold sweep as obstacles below.
    access={}
    for station in ('stop','pv-switch'):
        u=d['local']['stations'][station]
        for row in u['sweeps']:
            region=st.moved(row['region'],d['placements'][station])
            if region['xyz'][2]>=210:
                label=station+'/'+row['name']
                access['access/'+label]=cad.native(region)
                tests=_collisions({label:cad.native(region)},fixed,bb)
                checks.append(dict(name=label,clear=not tests,collisions=tests))
    for key,axis,travel,removed in [('antenna',2,30,[])]:
        moving=K+key
        objects={k:s for k,s in shapes.items() if k!=moving and k not in {K+q for q in removed}}
        bad=[]
        for t in range(1,travel+1):
            step=[0]*3;step[axis]=t
            bad.extend(dict(delta_mm=t,**q) for q in _collisions({moving:shapes[moving].translate(tuple(step))},objects,bb))
        checks.append(dict(name='rigid connector withdrawal '+key,axis=axis,travel_mm=travel,clear=not bad,collisions=bad,
                           flexible_follow_excluded=removed))
    return {'pass':bool(access) and all(c['clear'] for c in checks),'checks':checks,
            'scope':'Antenna withdrawal at 1mm increments with the full coax still in place. Roof and dock travel recorded by integrated service. Finger reach and rotation remain unqualified.'},access

def audit(d,shapes):
    from experiments import mechanical_r2_system_cad as nc
    m=d['exterior']
    routes=[]
    for name,r in m['routes'].items():
        actual=path(r['points'],r['radius_mm']).length
        area=r['width_mm']*r['thickness_mm'] if r['thickness_mm'] else math.pi*r['width_mm']**2/4
        volume=shapes[K+name].volume
        gaps=[shapes[K+name].distance_to(shapes[k]) for k in r['ends']]
        good=abs(actual+r['nonflex_mm']-r['total_mm'])<=1e-5 and math.isclose(volume,actual*area,rel_tol=1e-5)
        # The tether passes through each eye with a running clearance and seats against stops.
        limit=.35 if name=='keeper-tether' else .05
        routes.append(dict(r,length_occt_mm=actual,volume_mm3=volume,endpoint_surface_gaps_mm=gaps,
                           clear=good and max(gaps)<=limit))
    svc,access=service_check(d,shapes)
    fold=fold_check(dict(shapes,**access),m['moving'],m['removed_for_fold'],m['pivot_mm'])
    wheel=wheel_check(d,shapes)
    panel=shapes[K+'panel'];box0=nc.bounds(panel)
    pc=len(panel.solids())==28 and abs(shapes[K+'pv-internal'].bounding_box().size.X-10.65)<1e-4 and max(abs(x-y) for x,y in zip(box0[1],[170,116,224]))<1e-4
    from experiments.mechanical_r2_boolean import volume as intersection_volume
    full_insert=shapes[K+'pv-plug'].translate((0,0,-4))
    mv=intersection_volume(full_insert,shapes[K+'pv-contact'])
    mate_control=dict(m['pv_mate'],full_insert_pin_intersection_mm3=mv,full_insert_proxy_clear=mv<=1e-6)
    load_paths=[]
    for (a,b),step in m['bearings']:
        v=intersection_volume(shapes[a].translate(tuple(step)),shapes[b])
        load_paths.append(dict(pair=[a,b],probe_mm=step,contact_mm3=v,clear=v>1e-6))
    checks=dict(load_paths=all(p['clear'] for p in load_paths),routes=all(r['clear'] for r in routes),fold=fold['pass'],wheels=wheel['pass'],
                service=svc['pass'],panel=pc,coverage=set(m['required_native'])<=shapes.keys())
    return {'pass':all(checks.values()),'checks':checks,'pv_mate_diagnostic':mate_control,'load_paths':load_paths,'routes':routes,'fold':fold,'wheel_sweep':wheel,'service':svc,
        'native_panel':dict(bounds_mm=box0,solid_count=len(panel.solids()),step_sha256=m['panel_spec']['sha256'],
                            native_body_indices=[*range(26),32,33],relocated_plug_index=31,internal_jacket_index=28,internal_jacket_length_mm=shapes[K+'pv-internal'].bounding_box().size.X,replaced_lead_indices=[26,27,29,30]),
        'remaining_gates':m['gates'],'physical_validation':False}

LATCH='https://www.raspberrypi.com/documentation/accessories/camera-software.html'
FPC=K+'fpc'
FLAP=K+'host-latch'
SLIDE=K+'draw-slide'
LOCK=K+'slider-lock-screw'

def fpc_release_parts(d,lid,port):
    # 16mm conservative width, actual 22-way end narrower. Model 3mm insertion.
    cut(port,box([203.8,160.8,149.9],[3.3,16.4,.2]))
    flap=add(d,'host-latch',box([205,161.5,152],[1.6,15,1.2]),'connector','MOD3',LATCH,2)
    flap.update(group='PCB9',lid_stationary=True,travels_with='PCB9')
    cover=add(d,'access-hatch',box([187,139.5,210],[54,21,3]))
    cut(lid,box([199,142,207.9],[32,17,2.2]))
    removed=[cover['id']]
    for i,x in enumerate([192,236]):
        name='hatch-'+str(i)
        mounted(d,name,[x,150.5],cover,lid)
        removed.append(K+name+'-screw')
    # Underside slotted rail joined to the front of the tool hatch. Screw bears
    # on the rail. Slider body can translate 14mm with the head loosened 1/4 turn.
    union(lid,box([208,139.5,198],[22,2.5,10]))
    union(lid,box([208,142,198],[22,9,3]))
    for x in (211.5,225.5):cut(lid,cyl(x,146.5,197.9,3.5,3.2))
    cut(lid,box([211.5,144.75,197.9],[14,3.5,3.2]))
    slide=add(d,'draw-slide',box([207.5,142.5,190],[8,12,8]))
    # Offset neck keeps the actuation screw pocket clear.
    union(slide,box([209.5,150.5,150.1],[4,3,39.9]))
    union(slide,box([207.5,151.5,150.1],[8,8.5,3]))
    union(slide,box([210.5,160,150.1],[3,10,2.5]))
    lower=add(d,'draw-jaw',box([207.5,151.5,142.1],[8,8.5,8]))
    union(lower,box([210.5,160,147.4],[3,10,2.5]))
    cut(slide,cyl(211.5,156.5,150,3.5,3.2))
    st.fasten(d,K+'jaw-clamp','FPC jaw',4,[211.5,156.5],150.1,3,slide,lower)
    st.fasten(d,K+'slider-lock','FPC slide',4,[211.5,146.5],198,3,lid,slide)
    keys=[SLIDE,lower['id'],K+'jaw-clamp-screw',K+'jaw-clamp-nut',LOCK,K+'slider-lock-nut']
    d['exterior']['lid_release']=dict(removed=removed,slide_keys=keys,draw_mm=14,step_mm=.5,lock_rise_mm=.125,
        flap_travel_mm=1.25,flap_angle_deg=-4.,insertion_mm=3,tip_parked_x_mm=218,frame_overhang_x_mm=216,
        probe_diameter_mm=1,probe_tip_mm=[204.5,169,152.6],probe_end_mm=[204.5,143,245],free_turn_shift_mm=-7,
        source=LATCH,assumptions=['Latch geometry, 1.25mm travel and 4-degree tilt are design allowances for the pull-and-tilt documented procedure. Confirm on actual Pi.',
          'Grip thickness, clamp friction, PETG creep and contact forces unknown. The locked slide restrains the modeled tip during lift.',
          'Access via a 1mm probe and narrow driver. Verify tool contact, hand posture and actual force before hardware service.'])

def fpc_pose(d,travel):
    if travel<0 or travel>d['exterior']['lid_release']['draw_mm']:raise ValueError('draw outside slot')
    points=[list(p) for p in d['exterior']['routes']['fpc']['points']]
    for i in (2,3):points[i][0]-=travel/2
    points[-1][0]+=travel
    return points

def lid_release(d,shapes):
    """Pre-lift sequence with all conductors present, and final native shape substitutions.

    Caller removes report['removed'] only, updates with the returned shape map,
    and translates the roof group with all stationary bodies and leads in place.
    """
    import build123d as b
    from experiments import mechanical_r2_system_cad as nc
    from experiments.solar_revision import tube_between
    live=shapes.copy()
    spec=d['exterior']['lid_release']
    bb={k:nc.bounds(s) for k,s in live.items()}
    records=[]
    removed=spec['removed']
    tool='service/temporary-driver'
    probe='service/temporary-probe'
    def inspect(stage,value,parts,extras=None):
        fixed={k:s for k,s in live.items() if k not in parts}
        bad=_collisions(parts,fixed,bb)
        # The jaw, latch and following ribbon move relative to each other.
        for focus in (probe,FPC):
            if focus in parts:
                cohort={k:s for k,s in parts.items() if k!=focus}
                bad+=_collisions({focus:parts[focus]},cohort,{k:nc.bounds(s) for k,s in cohort.items()})
        info=extras or {}
        records.append(dict(stage=stage,pose=value,collisions=bad,**info,**{'pass':not bad and info.get('valid',True)}))
    def release_plate():
        cover,*screws=removed
        for k in [*screws,cover]:
            if k!=cover:
                r=nc.release_screw(live,live.keys(),k,1,bb)
            else:r=nc.travel(live,[k],sorted(live.keys()-{k}),120,bb)
            records.append(dict(r,stage='hatch removal '+k))
            del live[k]
    release_plate()
    # Inclined 1mm probe enters and exits axially. Translate latch out, then
    # tip away from cable as in the manufacturer procedure.
    start=spec['probe_tip_mm'];end=spec['probe_end_mm']
    initial=tube_between(start,end,1,0)
    delta=[q-p for p,q in zip(start,end)]
    axis=b.Axis((205,169,152),(0,1,0))
    def probe_pose(ds,angle=0,advance=0):
        p=initial.translate(tuple(v*advance for v in delta))
        q=live[FLAP]
        if angle:
            p=p.rotate(axis,angle)
            q=q.rotate(axis,angle)
        return {probe:p.translate((ds,0,0)),FLAP:q.translate((ds,0,0))}
    # Full rod envelope from installed tip to raised tip + one shaft length
    # is the continuous axial insertion volume.
    def access(stage,ds,angle):
        sh=tube_between(start,st.plus(end,delta),1,0)
        if angle:sh=sh.rotate(axis,angle)
        q=probe_pose(ds,angle)
        q[probe]=sh.translate((ds,0,0))
        inspect(stage,ds,q)
    access('insert latch probe',0,0)
    dx=spec['flap_travel_mm'];angle=spec['flap_angle_deg']
    for i in range(6):
        ps=probe_pose(dx*i/5)
        gap=ps[probe].distance_to(ps[FLAP])
        inspect('draw lock flap',dx*i/5,ps,dict(contact_gap_mm=gap,valid=gap<=.01))
    for i in range(1,5):
        ps=probe_pose(dx,angle*i/4)
        gap=ps[probe].distance_to(ps[FLAP])
        inspect('tilt flap',angle*i/4,ps,dict(contact_gap_mm=gap,valid=gap<=.01))
    access('withdraw latch probe',dx,angle)
    flap=probe_pose(dx,angle)[FLAP]
    live[FLAP]=flap
    bb[FLAP]=nc.bounds(flap)
    shift=spec['draw_mm']
    def slide(t,rise,ribbon):
        ps={k:live[k].translate((t,0,rise if k==LOCK else 0)) for k in spec['slide_keys']}
        ps[FPC]=ribbon
        ps[tool]=cad.native(cyl(211.5+t,146.5,204+rise,4,max(b[1][2] for b in bb.values())+5-(204+rise)))
        return ps
    rise=spec['lock_rise_mm']
    for r in (0,rise/2,rise):inspect('loosen captive lock',r,slide(0,r,live[FPC]))
    cable=d['exterior']['routes']['fpc']
    steps=round(shift/spec['step_mm'])
    for i in range(steps+1):
        t=i*shift/steps
        pts=fpc_pose(d,t)
        ribbon=sweep(pts,cable['radius_mm'],cable['width_mm'],cable['thickness_mm'])
        actual=path(pts,cable['radius_mm']).length
        good=ribbon.is_valid and len(ribbon.solids())==1 and abs(actual-500)<=1e-5 and math.isclose(ribbon.volume,1600,rel_tol=1e-5)
        p=slide(t,rise,ribbon)
        inspect('withdraw ribbon',t,p,dict(length_mm=actual,volume_mm3=ribbon.volume,valid=good,
            tip_mm=pts[-1],turn_x_mm=pts[2][0],radius_mm=8))
    for r in (rise/2,0):
        p=slide(shift,r,ribbon)
        inspect('lock tip at park',r,p)
    del p[tool]
    p[FLAP]=flap
    left=d['instances'][FLAP]['lid_stationary']
    held=all(not d['instances'][k].get('lid_stationary') for k in p if k!=FLAP)
    parked=pts[-1][0]-spec['frame_overhang_x_mm']
    same=set(shapes)-set(live)==set(removed) and all(d['instances'][k]['role']!='cable' for k in removed)
    stationary=sorted(k for k,v in d['instances'].items() if v.get('lid_stationary'))
    leads=[K+v for v in ('antenna','sma-male','sma-bulkhead','coax','pv-jack')]
    ok=all(c['pass'] for c in records) and held and left and same and set(leads)<=set(stationary) and parked>=2
    return {'pass':bool(ok),'stages':records,'preconditions':'Isolate pack. Cover and isolate PV input.',
        'removed':removed,'stationary':stationary,'displaced':list(p),'parked_tip_clearance_mm':parked,
        'steps':spec,'parked_ribbon_points_mm':pts,
        'scope':'Full conductors remain in place. Latch-probe approach and 14mm draw precede roof lift. The GNSS receiver, coax and antenna remain fixed. M3511 plug is captured in a roof fork. Probe and slider checks model access and travel, not delivered force or manipulation.'},p
