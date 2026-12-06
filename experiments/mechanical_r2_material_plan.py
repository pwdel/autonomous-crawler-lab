"""053 prototype process and geometry changes at the sensor termination."""
from collections import defaultdict
from copy import deepcopy
import math
from experiments import mechanical_r2_cad as cad

MODULE='experiments/mechanical_r2_material_plan.py'
def finished_plan(source):
    """Keep the independent stock source unchanged and revise coupon allocations."""
    plan=deepcopy(source)
    plan['processes'].update({
        'finish-insert': 'Prepare a 12 × 8 mm copper-clad coupon. Resolve trace/plating requirements on this oversize piece, blank unused copper and drill contact axes relative to the final outline datum. Hold the full coupon on a fixture carrier with the finished outline centered, mill the outline, then release from the carrier. Deburr and gauge 6.2 × 2.9 mm and both mounting holes before swaging. The final 2.9 mm width is below the external vendor minimum. Only the oversize coupon may be quoted as a finished PCB. Workholding, soldering, copper layout and swage retention require trials.',
        'cut-liner': 'Clamp the 2 mm silicone sheet between sacrificial faces. Cut the YZ profile against a guided blade with an adjustable spacer, then trial-fit a set of witness strips against measured housings and pocket walls. Reject torn, bulging or loose strips. A 1.005 mm nominal in-plane dimension records the CAD gap. No five-micron process accuracy, preload, compression or long-term grip has been established.',
        'cut-ring': 'Place 5 mm sheet between sacrificial covers in a fixture with a centered 11.5 mm cutting guide. Leave the cut slug supported in the guide, then punch the 10.5 mm bore concentrically. Peel the mandrel out while supporting the wall. Check the complete 0.5 mm annulus, bore fit and removal from a cell-sized mandrel. Reject tears, local collapse or insufficient retention. No process yield presumed.',
        'cast-joint': 'Prepare the 10 mm local conductor. Spread its stripped end around the 0.5 mm lead for 4.5 mm overlap. Tin the lap in a fixture to a 1 × 1 mm sectional envelope inside the 7 mm splice, then mold the encapsulant with exits held on center. Target 0.5 mm side cover, three millimeters of tinned wire outside. Inspect sacrificial sections, test continuity and pull, and measure pod fit and sensor response after cure. Solder wetting, finished minimum film and material compatibility require trials.',
    })
    stock=plan['stocks']['clad-fr4']
    coupon=0
    for label,part in sorted(plan['parts'].items()):
        if label in ('wing/TH101-pin-insert','wing/TH201-pin-insert','wing/TH301-pin-insert'):
            part.update(process='finish-insert',workpiece_mm=[12,8,1.6],
                        blank_xy_mm=[3+15*coupon,250],coupon_datum_mm=[2.9,2.55,0],
                        vendor_finished_cut=False)
            coupon+=1
    if coupon!=3:raise ValueError('Missing undersize contact insert')
    stock['layout_used_mm']=[stock['layout_used_mm'][0],261.]
    plan['revision']='053 process additions for finished inserts, liners, castings and rings'
    plan['fabrication']['prototype_process']='Machine final undersize inserts from 12 × 8 mm coupons, centered per the provided relative datum. See finish-insert.'
    plan['fabrication_ready']=False
    return plan

