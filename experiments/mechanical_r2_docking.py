"""Fixed wire-side contacts for removable 052 equipment. Never edits the 051 source."""
from copy import deepcopy
import math
from pathlib import Path
from experiments import mechanical_r2_study as st
from experiments import mechanical_r2_cad as cad

SOURCE='research/sources/mechanical-r2-integration-2026-12-05/raw/millmax-6116-drawing.pdf'
CATALOG='research/sources/mechanical-r2-integration-2026-12-05/raw/millmax-pins-catalog-page23.pdf'
CONFIG='configs/mechanical-r2/system-docking-pin.json'
SOCKET='6116-0-18-15-47-27-10-0'
DOC='https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/7153/6116018154727100.pdf'
VENDOR='https://www.digikey.com/en/products/detail/mill-max-manufacturing-corp/6116-0-18-15-47-27-10-0/26657340'
DEFAULT_PIN=dict(source_status='provisional',mpn='UNRESOLVED-PIN',manual_url=None,vendor_url=None,
                 diameter_mm=.762,post_mm=7.62,collar_mm=1.8,collar_h_mm=.5,tail_mm=2.54,tail_d_mm=.8)
MATE=3.05
# Reference length 2.29mm. Leave 0.29mm to blind soldercup bottom.
CUP=2.
cyl=cad.round_at
box=cad.primitive

def spec_check(pin):
    q=dict(pin['limits']) if pin.get('limits') else {}
    status=dict(pin_diameter_mm=pin['diameter_mm'],accepted_mm=[.635,.940],strip_npth_mm=1.549,
                socket_contact_tip_mm=2.33,nominal_insertion_mm=MATE,depth_mm=3.81,
                derated_socket_current_a=12,manufacturer_limits=q,
                male_source=pin['source_status'])
    status['pass']=pin['source_status']=='manufacturer drawing' and .635< pin['diameter_mm']<.94 and 2.33<MATE<3.81
    return status

def socket(x,y,z):
    """z is entrance plane. Half solder cup cut; 0.94 bore is largest accepted pin."""
    r=cyl(x,y,z-7.37,1.57,7.37)
    st.union(r,cyl(x,y,z-.64,1.83,.64))
    st.union(r,cyl(x,y,z-1.32,1.68,.68))
    st.cut(r,cyl(x,y,z-3.81,.940,3.91))
    st.cut(r,cyl(x,y,z-7.47,1.02,2.39))
    st.cut(r,box([x,y-1,z-7.47],[1,2,1.62]))
    return r

def terminal(x,y,z,pin):
    """Male terminal shoulder top bears against board underside z."""
    r=cyl(x,y,z-pin['post_mm'],pin['diameter_mm'],pin['post_mm'])
    st.union(r,cyl(x,y,z-pin['collar_h_mm'],pin['collar_mm'],pin['collar_h_mm']))
    st.union(r,cyl(x,y,z,pin['tail_d_mm'],pin['tail_mm']))
    if pin.get('swage_cavity_d_mm'):
        end=z+pin['tail_mm']
        st.cut(r,cyl(x,y,end-1.016,.635,1.026))
    return r

def annulus(x,y,z,od,inner,h):
    r=cyl(x,y,z,od,h)
    st.cut(r,cyl(x,y,z-.01,inner,h+.02))
    return r

def barrier_bridge(tray,slot):
    # Place a 4mm deep longitudinal bridge on the equipment side of
    # the 3mm tray. Both 3mm-long feet land on intact tray beyond the
    # ends of the released opening. The fin and its PCB slot stay put.
    fin,=[p for p in tray['union'] if p['size']==[2,8,16]]
    x,_,z=st.plus(tray['xyz'],fin['xyz'])
    y=slot['xyz'][1]-3.
    span=slot['size'][1]+6.
    if not (tray['xyz'][1]<=y and y+span<=tray['xyz'][1]+tray['size'][1]):
        raise ValueError('Barrier foot extends beyond supporting tray')
    st.union(tray,box([x,y,z],[2,span,4]))
    tray['barrier_bridge']=dict(span_mm=span,root_mm=3.,width_mm=2.,height_mm=4.,
        source='053 bridge parallel to insulating fin, feet on intact floor. Confirm print strength and electrical spacing after finishing.')

