"""Synthetic delivery fixtures; no native modules or registered run files."""
from copy import deepcopy
import gzip
import hashlib
import json
from pathlib import Path
import struct
import shutil
import subprocess
import tempfile
import unittest

from tools import audit_mechanical_r2_system_exports as audit

STEP = (b"ISO-10303-21;\nHEADER;\nFILE_SCHEMA(('AP214'));\nENDSEC;\nDATA;\n"
        b"#1=PRODUCT('fixture','fixture','',());\nENDSEC;\nEND-ISO-10303-21;")
SVG = (b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"><g id="dimensions">'
       b'<text>1 mm</text><text>1 mm</text></g><title>Feature datum D</title></svg>')
TRAYS = ['battery', 'ESC', 'GNSS', *(f'PCB{i}' for i in range(1, 12))]


def glb_bytes(doc, binary):
    data = json.dumps(doc).encode()
    data += b' ' * (-len(data) % 4)
    chunks = (struct.pack('<II', len(data), 0x4E4F534A) + data
              + struct.pack('<II', len(binary), 0x004E4942) + binary)
    return struct.pack('<4sII', b'glTF', 2, 12 + len(chunks)) + chunks


def tiny_scene():
    binary = struct.pack('<9f3H2x', 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 1, 2)
    doc = {
        'asset': {'version': '2.0'}, 'buffers': [{'byteLength': 42}],
        'bufferViews': [{'buffer': 0, 'byteLength': 36},
                        {'buffer': 0, 'byteOffset': 36, 'byteLength': 6}],
        'accessors': [{'bufferView': 0, 'count': 3, 'type': 'VEC3', 'componentType': 5126,
                       'min': [0, 0, 0], 'max': [1, 1, 0]},
                      {'bufferView': 1, 'count': 3, 'type': 'SCALAR', 'componentType': 5123}],
        'meshes': [{'primitives': [{'attributes': {'POSITION': 0}, 'indices': 1}]}],
        'scenes': [{'nodes': [0]}], 'nodes': [{'mesh': 0}],
    }
    return doc, binary


def fixture_design():
    ids = {station: ('battery/BT1' if station == 'battery' else station+'/part') for station in TRAYS}
    ids.update(chassis='base/part', roof='lid/part', hatch='lid/hatch', hatch_screw='lid/hatch-screw',
               receiver='receiver/harness', interconnect='interconnect/part',
               ribbon='exterior/fpc', slide='exterior/draw-slide', latch='exterior/host-latch')
    stationary_parts = ['antenna', 'sma-male', 'sma-bulkhead', 'coax', 'pv-jack']
    ids.update({key: 'exterior/'+key for key in stationary_parts})
    layers = dict.fromkeys([*stationary_parts, 'ribbon', 'slide', 'roof', 'hatch', 'hatch_screw'], 3)
    layers.update(chassis=-1, receiver=0, interconnect=0)
    instances = {label: dict(id=label, group=unit, layer=layers.get(unit, 2), xyz=[0, 0, 0],
                             role='printed' if unit == 'PCB1' else 'component',
                             source='fixture', reference=None) for unit, label in ids.items()}
    for key in [*stationary_parts, 'latch']:
        instances[ids[key]]['lid_stationary'] = True
    instances[ids['latch']]['group'] = 'PCB9'
    instances['battery/carrier'] = instances['battery/BT1'] | {'id': 'battery/carrier'}
    ids['battery-carrier'] = 'battery/carrier'
    routing = dict(pack_removed=['battery/BT1'], receiver_removed=['receiver/harness'], paired_stations=[])
    stock = {'parts': {}, 'stocks': {}}
    spec = dict(removed=[ids['hatch'], ids['hatch_screw']], slide_keys=[ids['slide']],
                flap_travel_mm=1.25, flap_angle_deg=-4., draw_mm=14., step_mm=7.,
                lock_rise_mm=.125, frame_overhang_x_mm=216.)
    exterior = dict(lid_release=spec, routes={'fpc': {'points': [[0, 0, 0]] * 4 + [[204, 0, 0]]}})
    return dict(stage='fixture-001', instances=instances, inventory={}, required_refs=[], materials=stock,
                routing=routing, exterior=exterior, mounts=[],
                local={'stations': {'battery': {'sweeps': [], 'mounts': []}}}, placements=dict.fromkeys(TRAYS, {}),
                required_native=list(instances), chassis_origin_mm=[0, 0, 0], shell_mm=[1, 1, 1],
                selection={'adverse_battery_comparison': {'mpn': 'fixture-pack'}}), ids


