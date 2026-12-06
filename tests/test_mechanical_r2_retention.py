from pathlib import Path
import importlib.util
import unittest
from copy import deepcopy
from experiments import mechanical_r2_study as st, mechanical_r2_system_cad as nc, mechanical_r2_docking as dk

ROOT=Path(__file__).resolve().parents[1]
NATIVE=importlib.util.find_spec('build123d') is not None

class Geometry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.d=st.frame_design(ROOT)

    def test_new_stage(self):
        self.assertEqual(self.d['stage'],'mechanical-checkpointed-system-056')

    def test_both_ends_of_raw_barrier_are_rooted_beyond_slot(self):
        # Inspect actual inverted placed feature descriptors.
        tray=self.d['instances']['PCB2/PCB2-tray']
        barrier=next(p for p in tray['union'] if p['size']==[2,8,16])
        slot=next(p for p in tray['cuts'] if p['size'][0]>40)
        feet=[p for p in tray['union'] if p['xyz'][0]==barrier['xyz'][0] and p['size'][1]>slot['size'][1]]
        self.assertEqual(len(feet),1)
        foot=feet[0]
        self.assertLessEqual(foot['xyz'][1]+2.99,slot['xyz'][1])
        self.assertGreaterEqual(foot['xyz'][1]+foot['size'][1],slot['xyz'][1]+slot['size'][1]+2.99)
        self.assertEqual(foot['xyz'][2]+foot['size'][2],0)

    def test_esp_axis_shift_avoids_j1402_on_full_head_radius(self):
        d=self.d
        old=[300,39.5]
        def clear(axis,part):
            a,b=st.cad.bounds(part)
            import math
            return math.hypot(*(max(lo-c,c-hi,0) for c,lo,hi in zip(axis,a,b)))-2.75
        self.assertLess(clear(old,d['instances']['PCB11/J1402']),-1)
        m=next(m for m in d['mounts'] if m['screw']=='frame/PCB11-1-screw')
        for k in ('J1402','J1401','MOD1','PCB11'):self.assertGreater(clear(m['axis_mm'],d['instances']['PCB11/'+k]),1.)
        tray=d['instances'][m['seat']]
        self.assertTrue(any(all(abs(tray['xyz'][i]+v['xyz'][i]+2.1-m['axis_mm'][i])<1e-6 for i in (0,1)) for v in tray['cuts'] if v['size'][0]==4.2))

    @unittest.skipUnless(NATIVE,'Hosted CAD')
    def test_raw_barrier_solid_guard_rejects_unsupported_slot(self):
        box=st.cad.primitive
        p=box([10,10,10],[35,40,3])
        st.union(p,box([22,20,13],[2,8,16]))
        relief=box([14,18,9.9],[23,17,3.2])
        st.cut(p,relief)
        with self.assertRaisesRegex(ValueError,'one connected solid'):st.cad.native(p)
        dk.barrier_bridge(p,relief)
        shape=st.cad.native(p)
        self.assertTrue(shape.is_valid)
        self.assertEqual(len(shape.solids()),1)
        barrier=st.cad.native(box([22,20,13.1],[2,8,15.9]))
        self.assertAlmostEqual(st.cad.intersection(shape,barrier),barrier.volume)

    @unittest.skipUnless(NATIVE,'Hosted CAD')
    def test_driver_can_enter_but_head_hits_high_obstruction(self):
        p=st.cad.primitive
        screw=st.cad.round_at(0,0,0,3,10)
        st.union(screw,st.cad.round_at(0,0,10,5.5,3))
        shapes={'s':st.cad.native(screw),'o':st.cad.native(p([2.3,-1,70],[4,2,2]))}
        bb={k:nc.bounds(s)for k,s in shapes.items()}
        r=nc.release_screw(shapes,set(shapes),'s',1,bb)
        self.assertTrue(r['driver']['pass'])
        self.assertGreater(r['driver']['region']['size'][2],59)
        self.assertFalse(r['withdrawal']['pass'])
        self.assertFalse(r['pass'])
        shapes['o']=st.cad.native(p([-1,-1,70],[2,2,2]))
        self.assertFalse(nc.release_screw(shapes,set(shapes),'s',1)['driver']['pass'])
        self.assertTrue(nc.release_screw(shapes,set(shapes),'s',-1)['pass'])

    def test_feature_schedule_reports_relative_axis_and_hex_af(self):
        p=st.cad.primitive([90,81,21],[12,10,7],holes=[[3,3,1.2]])
        st.cut(p,st.cad.round_at(98,87,20.9,6,3,'hex'))
        row=nc.features(p)
        self.assertEqual(row['datum_xyz_mm'],[90,81,21])
        holes=row['features']
        self.assertEqual(holes[0]['axis_mm'],[3,3])
        self.assertEqual(holes[1]['axis_mm'],[8,6])
        self.assertAlmostEqual(holes[1]['across_flats_mm'],5.1961524)

    def test_raw_tolerance_verdict_responds_to_both_actual_dimensions(self):
        q=nc.raw_fastener(4.5,6.6,3,5.5,.5)
        self.assertTrue(q['pass'])
        for dimensions,field in [((3.5,6.6),'bore_pass'),((4.5,5.7),'pocket_pass')]:
            q=nc.raw_fastener(*dimensions,3,5.5,.5)
            self.assertFalse(q[field]);self.assertFalse(q['pass'])
        q=nc.tolerance(self.d)
        self.assertTrue(q['pocket_failures'])
        self.assertTrue(q['bore_failures'])

    def test_comparison_has_independent_provenance(self):
        q=nc.comparison_record(self.d,'larger-pack-adverse')
        self.assertEqual(q['id'],'comparison/GEA402S60DGT')
        self.assertEqual(q['mpn'],'GEA402S60DGT')
        self.assertIn('4000',q['vendor_url'])
        self.assertTrue(q['manual_url'])
        self.assertNotEqual('BT1',q['reference'])