def carrier(d,station,ends,frame,pin):
    layer=d['layers'][station]
    xyz=d['placements'][station]
    pts=[(st.plus(xyz,e['xyz']),e)for e in ends]
    ys=[p[1] for p,e in pts];xs=[p[0] for p,e in pts]
    z=pts[0][0][2]-1.6
    mouth=z-pin['post_mm']+MATE
    plate_z=mouth-.64-1.6
    # Screw line 5.5 mm ahead of contact field.
    xa,xb=min(xs),max(xs)
    if xb-xa<9:
        xa,xb=(xa+xb)/2-4.5,(xa+xb)/2+4.5
    y=min(ys)-(5.8 if station=='PCB1' else 5.5)
    x0,y0,x1,y1=xa-4.5,y-4.5,xb+4.5,max(ys)+2.4
    if station in ('PCB8','PCB9'):
        y=max(ys)+5.5
        y0,y1=min(ys)-2.4,y+4.5
    if station=='PCB10':x0+=1;x1-=.5
    name='dock/'+station
    strip=st.place(d,name+'-strip',box([x0,y0,plate_z],[x1-x0,y1-y0,1.6]),'stationary contacts',layer,'board',
                   source='Custom 1.6 mm FR4, copper free, precision non-plated holes')
    tray=d['instances'][station+'/'+station+'-tray']
    if plate_z>xyz[2]-2:
        slot=box([x0-.4,y0-.4,xyz[2]-.1],[x1-x0+.8,y1-y0+.8,3.2])
        st.cut(tray,slot)
        if station=='PCB2':barrier_bridge(tray,slot)
    target=next(m['axis_mm'][1] for m in d['mounts'] if m['station']==station)
    if station in ('PCB8','PCB9'):target=st.W-2
    for j,x in enumerate([xa,xb]):
        start=min(xyz[2]-8,plate_z-8)
        st.union(frame,box([x-4.5,y-4.5,start],[9,9,plate_z-start]))
        st.union(frame,box([x-1.5,min(y,target)-1,xyz[2]-8],[3,abs(y-target)+2,3]))
        st.cut(strip,cyl(x,y,plate_z-.1,3.5,1.8))
        st.fasten(d,name+'-post'+str(j),'contact strip '+station,layer,[x,y],plate_z,1.6,strip,frame)
        # Extended hex access from underneath for taller risers (PCB9).
        if plate_z-start>8:
            st.cut(frame,cyl(x,y,start-.1,5.7/math.cos(math.pi/6),plate_z-start-7.8,'hex'))
    d['docking']['plates'].append(strip['id'])
    return pts,strip,mouth,z

def wire_terminal(d,station,index,p,e,strip,mouth,z,pin):
    x,y,_=p
    layer=d['layers'][station];name='dock/'+station+'-'+str(index)
    board=d['instances'][station+'/'+station]
    # Do not retain the old oversized solder-land drill in a swage pin footprint.
    matches=[hole for hole in board['holes'] if math.dist(st.plus(hole[:2],board['xyz'][:2]),[x,y])<1e-5]
    if len(matches)!=1:raise ValueError((station,x,y,matches))
    matches[0][2]=1.0922
    st.cut(strip,cyl(x,y,mouth-2.34,1.549,1.8))
    ss=st.place(d,name+'-socket',dict(socket(x,y,mouth),mpn=SOCKET),'stationary contacts',layer,'contact',source=SOURCE)
    male=st.place(d,name+'-pin',dict(terminal(x,y,z,pin),mpn=pin['mpn']),station,layer,'contact',
                  source=pin['manual_url'] or 'Provisional pin dimensions pending manufacturer selection')
    d['contacts'].append(dict(pair=[ss['id'],strip['id']],region=cyl(x,y,mouth-2.24,1.681,1.6),reason='6116 NPTH interference fit'))
    solder=station+'/'+station+'-solder-'+str(index)
    if solder not in d['instances']:raise ValueError(solder)
    r=annulus(x,y,z+1.6,1.6,pin['tail_d_mm'],.4)
    del d['instances'][solder]
    st.place(d,solder,dict(r,parent='MAT046'),station,layer,'solder',
             source='Solder allowance around formed swage. Model collar & unformed stem. Verify solder wetting and diameter after forming.')
    start=d['placements'][station][2]-8
    cup=mouth-7.37
    if cup<=start:raise ValueError('socket protrudes through route datum')
    power=str(e['awg'])=='20'
    od,bare=(1.8034,.94) if power else (1.6256,.76)
    end=cyl(x,y,start,od,cup-start)
    st.union(end,cyl(x,y,cup,bare,CUP))
    tail=st.place(d,name+'-stub',dict(end,parent=e['segment_id']),'stationary contacts',layer,'wire',
        source='Cup termination. Same cut as '+e['segment_id']+'. Check bare conductor fit.')
    d['dock_endpoints'].setdefault(e['segment_id'],{})[e['end']]=dict(xyz=[x,y,start],direction=[0,0,-1],
        insertion_mm=CUP,insulated_mm=cup-start,id=ss['id'],tail=tail['id'],station=station)
    d['docking']['contacts'].append(dict(pin=male['id'],socket=ss['id'],board=board['id'],plate=strip['id'],
             segment_id=e['segment_id'],end=e['end'],mated_mm=MATE,pitch_clearance_mm=2.54-1.83,
             cup_fill_mm=CUP,bare_diameter_reservation_mm=bare,requires_wire_acceptance=True))