def fixture_cases(design, ids):
    pairs = dict(solid_count=len(ids), invalid=[], collisions=[], errors=[], empty_objects=[],
                 dangling_contacts=[], candidate_count=0, native_pairs=[])
    pairs['pass'] = True
    registered_pops = sum(row['layer'] in (0, 1, 2) for row in design['instances'].values())
    containment = dict(tested=registered_pops, failures=[], limit_mm=[[0, 0, 0], [1, 1, 1]])
    containment['pass'] = True
    reimport = dict(valid=True, missing=[], extra=[], matched=len(ids), pair_report=pairs.copy())
    reimport['pass'] = True
    nominal = {key: {'pass': True} for key in audit.NOMINAL_CHECKS}
    nominal.update({'pass': True, 'pairs': pairs, 'reimport': reimport, 'containment': containment})
    nominal['clearance'].update(failures=[], limit_mm=2, distance_tests=[])
    def op(name, **fields):
        return {'name': name, 'pass': True, **fields}

    names = ['release underside with chassis', 'battery/battery-bridge00-screw release',
             'battery/battery-bridge01-screw release', 'battery/battery-bridge0 removal',
             'battery/battery-bridge10-screw release', 'battery/battery-bridge11-screw release',
             'battery/battery-bridge1 removal', 'disconnect pack and remove with both factory leads',
             'roof unplug', 'roof assembly removal', 'release both ends of receiver harness and parked AUX']
    operations = [op(name) for name in names]
    operations[0].update(moving=[ids['chassis']], obstacles=[])
    for index in (1, 2, 4, 5):
        operations[index].update(screw=operations[index]['name'].removesuffix(' release'),
                                 driver={'pass': True, 'obstacles': []},
                                 withdrawal={'pass': True, 'obstacles': []})
    for index in (3, 6):
        operations[index]['obstacles'] = []
    operations[7].update(checks=[op('withdraw pack and released leads', obstacles=[])],
                         samples=[{'pass': True, 'collisions': [], 'errors': [], 'geometry_failures': []}],
                         moving=[ids['battery']])
    spec = design['exterior']['lid_release']
    parks = [[0, 0, 0], [0, 0, 0], [-7, 0, 0], [0, 0, 0], [218, 0, 0]]
    stages = [
        op(ids['hatch_screw']+' release', stage='hatch removal '+ids['hatch_screw'], screw=ids['hatch_screw'],
           driver={'pass': True, 'obstacles': []}, withdrawal={'pass': True, 'obstacles': []}),
        {'stage': 'hatch removal '+ids['hatch'], 'pass': True, 'obstacles': []},
    ]
    def motion(stage, poses, **fields):
        stages.extend({'stage': stage, 'pass': True, 'collisions': [], 'pose': pose, **fields} for pose in poses)

    motion('insert latch probe', [0])
    motion('draw lock flap', [0, .25, .5, .75, 1, 1.25], contact_gap_mm=.005, valid=True)
    motion('tilt flap', [-1, -2, -3, -4], contact_gap_mm=.005, valid=True)
    motion('withdraw latch probe', [1.25])
    motion('loosen captive lock', [0, .0625, .125])
    for pose in (0, 7, 14):
        motion('withdraw ribbon', [pose], valid=True, length_mm=500., volume_mm3=1600.,
               radius_mm=8, tip_mm=[204+pose, 0, 0], turn_x_mm=-pose/2)
    motion('lock tip at park', [.0625, 0])
    stationary = sorted(key for key, record in design['instances'].items() if record.get('lid_stationary'))
    operations[8].update(removed=spec['removed'], stages=stages, steps=spec, parked_tip_clearance_mm=2.,
                         parked_ribbon_points_mm=parks, stationary=stationary,
                         displaced=[ids[key] for key in ('slide', 'ribbon', 'latch')])
    operations[9].update(moving=[ids[key] for key in ('roof', 'ribbon', 'slide')], obstacles=[])
    operations[10].update(moving=[ids['receiver']], obstacles=[])
    # Pack is already absent by the time the rack lift is recorded, but its carrier remains.
    operations += [op(station+' wired removal', stations=[station],
                      moving=[ids['battery-carrier'] if station == 'battery' else ids[station]]
                      + ([ids['latch']] if station == 'PCB9' else []),
                      removed=[], tools=[], connection_errors=[], obstacles=[],
                      stages=[{'pass': True, 'obstacles': []}]) for station in TRAYS]
    operations += [op('pack removal transitions to open rack', missing_removal_record=False),
                   op('independent service population', missing=[])]
    service = {'pass': True, 'checks': operations, 'field_trays': TRAYS,
               'removed_pack': [ids['battery']],
               'passive_core': sorted(set(stationary) - {ids['latch']} | {ids['interconnect']})}
    raw = {'assembly_spacing_failures': [], 'bore_failures': ['bolt'], 'pocket_failures': [],
           'raw_min_bore_mm': 1., 'raw_min_pocket_af_mm': 4.,
           'fasteners': [{'screw': 'bolt', 'raw_bore_mm': 1., 'raw_pocket_af_mm': 4.,
                          'shank_mm': 2., 'nut_af_mm': 4., 'bore_pass': False, 'pocket_pass': True, 'pass': False}],
           'pass': False}
    controls = {
        name: {'pass': False, 'containment': containment | {
            'pass': False, 'failures': [{'id': ids['battery'], 'overhang_mm': [1, 0, 0]}]},
            'gross_exterior_envelope': containment, 'obstructions': pairs,
            'obstruction_ids': ['comparison/' + name]}
        for name in audit.COMPARISONS[:2]
    }
    adverse = pairs | {'pass': False, 'comparison_product': {'id': 'comparison/fixture-pack'},
                       'mating_mismatch': True, 'withdrawal': {'pass': False, 'obstacles': [{}]}}
    return {'nominal-selected': nominal, 'service-extraction': service, 'worst-supplier-print-tolerance': raw,
            **controls, 'larger-pack-adverse': adverse}


