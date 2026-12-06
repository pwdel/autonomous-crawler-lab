"""Synthetic interruption and identity controls for the registered runner journal."""
from contextlib import ExitStack, contextmanager
import hashlib
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from experiments import mechanical_r2_system_cad as nc
from experiments import mechanical_r2_system_run as runner

RUN_ID = '056-run-01'
BINDING = {'checkpoints': True, 'run_id': RUN_ID, 'stage_id': 'mechanical-native-guide-056',
           'source_commit': 'a' * 40, 'frozen_descriptor_canonical_sha256': 'b' * 64}


class Checkpoints(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.start = self.root / (RUN_ID + '-start.json')
        self.start.write_text(json.dumps(BINDING))
        from experiments import mechanical_r2_checkpoints
        self.cp = mechanical_r2_checkpoints
        self.target = self.cp.checkpoint_path(self.root, RUN_ID)
        self.target.parent.mkdir(parents=True)

    def events(self):
        return [json.loads(line) for path in sorted(self.target.glob('journal-*.jsonl'))
                for line in path.read_text().splitlines()]

    def test_provenance_freshness_and_atomic_create_only_snapshot(self):
        with self.cp.recording(self.target, self.start, BINDING):
            self.cp.snapshot('first-audit', {'pass': True})
            with self.assertRaises(FileExistsError):
                self.cp.snapshot('first-audit', {'pass': False})
            with self.assertRaises(ValueError):
                self.cp.snapshot('../unsafe', {})
        data = json.loads((self.target / 'partial-first-audit.json').read_text())
        self.assertEqual(data['data'], {'pass': True})
        self.assertFalse(data['eligible_final_verdict'])
        self.assertEqual(data['scope'], 'PRE-EXPORT/PARTIAL')
        binding = json.loads((self.target / 'binding.json').read_text())
        self.assertEqual({key: binding[key] for key in BINDING}, BINDING)
        self.assertEqual(binding['start_record_sha256'], hashlib.sha256(self.start.read_bytes()).hexdigest())
        self.assertEqual(data['start_record_sha256'], binding['start_record_sha256'])
        with self.assertRaises(FileExistsError):
            self.cp.require_fresh_checkpoint(self.target)
        with self.assertRaises(FileExistsError):
            with self.cp.recording(self.target, self.start, BINDING):
                self.fail('reused prior evidence')
        with self.assertRaises(ValueError):
            self.cp.checkpoint_path(self.root, '../unsafe')
        dangling = self.target.with_name('dangling')
        dangling.symlink_to(self.root / 'missing')
        with self.assertRaises(FileExistsError):
            self.cp.require_fresh_checkpoint(dangling)

    def test_binding_mismatch_refuses_before_directory_creation(self):
        with self.assertRaisesRegex(ValueError, 'start record'):
            with self.cp.recording(self.target, self.start, dict(BINDING, stage_id='other')):
                self.fail('accepted mismatched producer binding')
        self.assertFalse(self.target.exists())

    def test_rotation_and_last_started_phase_visible_before_failure(self):
        with self.assertRaisesRegex(RuntimeError, 'injected'):
            with self.cp.recording(self.target, self.start, BINDING, max_chunk_bytes=260):
                for n in range(4):
                    with self.cp.phase(f'complete-{n}'):
                        pass
                with self.cp.phase('interrupted'):
                    events = self.events()
                    self.assertEqual(events[-1]['event'], 'phase-start')
                    self.assertEqual(events[-1]['phase'], 'interrupted')
                    raise RuntimeError('injected')
        chunks = sorted(self.target.glob('journal-*.jsonl'))
        self.assertGreater(len(chunks), 1)
        self.assertEqual([p.name for p in chunks],
                         [f'journal-{i:08d}.jsonl' for i in range(1, len(chunks) + 1)])
        self.assertTrue(all(0 < p.stat().st_size <= 260 for p in chunks))
        self.assertEqual(self.events()[-1]['phase'], 'interrupted')
        self.assertEqual(self.events()[-1]['event'], 'phase-start')
        self.assertTrue(all(e['elapsed_seconds'] >= 0 for e in self.events() if e['event'] == 'phase-end'))

    def test_pair_metadata_preserves_filter_query_order_shape_identity_and_return(self):
        calls = []
        keys = ('a', 0), ('b', 2), ('c', 3)
        class Solid:
            @property
            def volume(self):
                calls.append(('volume', self))
                return 1

            @property
            def is_valid(self):
                calls.append(('valid', self))
                return True

        solids = {key: Solid() for key in keys}
        first, second, third = list(solids.values())
        intersection = Solid()
        def bounds(solid):
            calls.append(('bounds', solid))
            return [[0, 0, 0], [1, 1, 1]]
        def admit(i, j):
            calls.append(('filter', i, j))
            return j == 'c'
        def common(i, j):
            calls.append(('common', i, j))
            if i is first:
                raise ValueError('injected native pair error')
            return intersection

        with patch.object(nc, 'bounds', bounds), patch.object(nc.bo, 'common', common):
            expected = nc.solid_pairs(solids, [], filter_pair=admit)
            baseline = calls.copy()
            calls.clear()
            with self.cp.recording(self.target, self.start, BINDING):
                with self.cp.phase('pairs'):
                    actual = nc.solid_pairs(solids, [], filter_pair=admit)
        self.assertEqual(calls, baseline)
        self.assertEqual([call for call in calls if call[0] == 'common'],
                         [('common', first, third), ('common', second, third)])
        self.assertEqual(actual, expected)
        self.assertEqual(actual['errors'][0]['error'], 'injected native pair error')
        pairs = [e for e in self.events() if e['event'].startswith('pair-')]
        self.assertEqual([(e['event'], e['pair']) for e in pairs], [
            ('pair-start', [['a', 0], ['c', 3]]), ('pair-end', [['a', 0], ['c', 3]]),
            ('pair-start', [['b', 2], ['c', 3]]), ('pair-end', [['b', 2], ['c', 3]])])
        self.assertEqual([e['query_error'] for e in pairs if e['event'] == 'pair-end'], [True, False])

    def test_writer_failure_precedes_native_query_and_propagates(self):
        a, b = SimpleNamespace(volume=1, is_valid=True), SimpleNamespace(volume=1, is_valid=True)
        with patch.object(nc, 'bounds', return_value=[[0, 0, 0], [1, 1, 1]]), patch.object(nc.bo, 'common') as native:
            with self.cp.recording(self.target, self.start, BINDING, max_chunk_bytes=8):
                with self.assertRaisesRegex(ValueError, 'journal chunk'):
                    nc.solid_pairs({('a', 0): a, ('b', 0): b}, [])
            native.assert_not_called()

    def test_registered_runner_persists_coverage_before_export_failure(self):
        with self.runner_fixture() as (config, d):
            shapes = {'native': object()}
            calls = []
            def audit(root, descriptor, rows, instances):
                self.assertIs(descriptor, d)
                self.assertIs(rows, d['inventory'])
                calls.append(instances)
                return {'pass': True, 'kind': 'descriptor' if instances is d['instances'] else 'native'}
            def build(descriptor):
                self.assertIs(descriptor, d)
                return {'design': d, 'shapes': shapes, 'cases': dict.fromkeys(runner.CASES)}
            def export(result, payload):
                self.assertIs(result['shapes'], shapes)
                raise RuntimeError('injected export failure')
            with patch.object(nc.st, 'runtime_coverage', audit), patch.object(nc.st, 'build_system', build), patch.object(nc.st, 'export_system', export):
                with self.assertRaisesRegex(RuntimeError, 'export failure'):
                    runner.run(self.root / RUN_ID)
        self.assertIs(calls[0], d['instances'])
        self.assertIs(calls[1], shapes)
        start = self.target.parent / (RUN_ID + '-start.json')
        self.assertIs(json.loads(start.read_text())['checkpoints'], True)
        for kind in ('descriptor', 'native'):
            p = self.target / f'partial-coverage--{kind}.json'
            self.assertEqual(json.loads(p.read_text())['data'], {'pass': True, 'kind': kind})
        self.assertEqual(self.events()[-1]['phase'], 'export')
        self.assertEqual(self.events()[-1]['event'], 'phase-start')
        manifest = json.loads((self.root / RUN_ID / 'manifest.json').read_text())
        self.assertEqual(manifest['status'], 'execution_failed')
        self.assertNotIn('checkpoints', manifest)
        self.assertTrue(all('checkpoint' not in r['path'] for r in manifest['outputs']))

    def test_registered_runner_refuses_stale_checkpoints_before_start_and_coverage(self):
        self.target.mkdir()
        witness = self.target / 'prior.txt'
        witness.write_text('preserve')
        with self.runner_fixture(), patch.object(nc.st, 'runtime_coverage', return_value={'pass': True}) as audit, patch.object(
                nc.st, 'build_system', side_effect=AssertionError('stale checkpoint reached model boundary')):
            with self.assertRaises(FileExistsError):
                runner.run(self.root / RUN_ID)
        audit.assert_not_called()
        self.assertEqual(witness.read_text(), 'preserve')
        self.assertFalse((self.target.parent / (RUN_ID + '-start.json')).exists())
        self.assertFalse((self.root / RUN_ID).exists())

    @contextmanager
    def runner_fixture(self):
        config = dict(BINDING, expected_tools=dict.fromkeys(
            ('python', 'build123d', 'cadquery-ocp-novtk', 'numpy', 'scipy'), 'fixture'), cases=runner.CASES)
        design = {'instances': {}, 'inventory': {}}
        with ExitStack() as stack:
            stack.enter_context(patch.object(runner, 'ROOT', self.root))
            stack.enter_context(patch.object(runner.Path, 'cwd', return_value=self.root))
            stack.enter_context(patch.object(runner, 'preflight',
                                            return_value=(config, {'commit': BINDING['source_commit'], 'inputs': []}, design)))
            stack.enter_context(patch.object(runner.platform, 'python_version', return_value='fixture'))
            stack.enter_context(patch.object(runner.importlib.metadata, 'version', return_value='fixture'))
            yield config, design

    def test_non_boolean_checkpoints_are_rejected_before_freeze_lookup(self):
        protocol = self.root / 'protocol.json'
        for value in (None, 1, 'true', []):
            protocol.write_text(json.dumps({'system_execution': {'status': 'frozen', 'checkpoints': value}}))
            with self.assertRaisesRegex(ValueError, 'JSON boolean'):
                runner.preflight(self.root, protocol)

    def test_output_cannot_live_inside_checkpoint_directory(self):
        with self.runner_fixture():
            with self.assertRaisesRegex(ValueError, 'outside'):
                runner.run(self.target / RUN_ID)
        self.assertFalse(self.target.exists())

    def test_native_interruption_exposes_entered_pair_live_without_completion(self):
        a, b = SimpleNamespace(volume=1, is_valid=True), SimpleNamespace(volume=1, is_valid=True)
        def common(left, right):
            self.assertIs(left, a)
            self.assertIs(right, b)
            entry = self.events()[-1]
            self.assertEqual((entry['event'], entry['pair']), ('pair-start', [['a', 0], ['b', 1]]))
            raise KeyboardInterrupt('native interruption')
        with patch.object(nc, 'bounds', return_value=[[0, 0, 0], [1, 1, 1]]), patch.object(nc.bo, 'common', common):
            with self.assertRaisesRegex(KeyboardInterrupt, 'native interruption'):
                with self.cp.recording(self.target, self.start, BINDING), self.cp.phase('nominal/pairs'):
                    nc.solid_pairs({('a', 0): a, ('b', 1): b}, [])
        self.assertEqual([entry['event'] for entry in self.events()], ['phase-start', 'pair-start'])

    def test_step_reimport_remains_partial_after_later_export_failure(self):
        design = {'stage': BINDING['stage_id'], 'instances': {}, 'inventory': {}, 'routing': {}, 'exterior': {},
                  'mounts': [], 'local': {'stations': {}}, 'chassis_origin_mm': [0, 0, 0], 'contacts': []}
        cases = {'nominal-selected': {'pass': True}, 'service-extraction': {'pass': True}}
        shapes = {}
        result = {'design': design, 'shapes': shapes, 'cases': cases, 'extra': {}}
        model = object()
        def export_step(value, path):
            self.assertIs(value, model)
            path.write_bytes(b'fake STEP')
            return True
        def reimport(path, values, contacts, allowances):
            self.assertIs(values, shapes)
            self.assertEqual(path.read_bytes(), b'fake STEP')
            self.assertEqual(self.events()[-1]['phase'], 'export/step-reimport')
            return {'pass': False}
        def export_gltf(value, path, **kwargs):
            self.assertIs(value, model)
            self.assertEqual(self.events()[-1]['phase'], 'export/assembly-glb')
            return False
        exporter = SimpleNamespace(export_step=export_step, export_gltf=export_gltf, export_stl=None)
        replacements = [
            (nc, 'assembly', lambda *_: model), (nc, 'mesh', lambda *_: {'objects': []}),
            (nc.cad, 'encode_mesh', lambda value: b'fake mesh'), (nc, 'file_groups', lambda *_: {}),
            (nc, 'drawings', lambda *_: []), (nc, 'outside_sizes', lambda *_: {}),
            (nc, 'reimport', reimport), (nc.loads, 'report', lambda *_: {}),
            (nc, 'feature_html', lambda *_: ''),
        ]
        payload = self.root / 'payload'
        with ExitStack() as stack:
            stack.enter_context(patch.dict(sys.modules, {'build123d': exporter}))
            for obj, attr, fn in replacements:
                stack.enter_context(patch.object(obj, attr, fn))
            with self.assertRaisesRegex(ValueError, 'GLB export'):
                with self.cp.recording(self.target, self.start, BINDING):
                    self.cp.snapshot('case/nominal-selected', cases['nominal-selected'])
                    with self.cp.phase('export'):
                        nc.export_system(result, payload)
        self.assertTrue(json.loads((self.target / 'partial-case--nominal-selected.json').read_text())['data']['pass'])
        step = json.loads((self.target / 'partial-export--step-reimport.json').read_text())
        self.assertEqual(step['scope'], 'EXPORT/PARTIAL')
        self.assertFalse(step['eligible_final_verdict'])
        self.assertFalse(step['data']['pass'])
        self.assertFalse(cases['nominal-selected']['pass'])
        self.assertFalse((payload / 'report.json').exists())

    def test_completed_nominal_audits_and_case_survive_later_case_failure(self):
        shapes = {'part': object()}
        d = {'materials': {'parts': ['part']}, 'inventory': {}, 'contacts': [], 'instances': {}}
        calls = []
        def fake(name, result=None):
            def call(*args):
                calls.append(name)
                if name == 'service':
                    raise RuntimeError('injected service failure')
                return {'pass': True} if result is None else result
            return call
        helper = SimpleNamespace(audit=fake('routing', {'pass': True, 'retention': {'gravity': 'token'}}))
        replacements = [
            (nc, 'native_shapes', fake('native_shapes', shapes)), (nc.st, 'helpers', lambda: [('routing', helper)]),
            (nc, 'bounds', fake('material_bounds', [[0, 0, 0], [1, 1, 1]])),
            (nc, 'local_checks', fake('local_retention')), (nc.st, 'runtime_coverage', fake('coverage')),
            (nc, 'pairs', fake('pairs')), (nc, 'containment', fake('containment')),
            (nc, 'clearance', fake('clearance')), (nc, 'seats', fake('seating')),
            (nc.lg, 'audit', fake('printed_ligaments')), (nc.loads, 'coverage', fake('reaction_coverage')),
            (nc, 'tolerance', fake('tolerance')), (nc, 'service', fake('service')),
        ]
        with ExitStack() as stack:
            for obj, attr, fn in replacements:
                stack.enter_context(patch.object(obj, attr, fn))
            stack.enter_context(patch('experiments.mechanical_r2_docking.audit', fake('docking')))
            stack.enter_context(patch('experiments.mechanical_r2_material_plan.audit', fake('materials')))
            with self.assertRaisesRegex(RuntimeError, 'service failure'):
                nc.build_system(d)
            baseline = calls.copy()
            calls.clear()
            with self.assertRaisesRegex(RuntimeError, 'service failure'):
                with self.cp.recording(self.target, self.start, BINDING):
                    nc.build_system(d)
        self.assertEqual(calls, baseline)
        self.assertEqual(calls, ['native_shapes', 'routing', 'material_bounds', 'materials', 'docking', 'local_retention',
                                'coverage', 'pairs', 'containment', 'clearance', 'seating', 'printed_ligaments',
                                'reaction_coverage', 'tolerance', 'service'])
        self.assertEqual(self.events()[-1]['phase'], 'case/service-extraction')
        self.assertEqual(self.events()[-1]['event'], 'phase-start')
        for file in ('partial-helper--routing.json', 'partial-nominal--pairs.json',
                     'partial-case--nominal-selected.json', 'partial-case--worst-supplier-print-tolerance.json'):
            data = json.loads((self.target / file).read_text())
            self.assertFalse(data['eligible_final_verdict'])
            self.assertTrue(data['data']['pass'])
            self.assertNotIn('selected_static_pass', data)
            self.assertNotIn('wired_service_pass', data)
        self.assertFalse((self.target / 'partial-case--service-extraction.json').exists())


if __name__ == '__main__':
    unittest.main()