class Closure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.full=st.design(ROOT)

    def delete(self,key,both):
        d=deepcopy(self.full)
        for r,row in list(d['inventory'].items()):
            if key in row['instances']:
                if r.startswith('custom/'):del d['inventory'][r]
                else:row['instances'].remove(key)
        if both:
            d['instances'].pop(key)
            d['required_native'].remove(key)
        return st.runtime_coverage(ROOT,d,d['inventory'],d['instances'])

    def test_custom_row_alone_and_together_with_shape(self):
        for both in [False,True]:
            q=self.delete('exterior/pv-guide',both)
            self.assertFalse(q['pass'])
            self.assertIn('exterior/pv-guide',str(q['functional_errors']))

    def test_two_ribbon_guides_required_independently(self):
        q=self.delete('exterior/ribbon-guide-113',True)
        self.assertFalse(q['pass'])
        self.assertIn('exterior/ribbon-guide-113',str(q['functional_errors']))

    def test_bad_included_parent(self):
        d=deepcopy(self.full)
        k='dock/PCB1-1-stub'
        d['instances'][k]['parent']='nonexistent'
        q=st.runtime_coverage(ROOT,d,d['inventory'],d['instances'])
        self.assertFalse(q['pass']);self.assertIn(k,str(q['functional_errors']))

    def test_wrong_custom_quantity(self):
        d=deepcopy(self.full)
        row=d['inventory']['custom/exterior/pv-guide']
        row['quantity']=3
        self.assertFalse(st.runtime_coverage(ROOT,d,d['inventory'],d['instances'])['pass'])

    def test_current_source_separate_from_inherited(self):
        for ref in ('MECH2','PCB8','ESC1'):
            row=self.full['inventory'][ref]
            self.assertNotEqual(row['source'],row['baseline_source'])
            self.assertNotIn('Molex Micro-Fit',row['source'])