def fixture_report(cases):
    summary = {key: {'pass': value['pass'], 'report': f'cases/{key}.json',
                     'checks': {name: row['pass'] for name, row in value.items()
                                if isinstance(row, dict) and 'pass' in row}}
               for key, value in cases.items()}
    for key in ('nominal-selected', *audit.COMPARISONS[:2]):
        summary[key]['outside'] = len(cases[key]['containment']['failures'])
    for key in audit.COMPARISONS[:2]:
        summary[key]['collisions'] = len(cases[key]['obstructions']['collisions'])
    summary['larger-pack-adverse']['collisions'] = len(cases['larger-pack-adverse']['collisions'])
    summary['nominal-selected'].update(collisions=0, invalid=0,
                                       solid_count=cases['nominal-selected']['pairs']['solid_count'], native_pairs=0)
    operations = cases['service-extraction']['checks']
    summary['service-extraction'].update(operation_count=len(operations), obstructions=sum(not op['pass'] for op in operations))
    summary['worst-supplier-print-tolerance']['raw_min_pocket_af_mm'] = cases['worst-supplier-print-tolerance']['raw_min_pocket_af_mm']
    return dict(cases=summary, physical_acceptance=False, charging_enabled=False, pack_count=1)


class ExportAuditTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def file(self, name, data):
        path = self.root / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(data)
        return path

    def test_manifest_bytes_and_exact_tree(self):
        original = b'original'
        path = self.file('parts/sample.step', original)
        records = {'parts/sample.step': {'sha256': hashlib.sha256(original).hexdigest(),
                                         'bytes': len(original)}}
        self.file('manifest.json', b'{}')
        audit.verify_outputs(self.root, records)
        path.write_bytes(b'altered!')
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            audit.verify_outputs(self.root, records)
        path.write_bytes(original)
        self.file('unrecorded.txt', b'extra')
        with self.assertRaisesRegex(ValueError, 'output tree'):
            audit.verify_outputs(self.root, records)

    def test_empty_and_truncated_step_data_are_rejected(self):
        empty = STEP.replace(b"#1=PRODUCT('fixture','fixture','',());\n", b'')
        data = self.file('empty.step.gz', gzip.compress(empty))
        with self.assertRaisesRegex(ValueError, 'STEP DATA'):
            audit.check_step(data)
        truncated = STEP.replace(b"#1=PRODUCT('fixture','fixture','',());", b"#1=PRODUCT('fixture'")
        with self.assertRaisesRegex(ValueError, 'STEP DATA'):
            audit.check_step(self.file('truncated.step.gz', gzip.compress(truncated)))

    def test_step_checks_every_multiline_entity_until_data_close(self):
        good = STEP.replace(b'ENDSEC;\nEND-ISO', b"#2=PRODUCT('ignore ); and ''quoted'' text',\n/* ); */'x','',());\nENDSEC;\nEND-ISO")
        audit.check_step(self.file('complete-second.step.gz', gzip.compress(good)))
        bad = good.replace(b"'x','',());", b"'x','',(")
        with self.assertRaisesRegex(ValueError, 'STEP DATA'):
            audit.check_step(self.file('incomplete-second.step.gz', gzip.compress(bad)))

    def test_nonfinite_stl_coordinate_is_rejected(self):
        coords = [0.] * 12
        coords[7] = float('inf')
        stl = self.file('bad.stl', bytes(80) + struct.pack('<I12fH', 1, *coords, 0))
        with self.assertRaisesRegex(ValueError, 'nonfinite'):
            audit.check_stl(stl)

    def test_step_and_binary_stl(self):
        step = b"ISO-10303-21;\nHEADER;\nFILE_SCHEMA(('AUTOMOTIVE_DESIGN'));\nENDSEC;\nDATA;\n#1=PRODUCT('x','x','',());\nENDSEC;\nEND-ISO-10303-21;\n"
        path = self.file('assembly.step.gz', gzip.compress(step))
        audit.check_step(path)
        # Align the trailer across the reader's chunk boundary.
        trailer = b'ENDSEC;\nEND-ISO-10303-21;\n'
        body = step[:-len(trailer)]
        boundary = 32768 + 1048576
        path.write_bytes(gzip.compress(body + b' ' * (boundary - len(body) - 12) + trailer))
        audit.check_step(path)
        path.write_bytes(gzip.compress(step[:-25]))
        with self.assertRaisesRegex(ValueError, 'STEP'):
            audit.check_step(path)
        stl = self.file('part.stl', bytes(80) + struct.pack('<I12fH', 1, *([0.] * 12), 0))
        self.assertEqual(audit.check_stl(stl), 1)
        stl.write_bytes(stl.read_bytes()[:-1])
        with self.assertRaisesRegex(ValueError, 'STL'):
            audit.check_stl(stl)

    def test_units_reject_duplicate_members(self):
        units = {'tray': {'members': ['piece'], 'step': 'units/tray.step.gz'}}
        self.assertEqual(audit.partition(units, {'piece'}), {'units/tray.step.gz'})
        units['roof'] = {'members': ['piece'], 'step': 'units/roof.step.gz'}
        with self.assertRaisesRegex(ValueError, 'partition'):
            audit.partition(units, {'piece'})

    def test_completed_negative_static_is_preserved(self):
        design, ids = fixture_design()
        cases = fixture_cases(design, ids)
        nominal = cases['nominal-selected']
        nominal['pass'] = False
        reimport = nominal['reimport']
        reimport.update({'pass': False, 'missing': [ids['PCB1']], 'matched': len(ids) - 1})
        reimport['pair_report']['solid_count'] = len(ids) - 1
        flags = dict(selected_static_pass=False, wired_service_pass=True, fitted_screen_pass=False)
        report = fixture_report(cases) | flags
        self.assertFalse(audit.verdict(flags, report, cases, design)['fitted_screen_pass'])
        report['fitted_screen_pass'] = True
        with self.assertRaisesRegex(ValueError, 'fitted_screen_pass'):
            audit.verdict(flags, report, cases, design)

    def test_mesh_index_and_native_identity(self):
        obj = {'id': 'sample', 'source': 'fixture', 'role': 'printed', 'reference': None,
               'group': 'tray', 'layer': 1, 'bounds_mm': [[0, 0, 0], [1, 1, 0]],
               'vertices': [[0, 0, 0], [1, 0, 0], [0, 1, 0]], 'triangles': [[0, 1, 2]]}
        def write():
            return self.file('mesh.json.gz', gzip.compress(json.dumps(
                {'schema_version': 1, 'units': 'mm', 'up': '+Z', 'objects': [obj]}).encode()))
        self.assertEqual(audit.check_mesh(write(), {'sample': obj}, {'sample': obj}), {'sample'})
        obj['triangles'] = [[0, 1, 3]]
        with self.assertRaisesRegex(ValueError, 'index'):
            audit.check_mesh(write(), {'sample': obj}, {'sample': obj})

    def test_sparse_consumer_helper_is_loaded_from_pinned_blob(self):
        from unittest.mock import patch
        helper = b'def parse_glb(data): return (data, None)\ndef inspect_glb(doc, binary): return {}\n'
        with patch.object(audit, 'git_blob', side_effect=[Path(audit.__file__).read_bytes(), helper]) as blobs:
            scope, identities = audit.consumer(self.root, 'git', 'c' * 40)
        self.assertEqual(scope['parse_glb'](b'test'), (b'test', None))
        self.assertEqual(identities[audit.HELPER], hashlib.sha256(helper).hexdigest())
        self.assertEqual(blobs.call_args.args[-1], audit.HELPER)

    def test_feature_section_checks_link_binding(self):
        html = self.file('features.html', b'<section id="A--B"><a href="parts/A--B.step">STEP</a></section>')
        parser = audit.FeatureLinks()
        parser.feed(html.read_text())
        self.assertEqual(parser.sections['A--B'], ['parts/A--B.step'])
        with self.assertRaisesRegex(ValueError, 'duplicate feature anchor'):
            parser.feed('<section id="A--B"></section>')


    def test_glb_scene_uses_pinned_binary_parser(self):
        from pcb.export_glb import inspect_glb, parse_glb
        binary = struct.pack('<9f3H2x', 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 1, 2)
        doc = {
            'asset': {'version': '2.0'}, 'buffers': [{'byteLength': 42}],
            'bufferViews': [{'buffer': 0, 'byteLength': 36},
                            {'buffer': 0, 'byteOffset': 36, 'byteLength': 6}],
            'accessors': [{'bufferView': 0, 'count': 3, 'type': 'VEC3', 'componentType': 5126,
                           'min': [0, 0, 0], 'max': [1, 1, 0]},
                          {'bufferView': 1, 'count': 3, 'type': 'SCALAR', 'componentType': 5123}],
            'meshes': [{'primitives': [{'attributes': {'POSITION': 0}, 'indices': 1}]}],
            'scenes': [{'nodes': [0]}], 'nodes': [{'mesh': 0}],
        }
        def write():
            data = json.dumps(doc).encode()
            data += b' ' * (-len(data) % 4)
            chunks = (struct.pack('<II', len(data), 0x4E4F534A) + data
                      + struct.pack('<II', len(binary), 0x004E4942) + binary)
            return self.file('assembly.glb', struct.pack('<4sII', b'glTF', 2, 12 + len(chunks)) + chunks)

        helper = dict(inspect_glb=inspect_glb, parse_glb=parse_glb)
        self.assertEqual(audit.assembly_glb(write(), helper)['triangle_count'], 1)
        doc['nodes'] = [{}]
        with self.assertRaisesRegex(ValueError, 'omits exported meshes'):
            audit.assembly_glb(write(), helper)

    def test_manufacturing_checks_required_part_and_printed_stl(self):
        descriptor = dict(id='tray/part', source='fixture', role='printed', xyz=[0, 0, 0])
        design = dict(instances={'tray/part': descriptor}, materials={'parts': {}, 'stocks': {}}, inventory={})
        prop = {'volume_mm3': 1}
        stem = 'parts/tray--part'
        files = {stem + suffix for suffix in ('.step', '.stl', '-plan.svg', '-elevation.svg')}
        svg = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"><g id="dimensions"><text>1 mm</text><text>1 mm</text></g><title>Feature datum D</title></svg>'
        self.file(stem + '-plan.svg', svg)
        self.file(stem + '-elevation.svg', svg)
        self.file(stem + '.step', b"ISO-10303-21;\nHEADER;\nFILE_SCHEMA(('AP214'));\nENDSEC;\nDATA;\n#1=PRODUCT('p','p','',());\nENDSEC;\nEND-ISO-10303-21;")
        self.file(stem + '.stl', bytes(80) + struct.pack('<I12fH', 1, *([0.] * 12), 0))
        self.file('features.html', ('<section id="tray--part">'
                                   + ''.join(f'<a href="{stem}{suffix}">part</a>' for suffix in
                                             ('.step', '-plan.svg', '-elevation.svg'))
                                   + '</section>').encode())
        cut = dict(source='fixture', role='printed', descriptor=descriptor, geometry=prop,
                   step=stem+'.step', stl=stem+'.stl', plan=stem+'-plan.svg',
                   elevation=stem+'-elevation.svg', features='features.html#tray--part',
                   feature_table=dict(datum_xyz_mm=[0, 0, 0], source='fixture', stock_ref=None,
                                      base=dict(id='P', operation='stock'), features=[]))
        audit.manufacturing(self.root, files, design, {'tray/part': prop}, {'tray/part': cut})
        with self.assertRaisesRegex(ValueError, 'STL link'):
            audit.manufacturing(self.root, files - {stem+'.stl'}, design, {'tray/part': prop}, {'tray/part': cut})


    def test_interrupted_execution_keeps_verified_files_without_fit(self):
        from unittest.mock import patch
        run = self.root
        design = {'stage': 'fixture'}
        producer = 'a' * 40
        consumer = 'b' * 40
        manifest = dict(frozen_descriptor_canonical_sha256=audit.digest(audit.canonical(design)),
                        stage_id='fixture', run_id=run.name, status='execution_failed', tools={},
                        source_repository='https://github.com/pwdel/autonomous-crawler-lab',
                        source_commit=producer, started_at='2026-01-01T00:00:00+00:00')
        runtime = json.dumps(manifest).encode()
        failure = b'{"traceback":"synthetic interrupt"}'
        self.file('runtime.json', runtime)
        self.file('execution-failure.json', failure)
        self.file('payload/partial.step', b'partial')
        self.file('runtime-coverage.json', b'{}')
        manifest.update(finished_at='2026-01-01T00:01:00+00:00', outputs=[
            dict(path=path, sha256=audit.digest(data), bytes=len(data))
            for path, data in [('runtime.json', runtime), ('execution-failure.json', failure),
                               ('payload/partial.step', b'partial'), ('runtime-coverage.json', b'{}')]])
        record = json.dumps(manifest).encode()
        self.file('manifest.json', record)
        with patch.object(audit, 'verify_inputs', return_value=(design, {}, 2)), \
             patch.object(audit, 'consumer', return_value=({}, {})):
            result = audit.audit_run(run, run, 'git', producer, consumer, audit.digest(record))
            self.assertIsNone(result['delivery'])
            self.assertEqual(result['verified_output_files'], 4)
            with self.assertRaisesRegex(ValueError, 'acquired manifest SHA-256'):
                audit.audit_run(run, run, 'git', producer, consumer, '0' * 64)
            broken = b'{"traceback":""}'
            self.file('execution-failure.json', broken)
            next(row for row in manifest['outputs'] if row['path'] == 'execution-failure.json').update(
                sha256=audit.digest(broken), bytes=len(broken))
            record = json.dumps(manifest).encode()
            self.file('manifest.json', record)
            with self.assertRaisesRegex(ValueError, 'invalid execution traceback'):
                audit.audit_run(run, run, 'git', producer, consumer, audit.digest(record))
            self.file('execution-failure.json', failure)
            next(row for row in manifest['outputs'] if row['path'] == 'execution-failure.json').update(
                sha256=audit.digest(failure), bytes=len(failure))
            (run / 'runtime-coverage.json').unlink()
            manifest['outputs'] = [row for row in manifest['outputs'] if row['path'] != 'runtime-coverage.json']
            record = json.dumps(manifest).encode()
            self.file('manifest.json', record)
            with self.assertRaisesRegex(ValueError, 'requires execution traceback and runtime coverage'):
                audit.audit_run(run, run, 'git', producer, consumer, audit.digest(record))


    def test_executed_sparse_delivery_rejects_sealed_schema_contradictions(self):
        design, ids = fixture_design()
        cases = fixture_cases(design, ids)
        flags = dict(selected_static_pass=True, wired_service_pass=True, fitted_screen_pass=True)
        stage = design['stage']
        report = fixture_report(cases) | flags | dict(schema_version=1, stage=stage, units='mm',
                     shell_mm=design['shell_mm'], outside_envelopes={}, parts=1, inventory_rows=0,
                     reference_count=0, station_count=len(design['placements']))
        props = {key: dict(group=row['group'], role=row['role'], references=[], parent=None, stock_ref=None,
                           bounds_mm=[[0, 0, 0], [1, 1, 1]], volume_mm3=1., com_mm=[.5, .5, .5],
                           central_inertia_mm5=[[1,0,0], [0,1,0], [0,0,1]], valid=True)
                 for key, row in design['instances'].items()}
        mesh = dict(bounds_mm=[[0, 0, 0], [1, 1, 1]], vertices=[[0,0,0], [1,0,0], [0,1,0]], triangles=[[0,1,2]])
        def mesh_bytes(objects):
            return gzip.compress(json.dumps(dict(schema_version=1, units='mm', up='+Z', objects=objects)).encode())

        def role(key):
            if key in ('hatch', 'hatch_screw', 'ribbon', 'slide'):
                return 'roof'
            if key in ('antenna', 'sma-male', 'sma-bulkhead', 'coax', 'pv-jack'):
                return 'interconnect'
            return {'battery-carrier': 'battery', 'latch': 'PCB9'}.get(key, key)

        memberships = {role(key): [] for key in ids}
        for key, label in ids.items():
            memberships[role(key)].append(label)
        units = {key: {'members': members, 'step': f'units/{key}.step.gz'}
                 for key, members in memberships.items()}
        coverage = {'pass': True, 'actual_shapes': len(ids), 'baseline_population': 0}
        printed = ids['PCB1']
        row = design['instances'][printed]
        stem = printed.replace('/', '--')
        part = 'parts/' + stem
        links = dict(step=part+'.step', plan=part+'-plan.svg', elevation=part+'-elevation.svg')
        feature = dict(datum_xyz_mm=[0,0,0], source=row['source'], stock_ref=None, features=[],
                       base=dict(id='P', operation='stock'))
        cut = dict(links, stl=part+'.stl', source=row['source'], role=row['role'], descriptor=row,
                   geometry=props[printed], feature_table=feature, features='features.html#'+stem)
        records = {
            'design.json': design, 'inventory.json': design['inventory'], 'wire-schedule.json': design['routing'],
            'exterior.json': design['exterior'], 'stock-schedule.json': design['materials'], 'wire-loads.json': {},
            'fastener-schedule.json': dict(integrated=[], hinge=[], station_local={'battery': []}, purchased=[]),
            'runtime-coverage.json': dict(descriptor=coverage, native=coverage), 'unit-schedule.json': units,
            'native-properties.json': dict(frame='001 enclosure', chassis_origin_mm=[0,0,0], tensor='mm⁵ / mm³',
                                           instances=props, outside_envelopes={}),
            'cut-schedule.json': {printed: cut}, 'report.json': report,
            **{f'cases/{key}.json': value for key, value in cases.items()},
        }
        gzstep = gzip.compress(STEP)
        binary = {
            'assembly.glb': glb_bytes(*tiny_scene()), 'assembly.step.gz': gzstep,
            'mesh.json.gz': mesh_bytes([mesh | row for row in design['instances'].values()]),
            'cases/larger-pack-adverse.step.gz': gzstep,
            'features.html': (f'<section id="{stem}">' +
                              ''.join(f'<a href="{href}">part</a>' for href in links.values()) +
                              '</section>').encode(),
            cut['step']: STEP, cut['plan']: SVG, cut['elevation']: SVG,
            cut['stl']: bytes(80) + struct.pack('<I12fH', 1, *([0.] * 12), 0),
            **{item['step']: gzstep for item in units.values()},
            **{f'{group}-{view}.svg.gz': gzip.compress(SVG) for group in ('all', '0', '1', '2', '3')
               for view in ('plan', 'elevation')},
        }
        for name in audit.COMPARISONS:
            labels = ['comparison/fixture-pack'] if name == 'larger-pack-adverse' else cases[name]['obstruction_ids']
            binary[f'cases/{name}.mesh.json.gz'] = mesh_bytes([dict(mesh, id=key) for key in labels])
        prefix = 'results/mechanical-r2/executed-fixture'
        git, producer, manifest, commit = self.git_fixture(prefix, design, status='executed', flags=flags)

        def seal(changes, binary_changes=None):
            data = {key: json.dumps(value).encode() for key, value in (records | changes).items()}
            data.update(binary | (binary_changes or {}))
            data['runtime.json'] = json.dumps(manifest).encode()
            for key, content in data.items():
                self.file(prefix + '/' + key, content)
            envelope = manifest | dict(finished_at='2026-01-01T00:01:00+00:00', outputs=[
                dict(path=name, sha256=audit.digest(content), bytes=len(content)) for name, content in data.items()])
            raw = json.dumps(envelope).encode()
            self.file(prefix+'/manifest.json', raw)
            return commit('Seal independently hashed synthetic output'), audit.digest(raw)

        good = seal({})
        mutations = []
        for name, field, value in (
            ('nominal-selected', 'collisions', 99), ('nominal-selected', 'invalid', 12),
            ('nominal-selected', 'solid_count', 3000), ('nominal-selected', 'native_pairs', 42),
            ('nominal-selected', 'outside', 7), ('service-extraction', 'operation_count', 1),
            ('service-extraction', 'obstructions', 1), ('old-box-negative-control', 'outside', 42),
            ('commercial-comparator', 'collisions', 42), ('larger-pack-adverse', 'collisions', 42),
            ('worst-supplier-print-tolerance', 'raw_min_pocket_af_mm', 99),
        ):
            altered = deepcopy(report)
            altered['cases'][name][field] = value
            mutations.append((seal({'report.json': altered}), name + '.*summary'))

        def change_case(name, alter, reason):
            rows = deepcopy(cases)
            alter(rows[name])
            revised_report = report | fixture_report(rows)
            mutations.append((seal({'report.json': revised_report, f'cases/{name}.json': rows[name]}), reason))

        change_case('worst-supplier-print-tolerance', lambda row: row.update({'pass': True}), 'tolerance verdict')
        change_case('larger-pack-adverse', lambda row: row.update({'pass': True}), 'adverse pack verdict')
        change_case('old-box-negative-control', lambda row: row.update({'pass': True}), 'comparator verdict')
        change_case('nominal-selected', lambda row: row['containment']['failures'].append(
            {'id': ids['PCB1'], 'overhang_mm': [1, 0, 0]}), 'containment')
        change_case('service-extraction', lambda row: row.update(checks=[{'pass': True}]), 'service operation')
        change_case('service-extraction', lambda row: next(
            op for op in row['checks'] if op['name'] == 'PCB1 wired removal'
        ).update(moving=[ids['PCB2']]), 'service lift')
        def unplug(service):
            return next(op for op in service['checks'] if op['name'] == 'roof unplug')

        def unplug_stage(service, index, **fields):
            unplug(service)['stages'][index].update(fields)

        for index, evidence in (
            (3, {'collisions': [{'pair': ['ribbon', 'wall']}], 'valid': False}),
            (2, {'collisions': [{'pair': ['probe', 'wall']}]}),
            (3, {'valid': False}),
            (0, {'driver': {'pass': True, 'obstacles': [{'id': 'wall'}]}}),
            (1, {'obstacles': [{'id': 'wall'}]}),
        ):
            change_case('service-extraction', lambda row: unplug_stage(row, index, **evidence), 'roof unplug stage')
        first_draw = 3
        first_withdrawal = next(i for i, row in enumerate(unplug(cases['service-extraction'])['stages'])
                                if row['stage'] == 'withdraw ribbon')
        for alter in (
            lambda row: unplug(row)['stages'].pop(first_withdrawal),
            lambda row: unplug(row)['stages'].insert(first_withdrawal, deepcopy(unplug(row)['stages'][first_withdrawal])),
            lambda row: unplug_stage(row, first_withdrawal, stage='unnamed motion'),
            lambda row: unplug(row)['stages'][first_draw].pop('pose'),
            lambda row: unplug_stage(row, first_withdrawal + 1, pose=0),
            lambda row: unplug(row)['stages'][first_withdrawal].pop('tip_mm'),
            lambda row: unplug(row)['stages'][first_draw].pop('contact_gap_mm'),
            lambda row: unplug(row)['stages'][first_draw].pop('valid'),
            lambda row: unplug(row)['displaced'].pop(),
            lambda row: unplug(row)['stationary'].pop(),
            lambda row: unplug(row)['parked_ribbon_points_mm'].pop(),
            lambda row: unplug(row).update(steps=unplug(row)['steps'] | {'step_mm': 14.}),
        ):
            change_case('service-extraction', alter, 'roof unplug')
        swapped = deepcopy(units)
        swapped['battery']['members'], swapped['PCB1']['members'] = swapped['PCB1']['members'], swapped['battery']['members']
        mutations.append((seal({'unit-schedule.json': swapped}), 'unit.*members'))
        empty_step = b'\n'.join(line for line in STEP.splitlines() if not line.startswith(b'#'))
        mutations.append((seal({}, {'assembly.step.gz': gzip.compress(empty_step)}), 'STEP DATA'))
        trailing_step = STEP.replace(b'ENDSEC;\nEND-ISO', b'#2=PRODUCT(\nENDSEC;\nEND-ISO')
        mutations.append((seal({}, {'assembly.step.gz': gzip.compress(trailing_step)}), 'STEP DATA'))

        shutil.rmtree(self.root / prefix)
        (self.root / audit.HELPER).unlink()

        def verify(pinned):
            return audit.audit_run(prefix, self.root, git, producer, *pinned, git_tree=True)

        verified = verify(good)
        self.assertTrue(verified['delivery']['fitted_screen_pass'])
        self.assertFalse(verified['delivery']['case_outcomes']['larger-pack-adverse'])
        self.assertEqual(verified['delivery']['assembly_glb']['triangle_count'], 1)
        self.assertEqual(verified['delivery']['printed_stls'], 1)
        for pinned, reason in mutations:
            with self.subTest(reason=reason, consumer=pinned[0]), self.assertRaisesRegex(ValueError, reason):
                verify(pinned)

    def git_fixture(self, prefix, design, status, flags=None):
        git = audit.DEFAULT_GIT if Path(audit.DEFAULT_GIT).exists() else shutil.which('git')
        def command(*args):
            return subprocess.check_output([git, '-C', str(self.root), *args]).decode().strip()

        def commit(message):
            command('add', '-A')
            command('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                    '-c', 'commit.gpgsign=false', 'commit', '-qm', message)
            return command('rev-parse', 'HEAD')

        command('init', '-q')
        marker = 'Run the synthetic registered study'
        placement_name = 'placement.json'
        placement = json.dumps(design).encode()
        placement_row = {'path': placement_name, 'sha256': audit.digest(placement)}
        self.file(placement_name, placement)
        protocol = {'status': 'frozen', 'placement_freeze_path': placement_name,
                    'execution_commit_subject': marker, 'stage_id': design['stage'],
                    'run_id': prefix.rsplit('/', 1)[-1], 'expected_tools': {}, 'cases': list(audit.CASES),
                    'source_inputs': [placement_row], 'commit_required_paths': [audit.PROTOCOL, placement_name]}
        protocol_data = json.dumps({'system_execution': protocol}).encode()
        self.file(audit.PROTOCOL, protocol_data)
        producer = commit(marker)
        self.file(audit.SCRIPT, Path(audit.__file__).read_bytes())
        self.file(audit.HELPER, (Path(audit.__file__).parents[1] / audit.HELPER).read_bytes())
        manifest = dict(stage_id=protocol['stage_id'], run_id=protocol['run_id'], status=status,
                        source_repository='https://github.com/pwdel/autonomous-crawler-lab',
                        source_commit=producer, started_at='2026-01-01T00:00:00+00:00',
                        frozen_descriptor_canonical_sha256=audit.digest(audit.canonical(json.loads(placement))),
                        inputs=[placement_row, {'path': audit.PROTOCOL, 'sha256': audit.digest(protocol_data)}],
                        tools={}, cases=list(audit.CASES), units=audit.UNITS)
        return git, producer, manifest | (flags or {}), commit

    def test_sparse_git_run_pins_tree_and_streams_only_committed_bytes(self):
        prefix = 'results/mechanical-r2/synthetic-run'
        git, producer, manifest, commit = self.git_fixture(prefix, {'stage': 'synthetic-stage'}, 'execution_failed')
        step = b'\n'.join(line for line in STEP.splitlines() if not line.startswith(b'#'))
        outputs = {'runtime.json': json.dumps(manifest).encode(),
                   'execution-failure.json': b'{"traceback":"synthetic failed run"}',
                   'runtime-coverage.json': b'{}', 'payload/partial.step.gz': gzip.compress(step)}
        for name, data in outputs.items():
            self.file(prefix + '/' + name, data)
        manifest.update(finished_at='2026-01-01T00:01:00+00:00', outputs=[
            dict(path=name, sha256=audit.digest(data), bytes=len(data)) for name, data in outputs.items()])
        manifest_bytes = json.dumps(manifest).encode()
        self.file(prefix + '/manifest.json', manifest_bytes)
        acquired_hash = audit.digest(manifest_bytes)
        consumer = commit('Retain exact run outputs')
        self.file(prefix + '/unexpected.txt', b'unrecorded')
        extra_consumer = commit('Add unrecorded output')
        (self.root / prefix / 'unexpected.txt').unlink()
        (self.root / prefix / 'payload/partial.step.gz').unlink()
        missing_consumer = commit('Remove one committed output')
        self.file(prefix + '/payload/partial.step.gz', b'x' * len(outputs['payload/partial.step.gz']))
        changed_consumer = commit('Change one committed output')
        (self.root / prefix / 'payload/partial.step.gz').unlink()
        (self.root / prefix / 'payload/partial.step.gz').symlink_to('../runtime.json')
        symlink_consumer = commit('Replace committed output with a symlink')
        shutil.rmtree(self.root / prefix)
        (self.root / audit.HELPER).unlink()

        def verify(revision):
            return audit.audit_run(prefix, self.root, git, producer, revision, acquired_hash, git_tree=True)

        self.assertFalse((self.root / prefix).exists())
        result = verify(consumer)
        self.assertEqual(result['output_source'], 'committed Git tree')
        self.assertEqual(result['verified_output_files'], 4)
        self.assertIsNone(result['delivery'])
        tree = audit.GitRun(self.root, git, consumer, prefix)
        with self.assertRaisesRegex(ValueError, 'STEP DATA'):
            audit.check_step(tree / 'payload/partial.step.gz')
        for revision, reason in ((extra_consumer, 'output tree mismatch'),
                                 (missing_consumer, 'output tree mismatch'),
                                 (changed_consumer, 'SHA-256'), (producer, 'manifest'),
                                 (symlink_consumer, 'nonregular')):
            with self.subTest(revision=revision), self.assertRaisesRegex(ValueError, reason):
                verify(revision)


if __name__ == '__main__':
    unittest.main()