def thermistor_lap(joint,tail,stem):
    # The solder envelope includes a continuous 10 mm local conductor, with
    # a 4.5 mm shared length against the preexisting 0.5 mm sensor lead.
    from experiments import mechanical_r2_study as st
    x,y,z=joint['xyz']
    begin=max(y,stem['xyz'][1])
    end=min(y+7,stem['xyz'][1]+stem['size'][1])
    xp,zp=[stem['xyz'][i] for i in (0,2)]
    if abs(end-begin-4.5)>1e-6 or math.dist([xp,zp],[x+.75,z+.75])>1e-6:
        raise ValueError('Changed sensor lead datum')
    if joint['size']!=[2,7,2] or not math.isclose(tail['size'][1],3):
        raise ValueError('Changed sensor stock envelope')
    far=tail['xyz'][1]
    if min(abs(far-(y+7)),abs(far+3-y))>1e-6:raise ValueError('Gap between lap and outgoing tail')
    joint['cuts']=[cad.primitive([.5,-.01,.5],[1,7.02,1])]
    st.union(tail,cad.primitive([x+.5,y,z+.5],[1,7,1]))
    st.cut(tail,cad.primitive(stem['xyz'],stem['size']))
    joint['splice']=dict(overlap_mm=end-begin,side_cover_mm=.5,joint_mm=7.,free_tail_mm=3.,
                          physical_qualification=False)
    tail['source']='053 tinned local wire and solder envelope around sensor lead. 4.5 mm overlap, 7 mm encapsulated and 3 mm external. Wire stock length 10 mm. Solder amount and physical lap require measurement.'

def splice_revision(d):
    rec=d['instances']
    for station,tag in [('battery','TH101'),('battery','TH201'),('PCB8','TH301')]:
        for i in (0,1):
            keys=[station+'/'+tag+'-'+part+str(i) for part in ('joint','tail','lead')]
            joint,tail,lead=[rec[k] for k in keys]
            thermistor_lap(joint,tail,lead)
            joint['splice'].update(tail=keys[1],lead=keys[2])

def audit(plan,sizes,tol=.002):
    groups=defaultdict(list)
    failed=[]
    checks=0
    total=0
    kerf=3.
    for label,r in plan['parts'].items():
        errors=[]
        stock=plan['stocks'][r['stock']]
        cuts=groups[r['stock']]
        unit=stock.get('blank_mm')
        if label not in sizes or math.dist(sizes[label],r['cut_mm'])>tol:errors.append('installed envelope differs')
        if r['process'] not in plan['processes']:errors.append('unknown process')
        if not stock['manual_url'] or not stock['vendor_url']:errors.append('missing material source')
        if unit:
            a,b=r['blank_xy_mm']
            l,w,h=r.get('workpiece_mm',r['sheet_cut_mm'])
            if min(a,b,unit[0]-a-l,unit[1]-b-w)<kerf-1e-6:errors.append('blank edge')
            i='xyz'.index(r['thickness_axis'])
            dimensions=[v for j,v in enumerate(r['cut_mm'])if j!=i]+[r['cut_mm'][i]]
            if any(x>y+1e-5 for x,y in zip(dimensions,[l,w,h])) or abs(h-unit[2])>1e-5:errors.append('undersize blank')
            for k,x,y,u,v in cuts:
                checks+=1
                if max(x-a-l,a-x-u,y-b-w,b-y-v)<kerf-1e-6:errors.append('blank gap to '+k)
            cuts.append((label,a,b,l,w))
        else:
            cuts.append(math.prod(r['cut_mm'])/1000)
        if errors:failed.append(dict(part=label,errors=errors))
    counts={}
    for code,stock in plan['stocks'].items():
        cuts=groups[code]
        qty=stock['finished_quantity']
        counts[code]=dict(placed=len(cuts),required=qty,purchased=stock['procurement_quantity'])
        if len(cuts)!=qty or stock['procurement_quantity']!=1:failed.append(dict(stock=code,error='quantity'))
        if not stock['blank_mm'] and sum(cuts)>stock['kit_volume_ml']:failed.append(dict(stock=code,error='insufficient casting volume'))
        total+=len(cuts)
    return dict(failures=failed,counts=counts,cut_count=len(plan['parts']),blank_count=len(groups),pair_checks=checks,
                quantity_check=total,edge_and_part_reserve_mm=kerf,fabrication_ready=False,
                scope='One candidate blank per thickness and compound kit. Workholding coupons included. No yield, acceptance, fabrication quote or measured performance claim.',
                **{'pass':bool(checks)and not failed})

