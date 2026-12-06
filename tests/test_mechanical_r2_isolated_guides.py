"""Profile individual bored parents at a synthetic origin using a gauge.

The standalone part is constructed with its source dimensions. A synthetic
cylinder slides out of one mounting bore. A second, oversize cylinder tests
the negative. The comparisons preserve the original sampling interval by
using the original bounds for both the full and clipped native operands.
No neighboring rover parts, registered assemblies or service cases are run.
"""
from pathlib import Path
from time import perf_counter
import hashlib
import importlib.util
import json
import os
import unittest
from experiments import mechanical_r2_routing_support as rs, mechanical_r2_ligaments as lg
from experiments import mechanical_r2_study as st
from experiments import mechanical_r2_system_cad as nc

ROOT=Path(__file__).resolve().parents[1]
GAUGES={
    'frame/deck-0':'frame/battery-0-screw',
    'frame/deck-1':'frame/J1500-0-screw',
    'frame/deck-2':'frame/PCB5-0-screw',
}
SCOPE='Single source-derived printed parts at a synthetic origin and cylindrical test gauges. No installed assembly or registered fit cases.'

def gauge_record(rec,mount,diameter):
    dx,dy,dz=rec['xyz']
    x,y=mount['axis_mm']
    z=min(mount['tip_mm'],mount['seat_z_mm'])
    return st.cad.round_at(x-dx,y-dy,z-dz,diameter,10),18*mount.get('axis_sign',1)

def trial(rec,mount,diameter,shape):
    p,distance=gauge_record(rec,mount,diameter)
    gauge=st.cad.native(p)
    shapes=dict(parent=shape,gauge=gauge)
    boxes={k:nc.bounds(s) for k,s in shapes.items()}
    traces=[[],[]]
    def motion(clip):
        return nc.travel(shapes,['gauge'],['parent'],distance,boxes,clip_heavy=clip,trace=traces[int(clip)])
    start=perf_counter()
    full=motion(False)
    direct_s=perf_counter()-start
    start=perf_counter()
    clipped=motion(True)
    clipped_s=perf_counter()-start
    ok=(full['pass']==clipped['pass']==(diameter<3.5) and
        full['samples']==clipped['samples'] and
        all(a[:3]==b[:3] and abs(a[3]-b[3])<1e-6 for a,b in zip(*traces)))
    # Check the gauge saw the same sampled obstruction, including volume.
    if not full['pass'] and not clipped['pass']:
        a=full['obstacles'][0]
        b=clipped['obstacles'][0]
        ok=ok and a['travel_mm']==b['travel_mm'] and abs(a['outside_mm3']-b['outside_mm3'])<1e-6
    return dict(diameter_mm=diameter,movement_mm=distance,full=full,clipped=clipped,
                direct_seconds=direct_s,clipped_seconds=clipped_s,**{'pass':ok})

def static_diff(a,b):
    errors=[]
    for field in ('pass','solid_count','invalid','errors','candidate_count'):
        if a[field]!=b[field]:errors.append(field)
    for key in ('native_pairs','collisions','intrinsic_supplier_overlaps'):
        if len(a[key])!=len(b[key]):errors.append(key+' count')
        for u,v in zip(a[key],b[key]):
            if u['pair']!=v['pair'] or any(abs(u.get(k,0)-v.get(k,0))>nc.EPS for k in ('gross_mm3','outside_mm3')):
                errors.append(dict(group=key,direct=u,clipped=v))
    return errors

