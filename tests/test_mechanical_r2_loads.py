"""Source-to-result load transfer for the conditional 1g scenario."""
from copy import deepcopy
from pathlib import Path
import unittest
from experiments import mechanical_r2_loads as loads, mechanical_r2_study as st

ROOT=Path(__file__).resolve().parents[1]
F=[[1.,2.,3.],[4.,5.,6.],[7.,8.,9.]]
M=[[.1,.2,.3],[.4,.5,.6],[.7,.8,.9]]
def reaction(point):
    return dict(xyz_mm=point,force_matrix_n=deepcopy(F),moment_matrix_n_mm=deepcopy(M))

class LoadRecord(unittest.TestCase):
    def setUp(self):
        h=dict(trees={'R':dict(anchor='beam',blocks=[dict(axis=2,sign=-1,low=[3,4,2],high=[5,6,12])])},
               bonds=['resin'],split=dict(sites={'cable':[[2,'split']]},halves=['floor','beam']),
               load_basis={'model':'test'})
        r=dict(shape='cable',spec=dict(start_station='X',end_station='Y',start_dock='sock'))
        self.d=dict(stage='fixture',routing=dict(retention=h,routes={'signal':r}),
                    instances=dict(cable=dict(path=[[[1,2,3],[1,0,0],[11,2,3]]])))
        self.g=dict(frame_reactions={'R':reaction([4,5,2])},
                    terminal_reactions={'cable':dict(A=reaction([1,2,3]),B=reaction([11,2,3]))},
                    split_reactions={'cable':[reaction([3,2,3])]})
        self.case=dict(printed_ligaments={'pass':True},routing=dict(retention={'gravity':self.g,'pass':True}),**{'pass':False})

    def test_coverage_requires_exact_members(self):
        self.assertTrue(loads.coverage(self.d,self.g)['pass'])
        for k in self.g:
            v=deepcopy(self.g);v[k]={}
            self.assertFalse(loads.coverage(self.d,v)['pass'],k)
        self.g['terminal_reactions']['cable'].pop('A')
        self.assertFalse(loads.coverage(self.d,self.g)['pass'])
        self.g['split_reactions']['unknown']=[]
        self.assertTrue(loads.coverage(self.d,self.g)['extra'])

    def test_exterior_point_matters_at_root(self):
        self.g['frame_reactions']['R']['xyz_mm'][2]=12
        self.assertTrue(loads.coverage(self.d,self.g)['misplaced'])

    def test_source_axis_sign_and_terminal_link(self):
        t=loads.targets(self.d)
        self.assertEqual(t['frame_reactions']['R'],dict(xyz_mm=[4,5,2],parent='beam'))
        self.assertEqual(t['terminal_reactions']['cable']['A']['dock'],'sock')
        self.assertEqual(t['terminal_reactions']['cable']['B']['station'],'Y')
        self.assertEqual(t['split_reactions']['cable'][0]['parents'],['floor','beam'])

    def test_nonfinite_or_incomplete_reactions_fail(self):
        rec=self.g['terminal_reactions']['cable']['B']
        for key,bad in [('moment_matrix_n_mm',[[1,2],[3,4]]),('force_matrix_n',[[1,2,3],[1,2,3],[1,float('nan'),3]]),('xyz_mm',[1,float('inf'),0])]:
            old=rec[key];rec[key]=bad
            self.assertFalse(loads.coverage(self.d,self.g)['pass'])
            rec[key]=old

    def test_manifested_loads_include_parent_accounting_and_keep_scenario(self):
        original=deepcopy(self.d)
        full=dict(volume_mm3=500)
        bare=dict(volume_mm3=440)
        r=loads.report(self.d,self.case,{'beam':full},{'beam':bare})
        self.assertEqual(original,self.d)
        self.assertFalse(r['selected_static_pass'])
        self.assertTrue(r['conditional_retention_pass'])
        self.assertFalse(r['physical_validation'])
        self.assertEqual(r['gravity'],self.g)
        self.assertEqual(r['load_basis'],{'model':'test'})
        self.assertEqual(r['source'],'cases/nominal-selected.json')
        self.assertEqual(r['parents']['beam'],dict(fused=full,base=bare))
        self.assertEqual(r['tack_labels'],['resin'])
        self.assertIn('network on',r['reaction_sign'])
        self.assertIn('columns',r['gravity_axes'])
        with self.assertRaises(ValueError):loads.report(self.d,self.case,{'beam':full},{})

    def test_conditional_result_requires_a_verified_material_path(self):
        for q in (None,{'pass':False}):
            self.case.pop('printed_ligaments',None)
            if q is not None:self.case['printed_ligaments']=q
            r=loads.report(self.d,self.case,{'beam':{}},{'beam':{}})
            self.assertTrue(r['coverage']['pass'])
            self.assertFalse(r['conditional_retention_pass'])
            self.assertFalse(r['printed_ligaments_pass'])

    def test_synthetic_unavailable_is_explicit(self):
        self.assertFalse(loads.report({'stage':'synth','routing':{}},{},{},{})['available'])

    def test_covers_each_revised_source_site(self):
        d=st.design(ROOT)
        t=loads.targets(d)
        self.assertEqual(set(t['frame_reactions']),set(d['routing']['retention']['trees']))
        self.assertEqual(set(t['terminal_reactions']),{v['shape']for v in d['routing']['routes'].values()})
        self.assertEqual(len(t['split_reactions']),2)
        for row in t['split_reactions'].values():
            self.assertAlmostEqual(row[0]['xyz_mm'][0],180)
            self.assertAlmostEqual(row[0]['xyz_mm'][2],21.43403325088777)

