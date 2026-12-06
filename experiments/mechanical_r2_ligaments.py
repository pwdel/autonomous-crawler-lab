"""Conservative printable-core screen for the individual guide trees.

Centers of balls at pitch h are accepted wholly inside stock and outside
the bores. Radius sqrt(r²+(h/2)²) guarantees the union of two face-neighbor
balls contains the capsule of radius r along their edge. A connected chain
therefore certifies a path of diameter 2r, even between sampled centers.
A failed search can be inconclusive for a curved ligament near the limit.
"""
import math
import itertools
from experiments import mechanical_r2_routing as rt

MODULE='experiments/mechanical_r2_ligaments.py'
DIAMETER=.50
PITCH=.25
EMBED=.50

def distances(points,s):
    """Exact nearest distance to a finite straight segment or circular arc."""
    import numpy as np
    relative=points-s['a']
    along=relative@s['t']
    R=s['radius_mm']
    if R is None:
        q=np.clip(along,0,s['length_mm'])
        d=relative-q[:,None]*s['t']
        return np.sqrt(np.sum(d*d,axis=1))
    toward=relative@s['n']
    normal=relative@rt.cross(s['t'],s['n'])
    radius=np.hypot(along,R-toward)
    angle=np.arctan2(along,R-toward)%(2*math.pi)
    nearest=np.hypot((along**2+toward**2-2*R*toward)/(radius+R),normal)
    outside=angle>s['length_mm']/R
    if outside.any():
        start=relative[outside];end=points[outside]-s['b']
        nearest[outside]=np.sqrt(np.minimum(np.sum(start**2,axis=1),np.sum(end**2,axis=1)))
    return nearest

def inside_boxes(parts):
    """Add virtual boxes strictly within the stock across rectangular seams."""
    boxes=[(b['low'],b['high']) for b in parts]
    for a,b in itertools.combinations(parts,2):
        lo=[max(i,j)for i,j in zip(a['low'],b['low'])]
        hi=[min(i,j)for i,j in zip(a['high'],b['high'])]
        if any(h<l for l,h in zip(lo,hi)):continue
        for axis in range(3):
            if any(hi[j]-lo[j]<=0 for j in range(3) if j!=axis):continue
            low=list(lo);high=list(hi)
            low[axis]=min(a['low'][axis],b['low'][axis])
            high[axis]=max(a['high'][axis],b['high'][axis])
            boxes.append((low,high))
    return boxes

def section(path,at):
    a=rt.subpath(path,at,at+.001)[0]
    return a[0],rt.unit(a[1])

