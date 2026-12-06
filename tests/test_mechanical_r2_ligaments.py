"""Minimum material path between an integral printed root and its wire eye."""
import importlib.util
import unittest
from copy import deepcopy
from experiments import mechanical_r2_ligaments as lg

SCI=importlib.util.find_spec('scipy') is not None
NATIVE=importlib.util.find_spec('build123d') is not None

def fixture():
    # A rectangular post rises from z0. Its cable passes through at z15.
    path=[[[-3,0,15],[1,0,0],[3,0,15]]]
    parts={'wire':dict(path=path,od_mm=1.6),'tack':dict(od_mm=1.76)}
    root=dict(low=[-2,-2,0],high=[2,2,20],axis=2,sign=-1,id='R',base='base')
    seat=dict(wire='wire',at=3.,bond='tack')
    tree=dict(id='R',anchor='base',blocks=[root],bores=[dict(diameter_mm=1.76,wire='wire',section=0,source_segment=path[0],extent=[])],wire_seats=[seat])
    return tree,parts

@unittest.skipUnless(SCI,'Pinned numerical tools required')
class Ligament(unittest.TestCase):
    def test_wide_core_reaches_eye(self):
        tree,p=fixture()
        initial=deepcopy(tree)
        v=lg.check(tree,p)
        self.assertTrue(v['pass'],v)
        self.assertEqual(v['diameter_mm'],.5)
        self.assertEqual(tree,initial)
        self.assertTrue(v['sites']['tack']['pass'])
        self.assertEqual(v['sites']['tack']['root_mm'][2],0.)

    def test_hairline_and_severed_post_fail(self):
        tree,p=fixture()
        # A transverse Ø3.8 bore leaves two 0.1 mm films at z8.
        tree['bores'].append(dict(source_segment=[[-3,0,8],[1,0,0],[3,0,8]],diameter_mm=3.8))
        for d in [3.8,4.1]:
            tree['bores'][-1]['diameter_mm']=d
            self.assertFalse(lg.check(tree,p)['pass'])
        tree['bores'][-1]['diameter_mm']=2.
        self.assertTrue(lg.check(tree,p)['pass'])

    def test_joint_crossing_only_on_a_line_is_not_a_core(self):
        tree,p=fixture()
        tree['blocks'][0]['high'][2]=12
        tree['blocks'].append(dict(low=[-2,-2,12],high=[2,2,20]))
        self.assertTrue(lg.check(tree,p)['pass'])
        tree['blocks'][1]['low'][2]+=.005
        self.assertFalse(lg.check(tree,p)['pass'])

    def test_arc_closest_point_at_ends_and_middle(self):
        import numpy as np
        from experiments.mechanical_r2_routing import arc
        s=arc([[0,0,0],[1,0,0],[10,10,0]])
        pts=np.array([[-1,0,0],[10,11,0],[*s['mid'][:2],2.]])
        np.testing.assert_allclose(lg.distances(pts,s),[1,1,2],atol=1e-10)

    @unittest.skipUnless(NATIVE,'Pinned CAD toolchain required')
    def test_roots_need_actual_material_beneath_them(self):
        from experiments import mechanical_r2_cad as cad
        tree,p=fixture()
        post=cad.native(cad.primitive([-2,-2,0],[4,4,20]))
        base=cad.native(cad.primitive([-4,-4,-2],[8,8,2]))
        r=lg.check(tree,p)
        self.assertTrue(lg.root_check(r,post,base)['pass'])
        self.assertFalse(lg.root_check(r,post,base.translate((0,0,-.05)))['pass'])


    def test_each_source_branch_has_a_neck_to_each_eye(self):
        from experiments import mechanical_r2_study as st
        from pathlib import Path
        # Pure local branch dimensions only. No installed scene or solver.
        d=st.design(Path(__file__).resolve().parents[1])
        failed={}
        for k,v in d['routing']['retention']['trees'].items():
            row=lg.check(v,d['instances'])
            if not row['pass']:failed[k]=[name for name,q in row['sites'].items()if not q['pass']]
        self.maxDiff=None
        self.assertFalse(failed,failed)

    @unittest.skipUnless(NATIVE,'Pinned CAD toolchain required')
    def test_root_may_use_another_site_within_the_same_connected_core(self):
        from experiments import mechanical_r2_cad as cad
        tree,p=fixture()
        shape=cad.native(cad.primitive([.1,-4,-2],[4,8,2]))
        shape.retention_base=shape
        shape.retention_ribs={'R':cad.native(cad.primitive([-2,-2,0],[4,4,20]))}
        outcome=lg.one(tree,p,shape)
        self.assertTrue(outcome['pass'])
        self.assertGreaterEqual(outcome['sites']['tack']['root_mm'][0],.35)
        self.assertGreater(outcome['root_witness']['roots'][0]['tested'],1)

@unittest.skipUnless(SCI,'Pinned numerical tools required')
class SleeveCertificate(unittest.TestCase):
    def test_large_radius_feature_and_thin_slot(self):
        import math
        tree,p=fixture()
        R=5155.
        path=[[[ -3.,0.,15.],[1.,0.,0.],[-3+R*math.sin(6/R),2*R*math.sin(3/R)**2,15.]]]
        p['wire']['path']=path
        tree['bores'][0].update(wire='wire',section=0,extent=[],source_segment=path[0])
        seat=tree['wire_seats'][0]
        result=lg.shell_certificate(tree,seat,p)
        self.assertTrue(result['pass'],result)
        # Poke a narrow bore through the sleeve, away from the central section.
        section=[[-.47,1.21,14.5],[0,0,1],[-.47,1.21,16.5]]
        tree['bores'].append(dict(wire='other',section=0,source_segment=section,diameter_mm=.10))
        self.assertFalse(lg.shell_certificate(tree,seat,p)['pass'])

    def test_missing_or_oversized_local_bore_fails(self):
        tree,p=fixture();seat=tree['wire_seats'][0]
        self.assertTrue(lg.shell_certificate(tree,seat,p)['pass'])
        tree['bores'][0]['diameter_mm']+=.01
        self.assertFalse(lg.shell_certificate(tree,seat,p)['pass'])
        tree['bores']=[]
        self.assertFalse(lg.shell_certificate(tree,seat,p)['pass'])

    def test_undersized_stock_fails(self):
        tree,p=fixture()
        tree['blocks'][0]['high'][1]=1.35
        self.assertFalse(lg.shell_certificate(tree,tree['wire_seats'][0],p)['pass'])

    def test_all_individual_source_sleeves(self):
        from experiments import mechanical_r2_study as st
        from pathlib import Path
        d=st.design(Path(__file__).resolve().parents[1])
        bad={}
        for tree in d['routing']['retention']['trees'].values():
            for seat in tree['wire_seats']:
                result=lg.shell_certificate(tree,seat,d['instances'])
                if not result['pass']:bad[seat['bond']]=result
        self.maxDiff=None
        self.assertFalse(bad,bad)