class LoadDirection(unittest.TestCase):
    def test_synthetic_load_transfer_has_correct_sign_and_origin(self):
        import importlib.util
        if not importlib.util.find_spec('scipy'):self.skipTest('Pinned scientific tools required')
        import numpy as np
        from experiments import mechanical_r2_routing_support as rs
        h=dict(trees={},spans={},bonds=[],split=dict(sites={'split':[[18,'pin']]},
                 radial_gap_mm=.1,halves=['floor','deck']),load_basis={})
        d=dict(stage='fixture',routing=dict(routes={},retention=h),instances={})
        for key,y in [('fixed',4),('split',-4)]:
            path=[[[3,y,2],[1,0,0],[63,y,2]]]
            d['instances'][key]=dict(path=path,od_mm=1.6)
            d['routing']['routes'][key]=dict(shape=key,spec={})
            h['spans'][key]=dict(stiffness_n_mm2=100.,line_mass_g_mm=.006,
                sites=[[0,'A'],*h['split']['sites'].get(key,[]),[60,'B']])
        original=deepcopy(d)
        gravity=rs.displacement(d)
        self.assertEqual(d,original)
        self.assertTrue(loads.coverage(d,gravity)['pass'])
        for key,y in [('fixed',4),('split',-4)]:
            sites=list(gravity['terminal_reactions'][key].values())+gravity['split_reactions'].get(key,[])
            expected_force=60*.006*.00980665*np.eye(3)
            expected_moment=np.cross([33,y,2],expected_force.T).T
            total_force=sum(np.array(v['force_matrix_n']) for v in sites)
            total_moment=sum(np.array(v['moment_matrix_n_mm'])+
                             np.cross(v['xyz_mm'],np.array(v['force_matrix_n']).T).T for v in sites)
            np.testing.assert_allclose(total_force,expected_force,atol=1e-8)
            np.testing.assert_allclose(total_moment,expected_moment,atol=1e-8)


    def test_transfer_includes_force_lever_and_free_couple(self):
        q=reaction([2,0,0])
        q['force_matrix_n']=[[1,0,0],[0,1,0],[0,0,1]]
        q['moment_matrix_n_mm']=[[1,0,0],[0,1,0],[0,0,1]]
        totals=loads.transfer_totals({'frame_reactions':{'R':q}})
        self.assertEqual(totals['all']['force_matrix_n'],q['force_matrix_n'])
        self.assertEqual(totals['all']['moment_matrix_n_mm'],[[1,0,0],[0,1,-2],[0,2,1]])
        self.assertEqual(totals['origin_mm'],[0,0,0])