def check(tree,parts,diameter=DIAMETER,pitch=PITCH,options=None):
    import numpy as np
    from scipy.ndimage import label
    if min(diameter,pitch)<=0 or not math.isfinite(pitch+diameter):raise ValueError('Invalid ligament size')
    rad=diameter/2
    probe=math.hypot(rad,pitch/2)+1e-7
    depth=probe+.001
    root=tree['blocks'][0]
    axis=root['axis'];sign=root['sign']
    center=(np.array(root['low'])+np.array(root['high']))*.5
    center[axis]=root['high' if sign>0 else 'low'][axis]
    origin=center.copy()
    origin[axis]-=sign*depth
    boxes=inside_boxes(tree['blocks'])
    cutters=[(source_arc(b),b['diameter_mm']*.5) for b in tree['bores']]
    low=np.min([b[0]for b in boxes],axis=0)
    high=np.max([b[1]for b in boxes],axis=0)
    grid=[o+pitch*np.arange(math.floor((l-o)/pitch),1+math.ceil((h-o)/pitch)) for l,h,o in zip(low,high,origin)]
    mask=np.zeros(tuple(map(len,grid)),dtype=bool)
    for lo,hi in boxes:
        ix=tuple(slice(np.searchsorted(g,a+probe),np.searchsorted(g,b-probe)) for g,a,b in zip(grid,lo,hi))
        mask[ix]=True
    idx=np.where(mask)
    pts=np.column_stack([g[i]for g,i in zip(grid,idx)])
    good=np.ones(len(pts),dtype=bool)
    for arc,r in cutters:
        good&=distances(pts,arc)>=r+probe
    mask[idx]=good
    components,n=label(mask)
    labels=components[idx]
    rooted={}
    near=np.isclose(pts[:,axis],origin[axis],atol=1e-9,rtol=0)&good
    for k in range(3):
        if k!=axis:near&=(pts[:,k]>=root['low'][k]+probe)&(pts[:,k]<=root['high'][k]-probe)
    for c in np.unique(labels[near]):
        subset=pts[near&(labels==c)]
        candidates=subset[np.argsort(np.sum((subset-origin)**2,axis=1),kind='stable')]
        candidates[:,axis]=center[axis]
        rooted[c]=candidates[0].tolist()
        if options is not None:options[tuple(rooted[c])]=candidates.tolist()
    reach=np.isin(labels,list(rooted))
    points=pts[reach];labels=labels[reach]
    def safe(x):
        ok=np.zeros(len(x),dtype=bool)
        for lo,hi in boxes:
            ok|=((x-np.asarray(lo)>=rad-1e-9)&(np.asarray(hi)-x>=rad-1e-9)).all(axis=1)
        for arc,r in cutters:ok&=distances(x,arc)>=r+rad-1e-8
        return ok
    def endpoint(seat):
        bond=seat['bond'];wire=parts[seat['wire']]['path']
        target_radius=parts[bond]['od_mm']*.5+rad
        middle,_=section(wire,seat['at'])
        near=np.linalg.norm(points-middle,axis=1)<=target_radius+pitch/2+.3
        candidates=points[near];groups=labels[near]
        for add in (0.,-.1,.1,-.2,.2):
            at=seat['at']+add
            a,t=section(wire,at)
            d=candidates-a
            axial=d@t
            d=d-axial[:,None]*t
            r=np.linalg.norm(d,axis=1)
            take=np.hypot(axial,r-target_radius)<=pitch*.5
            if not take.any():continue
            contact=a+(target_radius/r[take,None])*d[take]
            fits=np.flatnonzero(safe(contact))
            if len(fits):
                i=fits[0];p=candidates[take][i]
                root_point=rooted[groups[take][i]]
                return dict(root_mm=root_point,grid_end_mm=p.tolist(),eye_mm=contact[i].tolist(),eye_station_mm=at,**{'pass':True})
        return {'pass':False}
    sites={s['bond']:endpoint(s)for s in tree['wire_seats']}
    return dict(id=tree['id'],parent=tree['anchor'],diameter_mm=diameter,pitch_mm=pitch,probe_radius_mm=probe,
                root_axis=axis,root_sign=sign,depth_mm=depth,sites=sites,components=n,
                **{'pass':bool(sites)and all(x['pass']for x in sites.values())})

def frame_at(seg,s):
    """Position, tangent and in-plane normal on a canonical parent arc."""
    import numpy as np
    x=np.asarray(s)[:,None]
    a=np.asarray(seg['a']);t=np.asarray(seg['t']);R=seg['radius_mm']
    if R is None:
        n=np.asarray(rt.unit(rt.cross(t,[1,0,0]if abs(t[0])<.5 else [0,1,0])))
        return a+x*t,np.broadcast_to(t,(len(x),3)),np.broadcast_to(n,(len(x),3))
    n=np.asarray(seg['n']);u=x/R
    c,v=np.cos(u),np.sin(u)
    return a+R*v*t+2*R*(np.sin(u/2)**2)*n,c*t+v*n,c*n-v*t

def source_arc(bore):
    seg=rt.arc(bore['source_segment'])
    extent=bore.get('extent',[])
    if not extent:return seg
    a,t,n=frame_at(seg,extent)
    return dict(a=a[0],t=t[0],n=n[0],b=a[1],exit=t[1],radius_mm=seg['radius_mm'],length_mm=extent[1]-extent[0])

