import copy
import math
from pathlib import Path
import unittest
from experiments import mechanical_r2_routing as r

class RoutingTests(unittest.TestCase):
    def test_quarter_circle_length_radius_tangent(self):
        self.assertTrue(hasattr(r,'arc'))
        seg=r.arc(([0,0,0],[1,0,0],[20,20,0]))
        self.assertAlmostEqual(seg['length_mm'],math.pi*10)
        self.assertAlmostEqual(seg['radius_mm'],20)
        self.assertAlmostEqual(seg['exit'][1],1)
        self.assertAlmostEqual(seg['mid'][0],20/math.sqrt(2))
    def test_invalid_geometry(self):
        self.assertTrue(hasattr(r,'arc'))
        for a,t,b in [([0]*3,[1,0,0],[0]*3),([0]*3,[0]*3,[1]*3),([0]*3,[math.nan,0,0],[1]*3),([0]*3,[1,0,0],[-1,0,0])]:
            with self.assertRaises(ValueError):r.arc([a,t,b])
    def spec(self):
        return dict(start=[0,0,0],start_t=[1,0,0],end=[20,20,0],end_t=[0,-1,0],od_mm=1.6256,min_radius_mm=16.256)
    def test_shape_budget_and_negative_controls(self):
        self.assertTrue(hasattr(r,'inspect'))
        path=[[[0,0,0],[1,0,0],[20,20,0]]]
        self.assertTrue(r.inspect(self.spec(),path)['pass'])
        for delta in [dict(start=[1,0,0]),dict(end_t=[1,0,0]),dict(min_radius_mm=21),dict(fixed_mm=31),dict(fixed_mm=32)]:
            self.assertFalse(r.inspect(dict(self.spec(),**delta),path)['pass'])
        self.assertFalse(r.inspect(self.spec(),path+path)['pass'])
    def test_both_deletions_fail_and_endpoint_multiplicity(self):
        self.assertTrue(hasattr(r,'coverage'))
        req=[dict(segment_id=str(i),from_pin='A',to_pin='B') for i in range(2)]
        self.assertTrue(r.coverage(req,req,['0','1'])['pass'])
        self.assertFalse(r.coverage(req,req[:1],['0'])['pass'])
        self.assertFalse(r.coverage(req,[req[0],dict(req[1],from_pin='C')],['0','1'])['pass'])
        self.assertFalse(r.coverage(req,req,['0','0','1'])['pass'])
    def test_cut_and_stock(self):
        self.assertTrue(hasattr(r,'cut'))
        self.assertEqual(r.cut(50.2,10,2)['required_cut_mm'],62.2)
        self.assertEqual(r.cut(50.2,10,2)['blank_mm'],63)
        self.assertEqual(r.spools([20000,20000,20000],30480),3)
    def test_bundle_cannot_be_smaller_than_two_conductors_side_by_side(self):
        self.assertTrue(hasattr(r,'bundle'))
        b=r.bundle(2,2,120)
        self.assertGreaterEqual(b['envelope_od_mm'],4)
        self.assertAlmostEqual(b['conductors_volume_mm3'],240*math.pi)
    def test_repeated_pin_does_not_collapse_positions(self):
        self.assertTrue(hasattr(r,'wire_spec'))
        e=dict(station='A',xyz=[2,1,0],direction=[0,0,1],internal_cut_allowance_mm=10)
        w=dict(awg='24',piece='W',local_endpoints=dict(from_pin=e,to_pin=dict(e,xyz=[4,1,0])))
        s=r.wire_spec(dict(A=[4,5,6]),w)
        self.assertEqual(s['start'],[6,6,6])
        self.assertEqual(s['end'],[8,6,6])
        self.assertEqual(s['awg'],22)
        self.assertEqual(s['internal_mm'],20)
    def test_rejects_bend_inside_free_exit(self):
        p=[[[0,0,0],[1,0,0],[20,20,0]]]
        self.assertFalse(r.inspect(dict(self.spec(),start_free_mm=12.7),p)['pass'])
    def test_donor_boundary_is_not_terminal_reach(self):
        self.assertTrue(hasattr(r,'donor_end'))
        s=r.donor_end({},0)
        self.assertEqual(s['end'],[147,100,-10])
        self.assertTrue(s['external_route'])
        self.assertTrue(s['donor_pending'])
    def test_pack_tangency_bend_and_exact_length_during_unplug(self):
        self.assertTrue(hasattr(r,'pack_path'))
        for kind,target,t,limit,bend,delta in [('main',[92,29.5,10],[-1,0,0],120,14,[-12,0,0]),
                                                ('balance',[39.45,.725,-12],[0,0,-1],65,7,[0,0,-10])]:
            for j in range(13):
                s=dict(start=[0]*3,start_t=[1,0,0],end=r.add(target,r.scale(delta,j/12)),end_t=t,fixed_mm=limit,min_radius_mm=bend)
                report=r.inspect(s,r.pack_path(s,kind))
                self.assertTrue(report['pass'],report)
    def test_design_fixtures(self):
        from experiments import mechanical_r2_study as st
        self.assertTrue(hasattr(r,'fixtures'))
        d=st.frame_design(Path(__file__).resolve().parents[1])
        fixtures=r.fixtures(d,r.specs(d))
        self.assertEqual(len(fixtures['combs']),28)
        self.assertEqual(sum(len(x['wires']) for x in fixtures['combs']),92)
        self.assertEqual(len(fixtures['glands']),0 if d.get('donor_dock') else 2)
    def test_sleeve_uses_exact_path_segment(self):
        self.assertTrue(hasattr(r,'subpath'))
        path=[[[0,0,0],[1,0,0],[10,0,0]],[[10,0,0],[1,0,0],[20,10,0]]]
        sleeve=r.subpath(path,4,24)
        self.assertAlmostEqual(sum(r.arc(s)['length_mm'] for s in sleeve),20)
    def test_mass_is_per_length_of_replacement(self):
        self.assertTrue(hasattr(r,'mass'))
        n=r.mass(True,1000)['installed_mass_g']['nominal']
        self.assertTrue(5<n<7,n)
        self.assertGreater(r.mass(False,1000)['installed_mass_g']['nominal'],n)
        self.assertAlmostEqual(r.mass(True,2000)['installed_mass_g']['nominal'],2*n)
    def test_real_schedule_coverage_and_purchases(self):
        from experiments import mechanical_r2_study as st, mechanical_r2_exterior as ex
        self.assertTrue(hasattr(r,'prepare'))
        root=Path(__file__).resolve().parents[1]
        d=st.frame_design(root); ex.prepare(root,d);r.prepare(root,d)
        m=d['routing']
        self.assertTrue(m['geometry_check']['pass'],m['geometry_check'])
        self.assertEqual(len(m['cut_schedule']),159)
        self.assertEqual(len(m['sleeves']),0 if d.get('branch_details') else 6)
        self.assertEqual(sum(bool(x.get('donor_pending')) for x in m['cut_schedule']),2)
        self.assertEqual(sum(x['sensor_internal_mm'] for x in [*m['cut_schedule'],*m['supplementary_cuts']]),60)
        self.assertEqual(m['inventory_overrides']['W1500']['mpn'],'3051 BK005')
        self.assertTrue(m['descriptor_coverage']['pass'])
        row=m['cut_schedule'].pop()
        del d['instances'][row['native_id']]
        self.assertFalse(r.identity_check(d,d['instances'])['pass'])
    def test_torus_segment_centroid_and_volume(self):
        self.assertTrue(hasattr(r,'properties'))
        quarter=r.arc([[0,0,0],[1,0,0],[20,20,0]])
        props=r.properties(quarter,2,0)
        self.assertAlmostEqual(props['volume_mm3'],10*math.pi**2)
        center=(20+1/80)*2/math.pi
        self.assertAlmostEqual(props['centre_mm'][0],center)
        self.assertAlmostEqual(props['centre_mm'][1],20-center)
    def test_pack_stage_preserves_both_fixed_lengths(self):
        self.assertTrue(hasattr(r,'pack_states'))
        frames=list(r.pack_states())
        self.assertEqual(len(frames),45)
        self.assertEqual(frames[-1],(1,1))
        for p,q in zip(frames,frames[1:]):
            self.assertLessEqual(max(12*abs(p[0]-q[0]),10*abs(p[1]-q[1])),.500001)
    def test_native_api_exists(self):
        for k in ('build','audit','pack_service'):self.assertTrue(hasattr(r,k))

