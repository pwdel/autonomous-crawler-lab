"""Check that project production cannot consume an unfrozen or edited input."""
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from experiments.mechanical_r2_subassembly_run import preflight


class Freeze(unittest.TestCase):
    def fixture(self, directory):
        root=Path(directory)
        (root/'research').mkdir()
        (root/'research/registry.json').write_text(json.dumps({'nodes':[{'id':'mechanical-subassemblies-048'}]}))
        (root/'source.py').write_text('value = 1\n')
        cfg={'subassembly_execution':{'status':'frozen','stage_id':'mechanical-subassemblies-048','case':'nominal-selected',
             'commit_required_paths':['protocol.json','source.py','research/registry.json'],
             'source_inputs':[{'path':p,'sha256':hashlib.sha256((root/p).read_bytes()).hexdigest()}
                              for p in ['source.py','research/registry.json']]}}
        (root/'protocol.json').write_text(json.dumps(cfg))
        for args in [('init','-q'),('add','.'),('-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','-qm','Frozen fixture')]:
            subprocess.run(['git','-C',str(root),*args],check=True,capture_output=True)
        return root,cfg

    def test_committed_freeze_and_input_digest(self):
        with TemporaryDirectory() as directory:
            root,_=self.fixture(directory)
            config,snapshot=preflight(root,root/'protocol.json')
            self.assertEqual(config['stage_id'],'mechanical-subassemblies-048')
            self.assertEqual(len(snapshot['commit']),40)
            self.assertEqual(len(snapshot['inputs']),3)

    def test_edited_source_is_rejected(self):
        with TemporaryDirectory() as directory:
            root,_=self.fixture(directory)
            (root/'source.py').write_text('value = 2\n')
            with self.assertRaisesRegex(RuntimeError,'committed preregistration'):
                preflight(root,root/'protocol.json')

    def test_draft_is_rejected_before_native_import(self):
        with TemporaryDirectory() as directory:
            root,cfg=self.fixture(directory)
            cfg['subassembly_execution']['status']='draft'
            (root/'protocol.json').write_text(json.dumps(cfg))
            with self.assertRaisesRegex(ValueError,'frozen'):
                preflight(root,root/'protocol.json')

    def test_committed_wrong_digest_is_rejected(self):
        with TemporaryDirectory() as directory:
            root,cfg=self.fixture(directory)
            cfg['subassembly_execution']['source_inputs'][0]['sha256']='0'*64
            (root/'protocol.json').write_text(json.dumps(cfg))
            subprocess.run(['git','-C',str(root),'add','.'],check=True,capture_output=True)
            subprocess.run(['git','-C',str(root),'-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','-qm','Wrong digest fixture'],check=True,capture_output=True)
            with self.assertRaisesRegex(ValueError,'digest'):
                preflight(root,root/'protocol.json')

class ActualCoverage(unittest.TestCase):
    def fixture(self):
        from experiments import mechanical_r2_cad as cad
        u=cad.station('one','demo')
        cad.add(u,'p',[0,0,0],[1,2,3],reference='R1')
        cad.add(u,'cap',[0,0,3],[1,2,1])
        bom=[dict(reference='R1',quantity=1,mpn='fixture',included_in=None)]
        cfg=dict(stations=['one'],additional_stations=[],required_refs=['R1'])
        units={'one':u}
        return dict(stations=units,crosswalk=cad.crosswalk(bom,units),coverage={'pass':True}),cfg,bom,{}

    def test_runtime_does_not_trust_saved_summary_or_ledger(self):
        from experiments.mechanical_r2_subassembly_run import recompute
        a=self.fixture()
        self.assertTrue(recompute(*a)['pass'])
        del a[0]['stations']['one']
        self.assertFalse(recompute(*a)['pass'])
        del a[0]['crosswalk']['R1']
        check=recompute(*a)
        self.assertFalse(check['pass'])
        self.assertEqual(check['missing_stations'],['one'])
        self.assertEqual(check['absent_references'],['R1'])

    def test_runtime_requires_exact_instance_quantity_and_ledger(self):
        from experiments.mechanical_r2_subassembly_run import recompute
        a=self.fixture()
        a[0]['crosswalk']['R1']['quantity']=2
        self.assertFalse(recompute(*a)['pass'])
        a=self.fixture()
        a[2][0]['quantity']=2
        self.assertFalse(recompute(*a)['pass'])

    def test_runtime_checks_built_instance_names(self):
        from experiments.mechanical_r2_subassembly_run import recompute
        a=self.fixture()
        self.assertTrue(recompute(*a,executed={'one':['p','cap']})['pass'])
        self.assertFalse(recompute(*a,executed={'one':['p']})['pass'])
        self.assertFalse(recompute(*a,executed={})['pass'])

    def test_required_motion_and_bearing_not_optional(self):
        from experiments.mechanical_r2_subassembly_run import recompute
        a=self.fixture()
        a[1]['required_motion']={'one':['lift']}
        self.assertFalse(recompute(*a)['pass'])
        a[1].pop('required_motion')
        a[1]['required_bearings']={'one':['clamped']}
        self.assertFalse(recompute(*a)['pass'])