def clear_sector(seg,a,b,inner,outer,cutter,r):
    """Prove foreign bore exclusion with bounded polar cells in a sleeve."""
    import numpy as np
    # |dx/ds| <= 1+Rout/R, |dx/dr|=1, |dx/dtheta| <= Rout.
    bound=np.array([1.+outer/(seg['radius_mm']or math.inf),1.,outer])
    low=np.array([[a,inner,0.]])
    high=np.array([[b,outer,2*math.pi]])
    achieved=math.inf
    for iteration in range(48):
        mid=(low+high)/2
        s,radius,angle=mid.T
        pts,t,n=frame_at(seg,s)
        v=np.cross(t,n)
        pts+=radius[:,None]*(np.cos(angle)[:,None]*n+np.sin(angle)[:,None]*v)
        gap=distances(pts,cutter)-r
        R=cutter['radius_mm']
        if not R or (R>r and cutter['length_mm']/R<=math.pi):
            # A finite swept tube <=180° also lies between its two end planes.
            gap=np.maximum(gap,np.maximum(-(pts-cutter['a'])@cutter['t'],(pts-cutter['b'])@cutter['exit']))
        if min(gap)<=0:return False,float(min(gap))
        half=(high-low)*bound*.5
        margin=gap-half.sum(axis=1)-1e-7
        keep=margin<=0
        if (~keep).any():achieved=min(achieved,float(min(margin[~keep])))
        if not keep.any():return True,achieved
        low=low[keep];high=high[keep]
        if len(low)>32768:break
        ix=np.arange(len(low));j=half[keep].argmax(axis=1)
        next_low=low.copy();next_high=high.copy()
        next_low[ix,j]=next_high[ix,j]=mid[keep][ix,j]
        low=np.vstack([low,next_low]);high=np.vstack([next_high,high])
    return False,None

def shell_certificate(tree,seat,parts):
    """Sufficient source test for a complete wall along the adhesive band."""
    import numpy as np
    path=parts[seat['wire']]['path']
    segments=list(map(rt.arc,path))
    starts=np.cumsum([0.]+[q['length_mm']for q in segments])
    at=seat['at'];rad=parts[seat['bond']]['od_mm']*.5;outer=rad+.50
    boxes=inside_boxes(tree['blocks'])
    stock=math.inf;foreign=math.inf;refined=0
    def result(passed,reason=None):
        return {'pass':passed,'failure':reason,'stock_reserve_mm':stock if math.isfinite(stock)else None,
                'foreign_reserve_mm':foreign if math.isfinite(foreign)else None,
                'refined_queries':refined,'wall_mm':.5,'band_length_mm':1.25}
    if at-.625<0 or at+.625>starts[-1]:return result(False,'incomplete bore path')
    for j,s in enumerate(segments):
        a=max(0.,at-.625-starts[j]);b=min(s['length_mm'],at+.625-starts[j])
        if b<=a:continue
        R=s['radius_mm'] or math.inf
        if outer>=R:return result(False,'radius exceeds curvature')
        n=max(1,math.ceil((b-a)/.01));ds=(b-a)/n
        pts,tangent,_=frame_at(s,a+(np.arange(n)+.5)*ds)
        eps=ds*.5*(1+outer/R)+1e-7
        width=outer*np.sqrt(np.maximum(0,1-tangent*tangent))+eps
        margin=np.full(n,-np.inf)
        for lo,hi in boxes:margin=np.maximum(margin,np.minimum(pts-lo-width,hi-pts-width).min(axis=1))
        stock=min(stock,float(min(margin)))
        if stock<0:return result(False,'outer disk exceeds stock bound')
        source=False
        for bore in tree['bores']:
            i=bore['section'];r=bore['diameter_mm']*.5
            if bore['wire']==seat['wire']:
                if bore['source_segment']!=path[i]:return result(False,'wrong source arc')
                u,z=bore.get('extent') or (0,segments[i]['length_mm'])
                if i==j and r==rad:
                    if u<=a+1e-9 and z>=b-1e-9:source=True
                    continue
                if abs(i-j)==1:
                    # Opposite half spaces of the common tangent plane.
                    s0,s1=segments[min(i,j)],segments[max(i,j)]
                    R0=segments[i]['radius_mm'] or math.inf
                    theta=((segments[i]['length_mm']-u)if i<j else z)/R0
                    psi=(b if i<j else s['length_mm']-a)/R
                    if (r<R0 and max(theta,psi)<math.pi and math.dist(s0['exit'],s1['t'])<1e-10
                        and math.dist(s0['b'],s1['a'])<1e-10):continue
            arc=source_arc(bore)
            gap=float(min(distances(pts,arc)-r-outer-eps))
            if gap<=0:
                refined+=1
                ok,gap=clear_sector(s,a,b,rad,outer,arc,r)
                if not ok:return result(False,'foreign bore '+str(bore['wire']))
            foreign=min(foreign,gap)
        if not source:return result(False,'missing matching bore')
    return result(True)