import importlib.util
@unittest.skipUnless(importlib.util.find_spec('build123d'),'Needs pinned native dependencies')
class Native(unittest.TestCase):
    def test_line_torus_sleeve_roundtrip_properties(self):
        path=[[[0,0,0],[1,0,0],[10,0,0]],[[10,0,0],[1,0,0],[30,20,0]]]
        for inner in (0,1.5):
            p=dict(path=path,od_mm=2,inner_mm=inner)
            s=r.tube(p)
            self.assertTrue(r.native_check(p,s)['pass'])
            self.assertFalse(r.native_check(p,s.translate((0,1,0)))['pass'])
    def test_synthetic_advanced_pose_interference(self):
        import build123d as b
        from experiments import mechanical_r2_system_cad as nc
        p=dict(path=[[[0,0,0],[1,0,0],[10,0,0]]],od_mm=1.6256)
        a=r.tube(p)
        fixed=b.Solid.make_box(1,1,1).translate((4,-.5,.3))
        self.assertFalse(nc.pairs({'wire':a,'block':fixed},[])['pass'])

class DockTests(unittest.TestCase):
    def test_dock_replaces_terminal_and_recalculates_cut(self):
        self.assertTrue(hasattr(r,'apply_docks'))
        spec={'w':dict(start=[0]*3,start_t=[0,0,-1],start_insertion_mm=3.6,termination_mm=7.2)}
        dock=dict(id='contact',xyz=[1,2,3],direction=[0,0,1],insertion_mm=2.3,insulated_mm=5)
        r.apply_docks(spec,{'w':{'from_pin':dock}})
        self.assertEqual(spec['w']['start'],[1,2,3])
        self.assertAlmostEqual(spec['w']['termination_mm'],10.9)
    def test_factory_lead_deducts_docked_insertion(self):
        self.assertTrue(hasattr(r,'apply_docks'))
        spec={'f':dict(fixed_mm=274.9,end=[0]*3,end_t=[0,0,1])}
        dock=dict(id='contact',xyz=[1,2,3],direction=[0,0,1],insertion_mm=2.3,insulated_mm=5)
        r.apply_docks(spec,{'f':{'to_pin':dock}})
        self.assertAlmostEqual(spec['f']['fixed_mm'],267.6)
        self.assertAlmostEqual(spec['f']['manufacturer_datum_mm'],274.9)
    def test_guide_packing_uses_actual_occupied_cross_section(self):
        self.assertTrue(hasattr(r,'guide_packing'))
        p=r.guide_packing([[0,0],[0,3],[3,0],[3,3]],1.6256,17)
        self.assertEqual(p['conductor_count'],4)
        self.assertAlmostEqual(p['envelope_volume_mm3'],4.6256**2*17)
        self.assertAlmostEqual(p['packing_fraction'],4*math.pi*.8128**2/(4.6256**2))
    def test_terminal_ledger_accounts_both_finished_sides(self):
        from experiments import mechanical_r2_study as st, mechanical_r2_exterior as ex
        self.assertTrue(hasattr(r,'terminal_record'))
        root=Path(__file__).resolve().parents[1]
        d=st.frame_design(root);ex.prepare(root,d);r.prepare(root,d)
        rows=d['routing']['cut_schedule']
        self.assertEqual(len(rows)*2,318)
        micro=[t for w in rows for t in w['terminals'].values() if t['type']=='Micro-Fit crimp']
        self.assertEqual(len(micro),92)
        self.assertTrue(all(t['crimp'].startswith('CR') and t['strip_mm']==[2.54,2.92] for t in micro))
        for w in rows:
            self.assertEqual(w['from_pin'],w['terminals']['from_pin']['pin'])
            self.assertEqual(w['to_pin'],w['terminals']['to_pin']['pin'])
            self.assertAlmostEqual(w['required_cut_mm'],sum(t['insertion_mm'] for t in w['terminals'].values())+
                w['sensor_internal_mm']+w['route_length_mm']-w['deducted_oem_mm'])

