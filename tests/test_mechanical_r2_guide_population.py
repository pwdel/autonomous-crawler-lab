"""Independent source checks for integral harness guides and their tacks."""
from pathlib import Path
import unittest
import math
from copy import deepcopy
from experiments import mechanical_r2_population as pop
from experiments import mechanical_r2_features as ft
from experiments import mechanical_r2_study as st

ROOT=Path(__file__).resolve().parents[1]

class GuidePopulation(unittest.TestCase):
    def setUp(self):
        block=dict(id='retainer/9',base='rail',tree='retainer/9',low=[1,2,3],high=[5,6,12],axis=2,sign=1)
        self.plan=dict(blocks=[block],sites={'harness/A':[[24.5,'retainer/9']]})
        self.tree=dict(id='retainer/9',blocks=[deepcopy(block)],anchor='rail',wire_seats=[dict(wire='harness/A',at=24.5,bond='tack/A-0',branch='retainer/9')])
        self.parts=dict(rail={'integral_guides':[self.tree]},**{'tack/A-0':dict(kind='tack',role='adhesive',wire='harness/A',retainer='retainer/9'),'harness/A':{}})

    def test_sourced_sites_determine_kit_and_member_population(self):
        r=pop.tack_row(self.plan)
        self.assertEqual(r['mpn'],'301/8OZ')
        self.assertEqual(r['instances'],['tack/A-0'])
        self.assertEqual(r['quantity'],1)
        self.assertEqual(r['procurement_quantity'],1)
        self.assertEqual(r['procurement_unit'],'8 oz two-component kit')

    def test_missing_misplaced_or_duplicate_guide(self):
        def check():return pop.guide_errors(self.plan,self.parts,self.parts)
        self.assertEqual(check(),[])
        self.parts['rail']['integral_guides']=[]
        self.assertTrue(check())
        self.parts['rail']['integral_guides']=[self.tree,self.tree]
        self.assertTrue(check())
        self.parts['rail']['integral_guides']=[self.tree]
        self.tree['blocks'][0]['low'][0]+=1
        self.assertTrue(check())

    def test_missing_seat_and_misassociated_tack(self):
        def check():return pop.guide_errors(self.plan,self.parts,self.parts)
        self.parts['tack/A-0']['wire']='harness/B'
        self.assertTrue(check())
        self.parts['tack/A-0']['wire']='harness/A'
        self.tree['wire_seats']=[]
        self.assertTrue(check())

    def test_native_parent_must_have_all_features(self):
        class Parent:pass
        p=Parent()
        native=dict(self.parts,rail=p)
        self.assertTrue(pop.guide_errors(self.plan,self.parts,native))
        p.retention_ribs={'retainer/9':object()}
        self.assertEqual(pop.guide_errors(self.plan,self.parts,native),[])

    def test_guide_is_dimensioned_relative_to_printed_parent(self):
        s=st.cad.primitive([1,1,2],[3,4,5])
        s.update(self.parts['rail'])
        r=next(v for v in ft.features(s)['features'] if v['id']=='retainer/9')
        self.assertEqual(r['xyz_mm'],[0,1,1])
        self.assertEqual(r['size_mm'],[4,4,9])
        self.assertEqual(r['operation'],'union')


    def test_bore_has_centerline_endpoints_and_tangent_in_print_datum(self):
        p=st.cad.primitive([1,2,3],[3,3,3])
        p.update(self.parts['rail'])
        self.tree['bores']=[dict(diameter_mm=2,source_segment=[[3,0,9],[0,1,0],[3,8,9]],extent=[2,6])]
        r=next(v for v in ft.features(p)['features'] if v['id']=='retainer/9.B1.1')
        self.assertEqual(r['xyz_mm'],[2,0,6])
        self.assertEqual(r['end_mm'],[2,4,6])
        self.assertEqual(r['tangent'],[0,1,0])
        self.assertEqual(r['length_mm'],4)
        self.assertEqual(r['diameter_mm'],2)