class ProductReporting(unittest.TestCase):
    def test_outer_envelope_includes_external_ears_and_hardware(self):
        props={'body':dict(bounds_mm=[[0,-10,0],[310,220,210]]),'bolt':dict(bounds_mm=[[9,6,-7],[11,8,214]]),
               'panel':dict(bounds_mm=[[0,0,213],[80,100,224]])}
        d=dict(shell_mm=[310,210,210],instances={'body':dict(reference='MECH2'),'bolt':{},'panel':{}},
               mounts=[dict(support='body',screw='bolt',seat='other',nut='other')])
        x=nc.outside_sizes(d,props)
        self.assertEqual(x['case_solid']['size_mm'],[310,230,210])
        self.assertEqual(x['case_with_fasteners']['size_mm'],[310,230,221])
        self.assertEqual(x['complete']['size_mm'],[310,230,231])

    def test_all_cut_materials_have_independent_stock_and_geometry(self):
        d=st.design(ROOT)
        m=d['materials']
        self.assertEqual(len(m['parts']),211)
        for key,q in m['parts'].items():
            rec=d['instances'][key]
            self.assertTrue(nc.has_drawing(rec))
            a,b=st.cad.bounds(rec)
            size=[high-low for low,high in zip(a,b)]
            for x,y in zip(size,q['cut_mm']):self.assertAlmostEqual(x,y,places=4)
            stock=d['inventory'][rec['stock_ref']]
            self.assertGreater(stock['procurement_quantity'],0)
            self.assertEqual(stock['quantity'],0)
            self.assertIn(key,stock['supplies'])
            rows=[r for r in d['inventory'].values() if key in r['instances']]
            self.assertTrue(rows)
            for row in rows:
                self.assertEqual(row['procurement_quantity'],0)
                self.assertEqual(row['stock_ref'],rec['stock_ref'])
                self.assertTrue(row['manual_url'])
                self.assertTrue(row['vendor_url'])

    def test_missing_stock_fails_even_after_candidate_erasure(self):
        d=st.design(ROOT)
        ref=next(iter(d['materials']['stocks']))
        del d['materials']['stocks'][ref]
        del d['inventory']['stock/'+ref]
        q=st.runtime_coverage(ROOT,d,d['inventory'],d['instances'])
        self.assertFalse(q['pass'])
        self.assertIn(ref,str(q['functional_errors']))

    @unittest.skipUnless(NATIVE,'Hosted CAD')
    def test_source_derived_individual_changed_parts_at_fixture_origin(self):
        # Isolated part topology fixture. No installed assembly, study runner or fit checks.
        d=st.frame_design(ROOT)
        for name in ('PCB2/PCB2-tray','PCB11/PCB11-tray','frame/deck-2'):
            p=dict(d['instances'][name],id='translated fixture '+name,xyz=[0,0,0])
            with self.subTest(part=name):
                s=st.cad.native(p)
                self.assertTrue(s.is_valid)
                self.assertEqual(len(s.solids()),1)


class StagedRemoval(unittest.TestCase):
    def test_pi_and_endpoint_report_three_actual_axes(self):
        self.assertEqual(nc.exit_path(['PCB9'],110),[[0,0,28],[-6,0,0],[0,0,82]])
        self.assertEqual(nc.exit_path(['PCB8'],100),[[0,0,100]])
        with self.assertRaises(ValueError):nc.exit_path(['PCB9'],23)

    @unittest.skipUnless(importlib.util.find_spec('build123d'),'Hosted synthetic fixture')
    def test_lateral_dogleg_avoids_console_after_undocking(self):
        box=st.cad.primitive
        shapes={k:st.cad.native(box(*pair))for k,pair in [('tray',([0,0,0],[4,1,3])),
                    ('dock',([-3,0,-3],[2,1,9])),('console',([1,0,45],[6,5,5]))]}
        bb={k:nc.bounds(s)for k,s in shapes.items()}
        self.assertFalse(nc.travel(shapes,['tray'],['console','dock'],80)['pass'])
        self.assertFalse(nc.translation_path(shapes,['tray'],['console','dock'],[[-6,0,0],[0,0,80]],bb)['pass'])
        r=nc.translation_path(shapes,['tray'],['console','dock'],nc.exit_path(['PCB9'],80),bb)
        self.assertTrue(r['pass']);self.assertEqual(r['final_offset_mm'],[-6,0,80])
        self.assertEqual(nc.bounds(shapes['tray']),bb['tray'])