def benchmark_static(rec,shape):
    """Synthetic probes at four root regions of one stand-alone printed part."""
    parts={'parent':shape}
    features=rec['integral_guides']
    permitted=[]
    for j in range(4):
        r=features[len(features)*j//4]['blocks'][0]
        loc=[(a+b)/2-v for a,b,v in zip(r['low'],r['high'],rec['xyz'])]
        axis=r['axis']
        loc[axis]=r['high' if r['sign']>0 else 'low'][axis]-rec['xyz'][axis]
        for i in range(12):
            p=list(loc)
            # Cluster near a rib with intersecting, permitted, and disjoint queries.
            p[axis]-=r['sign']*(.8+1.2*(i%4))
            p[(axis+1)%3]+=[0,1.5,6.][i//4]
            label='gauge%d.%d'%(j,i)
            q=st.cad.primitive([x-.4 for x in p],[.8,.8,.8])
            parts[label]=st.cad.native(q)
            if i in (0,2):
                scope=q if i==0 else dict(q,size=[.4,.8,.8])
                permitted.append(dict(pair=['parent',label],region=scope))
    before=fingerprint(shape)
    records=[]
    for clip in (False,True):
        start=perf_counter()
        report=nc.pairs(parts,permitted,filter_pair=lambda i,j:'parent' in (i,j),clip_heavy=clip)
        records.append(dict(seconds=perf_counter()-start,result=report,after=fingerprint(shape)))
    direct,clipped=records
    a,b=[v['result']for v in records]
    diff=static_diff(a,b)
    if not before["valid"]:diff.append("invalid initial parent")
    for phase,item in zip(["direct","clipped"],records):
        diff.extend(phase+" changed "+field for field,v in before.items() if v!=item["after"][field])
    ok=not diff and not a['errors'] and a['collisions'] and any(p['gross_mm3']<=nc.EPS for p in a['native_pairs'])
    return dict(before=before,direct=direct,clipped=clipped,differences=diff,**{'pass':bool(ok)})

class IsolatedGuides(unittest.TestCase):
    def test_signed_gauge_relative_to_parent_datum(self):
        rec=dict(xyz=[10,20,30])
        m=dict(axis_mm=[22,36],tip_mm=47,seat_z_mm=37,axis_sign=-1)
        p,d=gauge_record(rec,m,3)
        self.assertEqual(p['xyz'],[10.5,14.5,7])
        self.assertEqual(d,-18)

    @unittest.skipUnless(importlib.util.find_spec('build123d'),'Pinned native toolchain required')
    def test_bored_parent_fixtures(self):
        d=st.design(ROOT)
        mounts={m['screw']:m for m in d['mounts']}
        parts=[(k,p) for k,p in d['instances'].items()if p.get('integral_guides')]
        rows=[]
        for k,p in sorted(parts,key=lambda kv:-len(kv[1]['integral_guides'])):
            row=dict(source_id=k,sha256=hashlib.sha256(json.dumps(p,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
                     guide_count=len(p['integral_guides']),trials=[])
            start=perf_counter()
            try:
                shape=rs.isolated_parent_fixture(p)
                row.update(build_seconds=perf_counter()-start,valid=shape.is_valid,
                           solid_count=len(shape.solids()),volume_mm3=shape.volume)
                # Source geometry remains an individual part at its synthetic
                # origin. Each witness is translated to the same coordinates.
                t0=perf_counter()
                bad=[]
                for v in p['integral_guides']:
                    check=lg.one(v,d['instances'],shape,offset=p['xyz'])
                    if not check['pass']:bad.append(check)
                row.update(core_failures=bad,core_seconds=perf_counter()-t0,diameter_mm=lg.DIAMETER)
                if k=='frame/deck-1':
                    row['static']=benchmark_static(p,shape)
                    if not row['static']['pass']:bad.append({'static':row['static']['differences']})
                if k in GAUGES:
                    for diam in [3,4]:
                        row['trials'].append(trial(p,mounts[GAUGES[k]],diam,shape))
                row['pass']=bool(not bad and shape.is_valid and row['solid_count']==1 and all(t['pass'] for t in row['trials']))
                del shape
            except Exception as e:
                row.update(error=str(e))
                row['pass']=False
            row['seconds']=perf_counter()-start
            print('Isolated guide parent',k,row['guide_count'],row['seconds'],'s',row['pass'],flush=True)
            rows.append(row)
        bad=[r for r in rows if not r['pass']]
        result=dict(scope=SCOPE,origin_mm=[0,0,0],parents=rows,failures=bad)
        if os.environ.get('MECHANICAL_R2_REQUIRE_NATIVE')=='1':
            folder=ROOT/'.tools/mechanical-r2-runner'
            folder.mkdir(parents=True,exist_ok=True)
            (folder/'isolated-guides.json').write_text(json.dumps(result,separators=(',',':'))+'\n')
        self.assertFalse(set(GAUGES)-{k for k,p in parts})
        self.maxDiff=None
        self.assertEqual(bad,[])

class ClippedTravel(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec('build123d'),'Pinned native toolchain required')
    def test_clip_keeps_sample_interval_and_thin_obstruction(self):
        # Multiple moving solids require both group and member windows. The
        # first is blocked by 0.01 mm of transverse overlap halfway
        # through travel. The second stays clear. Test all signed axes.
        import itertools
        for axis,sign in itertools.product(range(3),(-1,1)):
            coord=[6.,3.,6.]
            a=st.cad.primitive(coord,[1.,1.,1.])
            b=st.cad.primitive([10.,6.,10.],[1.,1.,1.])
            loc=list(coord)
            loc[axis]+=3*sign
            loc[(axis+1)%3]+=.99
            width=[2.,2.,2.]
            width[axis]=.4
            width[(axis+1)%3]=10.
            stop=st.cad.primitive(loc,width)
            cases={k:st.cad.native(q)for k,q in [('a',a),('b',b),('stop',stop)]}
            cases['stop'].retention_ribs={'fixture':None}
            a_trace=[];b_trace=[]
            direct=nc.travel(cases,['a','b'],['stop'],sign*5.,axis=axis,clip_heavy=False,trace=a_trace)
            cut=nc.travel(cases,['a','b'],['stop'],sign*5.,axis=axis,trace=b_trace)
            self.assertEqual([r[:3]for r in a_trace],[r[:3]for r in b_trace])
            for a,b in zip(a_trace,b_trace):self.assertAlmostEqual(a[-1],b[-1])
            self.assertFalse(direct['pass'])
            self.assertFalse(cut['pass'])
            self.assertEqual(cut['samples'],direct['samples'])
            self.assertEqual(cut['clipped_fixed_count'],1)
            self.assertEqual([r['pair']for r in cut['obstacles']],[['a','stop']])
            self.assertEqual(cut['obstacles'][0]['travel_mm'],direct['obstacles'][0]['travel_mm'])
            self.assertAlmostEqual(cut['obstacles'][0]['outside_mm3'],direct['obstacles'][0]['outside_mm3'])

    def test_clip_window_contains_every_translated_bound_with_pad(self):
        import itertools
        p=[[-2,4,0],[4,7,1]]
        for axis,sign in itertools.product(range(3),(-1,1)):
            delta=[0,0,0];delta[axis]=sign*5
            a,b=st.cad.bounds(nc.sweep_window(st.cad.travel_bounds(p,delta)))
            for n in range(21):
                for i in range(3):
                    self.assertGreaterEqual(p[0][i]+delta[i]*n/20-a[i],.01-1e-9)
                    self.assertGreaterEqual(b[i]-(p[1][i]+delta[i]*n/20),.01-1e-9)

class StaticWindows(unittest.TestCase):
    def test_invalid_volume_cannot_establish_region_or_travel_clearance(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        import sys
        from experiments import mechanical_r2_boolean as bo
        result=SimpleNamespace(is_valid=True,volume=0.)
        mock=SimpleNamespace(Compound=SimpleNamespace(cast=lambda wrapped:result))
        region=st.cad.primitive([0,0,0],[1,1,1])
        shapes=dict(fixed=object(),moving=object())
        bb={k:st.cad.bounds(region)for k in shapes}
        checks=(lambda:nc.region_check('test',region,shapes,bb,['fixed']),
                lambda:nc.travel(shapes,['moving'],['fixed'],2,bb))
        with patch.dict(sys.modules,build123d=mock),patch.object(bo,'raw'),patch.object(st.cad,'native'):
            for check in checks:self.assertTrue(check()['pass'])
            for value in (float('nan'),float('inf'),-.2):
                result.volume=value
                for check in checks:
                    with self.subTest(value=value),self.assertRaises(bo.InvalidResult):check()

    def test_impossible_measurements_fail_closed(self):
        for gross,cap in [(float('nan'),1),(float('inf'),1),(-1e-7,1),(1.1,1),(0,float('nan'))]:
            with self.assertRaises(ValueError):nc.limited(gross,cap)
        self.assertEqual(nc.limited(1+1e-8,1),1+1e-8)

    @unittest.skipUnless(importlib.util.find_spec('build123d'),'Pinned CAD toolchain required')
    def test_invalid_result_rejected_and_auxiliary_window_falls_back(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from experiments import mechanical_r2_boolean as bo
        from build123d import Compound
        q=st.cad.native(st.cad.primitive([0,0,0],[1,1,1]))
        with patch.object(bo,'raw',return_value=q.wrapped),patch.object(Compound,'cast',return_value=SimpleNamespace(is_valid=False)):
            with self.assertRaises(bo.InvalidResult):bo.common(q,q)
        with patch.object(bo,'common',side_effect=bo.InvalidResult('test failure')):
            self.assertIs(nc.clip_to_sweep(q,[[0,0,0],[1,1,1]]),q)

    def test_default_profiled_native_query_enabled(self):
        import inspect
        for q in (nc.pairs,nc.reimport):
            self.assertIs(inspect.signature(q).parameters['clip_heavy'].default,True)

    def test_complete_target_box_including_all_boundaries(self):
        for span in [.015,3.,32.,32.001,64.,80.,400.]:
            for shift in [-32.,-1e-8,0,31.999,350.]:
                a=[shift-span/2,-5.,9.]
                b=[shift+span/2,-4.,10.]
                low,high=nc.pair_window([a,b])
                for i in range(3):
                    self.assertLessEqual(low[i],a[i])
                    self.assertGreaterEqual(high[i],b[i])

    @unittest.skipUnless(importlib.util.find_spec('build123d'),'Pinned CAD toolchain required')
    def test_static_contact_and_reimport(self):
        import build123d as b
        import tempfile
        box=st.cad.primitive
        items={'parent':box([-64,2,2],[192,3,3]),'left':box([-64.5,1.9,1.9],[1,1,1]),
              'touch':box([31.999,4.999,2.5],[.002,.501,1.]),
              'partial':box([64,3,3],[.9,.2,.4]),'within':box([0,3,3],[1,.2,.4])}
        shapes={k:st.cad.native(p)for k,p in items.items()}
        shapes['parent'].retention_ribs={}
        contacts=[dict(pair=['parent','within'],region=items['within']),
                  dict(pair=['parent','partial'],region=box([64,3,3],[.45,.2,.4]))]
        direct=nc.pairs(shapes,contacts,clip_heavy=False)
        cut=nc.pairs(shapes,contacts)
        self.assertGreater(cut['windows']['built'],0)
        self.assertFalse(direct['pass'])
        self.assertEqual(len(direct['collisions']),3)
        self.assertEqual(static_diff(direct,cut),[])
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'probes.step'
            b.export_step(nc.assembly(shapes),path)
            base=nc.reimport(path,shapes,contacts,(),clip_heavy=False)
            local=nc.reimport(path,shapes,contacts,())
            self.assertEqual(base['matched'],len(shapes))
            self.assertEqual(base['matched'],local['matched'])
            self.assertEqual(static_diff(base['pair_report'],local['pair_report']),[])
            self.assertGreater(local['pair_report']['windows']['built'],0)

    def test_boolean_module_in_source_closure(self):
        from experiments import mechanical_r2_boolean as bo
        self.assertTrue(callable(bo.raw))

    @unittest.skipUnless(importlib.util.find_spec('build123d'),'Pinned CAD toolchain required')
    def test_mutation_guard_detects_vertex_tolerance_change(self):
        from OCP.BRep import BRep_Builder
        q=st.cad.native(st.cad.primitive([0,0,0],[3,5,7]))
        before=fingerprint(q)
        BRep_Builder().UpdateVertex(q.vertices()[0].wrapped,.01)
        after=fingerprint(q)
        self.assertEqual(before['volume_mm3'],after['volume_mm3'])
        self.assertNotEqual(before['tolerance_sha256'],after['tolerance_sha256'])
        self.assertNotEqual(before['binary_sha256'],after['binary_sha256'])

def fingerprint(shape):
    import struct
    from OCP.BRep import BRep_Tool
    from build123d.persistence import serialize_shape
    out=nc.properties(shape)
    tol=hashlib.sha256()
    for name in ('vertices','edges','faces'):
        seq=getattr(shape,name)()
        out[name]=len(seq)
        for v in seq:
            tol.update(struct.pack('>d',BRep_Tool.Tolerance_s(v.wrapped)))
    binary=serialize_shape(shape.wrapped)
    if not binary:raise ValueError('Empty native serialization')
    return dict(out,tolerance_sha256=tol.hexdigest(),binary_sha256=hashlib.sha256(binary).hexdigest())

@unittest.skipUnless(importlib.util.find_spec('build123d'),'Pinned CAD toolchain required')
class QuickNativeProbes(unittest.TestCase):
    def test_critical_parts_at_synthetic_origin(self):
        d=st.design(ROOT)
        results=[]
        for k,feature in [('frame/deck-1',None),('frame/deck-2','retainer/1401')]:
            p=d['instances'][k]
            row=dict(source=k,feature=feature,origin_mm=[0,0,0])
            results.append(row)
            start=perf_counter()
            try:
                if feature:
                    tree=next(x for x in p['integral_guides'] if x['id']==feature)
                    p=dict(p,integral_guides=[tree])
                shape=rs.isolated_parent_fixture(p)
                row.update(solid_count=len(shape.solids()),valid=shape.is_valid)
                if feature:
                    rib=shape.retention_ribs[feature]
                    row['core']=lg.one(tree,d['instances'],shape,offset=p['xyz'])
                    row['eyes']={s['bond']:rs.section_retained(rib,d['instances'][s['wire']],s['at'],p['xyz']) for s in tree['wire_seats']}
                    ok=row['core']['pass'] and bool(row['eyes']) and all(s['pass']for s in row['eyes'].values())
                else:
                    row['static']=benchmark_static(p,shape)
                    ok=row['static']['pass']
                row['pass']=bool(row['solid_count']==1 and row['valid'] and ok)
            except Exception as e:row.update(error=repr(e),**{'pass':False})
            row['seconds']=perf_counter()-start
        if os.environ.get('MECHANICAL_R2_REQUIRE_NATIVE')=='1':
            folder=ROOT/'.tools/mechanical-r2-runner'
            folder.mkdir(parents=True,exist_ok=True)
            (folder/'quick-native.json').write_text(json.dumps(dict(scope=SCOPE,results=results),separators=(',',':'))+'\n')
        self.assertEqual([(v['source'],v.get('error'),v.get('static',{}).get('differences'))for v in results if not v['pass']],[])
