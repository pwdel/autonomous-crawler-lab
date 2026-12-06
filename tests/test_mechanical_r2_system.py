import importlib.util
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if importlib.util.find_spec('experiments.mechanical_r2_study'):
    from experiments import mechanical_r2_study as study
else:
    study = None

class Frame(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(study, 'System frame and independent coverage are absent')
        self.d = study.frame_design(ROOT)

    def test_preserves_all_31_cassettes(self):
        d = self.d
        local = study.read(ROOT / study.LOCAL)
        self.assertEqual(set(local['stations']), set(d['placements']))
        for k, station in local['stations'].items():
            for key,p in station['instances'].items():
                new=d['instances'][k+'/'+key]
                if key.startswith(('TH101-tail','TH201-tail','TH301-tail')):
                    self.assertEqual(new['role'],'wire')
                    self.assertIn('branch_details',d)
                    continue
                if new.get('relocation'):
                    self.assertEqual(new['group'],'donor')
                    self.assertEqual(p['reference'],new['reference'])
                    continue
                if '-solder-' in key and p['role']=='solder':
                    self.assertEqual(new['parent'],'MAT046')
                    self.assertTrue(new['source'].startswith('Solder allowance around formed swage'))
                    continue
                self.assertEqual(p['size'], new['size'])
                point=study.transform_point(d,k,p['xyz'])
                if d['layers'][k]==0:
                    point[1]-=p['size'][1];point[2]-=p['size'][2]
                for a,b in zip(new['xyz'],point):self.assertAlmostEqual(a,b)

    def test_inverted_lower_deck_for_pack_exchange(self):
        d=self.d
        pack=d['instances']['battery/BT1']
        self.assertEqual(pack['xyz'][2],34)
        self.assertEqual(study.transform_direction(d,'battery',[1,-1,1]),[1,1,-1])
        self.assertEqual(d['instances']['frame/base']['layer'],-1)
        self.assertEqual(study.cad.bounds(d['instances']['frame/deck-0'])[0][2],2)

    def test_body_clearance_and_wall_allowance(self):
        self.assertEqual(study.installation_gaps(self.d, 3), [])

    def test_station_attachment_engagement(self):
        mounts=self.d['mounts']
        c=Counter(m['station'] for m in mounts)
        for k in self.d['placements']: self.assertEqual(2,c[k])
        for m in mounts:
            self.assertGreaterEqual(m['engagement_mm'],2.4-1e-6)
            self.assertGreater(m['projection_mm'],0)
            for k in ('screw','nut','seat','support'): self.assertIn(m[k],self.d['instances'])

    def test_one_selected_battery_and_independent_orphan_detection(self):
        d=self.d
        rows=study.inventory(d)
        pack=rows['BT1']
        self.assertEqual(pack['mpn'],'GEA352S60X6GT')
        self.assertEqual(pack['quantity'],1)
        del rows['BT1']
        del d['instances']['battery/BT1']
        c=study.coverage(d,rows,d['instances'])
        self.assertIn('BT1',c['missing_rows'])
        self.assertIn('battery/BT1',c['missing_native'])
        self.assertFalse(c['pass'])

    def test_frame_alone_fails_exterior_and_harness_coverage(self):
        d=self.d
        c=study.coverage(d,study.inventory(d),d['instances'])
        for k in ('PV1','AE1','MOD4','MECH1','W1301','W1201'):self.assertIn(k,c['unplaced'])
        self.assertFalse(c['pass'])


class PairChecks(unittest.TestCase):
    def test_sweep_line_matches_exhaustive(self):
        import random,itertools
        from experiments import mechanical_r2_system_cad as nc
        random.seed(87)
        boxes={}
        for i in range(50):
            low=[random.random()*3 for _ in range(3)]
            boxes[str(i)]=[low,[x+random.random() for x in low]]
        expected={frozenset((i,j)) for i,j in itertools.combinations(boxes,2)
                  if study.cad.intersects(boxes[i],boxes[j])}
        self.assertEqual({frozenset(p) for p in nc.candidates(boxes)},expected)

    def test_opening_tolerance_and_unfinished_pockets(self):
        from experiments import mechanical_r2_system_cad as nc
        result=nc.tolerance(study.frame_design(ROOT))
        self.assertFalse(result['pass'])
        self.assertLess(result['raw_min_pocket_af_mm'],5.5)

@unittest.skipUnless(importlib.util.find_spec('build123d'),'Native geometry requires hosted pinned toolchain')
class Native(unittest.TestCase):
    def setUp(self):
        from experiments import mechanical_r2_system_cad as nc
        self.nc=nc

    def test_bounded_pair_allows_only_its_own_volume(self):
        n=self.nc
        p=study.cad.primitive
        shapes={k:study.cad.native(p([x,0,0],[5,5,5])) for k,x in [('a',0),('b',4),('c',8)]}
        r=n.pairs(shapes,[dict(pair=['a','b'],region=p([4,0,0],[.5,5,5]))])
        self.assertFalse(r['pass'])
        self.assertEqual(len(r['collisions']),2)
        self.assertAlmostEqual(r['collisions'][0]['outside_mm3'],12.5)

    def test_mass_tensor_uses_true_solid_centre(self):
        shape=study.cad.native(study.cad.primitive([1,2,3],[2,4,6]))
        r=self.nc.properties(shape)
        self.assertEqual([round(v) for v in r['com_mm']],[2,4,6])
        self.assertAlmostEqual(r['central_inertia_mm5'][0][0],48*52/12)

    def test_motion_detects_mid_travel_barrier(self):
        shapes={k:study.cad.native(study.cad.primitive([0,0,z],[1,1,1])) for k,z in [('a',0),('b',7)]}
        r=self.nc.travel(shapes,['a'],['b'],20)
        self.assertFalse(r['pass'])
        self.assertEqual(r['obstacles'][0]['pair'],['a','b'])

    def test_support_and_seating_from_native_solids(self):
        d={'instances':{},'mounts':[],'contacts':[]}
        p=study.cad.primitive
        u=study.place(d,'upper',p([-5,-5,8],[10,10,3],holes=[[5,5,4.2]]),'tray',0)
        l=study.place(d,'lower',p([-5,-5,0],[10,10,8]),'frame',0)
        study.fasten(d,'s','tray',0,[0,0],8,3,u,l)
        shapes={k:study.cad.native(p) for k,p in d['instances'].items()}
        self.assertTrue(self.nc.pairs(shapes,d['contacts'])['pass'])
        self.assertTrue(self.nc.seats(d,shapes)['pass'])
        shapes['lower']=shapes['lower'].translate((0,0,-.3))
        self.assertFalse(self.nc.seats(d,shapes)['pass'])

    def test_independent_step_identity_and_interference_recheck(self):
        from tempfile import TemporaryDirectory
        import build123d as b
        shapes={k:study.cad.native(study.cad.primitive([x,0,0],[1,1,1])) for k,x in [('a',1),('b',4)]}
        with TemporaryDirectory() as td:
            path=Path(td)/'model.step'
            b.export_step(b.Compound(children=list(shapes.values())),path)
            self.assertTrue(self.nc.reimport(path,shapes,[],[])['pass'])
            shapes['a']=shapes['a'].translate((1,0,0))
            self.assertFalse(self.nc.reimport(path,shapes,[],[])['pass'])


class IndependentPopulation(unittest.TestCase):
    def test_deleting_candidate_expectations_too_does_not_erase_original(self):
        d=study.frame_design(ROOT)
        rows=study.inventory(d)
        rows['U201']['quantity']=99
        rows['J1103']['included_in']=None
        del rows['U101'];del d['instances']['PCB2/U101']
        d['required_refs'].remove('U101')
        d['required_native'].remove('PCB2/U101')
        d['baseline']=[r for r in d['baseline'] if r['reference']!='U101']
        d['local']['crosswalk'].pop('U101')
        check=study.runtime_coverage(ROOT,d,rows,d['instances'])
        self.assertFalse(check['pass'])
        self.assertIn('U101',check['missing_rows'])
        self.assertIn('PCB2/U101',check['missing_native'])
        self.assertIn('U201',check['quantity_errors'])
        self.assertIn('J1103',check['parent_errors'])
class ServiceExports(unittest.TestCase):
    def test_field_files_partition_every_native_key(self):
        from experiments import mechanical_r2_system_cad as nc
        rec={'t':dict(group='PCB8',layer=2),'s':dict(group='hardware',layer=2),
             'c':dict(group='exterior',layer=4,lid_stationary=True,travels_with='GNSS'),
             'p':dict(group='loom',layer=5),'h':dict(group='hardware',layer=3),
             'm':dict(group='vehicle',layer=-1),'a':dict(group='loom',layer=5),'r':dict(group='ESC',layer=0)}
        d=dict(instances=rec,mounts=[dict(station='PCB8',screw='s')],
               routing=dict(pack_removed=['p'],receiver_removed=['r']))
        groups=nc.file_groups(d)
        self.assertEqual(groups['PCB8'],['s','t'])
        self.assertEqual(groups['GNSS'],['c'])
        self.assertEqual(groups['battery'],['p'])
        self.assertEqual(groups['roof'],['h'])
        self.assertEqual(groups['receiver'],['r'])
        self.assertEqual(groups['chassis'],['m'])
        self.assertEqual(groups['interconnect'],['a'])

    def test_drawings_dimension_projected_axes(self):
        from experiments import mechanical_r2_system_cad as nc
        part=dict(id='k',role='board',vertices=[[0,0,0],[10,0,0],[0,3,1]],triangles=[[0,1,2]])
        out=dict(nc.drawings([part],'A'))
        for key,val in [('plan','3.00 mm'),('elevation','1.00 mm')]:
            self.assertIn('id="dimensions"',out[key])
            self.assertIn('10.00 mm',out[key])
            self.assertIn(val,out[key])

    @unittest.skipUnless(importlib.util.find_spec('build123d'),'Pinned CAD required')
    def test_export_fresh_root_and_reimport_on_artificial_parts(self):
        import json,tempfile
        from experiments import mechanical_r2_system_cad as nc
        d=dict(stage='synthetic',instances={},inventory={},mounts=[],routing={},exterior={},contacts=[],
               local={'stations':{}},shell_mm=[8,8,8],chassis_origin_mm=[0,0,0],required_refs=[],placements={})
        for i,(group,role) in enumerate([('PCB1','printed'),('loom','board')]):
            study.place(d,'artificial/'+role,study.cad.primitive([i*4,0,0],[2,2,2]),group,2,role,source='fixture')
        def canonical(v):return json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False)
        frozen=canonical(d)
        shapes={k:study.cad.native(p)for k,p in d['instances'].items()}
        self.assertEqual(canonical(d),frozen)
        cases={'nominal-selected':{'pass':True,'pairs':nc.pairs(shapes,[])},'service-extraction':{'pass':False,'checks':[]}}
        r=dict(design=d,shapes=shapes,cases=cases,extra={})
        with tempfile.TemporaryDirectory() as td:
            target=Path(td)/'out'
            report=nc.export_system(r,target)
            self.assertEqual(canonical(d),frozen)
            self.assertEqual(canonical(r['design']),frozen)
            self.assertEqual(canonical(json.loads((target/'design.json').read_text())),frozen)
            self.assertFalse(json.loads((target/'wire-loads.json').read_text())['available'])
            self.assertTrue(report['selected_static_pass'])
            self.assertFalse(report['fitted_screen_pass'])
            for name in ['assembly.step.gz','assembly.glb','all-plan.svg.gz','units/PCB1.step.gz','parts/artificial--printed.stl']:
                self.assertGreater((target/name).stat().st_size,0)
            volumes=json.loads((target/'native-properties.json').read_text())['instances']
            self.assertAlmostEqual(volumes['artificial/board']['volume_mm3'],8)
            with self.assertRaises(FileExistsError):nc.export_system(r,target)
            self.assertEqual(canonical(r['design']),frozen)

class NewSheetStock(unittest.TestCase):
    def test_cut_quantity_is_separate_from_sheet_purchase(self):
        d=study.frame_design(ROOT)
        rows=study.inventory(d)
        for ref,n,size,baseline in [('MECH9',1,[80,29,.5],'201-2-300'),('MECH10',3,[80,5,.5],'C110-0.5x5x80')]:
            r=rows[ref]
            self.assertEqual(r['baseline_mpn'],baseline)
            self.assertEqual(r['quantity'],n)
            self.assertEqual(r['procurement_quantity'],1)
            self.assertEqual(r['procurement_unit'],'sheet')
            self.assertEqual(r['cut_mm'],size)
            self.assertEqual(r['blank_mm'][2],size[2])
            self.assertGreater(r['blank_mm'][1],n*size[1])
            for key in r['instances']:
                part=d['instances'][key]
                self.assertEqual(part['size'],size)
                self.assertEqual(part['cut_id'],r['cut_id'])
            self.assertTrue(r['vendor_url'])
            self.assertTrue(r['manual_url'])
            self.assertFalse(r['physical_qualification'])