class DrawingDatums(unittest.TestCase):
    def test_drill_parallel_to_y_has_datum_relative_xz_axis(self):
        p=st.cad.primitive([11,20,35],[10,12,20],drill_y=[[13,24,39,3,14]])
        q=nc.features(p)['features'][0]
        self.assertEqual(q['axis_direction'],'Y')
        self.assertEqual(q['axis_mm'],[2,4])
        self.assertAlmostEqual(q['diameter_mm'],3)
        self.assertEqual(q['size_mm'],[3,14,3])

    def test_each_supplied_datum_is_visible_on_both_drawings(self):
        p=dict(id='block',role='printed',vertices=[[10,20,30],[19,20,30],[10,41,34]],triangles=[[0,1,2]])
        views=dict(nc.drawings([p],'block',[11,22,32]))
        self.assertIn('translate(11,-22)',views['plan'])
        self.assertIn('translate(11,-32)',views['elevation'])
        self.assertIn('Feature datum D',views['plan'])

    def test_free_regulator_nut_and_unfinished_donor_are_not_fictitious_raw_print_pockets(self):
        q=nc.tolerance(st.design(ROOT))
        rows={r['screw']:r for r in q['fasteners']}
        for k in ('PCB6/regulator0-screw','exterior/chassis-anchor-00-screw'):
            self.assertIsNone(rows[k]['pocket_pass'])
            self.assertTrue(rows[k]['pocket_exclusion'])
            self.assertNotIn(k,q['pocket_failures'])


class IdentityContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.d=st.design(ROOT)

    def test_stock_coverage_rejects_unit_and_part_mapping_mismatch(self):
        for kind in ['unit','stock_ref','plan']:
            d=deepcopy(self.d)
            k='wing/TH101-pin-insert'
            row=d['inventory']['custom/'+k]
            if kind=='unit': d['inventory'][row['stock_ref']]['procurement_unit']='finished board'
            if kind=='stock_ref':d['instances'][k]['stock_ref']='stock/epoxy-832b'
            if kind=='plan':d['materials']['parts'].pop(k)
            with self.subTest(kind=kind):
                q=st.runtime_coverage(ROOT,d,d['inventory'],d['instances'])
                self.assertFalse(q['pass'])

    def test_physical_reference_must_agree_with_independent_row_membership(self):
        d=deepcopy(self.d)
        d['instances']['ESC/ESC-rx-mate']['reference']='MECH1'
        q=st.runtime_coverage(ROOT,d,d['inventory'],d['instances'])
        self.assertFalse(q['pass'])
        self.assertIn('ESC/ESC-rx-mate',str(q['functional_errors']))

    def test_prior_population_snapshot_hash(self):
        import hashlib
        p=st.read(ROOT/st.pop.POPULATION)
        self.assertEqual(hashlib.sha256((ROOT/p['source']).read_bytes()).hexdigest(),p['sha256'])
        old=st.read(ROOT/p['source'])
        labels=set(p['parents']) | {k for v in p['inventory'].values()for k in v['instances']}
        self.assertEqual(labels,set(old['instances']))
        self.assertEqual(set(p['inventory']),set(old['inventory'])-{'custom/ESC/ESC-rx-mate'})


