import unittest,importlib.util,math
from pathlib import Path
from experiments import mechanical_r2_routing as r

class Retention053(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from experiments import mechanical_r2_study as st
        cls.d=st.design(Path(__file__).resolve().parents[1])

    def test_receiver_corner_clearance(self):
        wing=self.d['instances']['wing/ESC-plug-wing']
        cuts=[p for p in wing['cuts'] if p['kind']=='box']
        self.assertTrue(any(p['xyz'][0]<=18.5 and p['xyz'][1]<0 and p['size'][1]>=1.4 for p in cuts))

    def test_intermediate_spans_and_single_procurement(self):
        m=self.d['routing']
        self.assertIn('retention',m)
        h=m['retention']
        self.assertTrue(h['coverage']['pass'])
        self.assertEqual(len(h['spans']),176)
        self.assertTrue(all(v['max_span_mm']<=v['limit_mm']+1e-6 for v in h['spans'].values()))
        purchase=self.d['inventory']['custom/301/8OZ']
        self.assertEqual(set(purchase['instances']),set(h['bonds']))
        self.assertEqual(purchase['procurement_quantity'],1)
        self.assertLess(purchase['gross_mass_g'],purchase['package_mass_g'])

    def test_missing_support_is_not_a_valid_span(self):
        import copy
        from experiments import mechanical_r2_routing_support as rs
        d=copy.deepcopy(self.d)
        key=next(iter(d['routing']['retention']['bonds']))
        d['instances'].pop(key)
        self.assertFalse(rs.coverage(d,d['instances'])['pass'])

    def test_curved_beam_solver_straight_reference(self):
        from experiments import mechanical_r2_routing_support as rs
        if not importlib.util.find_spec('numpy'):self.skipTest('NumPy used in hosted structural screen')
        length=60.
        result=rs.clamped_response([[[0,0,0],[1,0,0],[length,0,0]]],100.,.006,.2)
        q=.006*.00980665
        expected=q*length**4/(384*100)+q*length**2/(8*1000)
        self.assertAlmostEqual(result['deflection_mm']/expected,1,places=3)
        for force in result['reactions_n']:self.assertAlmostEqual(force,q*length/2)
        for m in result['moments_n_mm']:self.assertAlmostEqual(m,q*length**2/12,places=5)

    def test_unrelated_apertures_are_distinct_from_tacked_eyes(self):
        from experiments import mechanical_r2_routing_support as rs
        h=self.d['routing']['retention'];visited=set()
        for tree in h['trees'].values():
            held={q['wire']for q in tree['wire_seats']}
            for bore in tree['bores']:
                k=bore['wire'];r0=(bore['diameter_mm']-self.d['instances'][k]['od_mm'])/2
                if k not in held:
                    self.assertGreaterEqual(r0-rs.RELIEF_FINISH,.7)
                    visited.add('unrelated')
                elif abs(r0-rs.EYE)<1e-7:visited.add('held')
                else:visited.add('remote')
        self.assertEqual(visited,{'held','remote','unrelated'})
        self.assertGreaterEqual(rs.INCIDENTAL_MARGIN,.5)

    def test_floor_split_retains_both_main_leads(self):
        h=self.d['routing']['retention']
        for k in ('harness/pack/main/0','harness/pack/main/1'):
            self.assertLess(h['spans'][k]['max_span_mm'],65)
            self.assertEqual(h['spans'][k]['sites'][1][1],'split battery guide')
        self.assertEqual(h['split']['halves'],['frame/base','frame/deck-0'])

@unittest.skipUnless(importlib.util.find_spec('build123d'),'Requires pinned native stack')
class RetentionNative053(unittest.TestCase):
    maxDiff=None
    def test_synthetic_cast_captures_wire_and_contacts_root(self):
        from experiments import mechanical_r2_routing_support as rs
        import build123d as b
        rec=dict(path=[[[0,0,0],[1,0,0],[10,0,0]]],od_mm=1.6)
        wire=r.tube(rec)
        post=rs.cast([dict(low=[4,-2,-6],high=[6,2,2])],wire.solids())
        self.assertEqual(len(post.solids()),1)
        self.assertAlmostEqual(post.volume,64-2*math.pi*.8**2,places=5)
        self.assertTrue(rs.section_retained(post,rec,5)['pass'])
        self.assertFalse(rs.section_retained(post.translate((3,0,0)),rec,5)['pass'])
        base=b.Solid.make_box(10,5,1).translate((0,-2.5,-7))
        shape=dict(low=[4,-2,-6],high=[6,2,2],axis=2,sign=-1)
        self.assertTrue(rs.bond_test(post,base,shape)['pass'])
        self.assertFalse(rs.bond_test(post,base.translate((0,0,-.1)),shape)['pass'])

    def test_loaded_jacket_hits_neighbor_despite_nominal_gap(self):
        from experiments import mechanical_r2_routing_support as rs
        import build123d as b
        rec=dict(path=[[[0,0,0],[1,0,0],[10,0,0]]],od_mm=1.6)
        blocker=b.Solid.make_box(1,1,1).translate((4,.85,-.5))
        sh=dict(w=r.tube(rec),block=blocker)
        self.assertTrue(rs.motion_pairs(sh,dict(w=r.tube(dict(rec,od_mm=1.68))),set(),[])['pass'])
        self.assertFalse(rs.motion_pairs(sh,dict(w=r.tube(dict(rec,od_mm=1.8))),set(),[])['pass'])


    def test_root_features_on_synthetic_planar_plates(self):
        # These are separately translated rib coupons. No project frame, installed
        # wire solids, assembly, supplier STEP or registered case is constructed.
        from experiments import mechanical_r2_study as st,mechanical_r2_routing_support as rs
        import build123d as b
        d=st.design(Path(__file__).resolve().parents[1])
        errors=[]
        for k,rec in d['routing']['retention']['trees'].items():
            q=rec['blocks'][0];axis=q['axis'];sign=q['sign']
            datum=list(q['low'])
            datum[axis]=q['high' if sign>0 else 'low'][axis]
            shift=lambda p:r.sub(p,datum)
            pa=lambda points:[[shift(a),t,shift(z)]for a,t,z in points]
            bars=[dict(id=v['id'],low=shift(v['low']),high=shift(v['high']))for v in rec['blocks']]
            a=list(bars[0]['low']);dims=r.sub(q['high'],q['low'])
            a[axis]=0 if sign>0 else -1
            dims[axis]=1.
            base=b.Solid.make_box(*dims).translate(tuple(a))
            try:
                cutters=[rs.bore_solid(v,datum)for v in rec['bores']]
                rib=rs.cast(bars,cutters)
                one=rs.integrated(base,[rib])
                if not one.is_valid or len(one.solids())!=1:errors.append((k,'invalid'))
                for v in rec['wire_seats']:
                    p=d['instances'][v['wire']]
                    eye=rs.section_retained(rib,p,v['at'],datum)
                    if not eye['pass']:errors.append((k,v['bond'],eye))
            except Exception as e:errors.append((k,dict(coupon_origin_mm=datum),str(e)))
        if errors:
            import json
            self.fail('Isolated guide failures '+json.dumps(errors))

    def test_boring_through_a_root_rejects_both_disconnected_pieces(self):
        from experiments import mechanical_r2_routing_support as rs
        import build123d as b
        blank=dict(id='severed-test-91',low=[0,0,0],high=[2,2,10])
        slot=b.Solid.make_box(3,3,1).translate((-.5,-.5,3))
        with self.assertRaisesRegex(ValueError,r'severed-test-91.*volumes_mm3'):
            rs.cast([blank],[slot])

    def test_disconnected_extension_is_rejected(self):
        from experiments import mechanical_r2_routing_support as rs
        import build123d as b
        plate=b.Solid.make_box(1,1,1)
        with self.assertRaises(ValueError):rs.integrated(plate,[plate.translate((0,0,2))])

@unittest.skipUnless(importlib.util.find_spec('scipy'),'Requires pinned numerical stack')
class ElasticFixtures(unittest.TestCase):
    def test_static_balance_and_straight_beam_analytic_peak(self):
        from experiments import mechanical_r2_routing_support as rs
        k='synthetic'
        span=dict(stiffness_n_mm2=100.,line_mass_g_mm=.006,sites=[[0,None],[60,None]])
        d=dict(instances={k:dict(path=[[[0,0,0],[1,0,0],[60,0,0]]])},
               routing=dict(retention=dict(trees={},spans={k:span})))
        m=rs.elastic_network(d,1.)
        self.assertLess(m['force_balance_n'],1e-7)
        self.assertLess(m['residual_n'],1e-7)
        q=.006*.00980665
        expected=q*60**4/(384*100)+q*60**2/(8*1000)
        self.assertAlmostEqual(m['sections'][k][0]/expected,1.,places=3)

    def test_rolling_restraint_cannot_replace_bond(self):
        from experiments import mechanical_r2_routing_support as rs
        path=[[[0,0,0],[1,0,0],[60,0,0]],[[60,0,0],[1,0,0],[80,20,0]]]
        g,p,_,_=rs.pin_response(path,[45],100,.006,[.14])
        clamped=rs.clamped_response(r.subpath(path,0,45),100,.006)
        self.assertGreater(max(g+p),.13)
        self.assertLess(clamped['deflection_mm'],.01)

    def test_post_mesh_and_couple_refinement(self):
        from experiments import mechanical_r2_routing_support as rs
        d=post_fixture()
        results=[rs.elastic_network(d,h)for h in (4.,2.,.5)]
        for key,expected in [(lambda x:x['support_center']['tree'],.00151605),
                             (lambda x:x['tack']['bond']['moment_n_mm'],.00362018)]:
            a,b,c=map(key,results)
            self.assertNotEqual(a,b)
            self.assertAlmostEqual(c,expected,delta=.00001)
            self.assertLess(abs(c-b),abs(c-a))
        self.assertGreater(results[-1]['support']['tree'],results[-1]['support_center']['tree'])

    def test_reject_zero_sparse_solve(self):
        import numpy as np
        from unittest.mock import patch
        from experiments import mechanical_r2_routing_support as rs
        d=post_fixture(60.)
        with patch('scipy.sparse.linalg.spsolve',side_effect=lambda k,b:np.zeros_like(b)):
            a=rs.elastic_network(d,2.)
            self.assertGreater(a['force_balance_n'],.001)
            self.assertGreater(a['equilibrium']['moment_balance_n_mm'],.01)
            self.assertGreater(a['residual_n'],1e-6)
            self.assertFalse(a['equilibrium']['pass'])
            self.assertFalse(rs.displacement(d)['numerics_pass'])

    def test_split_refined_and_reactions_reported(self):
        from experiments import mechanical_r2_routing_support as rs
        d=post_fixture()
        k='harness/pack/main/0'
        d['instances'][k]=dict(path=[[[0,0,0],[1,0,0],[60,0,0]]],od_mm=3.5)
        h=d['routing']['retention']
        h['spans'][k]=dict(stiffness_n_mm2=400.,line_mass_g_mm=.033,sites=[[0,'A'],[28,'split'],[60,'B']])
        h['split']=dict(sites={k:[28]},halves=['floor','deck'],radial_gap_mm=.125*math.sqrt(2))
        x=rs.displacement(d)
        self.assertTrue(x['numerics_pass'])
        self.assertGreater(x['split_change_mm'][k],0)
        self.assertGreater(x['modeled_peaks_mm'][k],.17)
        self.assertEqual(set(x['terminal_reactions'][k]),{'A','B'})
        self.assertEqual(len(x['split_reactions'][k]),1)
        self.assertGreater(x['tack_proof']['bond']['moment_change_n_mm'],0)

    def test_refinement_gates_change_in_support_and_proof(self):
        from unittest.mock import patch
        from experiments import mechanical_r2_routing_support as rs
        solver=rs.elastic_network
        def biased(d,step_mm,measurements):
            x=solver(d,step_mm,measurements)
            if step_mm==4:
                x['support']['tree']+=.02
                x['tack']['bond']['moment_n_mm']+=.04
            return x
        with patch.object(rs,'elastic_network',side_effect=biased):
            m=rs.displacement(post_fixture())
        self.assertFalse(m['numerics_pass'])
        self.assertIn('refinement',[row[0]for row in m['numerics_failures']])
        self.assertIn('bond',[row[0]for row in m['numerics_failures']])

    def test_reaction_export_conserves_force_and_moment(self):
        import numpy as np
        from experiments import mechanical_r2_routing_support as rs
        d=post_fixture()
        x=rs.elastic_network(d,2.)
        loads=[*x['anchors'].values(),*x['terminals']['wire'].values()]
        weight=.00980665
        post=58*3.45**2*.00127
        tip=.006*8+.0015
        mass=post+tip
        first=np.array([0,0,29*post+56*tip])
        def check(loads,mass,first):
            force=sum(np.asarray(v['force_matrix_n'])for v in loads)
            moment=sum(np.cross(v['xyz_mm'],np.asarray(v['force_matrix_n']).T).T+v['moment_matrix_n_mm']for v in loads)
            np.testing.assert_allclose(force,mass*weight*np.eye(3),atol=1e-8)
            np.testing.assert_allclose(moment,weight*np.cross(first,np.eye(3)).T,atol=1e-8)
        check(loads,mass,first)
        path=[[[15,20,12],[1,0,0],[75,20,12]]]
        p=rs.pin_response(path,[25],400,.033,[.125],detail=True)
        check([*p['terminals'].values(),*p['posts']],60*.033,np.array([45,20,12])*60*.033)

    def test_spatial_curve_matches_independent_complementary_energy(self):
        from experiments import mechanical_r2_routing_support as rs
        path=[[[0,0,0],[1,0,0],[20,20,0]],[[20,20,0],[0,1,0],[20,40,20]]]
        span=dict(stiffness_n_mm2=100.,line_mass_g_mm=.006,sites=[[0,None],[20*math.pi,None]])
        d=dict(instances=dict(w=dict(path=path)),routing=dict(retention=dict(trees={},spans=dict(w=span))))
        x=rs.elastic_network(d,.5)
        check=rs.clamped_response(path,100.,.006,.5)
        self.assertTrue(x['equilibrium']['pass'])
        self.assertAlmostEqual(max(x['sections']['w']),check['deflection_mm'],delta=1e-5)

    def test_nonpositive_and_nonfinite_rejected(self):
        from experiments import mechanical_r2_routing_support as rs
        for val in (0,-1,float('nan'),float('inf')):
            d=post_fixture()
            d['routing']['retention']['spans']['wire']['line_mass_g_mm']=val
            with self.assertRaises(ValueError):rs.elastic_network(d)

    def test_unbored_receiver_is_considered(self):
        from experiments import mechanical_r2_routing_support as rs
        d,a,k=receiver_fixture()
        self.assertEqual(rs.bore_schedule(d)['tree'],[])
        self.assertGreater(a['jacket_allowance_mm'][k][0],.056)
        self.assertIn((k,0),rs.nearby_sections(d,a)['tree'])

def post_fixture(length=8.):
    w=3.45
    wire=dict(path=[[[-length/2,0,56],[1,0,0],[length/2,0,56]]],od_mm=1.6)
    span=dict(stiffness_n_mm2=100.,line_mass_g_mm=.006,sites=[[0,'A'],[length/2,'tree'],[length,'B']])
    block=dict(low=[-w/2,-w/2,0],high=[w/2,w/2,58],axis=2,sign=-1,id='tree',base='deck')
    tree=dict(blocks=[block],anchor='deck',wire_seats=[dict(wire='wire',at=length/2,branch='tree',bond='bond')])
    return dict(instances=dict(wire=wire,bond=dict(inner_mm=1.6)),routing=dict(retention=dict(
        trees=dict(tree=tree),spans=dict(wire=span),split=dict(sites={}))))

def receiver_fixture():
    from experiments import mechanical_r2_routing_support as rs
    k='harness/receiver/0'
    wire=dict(path=[[[0,0,0],[1,0,0],[60,0,0]]],od_mm=1.6)
    delta=rs.clamped_response(wire['path'],35.,.006,.1)['deflection_mm']
    dummy=dict(path=[[[0,20,0],[1,0,0],[60,20,0]]],od_mm=1.6)
    tree=dict(anchor='base',blocks=[dict(low=[29,.81,-1],high=[31,2,1])],wire_seats=[])
    d=dict(instances={k:wire,'dummy':dummy},routing=dict(retention=dict(trees=dict(tree=tree),spans={k:{},'dummy':{}})))
    return d,dict(jacket_allowance_mm={k:[delta],'dummy':[delta]},rib_allowance_mm=dict(tree=0.)),k

@unittest.skipUnless(importlib.util.find_spec('build123d'),'Requires pinned native stack')
class EngagementFixtures(unittest.TestCase):
    def test_reject_detached_slit_and_short_engagement(self):
        import build123d as b
        from experiments import mechanical_r2_routing_support as rs
        wire=dict(path=[[[0,0,0],[1,0,0],[60,0,0]]],od_mm=1.6)
        def annulus(radius,width):
            return r.tube(dict(path=r.subpath(wire['path'],30-width/2,30+width/2),od_mm=4,inner_mm=2*radius)).solids()[0]
        good=annulus(.88,2)
        self.assertTrue(rs.section_retained(good,wire,30)['pass'])
        thin=r.tube(dict(path=r.subpath(wire['path'],29,31),od_mm=2*(.88+.49),inner_mm=1.76)).solids()[0]
        self.assertFalse(rs.section_retained(thin,wire,30)['pass'])
        slit=b.Solid.make_box(2,2,.01).translate((29,0,.15))
        for post in (annulus(.97,2),annulus(.88,.05),good.cut(slit)):
            self.assertFalse(rs.section_retained(post,wire,30)['pass'])

    def test_actual_band_and_jacket_must_cover_bond_length(self):
        from experiments import mechanical_r2_routing_support as rs
        wire=dict(path=[[[0,0,0],[1,0,0],[60,0,0]]],od_mm=1.6)
        band=r.tube(dict(path=r.subpath(wire['path'],30-rs.LENGTH/2,30+rs.LENGTH/2),od_mm=1.76,inner_mm=1.6)).solids()[0]
        self.assertTrue(rs.band_engaged(band,wire,30))
        self.assertFalse(rs.band_engaged(band,wire,30.02))
        self.assertTrue(rs.jacket_engaged(r.tube(wire),wire,30))
        self.assertFalse(rs.jacket_engaged(r.tube(dict(wire,od_mm=1.59)),wire,30))

    def test_unbored_receiver_collision_and_remote_bearing(self):
        from experiments import mechanical_r2_routing_support as rs
        d,a,k=receiver_fixture()
        tree=d['routing']['retention']['trees']['tree']
        post=rs.cast(tree['blocks'],[])
        for seats in ([],[dict(wire=k,at=10)]):
            tree['wire_seats']=seats
            x=rs.rib_clearance(d,dict(tree=post),a)
            self.assertFalse(x['pass'])
            self.assertLess(x['minimum_reserve_mm'],0)

class NestedMeasureFixtures(unittest.TestCase):
    def test_common_volumes_must_be_consistent(self):
        from experiments import mechanical_r2_routing_support as rs
        self.assertAlmostEqual(rs.annular_deficit(5,2,3,0),0)
        self.assertAlmostEqual(rs.annular_deficit(5,2,5,2),0)
        self.assertAlmostEqual(rs.annular_deficit(5,2,1,.5),2.5)
        for args in [(5,2,6,2),(5,2,2,3),(5,2,.3,.5),(5,2,4,0),
                     (2,5,1,0),(float('nan'),2,3,0),(5,2,-1,0)]:
            with self.assertRaises(ValueError):rs.annular_deficit(*args)

    def test_interval_retains_parent_radius_and_axis(self):
        from experiments import mechanical_r2_routing_support as rs
        path=curve(5155.256)
        [(v,start,stop)]=rs.interval_parts(path,32.001,33.251)
        self.assertEqual(v,r.arc(path[0]))
        self.assertEqual(stop-start,1.25)
        for a,b in ((-1,1),(1,61),(4,4)):
            with self.assertRaises(ValueError):rs.interval_parts(path,a,b)

def curve(R):
    a=[251.,97.,125.]
    t=r.unit([-3,2,1])
    n=r.unit(r.cross(t,[1,0,0]))
    length=min(60.,R*2.)
    end=r.add(a,r.add(r.scale(t,R*math.sin(length/R)),r.scale(n,2*R*math.sin(.5*length/R)**2)))
    return [[a,t,end]]

@unittest.skipUnless(importlib.util.find_spec('build123d'),'Requires pinned native stack')
class CurvedShellFixtures(unittest.TestCase):
    def test_nested_filled_sweeps_cover_curved_annulus(self):
        import build123d as b
        from experiments import mechanical_r2_routing_support as rs
        for R in [17.416,175.525,5155.256]:
            with self.subTest(radius=R):
                path=curve(R);wire=dict(path=path,od_mm=1.6256)
                v=r.arc(path[0]);at=18.765
                inn=wire['od_mm']+.16
                def sleeve(thick,length=3.,gap=0):
                    return rs.interval_solid(v,at-length/2,at+length/2,inn+2*thick,inn+2*gap)
                good=sleeve(.7)
                result=rs.section_retained(good,wire,at)
                self.assertTrue(result['pass'],result)
                vol=math.pi*1.25*((inn/2+.50)**2-(inn/2)**2)
                self.assertAlmostEqual(result['expected_mm3'],vol,delta=1e-7)
                self.assertAlmostEqual(result['outer_common_mm3']-result['inner_common_mm3'],vol,delta=1e-7)
                for bad in [sleeve(.49),sleeve(.7,.9),sleeve(.70,gap=.03),good.translate((0,.05,0))]:
                    self.assertFalse(rs.section_retained(bad,wire,at)['pass'])
                ctr,tan,_=r.subpath(path,at,at+.01)[0]
                normal=r.unit(r.cross(tan,[1,0,0]))
                # Remove one thin radial strip across the positive side of the ring.
                cp=r.add(ctr,r.scale(tan,-.02))
                plane=b.Plane(origin=tuple(cp),z_dir=tuple(normal),x_dir=tuple(tan))
                slit=b.Solid.make_box(.04,.12,2.,plane=plane)
                cut=good.cut(slit)
                self.assertFalse(rs.section_retained(cut,wire,at)['pass'])
                tack=rs.interval_solid(v,at-.625,at+.625,inn,wire['od_mm'])
                import json
                from build123d.persistence import serialize_shape
                installed=r.tube(wire)
                def state(t):
                    data=serialize_shape(t.wrapped)
                    if not data:raise ValueError('Empty binary shape')
                    return data
                bef=state(tack);wj=state(installed)
                band=rs.band_engaged(tack,wire,at,detail=True)
                jacket=rs.jacket_engaged(installed,wire,at,detail=True)
                # Experimental identity and direct differences are diagnostics only.
                canonical=rs.tack_solid(wire,at)
                canonical_bytes=state(canonical)
                proof=dict(radius=R,band=band,jacket=jacket,
                           band_unchanged=bef==state(tack),wire_unchanged=wj==state(installed),
                           canonical_byte_equal=canonical_bytes==state(tack),
                           wire_byte_equal=state(r.tube(wire))==state(installed),
                           band_bytes=len(bef))
                def difference(a,b):
                    try:return rs.boolean_volume(a,b,'cut')
                    except Exception as exc:return str(exc)
                proof['symmetric_missing']=difference(canonical,tack)
                proof['symmetric_excess']=difference(tack,canonical)
                print('Curved retention diagnostic '+json.dumps(proof),flush=True)
                with self.subTest(witness='band'):self.assertTrue(band['pass'],band)
                with self.subTest(witness='jacket'):self.assertTrue(jacket['pass'],jacket)
                # Deliberately altered bands exercise axial, radial, local and
                # volume-preserving placements independent of the fixture's method.
                changed=[rs.tack_solid(wire,at-.01),tack.translate((0,.01,0)),
                         rs.interval_solid(v,at-.6,at+.6,inn,wire['od_mm']),
                         rs.interval_solid(v,at-.625,at+.625,inn,wire['od_mm']+.01),
                         tack.cut(slit)]
                for bad in changed:
                    self.assertNotEqual(canonical_bytes,state(bad))
                    self.assertFalse(rs.band_engaged(bad,wire,at))
                self.assertFalse(rs.jacket_engaged(r.tube(dict(wire,od_mm=1.6156)),wire,at))

    def test_band_phase_trace(self):
        """Diagnostics for object state and coincident surface operations."""
        import json
        import build123d as b
        from experiments import mechanical_r2_routing_support as rs, mechanical_r2_boolean as bo
        from build123d.persistence import serialize_shape,deserialize_shape
        import hashlib
        from OCP.BRep import BRep_Tool
        digest=lambda x:hashlib.sha256(x).hexdigest()
        data=lambda s:serialize_shape(s.wrapped)
        def copy(s):return b.Compound.cast(deserialize_shape(data(s)))
        def subs(s):
            # Inspection on a fresh independent deserialization.
            yield s.wrapped
            for key in ('shells','faces','wires','edges','vertices'):
                for v in getattr(s,key)():yield v.wrapped
        def neutral(s):
            u=copy(s)
            for v in subs(u):
                for name in ('Modified','Checked','Free'):
                    getattr(v,name)(False)
            return data(u)
        def properties(s):
            p=copy(s)
            states=['Free','Modified','Checked','Orientable','Closed','Infinite','Convex']
            flags=[''.join('1' if getattr(v,name)()else '0'for name in states)for v in subs(p)]
            tol={k:[BRep_Tool.Tolerance_s(v.wrapped)for v in getattr(p,k)()]for k in ['vertices','edges','faces']}
            bounds=p.bounding_box()
            return dict(volume_mm3=p.volume,valid=p.is_valid,centre_mm=list(p.center(b.CenterOf.MASS)),
                        bounds_mm=[list(bounds.min),list(bounds.max)],tolerances_mm=tol,flags=flags)
        def trial(fn):
            try:return fn()
            except Exception as exc:return dict(error=repr(exc))
        # Test identical construction, a two-sector orthogonal join, and changes
        # on the copies only. No proposed certificate decides production status.
        for R in [17.416,175.525,5155.256,0]:
            path=curve(R) if R else [[[0,0,0],[1,0,0],[20,20,0]],[[20,20,0],[0,1,0],[20,40,20]]]
            at=18.765 if R else math.pi*10+.1
            wire=dict(path=path,od_mm=1.6256)
            inner=wire['od_mm'];outer=inner+2*rs.EYE
            T=rs.tack_solid(wire,at)
            initial=data(T);baseline=trial(lambda:properties(T));before=trial(lambda:digest(neutral(T)))
            canonical=rs.tack_solid(wire,at)
            parts=rs.band_parts(wire,at)
            raw=rs.interval_solid(*parts[0],outer,inner)
            trace=[];snapshot=initial
            proof=dict(radius=R,split=not R,baseline=baseline,
                       canonical_initial_equal=data(canonical)==initial,
                       raw_initial_equal=data(raw)==initial,original_sha256=digest(initial),phases=trace)
            def trace_step(name,action):
                nonlocal snapshot
                result=trial(action)
                new=data(T)
                row=dict(phase=name,changed=new!=snapshot)
                if isinstance(result,(float,int,str,dict)):row['result']=result
                if new!=snapshot:
                    current=trial(lambda:properties(T))
                    row.update(sha256=digest(new),bytes=len(new),normalized_equal=before==trial(lambda:digest(neutral(T))),
                               changes={k:v for k,v in current.items()if baseline.get(k)!=v},
                               byte_changes=sum(x!=y for x,y in zip(new,snapshot)))
                snapshot=new
                trace.append(row)
                return result
            trace_step('serialize and baseline only',lambda:None)
            trace_step('validity',lambda:T.is_valid)
            trace_step('checked_volume',lambda:rs.checked_volume(T.wrapped))
            for idx,part in enumerate(parts):
                O=rs.interval_solid(*part,outer);I=rs.interval_solid(*part,inner)
                ann=rs.interval_solid(*part,outer,inner)
                for name,p,op in [('outer',O,'common'),('inner',I,'common'),('direct',ann,'cut')]:
                    q=trace_step(f'{idx} {name} {op}',lambda:bo.raw(op,p,T))
                    trace_step(f'{idx} {name} volume',lambda:rs.checked_volume(q))
            proof['copied_nested']=trial(lambda:rs.band_nested_diagnostic(canonical,wire,at))
            proof['reference_after_copy_equal']=data(canonical)==initial
            if R:
                v,a,z=parts[0]
                probes=dict(radial_outer=rs.interval_solid(v,a-1,z+1,outer),
                            radial_inner=rs.interval_solid(v,a-1,z+1,inner),
                            axial=rs.interval_solid(v,a,z,outer+1))
                proof['separate_probes']={k:trial(lambda:rs.boolean_volume(piece,copy(canonical),'common'))for k,piece in probes.items()}
                center,tan,_=r.subpath(path,at,at+.01)[0]
                n=r.unit(r.cross(tan,[1,0,0]))
                n2=r.cross(tan,n)
                def membership(shape):
                    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
                    from OCP.TopAbs import TopAbs_OUT
                    item=copy(shape).solids()[0]
                    c=BRepClass3d_SolidClassifier(item.wrapped)
                    c.PerformInfinitePoint(1e-7)
                    def orbit(radius):
                        pts=[r.add(center,r.scale(q,h*radius))for q in (n,n2)for h in (-1,1)]
                        return sum(item.is_inside(tuple(p))for p in pts)
                    return dict(infinity_out=c.State()==TopAbs_OUT,axis_inside=item.is_inside(tuple(center)),
                                hole_hits=orbit(inner/2-.03),annular_hits=orbit((inner+outer)/4),
                                exterior_hits=orbit(outer/2+.03))
                proof['canonical_membership']=trial(lambda:membership(canonical))
                def reconstruction(extra):
                    def ring(start=a,stop=z,i=inner):
                        op=bo.cut(rs.interval_solid(v,start,stop,outer),rs.interval_solid(v,start-extra,stop+extra,i))
                        if not op.is_valid or len(op.solids())!=1:raise ValueError('Invalid reconstructed band')
                        return op.solids()[0]
                    x=ring()
                    result=dict(membership=trial(lambda:membership(x)),
                                nested=trial(lambda:rs.band_nested_diagnostic(x,wire,at)))
                    plane=b.Plane(origin=tuple(r.add(center,r.scale(tan,-.02))),x_dir=tuple(tan),z_dir=tuple(n))
                    slit=b.Solid.make_box(.04,.12,2,plane=plane)
                    wrong=dict(shift=lambda:ring(a+.01,z+.01),short=lambda:ring(a+.02,z-.02),
                               move=lambda:x.translate((0,.01,0)),thin=lambda:ring(i=inner+.01),slit=lambda:bo.cut(x,slit))
                    result['negatives']={k:trial(lambda:rs.band_nested_diagnostic(f(),wire,at)['pass'])for k,f in wrong.items()}
                    return result
                proof['filled_minus_hole']=trial(lambda:reconstruction(0))
                proof['filled_minus_extended_hole']=trial(lambda:reconstruction(.5))
            print('Band phase trace '+json.dumps(proof),flush=True)

    def test_band_identity_excludes_geometric_and_topological_changes(self):
        from experiments import mechanical_r2_routing_support as rs, mechanical_r2_boolean as bo
        from build123d.persistence import serialize_shape
        import build123d as b
        from OCP.BRep import BRep_Builder
        paths=[curve(x)for x in (17.416,175.525,5155.256)]
        paths.append([[[0,0,0],[1,0,0],[20,20,0]],[[20,20,0],[0,1,0],[20,40,20]]])
        paths.append([[[0,0,0],[1,0,0],[60,0,0]]])
        for path in paths:
            at=18.765 if len(path)==1 else math.pi*10+.1
            w=dict(od_mm=1.6256,path=path)
            good=rs.tack_solid(w,at)
            for free in (False,True):
                good.wrapped.Free(free)
                before=serialize_shape(good.wrapped)
                cert=rs.band_identity(good,w,at)
                self.assertTrue(cert['pass'],cert)
                self.assertTrue(cert['byte_equal'])
                self.assertEqual(before,serialize_shape(good.wrapped))
            p,tan,_=r.subpath(path,at,at+.01)[0]
            n=r.unit(r.cross(tan,[1,0,0]if abs(tan[0])<.8 else [0,1,0]))
            slit=b.Solid.make_box(.05,.02,2.,plane=b.Plane(origin=tuple(p),z_dir=tuple(n),x_dir=tuple(tan)))
            edited=rs.tack_solid(w,at)
            BRep_Builder().UpdateVertex(edited.vertices()[0].wrapped,1e-5)
            reversed_shape=rs.tack_solid(w,at)
            reversed_shape.wrapped.Reverse()
            changed_flag=rs.tack_solid(w,at)
            changed_flag.wrapped.Checked(not changed_flag.wrapped.Checked())
            bad={
                'tolerance':edited,'orientation':reversed_shape,'flag':changed_flag,
                'axial shift':rs.tack_solid(w,at+.01),
                'moved':good.translate((0,.01,0)),
                'equal volume rotated':good.rotate(b.Axis(tuple(p),tuple(n)),.5),
                'slit':bo.cut(good,slit),
                'wrong wire':rs.tack_solid(dict(w,od_mm=w['od_mm']-.01),at),
                'short':rs.interval_solid(*rs.interval_parts(path,at-.5,at+.5)[0],w['od_mm']+.16,w['od_mm']),
                'thin':rs.interval_solid(*rs.band_parts(w,at)[0],w['od_mm']+.15,w['od_mm']),
                'filled':rs.interval_solid(*rs.band_parts(w,at)[0],w['od_mm']+.16),
                'extra':b.Compound(children=[good,good.translate((0,6.,0))])
            }
            for key,part in bad.items():
                with self.subTest(change=key):
                    self.assertFalse(rs.band_identity(part,w,at)['pass'])

    def test_canonical_identity_on_all_isolated_source_bands(self):
        from experiments import mechanical_r2_study as st, mechanical_r2_routing_support as rs
        import json
        d=st.design(Path(__file__).resolve().parents[1])
        errors=[];counts={};max_error={}
        for tree in d['routing']['retention']['trees'].values():
            for seat in tree['wire_seats']:
                p=d['instances'][seat['wire']]
                # Each fixture has a separate artificial origin and no assembly.
                origin=p['path'][0][0]
                wire=dict(od_mm=p['od_mm'],path=[[r.sub(a,origin),t,r.sub(z,origin)]for a,t,z in p['path']])
                at=seat['at']
                sectors=len(rs.band_parts(wire,at))
                counts[sectors]=counts.get(sectors,0)+1
                try:
                    t=rs.tack_solid(wire,at)
                    t.wrapped.Free(False)
                    cert=rs.band_identity(t,wire,at)
                    for k,v in cert.get('residual',{}).items():max_error[k]=max(v,max_error.get(k,0))
                    if not cert['pass']:errors.append([seat['bond'],cert])
                except Exception as exc:errors.append([seat['bond'],repr(exc)])
        print('Isolated band certificate '+json.dumps(dict(counts=counts,max_error=max_error,failures=errors)),flush=True)
        self.assertEqual(counts,{1:575,2:28})
        self.assertEqual(sum(counts.values()),len(d['routing']['retention']['bonds']))
        self.assertEqual(len(errors),0)

    def test_raw_tolerance_below_native_serialization_floor(self):
        from experiments import mechanical_r2_routing_support as rs
        from build123d.persistence import serialize_shape
        wire=dict(path=curve(175.525),od_mm=1.6256)
        band=rs.tack_solid(wire,18.765)
        vertex=band.vertices()[0].wrapped.TShape()
        # Verify two distinct raw values serialize identically at the floor.
        vertex.Tolerance(1e-7)
        baseline=serialize_shape(band.wrapped)
        flags=list(rs.band_flags(band.wrapped))
        vertex.Tolerance(5e-8)
        self.assertEqual(vertex.Tolerance(),5e-8)
        self.assertEqual(serialize_shape(band.wrapped),baseline)
        self.assertNotEqual(flags,list(rs.band_flags(band.wrapped)))
        self.assertFalse(rs.band_identity(band,wire,18.765)['pass'])