class Branches(unittest.TestCase):
    def test_all_removable_branch_ends_have_docks(self):
        self.assertTrue(hasattr(r,'branch_docks'))
        from experiments import mechanical_r2_study as st
        d=st.frame_design(Path(__file__).resolve().parents[1])
        self.assertEqual(len(d['branch_details']['contacts']),21)
        for w in d['local']['wire_schedule']:
            for side,e in w['local_endpoints'].items():
                if e and (e['station'] in ('battery','ESC','GNSS') or e['station'].startswith('PCB')):
                    self.assertIn(side,d['dock_endpoints'][w['segment_id']])
    def test_sensor_replacement_uses_local_short_piece(self):
        self.assertTrue(hasattr(r,'branch_docks'))
        from experiments import mechanical_r2_study as st
        d=st.frame_design(Path(__file__).resolve().parents[1])
        local=d['branch_details']['local_pieces']
        self.assertEqual(len([p for p in local if p['sensor_internal_mm']]),6)
        self.assertEqual(sum(p['sensor_internal_mm'] for p in local),60)
    def test_servo_tail_alignment(self):
        self.assertTrue(hasattr(r,'servo_tail'))
        a=[1,49,-15];b=[1,62,-30]
        p=r.servo_tail(a,b)
        self.assertTrue(r.inspect(dict(start=a,start_t=[0,0,-1],end=b,end_t=[0,-1,0],min_radius_mm=6),p)['pass'])
    def test_receiver_group_complete(self):
        self.assertTrue(hasattr(r,'receiver_ids'))
        self.assertEqual(len(r.receiver_ids()),7)
        self.assertIn('PCB10/parked-aux',r.receiver_ids())
        self.assertIn('battery/BT1',r.pack_removed_ids())
        self.assertIn('harness/pack/main/0',r.pack_removed_ids())

    def test_supplementary_pair_deletion_fails_independent_coverage(self):
        from experiments import mechanical_r2_study as st
        d=st.design(Path(__file__).resolve().parents[1])
        self.assertTrue(r.identity_check(d,d['instances'])['pass'])
        local=d['routing']['supplementary_cuts'].pop(0)
        d['instances'].pop(local['native_id'])
        self.assertFalse(r.identity_check(d,d['instances'])['pass'])

    def test_provenance_matches_frozen_route_coordinates(self):
        import hashlib, json
        root=Path(__file__).resolve().parents[1]
        self.assertTrue(hasattr(r,'PROVENANCE'))
        info=json.loads((root/r.PROVENANCE).read_text())
        self.assertEqual(info['routes_sha256'],hashlib.sha256((root/r.PATHS).read_bytes()).hexdigest())
        self.assertIn('plan.cpp',info['temporary_artifact_sha256'])
        self.assertTrue((root/r.POWER_MANUAL).is_file())

class RetainedAssembly(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from experiments import mechanical_r2_study as st
        cls.d=st.design(Path(__file__).resolve().parents[1])

    def test_receiver_is_one_included_assembly(self):
        item=self.d['inventory']['W1115']
        self.assertEqual(item['included_in'],'ESC1')
        self.assertEqual(item['procurement_quantity'],0)
        self.assertTrue(set(r.receiver_ids())<=set(item['instances']))
        self.assertNotIn('custom/ESC/ESC-rx-mate',self.d['inventory'])

    def test_release_soldered_pi_assembly_as_a_unit(self):
        motions=self.d['local']['stations']['PCB9']['motions']
        step=next(m for m in motions if 'J1303' in m['moving'])
        self.assertIn('wing/J1303-power-wing',step['moving'])
        for i in range(2):
            self.assertIn(f'wing/J1303-power-tail-{i}',step['moving'])
            self.assertIn(f'wing/J1303-board-lock-{i}-screw',step['removed'])
