"""Datum-relative manufacturing features and limited raw-finish checks."""
from html import escape
import math
from collections import defaultdict
from experiments import mechanical_r2_cad as cad

COS=math.cos(math.pi/6)
def features(rec):
    """Record the CSG construction in the axes of the installed enclosure."""
    rows=[]
    def walk(q,key,op,offset):
        xyz=[p+s for p,s in zip(q['xyz'],offset)]
        r=dict(id=key,kind=q['kind'],operation=op,xyz_mm=xyz,size_mm=q['size'])
        if q['kind'] in ('cylinder','hex'):
            d=q['size'][0]
            r['axis_direction']='Z'
            r['axis_mm']=[xyz[0]+d/2,xyz[1]+d/2]
            if q['kind']=='cylinder':r['diameter_mm']=d
            else:r['across_flats_mm']=d*COS
        if q.get('op')=='rod':
            r.update(kind='tube',diameter_mm=q['diameter'],inner_diameter_mm=q.get('inner'),axis_direction='XYZ'[q['axis']])
        rows.append(r)
        for i,t in enumerate(q.get('union',[])):walk(t,key+'.U'+str(i+1),'union',xyz)
        for i,(a,c,d) in enumerate(q.get('holes',[])):
            walk(cad.round_at(a,c,-.1,d,q['size'][2]+.2),key+'.H'+str(i+1),'bore',xyz)
        for i,t in enumerate(q.get('cuts',[])):walk(t,key+'.C'+str(i+1),'subtract',xyz)
    walk(rec,'P','stock',[-p for p in rec['xyz']])
    for i,(x,y,z,d,l) in enumerate(rec.get('drill_y',[]),1):
        x,y,z=[q-p for q,p in zip((x,y,z),rec['xyz'])]
        rows.append(dict(id='P.Y'+str(i),operation='bore',kind='cylinder',
                         axis_mm=[x,z],axis_direction='Y',diameter_mm=d,xyz_mm=[x-d/2,y-l/2,z-d/2],size_mm=[d,l,d]))
    def relative(p):return [q-o for q,o in zip(p,rec['xyz'])]
    def centerline(op,key,path,diam,inner=None,canonical=None,**trace):
        from experiments.mechanical_r2_routing import arc
        for i,seg in enumerate(path,1):
            a,t,b=seg
            c=arc(seg)
            if canonical and 'source_segment' in canonical:
                parent=arc(canonical['source_segment'])
                c['radius_mm']=parent['radius_mm']
                span=canonical.get('extent')
                c['length_mm']=span[1]-span[0]if span else parent['length_mm']
            rows.append(dict(id=key+'.'+str(i),operation=op,kind='tube sweep',
                             diameter_mm=diam,inner_diameter_mm=inner,
                             xyz_mm=relative(a),end_mm=relative(b),tangent=t,
                             radius_mm=c.get('radius_mm'),length_mm=c['length_mm'],**trace))
    for tree in rec.get('integral_guides',[]):
        for block in tree['blocks']:
            rows.append(dict(id=block['id'],kind='box',operation='union',
                             xyz_mm=relative(block['low']),size_mm=[b-a for a,b in zip(block['low'],block['high'])]))
        for i,bore in enumerate(tree.get('bores',[]),1):
            from experiments.mechanical_r2_routing import subpath
            path=[bore['source_segment']]
            if bore['extent']:path=subpath(path,*bore['extent'])
            centerline('bore of '+tree['id'],tree['id']+'.B'+str(i),path,bore['diameter_mm'],
                       canonical=bore,wire=bore.get('wire'),section=bore.get('section'),extent_mm=bore.get('extent'))
    if rec['kind']=='tack':
        centerline('deposit','P.T',rec['path'],rec['od_mm'],rec['inner_mm'],wire=rec.get('wire'))
    return dict(datum_xyz_mm=rec['xyz'],base=rows[0],features=rows[1:],
                shape_definition='Boolean construction in installed axes. Coordinates relative to the minimum corner of the base primitive. U, H and C denote added feature, bore and cut within the parent feature. Subtraction tools may overrun the exterior by design.',
                source=rec.get('source'),stock_ref=rec.get('stock_ref'))