class IntegratedGuidePopulation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.d=st.design(ROOT)

    def test_erasing_tack_purchase_and_all_candidate_records_still_fails(self):
        d=deepcopy(self.d)
        row=d['inventory'].pop(pop.TACK)
        for key in row['instances']:del d['instances'][key]
        d['routing'].pop('retention')
        for v in d['instances'].values():v.pop('integral_guides',None)
        d['required_native']=list(d['instances'])
        d['required_refs']=list(d['inventory'])
        r=st.runtime_coverage(ROOT,d,d['inventory'],d['instances'])
        self.assertFalse(r['pass'])
        failures=r['functional_errors']
        self.assertTrue(any(v.get('ref')==pop.TACK for v in failures))
        self.assertTrue(any(v.get('error')=='missing_integral_guide'for v in failures))

    def test_all_guide_stock_members_and_features_present(self):
        d=self.d
        self.assertTrue(d['descriptor_coverage']['pass'])
        plan=pop.read(ROOT/pop.GUIDES)
        self.assertIn(pop.GUIDES,d['source_paths'])
        self.assertEqual(pop.guide_errors(plan,d['instances'],d['instances']),[])
        self.assertEqual(sorted(d['inventory'][pop.TACK]['instances']),sorted(pop.tack_row(plan)['instances']))

    def test_sourced_bore_extent_and_membership(self):
        parts=deepcopy(self.d['instances'])
        plan=pop.read(ROOT/pop.GUIDES)
        tree=next(v for parent in parts.values() for v in parent.get('integral_guides',[]) if any(b['extent'] for b in v['bores']))
        bore=next(b for b in tree['bores'] if b['extent'])
        for key in ('extent','wire','diameter_mm','section','source_segment'):
            with self.subTest(key=key):
                old=bore.pop(key)
                self.assertTrue(pop.guide_errors(plan,parts,parts))
                bore[key]=old
        tree['bores'].pop()
        self.assertTrue(pop.guide_errors(plan,parts,parts))

    def test_print_feature_links_to_exact_wire_and_arc(self):
        parts=self.d['instances']
        p=next(q for q in parts.values()if q.get('integral_guides'))
        tree=p['integral_guides'][0]
        bore=tree['bores'][0]
        key=tree['id']+'.B1.1'
        row=next(r for r in ft.features(p)['features'] if r['id']==key)
        self.assertEqual((row['wire'],row['section'],row['extent_mm']),
                         (bore['wire'],bore['section'],bore['extent']))

    def test_prepared_tree_equals_all_preserved_canonical_inputs(self):
        from tests.test_mechanical_r2_frozen_bores import FREEZE,project_legacy,successor
        old=project_legacy(pop.read(ROOT/FREEZE))
        check=successor(ROOT,old,self.d,'mechanical-checkpointed-system-056')
        self.assertTrue(check['pass'],check)

    def test_input_has_only_the_five_canonical_fields(self):
        for tree in self.d['routing']['retention']['trees'].values():
            for bore in tree['bores']:
                self.assertEqual(set(bore),{'section','extent','wire','source_segment','diameter_mm'})

    def test_execution_copy_must_match_printed_parent(self):
        d=deepcopy(self.d)
        trees=deepcopy(d['routing']['retention']['trees'])
        d['routing']['retention']['trees']=trees
        first=next(iter(trees.values()))['bores'][0]
        first['diameter_mm']=math.nextafter(first['diameter_mm'],math.inf)
        failures=pop.functional_errors(ROOT,d,d['inventory'],d['instances'])
        self.assertIn('wrong_execution_tree',[e.get('error')for e in failures])

    def test_compensating_change_to_wire_and_bore_is_detected(self):
        d=deepcopy(self.d)
        tree=next(iter(d['routing']['retention']['trees'].values()))
        bore=tree['bores'][0]
        v=d['instances'][bore['wire']]['path'][bore['section']][0]
        v[0]=math.nextafter(v[0],math.inf)
        bore['source_segment'][0][0]=v[0]
        failures=pop.functional_errors(ROOT,d,d['inventory'],d['instances'])
        self.assertIn('wrong_guide_wire_source',[e.get('error')for e in failures])

    def test_coordinated_wire_and_bore_diameter_change_fails(self):
        import json
        d=json.loads(json.dumps(self.d))
        part=d['instances']['harness/cut-001']
        od=math.nextafter(part['od_mm'],math.inf)
        part['od_mm']=od
        d['routing']['routes'][part['segment_id']]['spec']['od_mm']=od
        plan=pop.read(ROOT/pop.GUIDES)
        trees=list(d['routing']['retention']['trees'].values())
        trees.extend(t for p in d['instances'].values()for t in p.get('integral_guides',[]))
        n=0
        for t in trees:
            for b,src in zip(t['bores'],plan['bores'][t['id']],strict=True):
                if b['wire']=='harness/cut-001':
                    size=od+2*src[2]
                    n+=int(b['diameter_mm']!=size)
                    b['diameter_mm']=size
        self.assertEqual(n,16)
        v=st.runtime_coverage(ROOT,d,d['inventory'],d['instances'])
        self.assertFalse(v['pass'])
        self.assertIn(dict(error='wrong_wire_diameter',wire='harness/cut-001'),v['functional_errors'])

    def test_all_round_wire_diameters_and_route_specs_bound(self):
        d=deepcopy(self.d)
        self.assertIn(pop.WIRE_SOURCE,d['source_paths'])
        parts=[p for p in d['instances'].values()if p['kind']=='routing']
        self.assertEqual(len(parts),176)
        for p in parts:p['od_mm']=math.nextafter(p['od_mm'],0)
        bad=pop.wire_diameters(ROOT,d)
        self.assertEqual({r['wire']for r in bad},{p['id']for p in parts})
        d=deepcopy(self.d)
        route=next(iter(d['routing']['routes'].values()))
        route['spec']['od_mm']=math.nextafter(route['spec']['od_mm'],0)
        self.assertEqual(pop.wire_diameters(ROOT,d),[dict(error='wrong_wire_diameter',wire=route['shape'])])

    def test_unavailable_or_altered_reference_rejected(self):
        from unittest.mock import patch
        for error in (FileNotFoundError,PermissionError):
            with patch.object(Path,'read_bytes',side_effect=error):
                self.assertEqual(pop.wire_diameters(ROOT,self.d)[0]['error'],'invalid_wire_source')
        data=(ROOT/pop.WIRE_SOURCE).read_bytes()
        for raw in (b'{}',b'bad',data+b' '):
            with patch.object(Path,'read_bytes',return_value=raw):
                self.assertEqual(pop.wire_diameters(ROOT,self.d)[0]['error'],'invalid_wire_source')

