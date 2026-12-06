"""Material selection and machining checks use dimensions only."""
from pathlib import Path
import importlib.util
import unittest
from copy import deepcopy
from experiments import mechanical_r2_study as st, mechanical_r2_material_plan as mp
ROOT=Path(__file__).resolve().parents[1]

class Stock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d=st.design(ROOT)
        cls.plan=mp.finished_plan(cls.d['materials'])
        cls.sizes={k:[y-x for x,y in zip(*st.cad.bounds(r))]for k,r in cls.d['instances'].items()}

    def test_all_materials_fit_blanks_and_nominal_parts(self):
        report=mp.audit(self.plan,self.sizes)
        self.assertTrue(report['pass'],report['failures'][:3])
        self.assertEqual(report['cut_count'],211)
        self.assertEqual(report['blank_count'],7)
        self.assertEqual(report['quantity_check'],211)
        self.assertFalse(report['fabrication_ready'])

    def test_three_small_inserts_use_oversized_workholding_coupons(self):
        items=[q for q in self.plan['parts'].values() if q['role']=='board' and q['cut_mm'][1]==2.9]
        self.assertEqual(len(items),3)
        for q in items:
            self.assertGreaterEqual(q['workpiece_mm'][1],8)
            self.assertGreaterEqual(q['workpiece_mm'][0],12)
            self.assertFalse(q['vendor_finished_cut'])
            self.assertIn('fixture',self.plan['processes'][q['process']])

    def test_overlapping_or_missized_stock_fails(self):
        p=deepcopy(self.plan)
        first,second=[k for k,r in p['parts'].items()if r['stock']=='bare-fr4'][:2]
        p['parts'][second]['blank_xy_mm']=p['parts'][first]['blank_xy_mm']
        self.assertFalse(mp.audit(p,self.sizes)['pass'])
        p=deepcopy(self.plan)
        p['parts'][second]['cut_mm']=[1,2,3]
        self.assertFalse(mp.audit(p,self.sizes)['pass'])
        p=deepcopy(self.plan)
        p['stocks']['epoxy-832b']['kit_volume_ml']=.1
        self.assertFalse(mp.audit(p,self.sizes)['pass'])

    @unittest.skipUnless(importlib.util.find_spec('build123d'),'Hosted source-derived splice fixture')
    def test_lap_tin_envelope_has_continuity_and_resin_cover(self):
        for sign in (1,-1):
            # Source-derived 0.5 square stem and 2×7×2 resin fixture at artificial origin.
            box=st.cad.primitive
            joint=box([0,0,0],[2,7,2])
            tail=box([.62,7 if sign==1 else -3,.62],[.76,3,.76])
            stem=box([.75,-4.5 if sign==1 else 2.5,.75],[.5,9,.5])
            mp.thermistor_lap(joint,tail,stem)
            a,b,c=map(st.cad.native,[joint,tail,stem])
            self.assertAlmostEqual(a.volume,21)
            self.assertAlmostEqual(st.cad.intersection(a,b),0)
            self.assertAlmostEqual(st.cad.intersection(b,c),0)
            self.assertAlmostEqual(b.distance_to(c),0)
            self.assertGreater(st.cad.intersection(b,c.translate((.01,0,0))),0)
            self.assertEqual(joint['splice']['overlap_mm'],4.5)
            self.assertEqual(joint['splice']['side_cover_mm'],.5)


    def test_sensor_joint_stops_on_the_removable_cap(self):
        for station,ref in [('battery','TH101'),('battery','TH201'),('PCB8','TH301')]:
            for i in (0,1):
                p=next(v for v in self.d['local']['stations'][station]['bearings'] if v['name']==ref+'-joint'+str(i)+' throat')
                self.assertEqual(p['anchor'],ref+'-cap')

    @unittest.skipUnless(importlib.util.find_spec('build123d'),'Hosted source-derived fixture')
    def test_sensor_cap_nested_in_socket_recess_without_overlap(self):
        # Isolated representative cap and mating pod on a fixture datum.
        rec=self.d['instances']
        origin=rec['PCB8/TH301-cap']['xyz']
        def native(name):
            r=st.moved(rec['PCB8/TH301-'+name],[-x for x in origin])
            return st.cad.native(r)
        cap=native('cap')
        pod=native('pod')
        self.assertAlmostEqual(st.cad.intersection(pod,cap),0)
        for name in ('joint0','joint1'):
            s=native(name)
            self.assertAlmostEqual(st.cad.intersection(s,cap),0)
            self.assertGreater(st.cad.intersection(s.translate((0,-.02,0)),cap),.015)

