"""Individual 054 guide posts in their original numerical coordinate frame.

Each trial constructs only one post and its original bore tools. The first
pass shares cutter tools in original order, as the failed cast did. An
invalid cast is retried in isolation at the original and parent datums.
No assembly, service check, loads or registered study is constructed.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
from time import perf_counter
import unittest
from unittest.mock import patch

from experiments import mechanical_r2_routing_support as rs, mechanical_r2_boolean as bo
from experiments import mechanical_r2_routing as r

ROOT=Path(__file__).resolve().parents[1]
FREEZE='configs/mechanical-r2/system-placement-054-freeze.json'
FAILURE='retainer/158'
NEXT='configs/mechanical-r2/system-placement-055-freeze.json'
NATIVE=importlib.util.find_spec('build123d')
SCOPE='Standalone guide casts from 054 source. Original world coordinates, fresh tools and parent-relative coordinates. No assembled CAD or study.'

def save(name,value):
    if os.environ.get('MECHANICAL_R2_REQUIRE_NATIVE')=='1':
        folder=ROOT/'.tools/mechanical-r2-runner'
        folder.mkdir(parents=True,exist_ok=True)
        (folder/name).write_text(json.dumps(value,sort_keys=True,indent=2,allow_nan=False)+'\n')

def source():
    raw=(ROOT/FREEZE).read_bytes()
    d=json.loads(raw)
    return d,d['routing']['retention']['trees'],hashlib.sha256(raw).hexdigest()

def params(rec,offset,cache):
    blocks=[dict(b,low=r.sub(b['low'],offset),high=r.sub(b['high'],offset))for b in rec['blocks']]
    cutters=[]
    for b in rec['bores']:
        key=(b['wire'],b['section'],b['diameter_mm'],*b['extent'])
        if key not in cache:cache[key]=rs.bore_solid(b,offset)
        cutters.append(cache[key])
    return blocks,cutters

def binary(q):
    from build123d.persistence import serialize_shape
    return hashlib.sha256(serialize_shape(q.wrapped)).hexdigest()

def details(q):
    from experiments.mechanical_r2_system_cad import bounds
    return dict(valid=q.is_valid,pieces=[dict(valid=v.is_valid,mm3=v.volume,bounds=bounds(v)) for v in q.solids()])

def diagnose(rec,offset):
    import build123d as b
    blocks,tools=params(rec,offset,{})
    boxes=[b.Solid.make_box(*r.sub(p['high'],p['low'])).translate(tuple(p['low'])) for p in blocks]
    base=bo.fuse(boxes[0],*boxes[1:]) if len(boxes)>1 else boxes[0]
    row=dict(datum=offset,base=details(base),tools=[details(v)for v in tools])
    before=list(map(binary,[base,*tools]))
    cut=b.Compound.cast(bo.raw('cut',base,*tools))
    row['unchanged']=before==list(map(binary,[base,*tools]))
    row['cut']=details(cut)
    row['invalid_faces']=[i for i,v in enumerate(cut.faces()) if not v.is_valid]
    row['invalid_edges']=[i for i,v in enumerate(cut.edges()) if not v.is_valid]
    if not cut.is_valid:
        # Identify a minimal failing prefix and whether each cutter alone is valid.
        row['prefix_valid']=[b.Compound.cast(bo.raw('cut',base,*tools[:n])).is_valid for n in range(1,len(tools)+1)]
        row['alone_valid']=[b.Compound.cast(bo.raw('cut',base,v)).is_valid for v in tools]
    else:
        row['translated']=details(cut.translate(tuple(offset)))
    return row

@unittest.skipUnless(NATIVE,'Pinned native toolchain required')
class WorldGuideDiagnostic(unittest.TestCase):
    def test_individual_original_post_constructions(self):
        d,trees,digest=source()
        cache={};rows=[]
        start=perf_counter()
        # The complete 465-cast diagnostic is preserved at 1782375.
        for key,rec in [(FAILURE,trees[FAILURE])]:
            parent=rec['anchor']
            row=dict(id=key,parent=parent,blocks=[b['id'] for b in rec['blocks']],bores=len(rec['bores']))
            rows.append(row)
            try:
                blocks,tools=params(rec,rs.ZERO,cache)
                post=rs.cast(blocks,tools)
                row['valid']=post.is_valid
                row['volume_mm3']=post.volume
                row['pass']=bool(post.is_valid and len(post.solids())==1)
            except Exception as e:
                row.update(error=repr(e),source=rec,**{'pass':False})
                for name,offset in [('fresh_world',rs.ZERO),('fresh_parent',d['instances'][parent]['xyz'])]:
                    try:row[name]=diagnose(rec,offset)
                    except Exception as exc:row[name]=dict(error=repr(exc))
                print('Failed standalone guide',key,parent,repr(e),flush=True)
        failures=[r['id'] for r in rows if not r['pass']]
        out=dict(scope=SCOPE,sha256=digest,freeze=FREEZE,results=rows,failures=failures,
                 compiled=len(cache),seconds=perf_counter()-start)
        save('world-guide-diagnostic.json',out)
        self.assertEqual(failures,[FAILURE])
        v=rows[0]
        self.assertFalse(v['fresh_world']['cut']['valid'])
        self.assertTrue(v['fresh_parent']['cut']['valid'])
        self.assertTrue(v['fresh_parent']['unchanged'])
        self.assertTrue(v['fresh_parent']['translated']['valid'])

def current():
    path=ROOT/NEXT
    if not path.exists() and os.environ.get('MECHANICAL_R2_FROZEN_055_REQUIRED')!='1':
        path=ROOT/FREEZE
    raw=path.read_bytes()
    return path.relative_to(ROOT).as_posix(),hashlib.sha256(raw).hexdigest(),json.loads(raw)

def occupied(rec,pts):
    import numpy as np
    from experiments import mechanical_r2_ligaments as lg
    ok=np.ones(len(pts),bool)
    for bore in rec['bores']:
        seg=lg.source_arc(bore)
        a,b,t,u=map(np.asarray,[seg['a'],seg['b'],seg['t'],seg['exit']])
        z=pts-a
        R=seg['radius_mm']
        inside=(z@t>=0) & ((pts-b)@u<=0)
        if R is None:
            dist2=np.sum(z*z,axis=1)-(z@t)**2
        else:
            assert seg['length_mm']/R<np.pi
            n=np.asarray(seg['n'])
            dist2=(np.hypot(z@t,z@n-R)-R)**2+(z@np.cross(t,n))**2
        ok &= ~(inside & (dist2<(bore['diameter_mm']/2)**2))
    return ok


def occupancy(rec,post):
    import numpy as np
    from scipy.stats import qmc
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    from OCP.TopAbs import TopAbs_IN,TopAbs_OUT
    from OCP.gp import gp_Pnt
    classifier=BRepClass3d_SolidClassifier(post.wrapped)
    misses=[]
    count=0
    for v in rec['blocks']:
        points=qmc.scale(qmc.Sobol(3,scramble=True,seed=40).random_base2(9),v['low'],v['high'])
        for pt,solid in zip(points,occupied(rec,points),strict=True):
            classifier.Perform(gp_Pnt(*map(float,pt)),1e-8)
            if classifier.State()!=(TopAbs_IN if solid else TopAbs_OUT):misses.append(pt.tolist())
            count+=1
    return dict(points=count,mismatches=misses)

def snapshot(shape):
    from experiments.mechanical_r2_system_cad import properties
    return dict(binary=binary(shape),flags=list(rs.band_flags(shape.wrapped)),**properties(shape))

class FrameContract(unittest.TestCase):
    def test_missing_tree_cannot_be_built(self):
        with self.assertRaises(ValueError):
            rs.construct_parent(dict(id='missing',integral_guides=[]),{})

@unittest.skipUnless(NATIVE,'Pinned native stack required')
class PlacementRegression(unittest.TestCase):
    def test_critical_guide(self):
        file,sha,d=current()
        tree=d['routing']['retention']['trees'][FAILURE]
        p=dict(d['instances'][tree['anchor']],integral_guides=[tree])
        before=json.dumps(p,sort_keys=True)
        result=rs.construct_parent(p,d['instances'])
        world=result['world']
        post=world.retention_ribs[FAILURE]
        record=occupancy(tree,post)
        self.assertEqual(record['mismatches'],[])
        self.assertTrue(all(v['pass']for v in result['eyes'][FAILURE].values()))
        self.assertTrue(all(v['pass']for v in result['placement'].values()))
        self.assertEqual(json.dumps(p,sort_keys=True),before)
        self.assertAlmostEqual(post.volume,200.07993619610653,delta=1e-6)
        missing=dict(tree,bores=[v for v in tree['bores']if v['wire']!='harness/cut-034'])
        blocks,tools=params(missing,p['xyz'],{})
        wrong=rs.cast(blocks,tools).translate(tuple(p['xyz']))
        negative=occupancy(tree,wrong)
        self.assertTrue(negative['mismatches'])
        save('placed-regression.json',dict(source=file,sha256=sha,id=FAILURE,
             placement=result['placement'],eyes=result['eyes'],positive=record,missing_cutter=negative))

    def test_inverse_and_membership_require_same_unmodified_payload(self):
        import build123d as b
        local=b.Solid.make_box(2,4,7)
        shift=[41.,-73.,113.125]
        pos=b.Location(tuple(shift)).wrapped
        state=snapshot(local)
        placed,v=rs.locate(local,pos,shift)
        self.assertTrue(v['pass'])
        self.assertEqual(snapshot(local),state)
        for bad in [local,placed.translate((.001,0,0)),placed.rotate(b.Axis.Z,1),
                    b.Solid.make_box(2,4,7).translate(tuple(shift))]:
            self.assertFalse(rs.placement_check(local,bad,pos,shift)['pass'])
        self.assertFalse(rs.placement_check(local,placed,pos,[-41.,-73.,113.125])['pass'])
        self.assertEqual(snapshot(local),state)

    def test_band_uses_parent_datum(self):
        wire=dict(od_mm=1.6,path=[[[70,23,125],[1,0,0],[90,43,125]]])
        shift=[76,17,80]
        tack,v=rs.placed_tack(wire,4.,shift)
        self.assertTrue(v['pass'])
        self.assertTrue(rs.band_identity(tack,wire,4.,shift)['pass'])
        self.assertFalse(rs.band_identity(tack,wire,4.)['pass'])
        self.assertFalse(rs.band_identity(tack.translate((0,0,.001)),wire,4.,shift)['pass'])

@unittest.skipUnless(NATIVE,'Pinned native stack required')
class FusionOmissionRegression(unittest.TestCase):
    def test_actual_parent_rejects_omitted_posts(self):
        file,sha,d=current()
        tree=d['routing']['retention']['trees'][FAILURE]
        parent=d['instances'][tree['anchor']]
        # A valid actual substrate with all correct standalone metadata used to
        # pass the fusion boundary. The fault changes only the returned body.
        faulty=[]
        def omit(base,posts):
            self.assertTrue(base.is_valid)
            self.assertEqual(len(base.solids()),1)
            base.retention_base=base
            base.retention_ribs={rec['id']:post for rec,post in zip(parent['integral_guides'],posts,strict=True)}
            faulty.append(base)
            return base
        with patch.object(rs,'integrated',side_effect=omit):
            with self.assertRaises(rs.MissingNativeMaterial) as caught:
                rs.construct_parent(parent,d['instances'])
        self.assertIn('parent '+parent['id'],str(caught.exception))
        self.assertIn('member '+parent['integral_guides'][0]['id'],str(caught.exception))
        self.assertIn('missing volume ',str(caught.exception))
        self.assertEqual(len(faulty),1)
        self.assertEqual(set(faulty[0].retention_ribs),{v['id'] for v in parent['integral_guides']})
        save('fusion-omission.json',dict(source=file,sha256=sha,parent=parent['id'],
             posts=len(parent['integral_guides']),omitted_actual_posts=True,rejected=True,error=str(caught.exception)))

@unittest.skipUnless(NATIVE,'Pinned native stack required')
class PlacedSources(unittest.TestCase):
    def test_all_separate_printed_parents(self):
        from experiments import mechanical_r2_ligaments as lg
        file,sha,d=current()
        rows=[];posts=0;eyes=0;tacks=0
        for k,p in d['instances'].items():
            if not p.get('integral_guides'):continue
            row=dict(id=k,origin=p['xyz'],failures=[])
            rows.append(row)
            start=perf_counter()
            try:
                result=rs.construct_parent(p,d['instances'])
                world=result['world']
                row['placement']=result['placement']
                row['native_coverage']=result['native_coverage']
                self.assertEqual(set(result['native_coverage']),{'base/'+k,*[v['id'] for v in p['integral_guides']]})
                self.assertTrue(all(v['pass'] for v in result['native_coverage'].values()))
                row['eye_records']=result['eyes']
                for tree in p['integral_guides']:
                    key=tree['id']
                    posts+=1
                    check=lg.one(tree,d['instances'],world)
                    if not check['pass']:row['failures'].append(check)
                    for seat in tree['wire_seats']:
                        eyes+=1
                        eye=result['eyes'][key][seat['bond']]
                        if not eye['pass']:row['failures'].append([key,seat['bond'],eye])
                        band=result['tacks'][seat['bond']]
                        wire=d['instances'][seat['wire']]
                        cert=rs.band_identity(band,wire,seat['at'],p['xyz'])
                        if not cert['pass']:row['failures'].append([key,seat['bond'],cert])
                        tacks+=1
                self.assertTrue(all(v['pass']for v in result['placement'].values()))
                self.assertEqual(set(world.retention_ribs),{t['id']for t in p['integral_guides']})
            except Exception as exc:row['failures'].append(repr(exc))
            row['seconds']=perf_counter()-start
            print('Standalone placed parent',k,row['seconds'],len(row['failures']),flush=True)
        failures={r['id']:r['failures']for r in rows if r['failures']}
        save('placed-guides.json',dict(scope='One parent in its installed coordinates at a time, no assembly.',
             source=file,sha256=sha,results=rows,posts=posts,eyes=eyes,tacks=tacks,failures=failures))
        self.assertFalse(failures,sorted(failures))
        self.assertEqual([len(rows),posts,eyes,tacks],[15,465,603,603])

@unittest.skipUnless(NATIVE,'Pinned native stack required')
class WorldJacketSources(unittest.TestCase):
    def test_installed_wire_at_each_bond_site(self):
        """One complete source wire at a time, with its own annular probes."""
        file,sha,d=current()
        h=d['routing']['retention']
        seats={b['wire']:[]for t in h['trees'].values()for b in t['bores']}
        for tree in h['trees'].values():
            for seat in tree['wire_seats']:
                seats[seat['wire']].append(seat)
        covered=set();records={};bad=[]
        for wire,sites in seats.items():
            spec=d['instances'][wire]
            results={}
            row=dict(sites=results)
            records[wire]=row
            start=perf_counter()
            try:
                shape=r.tube(spec)
                before=rs.state(shape)
                row['valid_before']=shape.is_valid
                row['native_sections']=len(shape.solids())
                for s in sites:
                    label=s['bond']
                    if label in covered:raise ValueError('Duplicate seat '+label)
                    covered.add(label)
                    try:
                        check=rs.jacket_engaged(shape,spec,s['at'],detail=True)
                        results[label]=dict(check,at_mm=s['at'])
                    except Exception as exc:
                        results[label]=dict(error=repr(exc),**{'pass':False})
                row['valid_after']=shape.is_valid
                after=rs.state(shape)
                row['bytes_unchanged']=before[0]==after[0]
                row['raw_flags_and_tolerances_unchanged']=before[1]==after[1]
                row['pass']=(row['valid_before'] and row['valid_after'] and before==after and
                             row['native_sections']==len(spec['path']) and all(v['pass']for v in results.values()))
            except Exception as exc:row.update(error=repr(exc),**{'pass':False})
            row['seconds']=perf_counter()-start
            if not row['pass']:bad.append(wire)
        save('world-jackets.json',dict(scope='Independent world-coordinate source wires and their individual jacket witnesses. No assembly.',
             source=file,sha256=sha,results=records,wire_count=len(records),site_count=len(covered),failures=bad))
        self.assertEqual(len(records),164)
        self.assertEqual([k for k,v in seats.items() if not v],['harness/cut-101'])
        self.assertEqual(len(covered),603)
        self.assertEqual(covered,set(h['bonds']))
        self.assertEqual(bad,[])

    def test_narrow_displaced_and_short_wire_rejected(self):
        wire=dict(path=[[[156,78,92],[1,0,0],[166,78,92]]],od_mm=1.6)
        self.assertTrue(rs.jacket_engaged(r.tube(wire),wire,5.))
        for bad in [r.tube(dict(wire,od_mm=1.58)),r.tube(wire).translate((0,.015,0)),
                    r.tube(dict(wire,path=r.subpath(wire['path'],0,5.2)))]:
            self.assertFalse(rs.jacket_engaged(bad,wire,5.))
