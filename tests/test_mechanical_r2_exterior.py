import importlib.util
import unittest
from pathlib import Path
from experiments import mechanical_r2_study as study

ROOT=Path(__file__).resolve().parents[1]

class Exterior(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(importlib.util.find_spec('experiments.mechanical_r2_exterior'))
        from experiments import mechanical_r2_exterior as ext
        self.ext=ext
        self.d=study.frame_design(ROOT)
        ext.prepare(ROOT,self.d)
        self.meta=self.d['exterior']

    def test_source_panel_and_single_camera(self):
        parts=self.d['instances']
        pv=parts['exterior/panel']
        self.assertEqual(self.meta['panel_spec']['body_size_mm'],[136,112,3.1])
        self.assertEqual(pv['size'][:2],[136,112])
        self.assertGreater(pv['size'][2],8)
        self.assertTrue(pv['source_intrinsic'])
        self.assertEqual(parts['exterior/pv-plug']['source_index'],31)
        self.assertEqual(parts['exterior/camera']['size'],[11.3,25,23.862])
        self.assertEqual(sum(x.get('reference')=='MOD4' for x in parts.values()),1)
        self.assertIn('exterior/empty-rear-mount',parts)

    def test_lengths_and_datum(self):
        r=self.meta['routes']
        for name,total in [('fpc',500),('coax',200),('pv-lead',260)]:
            item=r[name]
            self.assertAlmostEqual(self.ext.length(item['points'],item['radius_mm'])+item['nonflex_mm'],total)
        self.assertEqual(r['pv-lead']['nonflex_mm'],10.65)
        for p in self.d['pigtail_specs'].values():self.assertAlmostEqual(p['fixed_mm']+30.1,305)
        with self.assertRaises(ValueError):self.ext.length([[0,0,0],[2,0,0],[2,1,0]],4)

    def test_pv_factory_internal_is_material_not_just_allowance(self):
        item=self.d['instances'].get('exterior/pv-internal')
        self.assertIsNotNone(item)
        self.assertEqual((item['source_index'],item['size'][0]),(28,10.65))
        start=self.meta['routes']['pv-lead']['points'][0]
        self.assertAlmostEqual(item['xyz'][0]+10.65,start[0])
        self.assertNotEqual(self.meta['routes']['pv-lead']['ends'][0],'exterior/panel')

    def test_attachment_paths_terminate_in_real_parts(self):
        pin=self.d['instances'].get('exterior/pv-contact')
        self.assertIsNotNone(pin)
        self.assertEqual(pin['size'][0],1.0)
        self.assertIn('exterior/jack-carrier',self.d['instances'])
        jack=self.meta['pv_mate']
        self.assertEqual(jack['panel_hole_mm'],11.5)
        self.assertFalse(jack['validated'])
        paths=self.meta['bearings']
        self.assertGreater(len(paths),14)
        for pair,step in paths:
            self.assertFalse(set(pair)-self.d['instances'].keys())
            self.assertTrue(any(step))

    def test_bonded_mast_sources_and_stock(self):
        rows=self.meta['inventory_overrides']
        self.assertTrue('custom/CFPTUBE-4-3-1' in rows)
        self.assertEqual(rows['custom/CFPTUBE-4-3-1']['cut_lengths_mm'],[52,52])
        self.assertEqual(rows['custom/7100319970']['procurement_quantity'],1)
        bonds=[k for k,r in self.d['instances'].items() if r.get('mpn')=='7100319970']
        self.assertEqual(len(bonds),6)
        self.assertFalse(set(bonds)-set(self.meta['moving']))

    def test_fixed_console_solar_return(self):
        self.assertTrue(self.d['instances']['exterior/pv-contact'].get('lid_stationary'))
        self.assertFalse(self.d['instances']['exterior/pv-plug'].get('lid_stationary'))
        self.assertEqual(self.meta['routes']['pv-lead']['points'][-1][:2],self.d['console']['jack_axis'])
        self.assertNotIn('exterior/return-land',self.d['instances'])
        self.assertEqual(self.d['pigtail_specs']['pigtail/return']['end'],self.d['dock_endpoints']['pigtail/return']['to_pin']['xyz'])
        for m in self.d['mounts']:
            if 'jack-mount-' in m['screw']:
                self.assertEqual(m['support'],'frame/deck-2')
                self.assertEqual(m['seat_z_mm'],204)

    def test_width_reservation_uses_local_tray_relief(self):
        r=self.meta['routes']['fpc']
        self.assertEqual(r['width_mm'],16)
        self.assertFalse(r.get('pcn36_exact_mpn_confirmed',True))
        self.assertTrue('tray_relief' in self.meta)
        self.assertEqual(self.meta['tray_relief']['residual_post_mm'],6.5)
        self.assertEqual(self.meta['tray_relief']['margin_mm'],1)

    def test_stationary_receiver_release(self):
        for key in ('antenna','sma-bulkhead','sma-male','coax','sma-nut','antenna-carrier'):
            part=self.d['instances'].get('exterior/'+key,{})
            self.assertTrue(part.get('lid_stationary'))
            self.assertEqual(part.get('travels_with'),'GNSS')
        self.assertEqual(len(self.meta['gnss_removal']),2)

    def test_preserve_ribbon_and_real_clearance_during_lift(self):
        self.assertIn('lid_release',self.meta)
        spec=self.meta['lid_release']
        self.assertTrue(spec['removed'])
        self.assertTrue(all(self.d['instances'][k]['role']!='cable' for k in spec['removed']))
        start=self.meta['routes']['fpc']['points']
        self.assertEqual(start[-1][0],204)
        for s in [i*.5 for i in range(29)]:
            points=self.ext.fpc_pose(self.d,s)
            self.assertEqual(points[0],start[0])
            self.assertAlmostEqual(self.ext.length(points,8),500)
            self.assertAlmostEqual(points[-1][0],204+s)
        self.assertGreater(points[-1][0],216)
        self.assertTrue(callable(self.ext.lid_release))

    def test_suspension_and_service(self):
        wheels=self.meta['wheels']
        self.assertEqual(len(wheels),4)
        self.assertEqual(len(set(round(v[0],2) for v in wheels.values())),2)
        self.assertEqual(self.meta['spring_mm'],[-12,12])
        self.assertIn('unconfirmed',self.meta['donor'])
        self.assertIn('disconnect',self.meta['service']['fold'])
        self.assertIn('exterior/keeper-tether',self.d['instances'])
        for name in self.meta['required_native']:
            self.assertIn(name,self.d['required_native'])
        for path in self.meta['source_paths']:
            self.assertTrue((ROOT/path).is_file(),path)

@unittest.skipUnless(importlib.util.find_spec('build123d'),'hosted native dependencies')
class Fixture(unittest.TestCase):
    def test_ribbon_sweep_volume_and_width(self):
        from experiments import mechanical_r2_exterior as e
        points=[[0,0,25],[0,0,0],[20,0,0]]
        s=e.sweep(points,4,16,.2)
        self.assertTrue(s.is_valid)
        self.assertAlmostEqual(s.volume,e.length(points,4)*16*.2,places=4)
        self.assertAlmostEqual(s.bounding_box().size.Y,16,places=4)

    def test_ribbon_keeps_volume_during_draw(self):
        from experiments import mechanical_r2_exterior as e
        r=dict(width_mm=16,thickness_mm=.2,radius_mm=8,total_mm=500)
        base=lambda u:[[140,20,150],[140,20,76],[u,20,76],[u,20,45],[230,20,45],[230,20,-20],[196,20,-20]]
        r['points']=e.fit_path(base,25,8,500,-2)
        d={'exterior':{'routes':{'fpc':r},'lid_release':{'draw_mm':14}}}
        for travel in (0,7,14):
            shape=e.sweep(e.fpc_pose(d,travel),8,16,.2)
            self.assertTrue(shape.is_valid)
            self.assertEqual(len(shape.solids()),1)
            self.assertAlmostEqual(shape.volume,1600,places=3)

    def test_fold_rejects_remote_block(self):
        from experiments import mechanical_r2_exterior as e
        import build123d as b
        a=b.Solid.make_box(1,1,1).translate((0,0,10))
        block=b.Solid.make_box(4,4,4).translate((9,-1,-2))
        r=e.fold_check({'m':a,'b':block},['m'],[],[0,0,0])
        self.assertFalse(r['pass'])
        self.assertTrue(r['collisions'])
