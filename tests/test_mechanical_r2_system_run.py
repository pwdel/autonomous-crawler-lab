"""Synthetic boundaries for the registered system production runner."""
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import os
from contextlib import contextmanager

try:
    from experiments import mechanical_r2_system_run as runner
except ImportError:
    runner=None

class Freeze(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(runner, "Integrated production guard is absent")

    def fixture(self, directory):
        root=Path(directory)
        (root/'research').mkdir()
        stage='mechanical-system-cad-052'
        (root/'research/registry.json').write_text(json.dumps({'nodes':[{'id':stage,'status':'planned'}]}))
        (root/'source.py').write_text('value=1\n')
        (root/'design.json').write_text(json.dumps({'stage':stage,'source_paths':['source.py'],'cases':runner.CASES,'inventory':{},'instances':{},'fixture_bool':False,'exterior':{'panel_spec':{'path':'panel.step'}}}))
        paths=['protocol.json','source.py','design.json',*sorted(runner.MANDATORY),'panel.step']
        for p in paths:
            target=root/p
            if p!='protocol.json' and not target.exists():
                target.parent.mkdir(parents=True,exist_ok=True);target.write_text('fixture input\n')
        config=dict(status='frozen',stage_id=stage,run_id='052-run-01',placement_freeze_path='design.json',
                    cases=runner.CASES.copy(),expected_tools={'python':'fixture','build123d':'fixture','cadquery-ocp-novtk':'fixture','numpy':'fixture','scipy':'fixture'},commit_required_paths=paths,
                    source_inputs=[{'path':p,'sha256':hashlib.sha256((root/p).read_bytes()).hexdigest()} for p in paths if p!='protocol.json'])
        (root/'protocol.json').write_text(json.dumps({'system_execution':config}))
        self.commit(root,initial=True)
        return root,config

    def commit(self,root,initial=False):
        if initial:subprocess.run(['git','-C',str(root),'init','-q'],check=True,capture_output=True)
        for args in [('add','.'),('-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','-qm','Frozen fixture')]:
            subprocess.run(['git','-C',str(root),*args],check=True,capture_output=True)

    def amend(self,root,config):
        config['source_inputs']=[dict(path=p,sha256=hashlib.sha256((root/p).read_bytes()).hexdigest()) for p in config['commit_required_paths'] if p!='protocol.json']
        (root/'protocol.json').write_text(json.dumps({'system_execution':config}))
        self.commit(root)

    def test_valid_committed_freeze(self):
        with TemporaryDirectory() as td:
            root,_=self.fixture(td)
            c,s,d=runner.preflight(root,root/'protocol.json')
            self.assertEqual(c['stage_id'],d['stage'])
            self.assertEqual(len(s['inputs']),len(runner.MANDATORY)+4)

    def test_edited_source_rejected(self):
        with TemporaryDirectory() as td:
            root,_=self.fixture(td)
            (root/'source.py').write_text('value=2\n')
            with self.assertRaisesRegex(RuntimeError,'committed preregistration'):runner.preflight(root,root/'protocol.json')

    def test_unfrozen_rejected(self):
        with TemporaryDirectory() as td:
            root,c=self.fixture(td)
            c['status']='draft';self.amend(root,c)
            with self.assertRaisesRegex(ValueError,'frozen'):runner.preflight(root,root/'protocol.json')

    def test_unlisted_design_dependency_rejected(self):
        with TemporaryDirectory() as td:
            root,c=self.fixture(td)
            d=json.loads((root/'design.json').read_text());d['source_paths'].append('unfrozen.step')
            (root/'design.json').write_text(json.dumps(d));self.amend(root,c)
            with self.assertRaisesRegex(ValueError,'dependency'):runner.preflight(root,root/'protocol.json')

    def test_mismatched_stage_or_case_rejected(self):
        for field,value in [('stage','other'),('cases',['other'])]:
            with self.subTest(field=field),TemporaryDirectory() as td:
                root,c=self.fixture(td)
                d=json.loads((root/'design.json').read_text());d[field]=value
                (root/'design.json').write_text(json.dumps(d));self.amend(root,c)
                with self.assertRaisesRegex(ValueError,'stage|case'):runner.preflight(root,root/'protocol.json')

    def test_terminal_stage_cannot_execute(self):
        with TemporaryDirectory() as td:
            root,c=self.fixture(td)
            r=json.loads((root/'research/registry.json').read_text());r['nodes'][0]['status']='completed'
            (root/'research/registry.json').write_text(json.dumps(r));self.amend(root,c)
            with self.assertRaisesRegex(ValueError,'planned'):runner.preflight(root,root/'protocol.json')

    def test_duplicate_inputs_rejected(self):
        with TemporaryDirectory() as td:
            root,c=self.fixture(td);c['commit_required_paths'].append('source.py');self.amend(root,c)
            with self.assertRaisesRegex(ValueError,'once'):runner.preflight(root,root/'protocol.json')

    def test_existing_output_rejected_before_preflight(self):
        with TemporaryDirectory() as td:
            with self.assertRaises(FileExistsError):runner.run(Path(td),Path(td)/'absent.json')


class NewSourceClosure(unittest.TestCase):
    fixture=Freeze.fixture
    commit=Freeze.commit
    amend=Freeze.amend
    def test_new_execution_modules_cannot_be_omitted(self):
        for module in ('population','routing_support','loads','ligaments','boolean'):
            with self.subTest(module=module),TemporaryDirectory() as td:
                root,c=self.fixture(td)
                name='experiments/mechanical_r2_'+module+'.py'
                target=root/name;target.parent.mkdir(exist_ok=True);target.write_text('new execution source\n')
                if name in c['commit_required_paths']:c['commit_required_paths'].remove(name)
                self.amend(root,c)
                with self.assertRaisesRegex(ValueError,'mandatory'):runner.preflight(root,root/'protocol.json')

    def test_direct_data_cannot_be_removed_from_both_source_lists(self):
        for name in ('results/junction-carrier/run-05/harness/wire-cut-list.csv',
                     'configs/mechanical-r2/routing-paths.json',
                     'configs/mechanical-r2/system-placement-053-freeze.json'):
            with self.subTest(path=name),TemporaryDirectory() as td:
                self.assertIn(name,runner.MANDATORY)
                root,c=self.fixture(td)
                d=json.loads((root/'design.json').read_text())
                d['source_paths']=[v for v in d['source_paths'] if v!=name]
                (root/'design.json').write_text(json.dumps(d))
                c['commit_required_paths'].remove(name)
                self.amend(root,c)
                with self.assertRaisesRegex(ValueError,'mandatory'):
                    runner.preflight(root,root/'protocol.json')

class Orchestration(unittest.TestCase):
    fixture=Freeze.fixture
    commit=Freeze.commit
    amend=Freeze.amend
    @contextmanager
    def executing(self,td):
        root,c=self.fixture(td)
        old=Path.cwd();os.chdir(root)
        try:
            with patch.object(runner,'ROOT',root), patch.object(runner.platform,'python_version',return_value='fixture'),patch.object(runner.importlib.metadata,'version',return_value='fixture'):
                yield root,c
        finally:os.chdir(old)

    def test_existing_start_is_never_overwritten(self):
        with TemporaryDirectory() as td,self.executing(td) as (root,c):
            start=root/'.tools/mechanical-r2-runner/052-run-01-start.json';start.parent.mkdir(parents=True);start.write_text('prior interrupted start')
            with patch('experiments.mechanical_r2_study.runtime_coverage',return_value={'pass':True}),patch('experiments.mechanical_r2_study.build_system',side_effect=RuntimeError('should not build')) as build:
                with self.assertRaises(FileExistsError):runner.run(root/'052-run-01',root/'protocol.json')
                build.assert_not_called()
            self.assertEqual(start.read_text(),'prior interrupted start')

    def test_wrong_cwd_rejected_before_start(self):
        with TemporaryDirectory() as td:
            root,c=self.fixture(td)
            with patch.object(runner,'ROOT',root),patch.object(runner.platform,'python_version',return_value='fixture'),patch.object(runner.importlib.metadata,'version',return_value='fixture'):
                with self.assertRaisesRegex(ValueError,'working directory'):runner.run(root/'052-run-01',root/'protocol.json')
            self.assertFalse((root/'.tools').exists())

    def test_omitted_registry_does_not_accept_dirty_planned_state(self):
        with TemporaryDirectory() as td:
            root,c=self.fixture(td)
            c['commit_required_paths'].remove('research/registry.json');self.amend(root,c)
            with self.assertRaisesRegex(ValueError,'mandatory'):runner.preflight(root,root/'protocol.json')

    def test_declared_case_omission_is_rejected(self):
        with TemporaryDirectory() as td:
            root,c=self.fixture(td)
            d=json.loads((root/'design.json').read_text());d['cases']=[];c['cases']=[]
            (root/'design.json').write_text(json.dumps(d));self.amend(root,c)
            with self.assertRaisesRegex(ValueError,'case'):runner.preflight(root,root/'protocol.json')

    def test_duplicate_descriptor_dependencies_rejected(self):
        with TemporaryDirectory() as td:
            root,c=self.fixture(td)
            d=json.loads((root/'design.json').read_text());d['source_paths'].append('source.py')
            (root/'design.json').write_text(json.dumps(d));self.amend(root,c)
            with self.assertRaisesRegex(ValueError,'once'):runner.preflight(root,root/'protocol.json')



class Pipeline(unittest.TestCase):
    fixture=Freeze.fixture
    commit=Freeze.commit
    amend=Freeze.amend
    executing=Orchestration.executing

    def invoke(self,root,c,*,coverage=(True,True),mutation=None,export_error=False,build_error=False):
        calls=[];built={};audit_count=0
        def audit(r,d,rows,shapes):
            nonlocal audit_count
            calls.append(('coverage',shapes));value=coverage[audit_count];audit_count+=1
            if mutation=='mutated-descriptor' and audit_count==1:d['instances']['injected']='audit changed input'
            if mutation=='mutated-native' and audit_count==2:d['instances']['injected']='native audit changed input'
            return {'pass':value}
        def build(d):
            calls.append(('build',d))
            if build_error:raise RuntimeError('synthetic build failure')
            built.update(design=d,shapes={'actual-native':'shape-token'},cases={k:{'pass':k in ('nominal-selected','service-extraction')} for k in runner.CASES})
            built['cases']['nominal-selected']['native_pairs']=[{'pair':[('part',0),('other',1)],'counts':{1:2}}]
            if mutation=='missing-built':built['cases'].pop('larger-pack-adverse')
            if mutation=='extra-built':built['cases']['extra']={'pass':True}
            if mutation=='mutated-input':d['instances']['injected']='not frozen'
            return built
        def export(result,path):
            calls.append(('export',path));path.mkdir()
            if mutation=='mutated-export':result['design']['instances']['injected']='export changed input'
            (path/'partial.txt').write_text('preserve partial export')
            if export_error:raise RuntimeError('synthetic export failure')
            # Reimport can change the nominal verdict during actual export.
            result['cases']['nominal-selected'].update({'pass':False,'reimport':{'pass':False}})
            report=dict(stage=c['stage_id'],cases={k:{'pass':v['pass']} for k,v in result['cases'].items()},
                        selected_static_pass=False,wired_service_pass=True,fitted_screen_pass=False,
                        physical_acceptance=False,charging_enabled=False,pack_count=1,fixture_json_types={1:('id',2)})
            if mutation=='bad-report':report['cases']['nominal-selected']['pass']=True
            if mutation=='missing-reported':report['cases'].pop('commercial-comparator')
            if mutation=='case-pass-type':report['cases']['nominal-selected']['pass']=0
            if mutation=='summary-type':report['selected_static_pass']=0
            for k,v in result['cases'].items():
                p=path/'cases'/(k+'.json');p.parent.mkdir(exist_ok=True)
                if mutation=='missing-file' and k=='commercial-comparator':continue
                p.write_text(json.dumps(dict(v,**{'pass':0}) if mutation=='persisted-case-type' and k=='nominal-selected' else v))
            for name,value in {'design.json':result['design'],'inventory.json':result['design']['inventory'],
                               'wire-schedule.json':result['design'].get('routing',{}),
                               'exterior.json':result['design']['exterior'],
                               'stock-schedule.json':result['design'].get('materials',{})}.items():
                if mutation=='absent-'+name:continue
                if mutation=='altered-'+name:value={'injected':'not the frozen value'}
                if mutation=='type-flip' and name=='design.json':value=dict(value,fixture_bool=0)
                (path/name).write_text(json.dumps(value))
            (path/'report.json').write_text(json.dumps(dict(report,selected_static_pass=0) if mutation=='persisted-report-type' else report))
            if mutation=='removed-returned-design':result.pop('design')
            return report
        with patch('experiments.mechanical_r2_study.runtime_coverage',side_effect=audit),patch('experiments.mechanical_r2_study.build_system',side_effect=build),patch('experiments.mechanical_r2_study.export_system',side_effect=export):
            runner.run(root/c['run_id'],root/'protocol.json')
        return calls,built

    def test_exact_frozen_input_call_order_negative_outcomes_and_output_digests(self):
        with TemporaryDirectory() as td,self.executing(td) as (root,c):
            frozen=json.loads((root/'design.json').read_text())
            calls,built=self.invoke(root,c)
            self.assertEqual([v[0] for v in calls],['coverage','build','coverage','export'])
            self.assertEqual(calls[1][1],frozen)
            self.assertIs(calls[2][1],built['shapes'])
            target=root/c['run_id'];m=json.loads((target/'manifest.json').read_text())
            self.assertEqual(m['status'],'executed');self.assertFalse(m['selected_static_pass'])
            self.assertEqual(m['cases'],runner.CASES)
            for row in m['outputs']:
                b=(target/row['path']).read_bytes();self.assertEqual(len(b),row['bytes']);self.assertEqual(hashlib.sha256(b).hexdigest(),row['sha256'])
            self.assertNotIn('manifest.json',[v['path'] for v in m['outputs']])
            self.assertFalse((target/'payload').exists())

    def test_shared_design_mutation_is_rejected(self):
        for mutation in ('mutated-descriptor','mutated-input','mutated-native','mutated-export'):
            with self.subTest(phase=mutation),TemporaryDirectory() as td,self.executing(td) as (root,c):
                with self.assertRaisesRegex(ValueError,'Frozen descriptor mutated'):
                    self.invoke(root,c,mutation=mutation)
                manifest=json.loads((root/c['run_id']/'manifest.json').read_text())
                self.assertEqual(manifest['status'],'execution_failed')
                frozen=json.loads((root/'design.json').read_text())
                self.assertEqual(manifest['frozen_descriptor_canonical_sha256'],hashlib.sha256(json.dumps(frozen,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest())

    def test_missing_or_changed_persisted_descriptor_copies_are_rejected(self):
        copies=('design.json','inventory.json','wire-schedule.json','exterior.json','stock-schedule.json')
        mutations=[prefix+name for name in copies for prefix in ('absent-','altered-')]+['removed-returned-design','type-flip']
        for mutation in mutations:
            with self.subTest(mutation=mutation),TemporaryDirectory() as td,self.executing(td) as (root,c):
                with self.assertRaises((ValueError,FileNotFoundError)):
                    self.invoke(root,c,mutation=mutation)
                target=root/c['run_id']
                self.assertEqual(json.loads((target/'manifest.json').read_text())['status'],'execution_failed')
                self.assertTrue((target/'payload').exists())
                self.assertFalse((target/'report.json').exists())

    def test_case_mismatches_and_missing_case_file_preserve_failure(self):
        for mutation in ('missing-built','extra-built','bad-report','missing-reported','missing-file','case-pass-type','summary-type','persisted-case-type','persisted-report-type'):
            with self.subTest(mutation=mutation),TemporaryDirectory() as td,self.executing(td) as (root,c):
                with self.assertRaises((ValueError,FileNotFoundError)):self.invoke(root,c,mutation=mutation)
                target=root/c['run_id'];m=json.loads((target/'manifest.json').read_text())
                self.assertEqual(m['status'],'execution_failed');self.assertTrue((target/'execution-failure.json').exists())

    def test_coverage_failures_block_next_phase_and_keep_audit(self):
        for values,expected in [((False,True),1),((True,False),2)]:
            with self.subTest(values=values),TemporaryDirectory() as td,self.executing(td) as (root,c):
                with self.assertRaisesRegex(RuntimeError,'coverage failed'):self.invoke(root,c,coverage=values)
                data=json.loads((root/c['run_id']/'runtime-coverage.json').read_text())
                self.assertEqual(len(data),expected);self.assertFalse(list(data.values())[-1]['pass'])
                self.assertFalse((root/c['run_id']/'payload').exists())

    def test_build_and_partial_export_failures_are_retained(self):
        for export_error in (False,True):
            with self.subTest(export_error=export_error),TemporaryDirectory() as td,self.executing(td) as (root,c):
                with self.assertRaises(RuntimeError):self.invoke(root,c,build_error=not export_error,export_error=export_error)
                target=root/c['run_id'];self.assertEqual(json.loads((target/'manifest.json').read_text())['status'],'execution_failed')
                self.assertEqual((target/'payload/partial.txt').exists(),export_error)

    def test_tool_mismatch_blocks_start_and_build(self):
        with TemporaryDirectory() as td,self.executing(td) as (root,c),patch.object(runner.platform,'python_version',return_value='wrong'):
            with patch('experiments.mechanical_r2_study.build_system') as build:
                with self.assertRaisesRegex(RuntimeError,'runtime mismatch'):runner.run(root/c['run_id'],root/'protocol.json')
                build.assert_not_called()
            self.assertFalse((root/c['run_id']).exists());self.assertFalse((root/'.tools').exists())

    def test_competing_output_created_after_preflight_is_preserved(self):
        with TemporaryDirectory() as td,self.executing(td) as (root,c):
            original=runner.preflight;target=root/c['run_id']
            def compete(*args):
                result=original(*args);target.mkdir();(target/'manifest.json').write_text('other owner');return result
            with patch.object(runner,'preflight',side_effect=compete),patch('experiments.mechanical_r2_study.build_system') as build:
                with self.assertRaises(FileExistsError):runner.run(target,root/'protocol.json')
                build.assert_not_called()
            self.assertEqual((target/'manifest.json').read_text(),'other owner')
            self.assertEqual([p.name for p in target.iterdir()],['manifest.json'])

    def test_missing_mandatory_module_and_wrong_committed_digest(self):
        for mode in ('module','digest'):
            with self.subTest(mode=mode),TemporaryDirectory() as td:
                root,c=self.fixture(td)
                if mode=='module':
                    c['commit_required_paths'].remove('experiments/mechanical_r2_system_cad.py');self.amend(root,c)
                else:
                    c['source_inputs'][0]['sha256']='0'*64
                    (root/'protocol.json').write_text(json.dumps({'system_execution':c}));self.commit(root)
                with self.assertRaisesRegex(ValueError,'mandatory|digest'):runner.preflight(root,root/'protocol.json')

if __name__=='__main__':unittest.main()