def feature_html(records,stage="R2"):
    def show(v):
        if v is None:return '—'
        if isinstance(v,(float,int)):return ('%.4f'%v).rstrip('0').rstrip('.')
        if isinstance(v,(list,tuple)):return ' / '.join(map(show,v))
        return escape(str(v))
    html=['<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>'+escape(stage)+' · Part features</title>',
          '<style>body{font:15px system-ui;margin:4vw;color:#153349}td,th{padding:.36rem .7rem;text-align:left;border-bottom:1px solid #bcc9c9}table{border-collapse:collapse;font-variant-numeric:tabular-nums}section{overflow:auto;margin:3rem 0}section:target{border-top:4px solid #047773}a{color:#046667}</style>',
          '<h1>'+escape(stage)+' · Part features</h1><p>All dimensions in mm. The red D marks the minimum corner of the indicated base primitive in installed X, Y and Z. Feature origins are relative to that datum. For a Z-axis drill the axis coordinates show X and Y. For a Y-axis drill they show X and Z. U adds a solid, H drills a cylindrical hole, and C removes material. A nested feature acts on its immediate parent. The boxes identified as retainers form printed branches. Their numbered bores follow the listed start and end positions along a line or circular arc defined by the initial tangent and radius. Wire section indices begin at zero in the wire schedule. A section interval lists the start and end arc lengths from that section’s start. A blank interval covers the entire section. Each bore acts on the indicated printed branch before its union with the parent. For a deposited adhesive band the envelope gives the datum and the tube sweep defines the deposit. Negative coordinates and tool overruns are intentional. Actual bores and pockets require inspection. For curved or imported geometry use the native STEP and source descriptor. The nominal schedule leaves finishing and strength qualification open.</p>']
    fields=['id','operation','kind','xyz_mm','size_mm','axis_direction','axis_mm','diameter_mm','inner_diameter_mm','across_flats_mm','end_mm','tangent','radius_mm','length_mm','wire','section','extent_mm']
    for key,rec in records.items():
        f=rec['feature_table']
        html += ['<section id="'+escape(key.replace('/','--'))+'"><h2>'+escape(key)+'</h2><p>Datum X / Y / Z '+show(f['datum_xyz_mm'])+' mm · '+show(f['source'])+'</p>']
        html += ['<p>'+ ' · '.join('<a href="'+escape(rec[k])+'">'+k+'</a>' for k in ('step','plan','elevation'))+'</p>']
        html += ['<table><thead><tr>'+''.join('<th>'+h+'</th>'for h in ['ID','Operation','Primitive','X / Y / Z','Length / width / height','Drill direction','Axis coords','Diameter','Inside diameter','Across flats','End X / Y / Z','Start tangent','Bend radius','Path length','Wire','Section index','Section interval'])+'</tr></thead><tbody>']
        for row in [f['base'],*f['features']]:
            html+=['<tr>'+''.join('<td>'+show(row.get(k))+'</td>'for k in fields)+'</tr>']
        html+=['</tbody></table></section>']
    return '\n'.join(html)+'</html>'

def raw_fastener(bore,pocket,shank,nut,allowance):
    a=None if bore is None else bore-2*allowance
    b=None if pocket is None else pocket-2*allowance
    ok1=a is not None and a>=shank
    ok2=b is not None and b>=nut
    return dict(bore_mm=bore,pocket_af_mm=pocket,shank_mm=shank,nut_af_mm=nut,
                raw_bore_mm=a,raw_pocket_af_mm=b,bore_pass=ok1,pocket_pass=ok2,
                **{'pass':ok1 and ok2})

def raw_stacks(d,allowance=.5):
    """Recover concentric shaft bores and polyhedral traps in the actual carriers."""
    rec=d['instances']
    holders=defaultdict(list)
    for k,p in rec.items():
        if p['role']!='printed':continue
        cuts=[]
        for f in features(p)['features']:
            if f['operation'] in ('bore','subtract'):
                xyz=[x+y for x,y in zip(f['xyz_mm'],p['xyz'])]
                cuts.append(dict(f,xyz_mm=xyz,part=k))
        holders[k]=cuts
    rows=[]
    mounts=[(v['screw'],v['nut'],[v['support'],v['seat']],'frame')for v in d['mounts']]
    for k,u in d['local']['stations'].items():
        names=[name for name in holders if rec[name]['group']==k]
        mounts.extend((k+'/'+v['screw'],k+'/'+v['nut'],names,'local')for v in u['mounts'])
    for screw,bolt,parts,kind in mounts:
        s,n=rec[screw],rec[bolt]
        sh=s['size'][0];af=n['size'][0]*COS
        x,y=[s['xyz'][i]+sh/2 for i in (0,1)]
        nut_z=n['xyz'][2]+n['size'][2]/2
        a_z,b_z=s['xyz'][2],s['xyz'][2]+s['size'][2]
        bores=[];pockets=[]
        for k in parts:
            for f in holders[k]:
                a,b,c=f['xyz_mm'];w,l,h=f['size_mm']
                centered=math.dist([x,y],[a+w/2,b+l/2])<1e-5
                if centered and f['kind']=='cylinder' and a_z<c+h and b_z>c:
                    bores.append((w,k,f['id']))
                if c<nut_z<c+h:
                    if centered and f['kind']=='hex':pockets.append((w*COS,k,f['id']))
                    if f['kind']=='box' and a<x<a+w and b<y<b+l and min(w,l)<af+1.5:
                        pockets.append((min(w,l),k,f['id']))
        bore=min(bores) if bores else None
        pocket=min(pockets) if pockets else None
        q=raw_fastener(bore[0] if bore else None,pocket[0] if pocket else None,sh,af,allowance)
        reason=None
        if kind=='frame' and rec[parts[0]]['role']!='printed':
            reason='Support is an unmeasured donor proxy. The reserved pocket requires donor validation outside the raw-print calculation.'
        elif screw in ('PCB6/regulator0-screw','PCB6/regulator1-screw'):
            reason='Free nut bears under the board. No printed pocket. Bench installation requires holding this nut.'
        if reason:
            q.update(pocket_pass=None,pocket_exclusion=reason)
            q['pass']=q['bore_pass']
        rows.append(dict(q,screw=screw,nut=bolt,family=kind,axis_mm=[x,y],bore_feature=bore,pocket_feature=pocket))
    return rows