def prepare(root,d,shell):
    path=Path(root)/CONFIG
    pin=st.read(path) if path.exists() else DEFAULT_PIN
    d['dock_endpoints']={}
    overrides={'custom/'+SOCKET:dict(vendor_url=VENDOR,manual_url=DOC,description='Press-fit solder cup receptacle'),
               'custom/'+pin['mpn']:dict(vendor_url=pin['vendor_url'],manual_url=pin['manual_url'],description='Mating terminal pin')}
    d['docking']=dict(plates=[],contacts=[],pin=pin,socket=SOCKET,inventory_overrides=overrides,
        source_paths=['experiments/mechanical_r2_docking.py',SOURCE,CATALOG]+([CONFIG] if path.exists() else []),
        specification=spec_check(pin))
    for station,u in d['local']['stations'].items():
        if not station.startswith('PCB'):continue
        ends=[e for e in u['endpoints']if 'drill_mm'in e]
        pts,strip,mouth,z=carrier(d,station,ends,shell[d['layers'][station]],pin)
        for index,(p,e) in enumerate(pts,1):
            wire_terminal(d,station,u['endpoints'].index(e)+1,p,e,strip,mouth,z,pin)
        overrides[station]=dict(mpn='R2-C-D-'+station,description='Removable '+station+' with underside docking pin field, electrically unrouted')
    if pin['source_status']=='manufacturer drawing':
        solar_return(d,pin)
        donor(d,shell,pin)
    from experiments import mechanical_r2_routing as routing
    if hasattr(routing,'branch_docks'):routing.branch_docks(d,shell,pin)
    # Endpoint dictionary delivered in final world coordinates.
    for sides in d['dock_endpoints'].values():
        for end in sides.values():
            if d['layers'].get(end['station'],0)==0:
                end['xyz']=st.flip(end['xyz'])
                end['direction']=[0,0,1]


ALT='3305-1-15-80-47-27-10-0'
ALT_SOURCE='research/sources/mechanical-r2-system-2026-12-05/millmax-3305.pdf'
ALT_DOC='https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/6620/3305-1-15-80-47-27-10-0.pdf'
ALT_VENDOR='https://www.digikey.com/en/products/detail/mill-max-manufacturing-corp/3305-1-15-80-47-27-10-0/13901952'