class CanonicalBoreTests(unittest.TestCase):
    def test_one_ulp_or_malformed_input_fails(self):
        branch=dict(id='R',tree='R',base='P',low=[1.,2.,3.])
        src=[[1.,2.,3.],[1.,0.,0.],[11.,2.,3.]]
        plan=dict(blocks=[branch],sites={},bores={'R':[['W',0,.125,2.,6.]]})
        valid=dict(wire='W',section=0,extent=[2.,6.],source_segment=src,diameter_mm=1.75)
        tree=dict(id='R',blocks=[deepcopy(branch)],anchor='P',wire_seats=[],bores=[deepcopy(valid)])
        parts=dict(P=dict(integral_guides=[tree]),W=dict(path=[src],od_mm=1.5))
        check=lambda:pop.guide_errors(plan,parts,parts)
        self.assertEqual(check(),[])
        for field,v in (('section',False),('section',0.),('section',1),('wire','wrong'),
                        ('diameter_mm',math.nextafter(1.75,2)),('diameter_mm',math.nan),
                        ('extent',[2.,math.nextafter(6.,7)]),('extent',[2.,6.1]),
                        ('source_segment',[[math.nextafter(1.,2),2.,3.],*src[1:]]),
                        ('source_segment',[src[0],[1.,-0.,0.],src[2]]),
                        ('source_segment',[src[0],[True,0.,0.],src[2]]),
                        ('path',[src])):
            with self.subTest(field=field,value=v):
                tree['bores']=[{**valid,field:v}]
                self.assertEqual([v['error'] for v in check()],['wrong_bore_schedule'])
        tree['bores']=[valid]
        tree['blocks'][0]['low'][2]=math.nextafter(3.,4)
        self.assertEqual([v['error']for v in check()],['wrong_integral_guide'])