class ServoStrip(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.strip=st.frame_design(ROOT)['instances']['dock/PCB10-strip']

    def test_servo_tab_extends_from_body_to_final_hole_with_full_ring(self):
        r=self.strip
        tab=r['union'][0]
        last=max(q['xyz'][0]+q['size'][0]for q in r['cuts'])
        self.assertGreater(r['size'][0]-tab['xyz'][0],.7)
        self.assertGreater(tab['xyz'][0]+tab['size'][0]-last,1)
        self.assertAlmostEqual(tab['xyz'][0]+tab['size'][0],18.78)
        self.assertEqual(tab['size'][1:],[4.5,1.6])

    @unittest.skipUnless(NATIVE,'Hosted source-derived isolated fixture')
    def test_severed_servo_strip_negative_and_repaired_volume(self):
        import math
        r=dict(self.strip,xyz=[0,0,0])
        bad=deepcopy(r)
        bad['union'][0]['xyz'][0]=17.28
        bad['union'][0]['size'][0]=1.5
        with self.assertRaisesRegex(ValueError,'one connected solid'):st.cad.native(bad)
        shape=st.cad.native(r)
        self.assertTrue(shape.is_valid)
        self.assertEqual(len(shape.solids()),1)
        holes=2*math.pi*1.75**2+5*math.pi*(1.549/2)**2
        self.assertAlmostEqual(shape.volume,1.6*(16.5*12.4+2.28*4.5-holes))


class DriverFixture(unittest.TestCase):
    def test_tool_access_recomputed_from_remaining_solids(self):
        d=st.design(ROOT)
        for m in d['mounts']:
            self.assertNotIn('tool',m)
            self.assertEqual(m['tool_od_mm'],4)

    @unittest.skipUnless(NATIVE,'Hosted CAD')
    def test_j1402_blocks_original_shaft_at_fixture_origin(self):
        parts=st.frame_design(ROOT)['instances']
        keys=['frame/PCB11-1-screw','PCB11/J1402']
        screw=keys[0]
        def local(k):
            p=parts[k]
            return st.cad.native(dict(p,xyz=[a-b for a,b in zip(p['xyz'],parts[screw]['xyz'])]))
        shapes={k:local(k)for k in keys}
        self.assertTrue(nc.release_screw(shapes,keys,screw,1)['pass'])
        shapes[screw]=shapes[screw].translate((0,-13,0))
        self.assertFalse(nc.release_screw(shapes,keys,screw,1)['driver']['pass'])

class SolderStock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.d=st.design(ROOT)

    def test_installed_solder_deposit_budget_and_exact_spool(self):
        d=self.d
        r=d['inventory']['MAT046']
        self.assertEqual((r['stock_mpn'],r['procurement_quantity'],r['procurement_unit']),('24-7068-7617',1,'spool'))
        self.assertEqual(r['quantity'],160)
        self.assertEqual(r['mass']['installed_mass_g'],dict(low=4,nominal=8,high=16))
        self.assertEqual(len(r['instances']),199)
        self.assertEqual(set(r['instances']),{k for k,p in d['instances'].items()if p.get('parent')=='MAT046'})
        self.assertIn('kester.com',r['manual_url'])
        self.assertIn('24-7068-7617',r['vendor_url'])
        self.assertEqual(sum(v.get('procurement_quantity',0)for v in d['inventory'].values() if v.get('stock_mpn')=='24-7068-7617' or v.get('mpn')=='24-7068-7617'),1)
        self.assertLessEqual(set(r['source_paths']),set(d['source_paths']))

    def test_wrong_alloy_or_spool_procurement_fails(self):
        d=deepcopy(self.d)
        for key,value in [('stock_mpn','unknown'),('procurement_quantity',199),('mass',{'installed_mass_g':454})]:
            row=deepcopy(d['inventory']['MAT046'])
            d['inventory']['MAT046'][key]=value
            result=st.runtime_coverage(ROOT,d,d['inventory'],d['instances'])
            self.assertFalse(result['pass'],key)
            d['inventory']['MAT046']=row