def solar_return(d,pin):
    """18 AWG pigtail gets its own through-pad, avoiding the 1.02 mm wire cup."""
    strip=d['instances']['dock/PCB1-strip']
    board=d['instances']['PCB1/PCB1']
    bx,by,bz=board['xyz']
    x,y=bx+49,by+44
    mouth=strip['xyz'][2]+1.6+.25
    def fixed(key,p,role,source):
        return st.place(d,'dock/PV-'+key,p,'stationary contacts',0,role,source=source)
    r=cyl(x,y,mouth-3.3,1.47,3.3)
    st.union(r,cyl(x,y,mouth-.25,1.96,.25))
    st.cut(r,cyl(x,y,mouth-3.08,1.30,3.18))
    s=fixed('socket',dict(r,mpn=ALT),'contact',ALT_SOURCE)
    st.cut(strip,cyl(x,y,mouth-2,1.575,2))
    p=st.place(d,'dock/PV-pin',dict(terminal(x,y,bz,pin),mpn=pin['mpn']),'PCB1',0,'contact',source=pin['manual_url'])
    board['holes'].append([49,44,1.0922])
    wx,wy=bx+52,by+40
    start=d['placements']['PCB1'][2]-8
    z=strip['xyz'][2]
    st.cut(strip,cyl(wx,wy,z-.1,1.5,1.8))
    r=cyl(wx,wy,start,2.2,z-.04-start)
    st.union(r,cyl(wx,wy,z-.04,1.15,2.04))
    tail=fixed('stub',dict(r,parent='J1102'),'wire','Dedicated 18AWG return pad on fixed socket strip, retain full pigtail')
    # Thin copper trace and terminal annuli on entering face of strip.
    trace=box([x,y-.55,z-.035],[wx-x,1.1,.035])
    st.union(trace,box([wx-.55,wy,z-.035],[1.1,y-wy+.55,.035]))
    for a,b,diam in [(wx,wy,1.15),(x,y,1.47)]:
        st.union(trace,cyl(a,b,z-.035,2.4,.035))
        st.cut(trace,cyl(a,b,z-.05,diam,.1))
    fixed('trace',dict(trace,parent='dock/PCB1-strip'),'bus','Isolated 35 µm return trace on fixed strip. Via stack and solder unqualified.')
    d['dock_endpoints']['pigtail/return']=dict(to_pin=dict(xyz=[wx,wy,start],direction=[0,0,-1],insertion_mm=2.04,
        insulated_mm=z-.04-start,id=s['id'],tail=tail['id'],station='PCB1'))
    d['docking']['source_paths'].append(ALT_SOURCE)
    d['docking']['inventory_overrides']['custom/'+ALT]=dict(description='Solder-mounted receptacle, solar return',vendor_url=ALT_VENDOR,manual_url=ALT_DOC)
    d['docking']['contacts'].append(dict(pin=p['id'],socket=s['id'],board=board['id'],plate=strip['id'],segment_id='pigtail/return',
        end='to_pin',mated_mm=2.66,pitch_clearance_mm=4-1.96,contact_tip_mm=2.11,depth_mm=3.08,derated_current_a=4.5))