def root_check(result,post,base,offset=(0,0,0),options=None):
    import build123d as b
    out=[]
    axis=result['root_axis'];sign=result['root_sign'];depth=result['depth_mm']
    direction=[sign if j==axis else 0 for j in range(3)]
    roots={tuple(v['root_mm'])for v in result['sites'].values()if v['pass']}
    def witness(point):
        a=rt.sub(rt.sub(point,offset),rt.scale(direction,depth))
        plane=b.Plane(origin=tuple(a),z_dir=tuple(direction))
        cylinder=b.Solid.make_cylinder(result['diameter_mm']*.5,depth+EMBED,plane=plane)
        from experiments import mechanical_r2_boolean as bo
        missing=bo.cut(cylinder,post,base)
        volume=float(missing.volume)if missing else 0.
        valid=not missing or missing.is_valid
        return dict(xyz_mm=point,missing_mm3=volume,**{'pass':valid and volume<=1e-6})
    for first in sorted(roots):
        candidates=(options or {}).get(first,[first])
        best=None
        for i,point in enumerate(candidates,1):
            v=witness(point)
            if v['pass']:
                best=v
                break
            if best is None or v['missing_mm3']<best['missing_mm3']:best=v
        out.append(dict(best,initial_point_mm=first,tested=i))
    return {'pass':bool(out)and all(v['pass']for v in out),'roots':out,'embed_mm':EMBED}


def one(tree,parts,shape,offset=(0,0,0)):
    key=tree['id']
    options={}
    q=check(tree,parts,options=options)
    root=root_check(q,shape.retention_ribs[key],shape.retention_base,offset,options)
    actual={tuple(v['initial_point_mm']):v['xyz_mm']for v in root['roots']if v['pass']}
    for v in q['sites'].values():
        if v['pass']:
            point=actual.get(tuple(v['root_mm']))
            if point is None:v['pass']=False
            else:v['root_mm']=point
    q['root_witness']=root
    sleeves={v['bond']:shell_certificate(tree,v,parts)for v in tree['wire_seats']}
    q['source_sleeves']=sleeves
    q['pass']=q['pass'] and root['pass'] and all(v['pass']for v in sleeves.values())
    return q

def audit(d,shapes):
    rows={key:one(t,d['instances'],shapes[t['anchor']])for key,t in d['routing']['retention']['trees'].items()}
    missing=[k for k,v in rows.items()if not v['pass']]
    return {'pass':bool(rows)and not missing,'diameter_mm':DIAMETER,'pitch_mm':PITCH,
        'root_embed_mm':EMBED,'results':rows,'failures':missing,
        'scope':'Geometric lower bound on a connected material path from substrate to each wall at the nominal CAD dimensions. The separate native shell check tests continuity of the bonded wall. Section stiffness, print orientation, actual minimum wall after finishing, defects and pull strength require tests.',
        'source_sleeve':'Independently bound each complete outer disk in stock using axial intervals ≤0.01 mm and inflation by half the interval times (1 + outer radius / curvature radius) plus 1e−7 mm. Check exact same-section concentric bore coverage. Adjacent arcs that span less than half a turn and share their tangent plane within 1e−10 occupy opposite half spaces. Bound distance to other bores using spherical caps and, when necessary, polar cells. Spatial inflation for these cells sums the half intervals in the axial, radial and angular coordinates multiplied by 1 + outer radius / curvature radius, 1 and outer radius. End planes provide further exclusion for finite sweeps under half a turn. This source check accompanies the native volume and physical contact tests.',
        'method':'Centers on a grid remain inside the stock boxes and outside tubes around the finite bore centerlines. Each accepted center carries a ball of radius sqrt((diameter/2)² + (pitch/2)²). The union of adjacent accepted balls contains a swept core with the required diameter. Virtual transition boxes lie wholly in the union across block seams. Search face-neighbor routes to the mid-wall radius of each eye, with an endpoint ball of diameter 0.50 mm no further than half a grid pitch from the last grid center. Candidate ring points lie within ±0.20 mm along the centerline from the bonded midpoint. Neighboring bores are excluded along their exact straight or circular paths, with spherical end caps as a conservative reserve. An explicit native cylinder at the root spans the last grid plane to 0.50 mm inside the parent base. A failed search can also reflect finite grid resolution. This is a design criterion for prototype coupons. It gives no printer accuracy or material modulus.'}