DONOR_KEYS=['wire:MECH11:J1113.A>J1114.A','wire:MECH11:J1113.B>J1114.B',*('servo/'+str(i) for i in range(3))]
def donor(d,shell,pin):
    """Floor-mounted male strip pulls out of fixed upper receptacles as one unit."""
    y=st.W-68
    z=st.FLIP_Z-3.6
    mouth=z-pin['post_mm']+MATE
    pz=mouth-2.24
    strip=st.place(d,'dock/donor-strip',box([165,y-4.5,pz],[37,9,1.6]),'stationary contacts',0,'board',
                   source='Custom FR4 NPTH 6116 carrier')
    board=st.place(d,'dock/donor-board',box([162,y-3,z],[22,34,1.6]),'donor',-1,'board',source='Custom FR4 3111-2 swage terminal and donor return strip')
    # Early construction takes place in preflip coordinates.
    old_y=next(m['axis_mm'][1] for m in d['mounts'] if m['station']=='PCB4')
    for j,x in enumerate([187,197]):
        st.union(shell[0],box([x-1.5,min(old_y,y)-1,4],[3,abs(old_y-y)+2,4]))
        st.union(shell[0],box([x-4.5,y-4.5,4],[9,9,pz-4]))
        st.cut(strip,cyl(x,y,pz-.1,3.5,1.8))
        st.fasten(d,'dock/donor-inner-'+str(j),'donor fixed strip',0,[x,y],pz,1.6,strip,shell[0])
        st.cut(shell[0],cyl(x,y,3.9,5.7/math.cos(math.pi/6),pz-11.8,'hex'))
    d['donor_dock']=dict(board=board['id'],plate=strip['id'],positions_mm=[])
    for index,key in enumerate(DONOR_KEYS):
        name='dock/donor-'+str(index)
        x=167+index*3
        d['donor_dock']['positions_mm'].append([x,68,-10])
        st.cut(strip,cyl(x,y,pz-.1,1.549,1.8))
        st.cut(board,cyl(x,y,z-.1,1.0922,1.8))
        p=st.place(d,name+'-pin',dict(terminal(x,y,z,pin),mpn=pin['mpn']),'donor',-1,'contact',source=pin['manual_url'])
        s=st.place(d,name+'-socket',dict(socket(x,y,mouth),mpn=SOCKET),'stationary contacts',0,'contact',source=SOURCE)
        d['contacts'].append(dict(pair=[s['id'],strip['id']],region=cyl(x,y,mouth-2.24,1.681,1.6),reason='6116 NPTH interference fit'))
        # Independent PTH solder land 3mm from pin, connected by copper.
        yy=y+3
        od,bare=(1.8034,.94)if index<2 else (1.6256,.76)
        if index<2:
            st.cut(board,cyl(x,yy,z-.1,1.3,1.8))
            a=cyl(x,yy,z+2,od,st.FLIP_Z+10-z-2)
            st.union(a,cyl(x,yy,z-.2,bare,2.2))
            st.place(d,name+'-donor-stub',dict(a,parent='MECH1'),'donor',-1,'wire',source='Proxy soldered donor terminal to carrier; verify actual endpoints')
            trace=box([x-.7,y,z+1.6],[1.4,3,.035])
            for yy0,diam in [(y,pin['tail_d_mm']),(yy,bare)]:
                st.union(trace,cyl(x,yy0,z+1.6,2.1,.035))
                st.cut(trace,cyl(x,yy0,z+1.59,diam,.05))
            st.place(d,name+'-trace',dict(trace,parent=board['id']),'donor',-1,'bus',source='Copper witness to swage terminal. Thermal rating unverified.')
            d['donor_dock']['positions_mm'][-1][1]=65
        z0=st.FLIP_Z-20
        cup=mouth-7.37
        wire=cyl(x,y,z0,od,cup-z0)
        st.union(wire,cyl(x,y,cup,bare,CUP))
        stub=st.place(d,name+'-stub',dict(wire,parent=key),'stationary contacts',0,'wire',source='Wire termination. Stock included with '+key)
        d['dock_endpoints'][key]=dict(to_pin=dict(xyz=[x,y,z0],direction=[0,0,-1],insertion_mm=CUP,insulated_mm=cup-z0,id=s['id'],tail=stub['id'],station='donor'))
        d['docking']['contacts'].append(dict(pin=p['id'],socket=s['id'],board=board['id'],plate=strip['id'],segment_id=key,end='to_pin',
            mated_mm=MATE,pitch_clearance_mm=3-1.83,cup_fill_mm=CUP,bare_diameter_reservation_mm=bare,requires_wire_acceptance=True))

def attach_floor(d):
    if not d.get('donor_dock'):return
    floor=d['instances']['frame/base']
    board=d['instances']['dock/donor-board']
    st.cut(floor,box([165,63.5,-.1],[16,6,2.2]))
    for x,y in ((166,57),(179,42)):
        st.union(floor,box([x-4.5,y-4.5,-6],[9,9,6]))
        st.cut(board,cyl(x,y,1.9,3.5,1.8))
        st.fasten(d,'dock/donor-outer-'+str(x),'donor floor strip',-1,[x,y],2,1.6,board,floor)
    move_servo(d,board,floor)

def move_servo(d,board,floor):
    # Exchange X and Y, reverse Z. The existing complete JR header and
    # OEM mate now project beneath the floor, beyond the chassis flank.
    def rotate(rec):
        x,y,z=rec['xyz'];a,b,c=rec['size']
        return dict(rec,xyz=[175+y-11.31,49+x-21.77,12-z-c],size=[b,a,c])
    u=d['local']['stations']['PCB10']
    names=[k for k in u['instances'] if k.startswith('J1117')]
    for name in names:
        r=rotate(u['instances'][name])
        key='PCB10/'+name
        d['instances'][key].update(xyz=r['xyz'],size=r['size'],group='donor',layer=-1,
                                   relocation='051 servo interface moved intact to floor-mounted donor board')
    st.cut(floor,box([169.9,46.45,-.1],[10.2,5.1,2.2]))
    for c in d['contacts']:
        if set(c['pair'])=={'PCB10/J1117','PCB10/J1117-mate'}:
            original=next(cc for cc in u['contacts'] if 'J1117-mate' in cc['pair'])
            c['region']=rotate(original['region'])
    d['donor_dock']['servo_mate_exits_mm']=ports=[]
    for i,x in enumerate([172.46,175,177.54]):
        st.cut(board,cyl(x,49,1.9,1.25,1.8))
        ports.append([x,49,-15])
        d['donor_dock']['positions_mm'][i+2]=[x,62,-30]
        xp=173+3*i
        trace=box([x-.55,49,3.6],[1.1,8,.035])
        st.union(trace,box([x-.55,56.8,3.6],[xp-x+1.1,1.1,.035]))
        st.union(trace,box([xp-.55,57,3.6],[1.1,11,.035]))
        st.cut(trace,cyl(xp,68,3.59,1.778,.06))
        st.cut(trace,box([x-.4,48.6,3.59],[.8,.8,.06]))
        st.place(d,'dock/donor-servo-trace'+str(i),dict(trace,parent=board['id']),'donor',-1,'bus',
                 source='35µm plated through trace witness. Verify signal mapping, current and fabrication.')

def engagement(record,bb):
    pin,socket,board,strip=(bb[record[k]] for k in ['pin','socket','board','plate'])
    down=sum(p[2] for p in board)>sum(p[2] for p in strip)
    depth=socket[1][2]-pin[0][2] if down else pin[1][2]-socket[0][2]
    centre=lambda b:[(b[0][i]+b[1][i])/2 for i in (0,1)]
    ecc=math.dist(centre(pin),centre(socket))
    tip=record.get('contact_tip_mm',2.33)
    base=record.get('depth_mm',3.81)
    ok=tip<depth<base and abs(depth-record['mated_mm'])<1e-5 and ecc<1e-5
    return dict(record,actual_mate_mm=depth,clip_beyond_mm=depth-tip,bottom_gap_mm=base-depth,axis_offset_mm=ecc,**{'pass':ok})

def audit(d,shapes):
    from experiments.mechanical_r2_system_cad import bounds
    bb={k:bounds(s) for k,s in shapes.items()}
    rows=d['docking']['contacts']
    checks=[engagement(r,bb) for r in rows]
    # Independent set of changed endpoints from released rows, plus donor and pigtail.
    required={(e['segment_id'],e['end'])for k,u in d['local']['stations'].items()if k.startswith('PCB')
              for e in u['endpoints']if 'drill_mm'in e}
    required.update((k,'to_pin') for k in ['pigtail/return',*DONOR_KEYS])
    found={(x['segment_id'],x['end'])for x in rows}
    holes=[k for k in shapes if d['instances'][k].get('mpn')==d['docking']['pin']['mpn']]
    missing=sorted(required-found)
    from collections import Counter
    repeats={key:[k for k,count in Counter(x[key]for x in rows).items() if count!=1] for key in ('pin','socket')}
    missing_labels=sorted(set(holes)-{r['pin']for r in rows})
    spec=spec_check(d['docking']['pin'])
    force={}
    for group,count in Counter(d['instances'][r['pin']]['group'] for r in rows).items():
        force[group]=dict(count=count,initial_nominal_n=1.96133*count,extraction_nominal_n=.784532*count,
                          initial_upper_diameter_n=3.13813*count,extraction_upper_diameter_n=1.07873*count)
    passed=all(r['pass']for r in checks) and not missing and not missing_labels and not any(repeats.values()) and spec['pass']
    return dict(checks=checks,missing=missing,duplicate_sides=repeats,unaccounted_pins=missing_labels,specification=spec,
        typical_force_estimates=force,force_basis='6116 typical polished gauge at 0.030 in, 200/80 gf initial/extraction, 0.032 in 320/110 gf. Multiply by terminal count. Actual phased contacts and retention differ. No mechanical maximum inferred.',
        remaining_gates=['Qualify swaging die, 1.6 mm substrate and rolled tail allowance. Inspect NPTH 1.549 mm press fits and solder wetting.',
                         'Gauge pin-to-mouth axes and insertion. Raw PETG does not deliver mating precision. Finish/gauge docking carrier positions.',
                         '12 A derating describes one socket. The pin and entire interconnect need current, heating, vibration, contamination and insulation qualification.',
                         'Each isolated loaded tray must be supported directly during mating. Confirm total force against the FR4 strip and carrier before energizing.'],
        physical_acceptance=False,**{'pass':passed})
