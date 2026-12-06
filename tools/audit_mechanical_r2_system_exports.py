"""Verify an acquired integrated rover delivery without executing its producer."""
import argparse
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
import gzip
import hashlib
from html.parser import HTMLParser
import json
import math
import os
from pathlib import Path
import platform
import re
import stat
import struct
import subprocess
import xml.etree.ElementTree as ET

CASES = (
    'nominal-selected', 'worst-supplier-print-tolerance', 'service-extraction',
    'old-box-negative-control', 'commercial-comparator', 'larger-pack-adverse',
)
COMPARISONS = CASES[-3:]
FIELD_TRAYS = ('battery', 'ESC', 'GNSS', *(f'PCB{index}' for index in range(1, 12)))
PROTOCOL = 'configs/mechanical-r2/protocol.json'
HELPER = 'pcb/export_glb.py'
SCRIPT = 'tools/audit_mechanical_r2_system_exports.py'
DEFAULT_GIT = '/Library/Developer/CommandLineTools/usr/bin/git'
UNITS = {'length': 'mm', 'volume': 'mm3', 'central_volume_inertia': 'mm5'}
NOMINAL_CHECKS = {
    'materials', 'docking', 'local_retention', 'coverage', 'pairs', 'containment',
    'clearance', 'seating', 'exterior', 'routing', 'printed_ligaments', 'reaction_coverage', 'reimport',
}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def decode(data):
    def pairs(entries):
        result = dict(entries)
        require(len(result) == len(entries), 'duplicate JSON key')
        return result

    def decimal(value):
        number = float(value)
        require(math.isfinite(number), 'nonfinite JSON number')
        return number

    return json.loads(data, object_pairs_hook=pairs, parse_float=decimal, parse_constant=decimal)


def stamp(value):
    parsed = datetime.fromisoformat(value)
    require(parsed.utcoffset() is not None, 'run timestamp lacks timezone')
    return parsed


def safe_path(name):
    require(isinstance(name, str) and all(part not in ('', '.', '..') for part in name.split('/'))
            and not any(ch in '\\:' or ord(ch) < 32 or ord(ch) == 127 for ch in name),
            f'invalid relative path {name!r}')
    return name


def hex_value(value, width):
    require(isinstance(value, str) and re.fullmatch(f'[0-9a-f]{{{width}}}', value),
            f'expected {width} lowercase hexadecimal digits')


def records(rows):
    result = {}
    for row in rows:
        name = safe_path(row['path'])
        require(name not in result, f'duplicate manifest path {name}')
        hex_value(row['sha256'], 64)
        result[name] = row
    return result


def git_command(repo, git, *args):
    return [git, '-C', str(repo), *args]


def git_environment():
    return dict(os.environ, GIT_NO_LAZY_FETCH='1', GIT_NO_REPLACE_OBJECTS='1')


def git_object(repo, git, kind, revision):
    try:
        return subprocess.check_output(
            git_command(repo, git, 'cat-file', kind, revision), env=git_environment(),
        )
    except subprocess.CalledProcessError as exc:
        raise ValueError(f'Git {kind} unavailable at {revision}') from exc


def git_blob(repo, git, commit, name):
    hex_value(commit, 40)
    safe_path(name)
    return git_object(repo, git, 'blob', f'{commit}:{name}')


def verify_inputs(repo, git, manifest):
    commit = manifest['source_commit']
    inputs = records(manifest['inputs'])
    protocol_bytes = git_blob(repo, git, commit, PROTOCOL)
    frozen = decode(protocol_bytes)['system_execution']
    required = frozen['commit_required_paths']
    require(len(required) == len(inputs) and set(required) == inputs.keys() and PROTOCOL in inputs,
            'manifest inputs differ from committed protocol closure')
    expected = records(frozen['source_inputs'])
    require(expected.keys() == inputs.keys() - {PROTOCOL}
            and all(row['sha256'] == inputs[name]['sha256'] for name, row in expected.items()),
            'manifest input hashes differ from frozen protocol')
    for name in inputs:
        data = protocol_bytes if name == PROTOCOL else git_blob(repo, git, commit, name)
        require(digest(data) == inputs[name]['sha256'], f'committed input SHA-256 mismatch: {name}')
    require(frozen['status'] == 'frozen' and frozen['stage_id'] == manifest['stage_id']
            and frozen['run_id'] == manifest['run_id'] and frozen['expected_tools'] == manifest['tools']
            and frozen['cases'] == manifest['cases'] == list(CASES) and manifest['units'] == UNITS,
            'manifest disagrees with frozen run identity, cases, units or tools')
    message = git_object(repo, git, 'commit', commit).partition(b'\n\n')[2]
    marker = message.decode().split('\n', 1)[0]
    require(marker == frozen['execution_commit_subject'], 'producer commit lacks the frozen execution marker')
    placement = frozen['placement_freeze_path']
    require(placement in expected, 'placement missing from committed closure')
    return decode(git_blob(repo, git, commit, placement)), inputs[placement], len(inputs)


class GitRun:
    """Exact committed run tree. No checkout paths are consulted."""

    def __init__(self, repo, git, commit, prefix):
        self.repo = repo
        self.git = git
        self.name = safe_path(prefix).rsplit('/', 1)[-1]
        hex_value(commit, 40)
        try:
            entries = subprocess.check_output(
                git_command(repo, git, 'ls-tree', '-rzt', '--full-tree', commit, '--', ':(literal)' + prefix),
                env=git_environment(),
            )
        except subprocess.CalledProcessError as error:
            raise ValueError(f'committed run tree unavailable at {commit}:{prefix}') from error
        self.files = {}
        self.dirs = set()
        for entry in entries.split(b'\0')[:-1]:
            fields, pathname = entry.split(b'\t', 1)
            mode, kind, oid = fields.decode('ascii').split()
            path = pathname.decode('utf-8')
            if mode == '040000' and kind == 'tree' and (path == prefix or prefix.startswith(path + '/')):
                continue
            require(path.startswith(prefix + '/'), f'nonregular committed run tree entry: {path}')
            name = safe_path(path[len(prefix) + 1:])
            if mode == '040000' and kind == 'tree':
                self.dirs.add(name)
            else:
                require(kind == 'blob' and mode in {'100644', '100755'},
                        f'nonregular committed run tree entry: {path}')
                hex_value(oid, 40)
                self.files[name] = oid

    def __truediv__(self, name):
        require(name in self.files, f'missing committed output: {name}')
        return GitRunFile(self.repo, self.git, name, self.files[name])


class GitRunFile:
    def __init__(self, repo, git, path, oid):
        self.repo = repo
        self.git = git
        self.name = Path(path).name
        self.suffix = Path(path).suffix
        self.oid = oid

    @contextmanager
    def open(self, mode):
        require(mode == 'rb', 'Git output streams are binary')
        with subprocess.Popen(git_command(self.repo, self.git, 'cat-file', 'blob', self.oid),
                              stdout=subprocess.PIPE, env=git_environment()) as process:
            try:
                yield process.stdout
            finally:
                process.stdout.close()
            require(process.wait() == 0, f'committed output blob unavailable: {self.name}')

    def read_bytes(self):
        with self.open('rb') as source:
            return source.read()

    def read_text(self, encoding):
        return self.read_bytes().decode(encoding)


def filesystem_tree(root, expected_dirs):
    require(root.is_dir() and not root.is_symlink(), 'run directory must be a real directory')
    seen = set()
    for current, dirs, files in os.walk(root):
        for leaf in dirs + files:
            path = Path(current) / leaf
            name = path.relative_to(root).as_posix()
            mode = path.lstat().st_mode
            require(stat.S_ISREG(mode) or (stat.S_ISDIR(mode) and name in expected_dirs),
                    f'nonregular or unexpected output tree entry: {name}')
            if stat.S_ISREG(mode):
                seen.add(name)
    return seen


def verify_outputs(root, entries):
    expected = entries.keys() | {'manifest.json'}
    require('manifest.json' not in entries, 'manifest must be excluded from its own outputs')
    expected_dirs = {p.as_posix() for name in expected for p in Path(name).parents} - {'.'}
    if isinstance(root, GitRun):
        require(root.dirs == expected_dirs, 'output tree mismatch in committed directories')
        seen = root.files.keys()
    else:
        seen = filesystem_tree(root, expected_dirs)
    require(seen == expected,
            f'output tree mismatch: missing {sorted(expected-seen)}, extra {sorted(seen-expected)}')
    for name, row in entries.items():
        length = 0
        hasher = hashlib.sha256()
        with (root / name).open('rb') as source:
            while chunk := source.read(1048576):
                length += len(chunk)
                hasher.update(chunk)
        require(type(row['bytes']) is int and length == row['bytes'],
                f'output byte count mismatch: {name}')
        require(hasher.hexdigest() == row['sha256'], f'output SHA-256 mismatch: {name}')


@contextmanager
def decompressed(path):
    with path.open('rb') as raw:
        if path.suffix == '.gz':
            with gzip.GzipFile(fileobj=raw, mode='rb') as source:
                yield source
        else:
            yield raw


STEP_INSTANCE = re.compile(rb'#[1-9][0-9]*\s*=\s*(?:\(\s*)?[A-Z_][A-Z_0-9]*\s*\(')
STEP_TOKENS = re.compile(rb"/\*|\*/|''|['();]")


def check_step(path):
    with decompressed(path) as source:
        require(source.readline().strip() == b'ISO-10303-21;'
                and source.readline().strip() == b'HEADER;', f'invalid STEP header: {path.name}')
        schema = False
        for line in source:
            schema |= bool(re.match(rb'\s*FILE_SCHEMA\s*\(', line))
            if line.strip() == b'ENDSEC;':
                break
        require(schema and source.readline().strip() == b'DATA;', f'invalid STEP header: {path.name}')
        check_step_data(source, path.name)


def check_step_data(source, name):
    """Check record boundaries in the Open CASCADE Part 21 DATA layout."""
    found = closed = trailer = comment = active = quoted = False
    depth = 0
    for line in source:
        text = line.strip()
        while text:
            if not active:
                if comment or text.startswith(b'/*'):
                    start = 0 if comment else 2
                    end = text.find(b'*/', start)
                    comment = end < 0
                    text = b'' if comment else text[end + 2:].lstrip()
                    continue
                if closed:
                    require(not trailer and text == b'END-ISO-10303-21;', f'invalid STEP DATA trailer: {name}')
                    trailer = True
                    break
                if text == b'ENDSEC;':
                    require(found, f'empty STEP DATA section: {name}')
                    closed = True
                    break
                require(STEP_INSTANCE.match(text), f'invalid STEP DATA instance: {name}')
                active = True
            elif not (quoted or comment):
                require(text not in (b'ENDSEC;', b'END-ISO-10303-21;') and not STEP_INSTANCE.match(text),
                        f'unterminated STEP DATA instance: {name}')

            for match in STEP_TOKENS.finditer(text):
                token = match[0]
                if comment:
                    if token == b'*/':
                        comment = False
                elif token == b"'":
                    quoted = not quoted
                elif not quoted:
                    if token == b'/*':
                        comment = True
                    elif token == b'(':
                        depth += 1
                    elif token == b')':
                        depth -= 1
                        require(depth >= 0, f'unbalanced STEP DATA instance: {name}')
                    elif token == b';':
                        require(depth == 0, f'unbalanced STEP DATA instance: {name}')
                        found, active = True, False
                        text = text[match.end():].lstrip()
                        break
            else:
                break
    require(found and closed and trailer and not (active or comment or quoted),
            f'incomplete STEP DATA section: {name}')


def check_stl(path):
    triangle = struct.Struct('<12fH')
    with path.open('rb') as source:
        header = source.read(84)
        require(len(header) == 84, f'truncated binary STL header: {path.name}')
        count, = struct.unpack_from('<I', header, 80)
        length = 0
        while chunk := source.read(triangle.size * 16384):
            require(len(chunk) % triangle.size == 0, f'incomplete binary STL triangle: {path.name}')
            length += len(chunk)
            require(all(all(math.isfinite(value) for value in record[:12])
                        for record in triangle.iter_unpack(chunk)), f'nonfinite STL normal or vertex: {path.name}')
    require(count > 0 and length == count * triangle.size, f'invalid binary STL triangle count: {path.name}')
    return count


def unit_members(design):
    files = {}
    routing = design['routing']
    mounted = {row['screw']: row['station'] for row in design['mounts'] if row['station'] in FIELD_TRAYS}
    pack = {key for key in routing.get('pack_removed', []) if not key.startswith('J1103/J1103-clip')}
    receiver = set(routing.get('receiver_removed', []))
    for label, row in design['instances'].items():
        group = row.get('travels_with') or row['group']
        if label in receiver:
            unit = 'receiver'
        elif label in pack:
            unit = 'battery'
        elif label in mounted:
            unit = mounted[label]
        elif group in FIELD_TRAYS:
            unit = group
        elif row['layer'] == -1:
            unit = 'chassis'
        elif row['layer'] in (3, 4) and not row.get('lid_stationary'):
            unit = 'roof'
        else:
            unit = 'interconnect'
        files.setdefault(unit, set()).add(label)
    return files


def partition(units, labels, expected_units=None):
    members = Counter()
    files = set()
    if expected_units is not None:
        require(expected_units.keys() == units.keys(), 'unit schedule names differ from frozen service groups')
    for key, row in units.items():
        require(safe_path(key) == key and '/' not in key, f'invalid unit name: {key}')
        step = f'units/{key}.step.gz'
        require(row['step'] == step and isinstance(row['members'], list) and row['members'],
                f'invalid standalone unit schedule: {key}')
        if expected_units is not None:
            require(Counter(row['members']) == Counter(expected_units[key]),
                    f'unit {key} members differ from frozen service groups')
        members.update(row['members'])
        files.add(step)
    require(bool(members) and members == Counter(labels), 'unit schedule does not partition installed labels')
    return files


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def vector(value):
    return isinstance(value, list) and len(value) == 3 and all(map(finite, value))


def box(value):
    return (isinstance(value, list) and len(value) == 2 and all(map(vector, value))
            and all(a <= b for a, b in zip(*value)))


def check_mesh(path, instances=None, properties=None):
    with decompressed(path) as source:
        mesh = decode(source.read())
    require(mesh['schema_version'] == 1 and mesh['units'] == 'mm' and mesh['up'] == '+Z',
            f'invalid mesh frame or units: {path.name}')
    labels = set()
    for item in mesh['objects']:
        key = item['id']
        require(key not in labels and box(item['bounds_mm']), f'duplicate mesh ID or invalid bounds: {key}')
        labels.add(key)
        bounds = item['bounds_mm']
        if instances is not None:
            require(key in instances and all(item[field] == instances[key][field]
                    for field in ('source', 'role', 'reference', 'group', 'layer')),
                    f'mesh identity differs from frozen descriptor: {key}')
            require(all(abs(a-b) <= .15 for v, w in zip(bounds, properties[key]['bounds_mm'])
                        for a, b in zip(v, w)), f'mesh bounds differ from native properties: {key}')
        vertices, triangles = item['vertices'], item['triangles']
        require(vertices and triangles and all(vector(v) for v in vertices), f'empty or invalid mesh: {key}')
        require(all(all(a-.15 <= x <= b+.15 for a, x, b in zip(bounds[0], v, bounds[1])) for v in vertices),
                f'vertex outside mesh bounds: {key}')
        require(all(len(face) == 3 and all(type(i) is int and 0 <= i < len(vertices) for i in face)
                    for face in triangles), f'invalid triangle index: {key}')
    require(bool(labels) and (instances is None or labels == instances.keys()),
            f'mesh does not cover its expected population: {path.name}')
    return labels


def check_properties(design, native):
    instances, properties = design['instances'], native['instances']
    require(instances and properties.keys() == instances.keys(),
            'native property identities differ from frozen descriptor')
    require(native['frame'] == design['stage'].rsplit('-', 1)[-1] + ' enclosure'
            and native['chassis_origin_mm'] == design['chassis_origin_mm']
            and 'mm⁵' in native['tensor'] and 'mm³' in native['tensor'],
            'native property frame or units differ')
    for key, prop in properties.items():
        row = instances[key]
        refs = sorted(set(filter(None, [row.get('reference'), *row.get('references', [])])))
        require(row['id'] == key and prop['references'] == refs
                and all(prop[field] == row.get(field) for field in ('group', 'role', 'parent', 'stock_ref')),
                f'native property identity mismatch: {key}')
        require(type(prop['valid']) is bool and finite(prop['volume_mm3']) and vector(prop['com_mm'])
                and box(prop['bounds_mm']) and len(prop['central_inertia_mm5']) == 3
                and all(map(vector, prop['central_inertia_mm5'])), f'invalid native property numerics: {key}')
    return properties


def pair_outcome(row, full=False):
    outcome = row['solid_count'] > 0 and not any(row[key] for key in ('invalid', 'collisions', 'errors'))
    require(row['candidate_count'] == len(row['native_pairs']) + len(row['errors']),
            'native pair candidate count disagrees with persisted evidence')
    if full:
        outcome = outcome and not row['empty_objects'] and not row['dangling_contacts']
    return outcome


def summary_row(name, case):
    checks = {key: row['pass'] for key, row in case.items() if isinstance(row, dict) and 'pass' in row}
    require(type(case['pass']) is bool and all(type(flag) is bool for flag in checks.values()),
            f'{name} case outcome or subcheck must be boolean')
    summary = {'pass': case['pass'], 'checks': checks, 'report': f'cases/{name}.json'}
    if name == 'nominal-selected':
        pairs = case['pairs']
        summary.update(collisions=len(pairs['collisions']), invalid=len(pairs['invalid']),
                       solid_count=pairs['solid_count'], native_pairs=pairs['candidate_count'])
    elif name == 'service-extraction':
        operations = case['checks']
        require(all(type(row['pass']) is bool for row in operations), 'service operation verdict must be boolean')
        summary.update(operation_count=len(operations), obstructions=sum(not row['pass'] for row in operations))
    elif name == 'worst-supplier-print-tolerance':
        summary['raw_min_pocket_af_mm'] = case['raw_min_pocket_af_mm']
    elif name == 'larger-pack-adverse':
        summary['collisions'] = len(case['collisions'])
    if 'containment' in case:
        summary['outside'] = len(case['containment']['failures'])
    if 'obstructions' in case:
        summary['collisions'] = len(case['obstructions']['collisions'])
    return summary


def check_containment(row, design):
    labels = {key for key, item in design['instances'].items()
              if (item['layer'] in (0, 1, 2) and not key.startswith('frame/'))
              or (item['layer'] == 5 and not item.get('external_route'))}
    failures = row['failures']
    require(type(row['tested']) is int and row['tested'] == len(labels) and box(row['limit_mm'])
            and row['pass'] is (bool(labels) and not failures), 'containment verdict or tested population disagrees')
    ids = {failure['id'] for failure in failures}
    require(len(ids) == len(failures) and ids <= labels and all(
        vector(failure['overhang_mm']) and min(failure['overhang_mm']) >= 0
        and max(failure['overhang_mm']) > 1e-5 for failure in failures), 'containment failure evidence disagrees')


def travel_outcome(row):
    outcome = not row['obstacles']
    require(row['pass'] is outcome, 'service motion or adverse withdrawal disagrees with obstacles')
    return outcome


def screw_outcome(row):
    driver = travel_outcome(row['driver'])
    withdrawal = travel_outcome(row['withdrawal'])
    require(row['pass'] is (driver and withdrawal), 'service screw release verdict disagrees')
    return row['pass']


def service_lifts(design, remaining, operations):
    routing = design['routing']
    groups = routing.get('paired_stations', [])
    covered = set()
    removed = set()
    names = []
    for tray in FIELD_TRAYS:
        if tray in covered:
            continue
        group = next((items for items in groups if tray in items), [tray])
        name = ' + '.join(group) + ' wired removal'
        names.append(name)
        row = operations.get(name, {})
        screws = [mount['screw'] for mount in design['mounts'] if mount['station'] in group]
        moving = {key for key in remaining - set(screws)
                  if any(design['instances'][key].get(field) in group for field in ('group', 'travels_with'))}
        require(row.get('stations') == group and moving and Counter(row.get('moving', [])) == Counter(moving)
                and row['removed'] == screws and [tool['screw'] for tool in row['tools']] == screws,
                f'service lift members or releases differ: {name}')
        tools = [screw_outcome(tool) for tool in row['tools']]
        stages = [travel_outcome(stage) for stage in row['stages']]
        require(stages and row['pass'] is (all(stages) and not row['connection_errors'] and all(tools))
                and bool(row['obstacles']) == (not all(stages)), f'service lift verdict disagrees: {name}')
        covered.update(group)
        removed.update(moving)
        removed.update(screws)
    return names, covered, removed


def roof_motion_schedule(spec):
    """Expected persisted probe, lock, and ribbon poses from the frozen release specification."""
    travel = spec['flap_travel_mm']
    angle = spec['flap_angle_deg']
    rise = spec['lock_rise_mm']
    draw = spec['draw_mm']
    steps = round(draw / spec['step_mm'])
    return [
        ('insert latch probe', 0),
        *(('draw lock flap', travel * i / 5) for i in range(6)),
        *(('tilt flap', angle * i / 4) for i in range(1, 5)),
        ('withdraw latch probe', travel),
        *(('loosen captive lock', pose) for pose in (0, rise / 2, rise)),
        *(('withdraw ribbon', i * draw / steps) for i in range(steps + 1)),
        *(('lock tip at park', pose) for pose in (rise / 2, 0)),
    ]


def check_roof_motion(stage, name, pose):
    recorded = stage['pose']
    require(stage['stage'] == name and finite(recorded) and math.isclose(recorded, pose, abs_tol=1e-10, rel_tol=0),
            f'expected {name} at pose {pose}')
    valid = stage.get('valid', True)
    require(isinstance(stage['collisions'], list) and type(valid) is bool,
            'collision or validity evidence is malformed')
    if name in ('draw lock flap', 'tilt flap'):
        gap = stage['contact_gap_mm']
        require(finite(gap) and gap >= 0 and stage['valid'] is (gap <= .01),
                'probe contact gap and validity evidence disagree')
    if name == 'withdraw ribbon':
        length, volume = stage['length_mm'], stage['volume_mm3']
        require('valid' in stage and vector(stage['tip_mm']) and finite(stage['turn_x_mm'])
                and stage['radius_mm'] == 8 and finite(length) and finite(volume),
                'ribbon pose witnesses are missing or invalid')
        if valid:
            require(abs(length - 500) <= 1e-5 and math.isclose(volume, 1600, rel_tol=1e-5),
                    'valid ribbon pose disagrees with recorded length or volume')
    require(stage['pass'] is (not stage['collisions'] and valid),
            'motion verdict disagrees with collision or validity evidence')


def check_roof_unplug(unplug, design, remaining):
    exterior = design['exterior']
    spec = exterior['lid_release']
    removed = spec['removed']
    require(removed and unplug['removed'] == removed and unplug.get('steps') == spec,
            'roof unplug frozen release specification or removal population differs')
    hatch = [(f'hatch removal {part}', None) for part in [*removed[1:], removed[0]]]
    schedule = hatch + roof_motion_schedule(spec)
    stages = unplug['stages']
    require(len(stages) == len(schedule), 'roof unplug stage population differs from the frozen sequence')
    for index, (stage, (name, pose)) in enumerate(zip(stages, schedule)):
        try:
            if pose is not None:
                check_roof_motion(stage, name, pose)
            else:
                require(stage['stage'] == name, 'hatch removal order or identity differs')
                if index == len(hatch) - 1:
                    travel_outcome(stage)
                else:
                    require(stage['screw'] == removed[index + 1], 'hatch screw identity differs')
                    screw_outcome(stage)
        except (KeyError, ValueError) as error:
            raise ValueError(f'roof unplug stage {index + 1} ({name}): {error}') from error

    instances = design['instances']
    stationary = sorted(key for key, row in instances.items() if row.get('lid_stationary'))
    latch = 'exterior/host-latch'
    displaced = {*spec['slide_keys'], 'exterior/fpc', latch}
    require(unplug.get('stationary') == stationary and Counter(unplug.get('displaced', [])) == Counter(displaced)
            and displaced | set(removed) <= remaining, 'roof unplug stationary or displaced population differs')
    points = unplug['parked_ribbon_points_mm']
    last_ribbon = stages[-3]
    require(points and len(points) == len(exterior['routes']['fpc']['points']) and all(map(vector, points))
            and points[-1] == last_ribbon['tip_mm'] and points[2][0] == last_ribbon['turn_x_mm'],
            'roof unplug parked ribbon witnesses disagree with the final withdrawal pose')
    clearance = points[-1][0] - spec['frame_overhang_x_mm']
    require(unplug['parked_tip_clearance_mm'] == clearance, 'roof unplug parked tip clearance disagrees')
    fixed_leads = {f'exterior/{key}' for key in ('antenna', 'sma-male', 'sma-bulkhead', 'coax', 'pv-jack')}
    expected = (all(stage['pass'] for stage in stages) and clearance >= 2
                and fixed_leads | {latch} <= set(stationary)
                and not (displaced - {latch}) & set(stationary)
                and all(instances[key]['role'] != 'cable' for key in removed))
    require(unplug['pass'] is expected, 'roof unplug sequence verdict disagrees')


def check_service(service, design):
    rows = service['checks']
    names = [row.get('name') for row in rows]
    require(all(isinstance(name, str) and name for name in names) and len(set(names)) == len(names),
            'service operation names must be nonempty and distinct')
    operations = dict(zip(names, rows))
    expected = set()
    for station, cassette in design['local']['stations'].items():
        for sweep in cassette['sweeps']:
            if sweep['operation'] == 'static keepout' and any(term in sweep['name'] for term in
                    ('vent', 'antenna in air', 'thermal', 'actuator reach', 'toggle actuation')):
                expected.add(f"{station}/{sweep['name']}")
    expected.update(sweep['name'] + ' tool' for sweep in design['local']['stations']['battery']['sweeps']
                    if 'bridge' in sweep['name'])

    def operation(name):
        expected.add(name)
        require(name in operations, f'missing service operation: {name}')
        return operations[name]

    for name in expected.copy():
        travel_outcome(operation(name))

    def release(screw):
        row = operation(screw + ' release')
        require(row['screw'] == screw, f'service screw identity differs: {screw}')
        screw_outcome(row)

    routing = design['routing']
    pack_spec = routing.get('pack_service', {})
    instances = design['instances']
    remaining = instances.keys() - set(pack_spec.get('floor_disconnect', []))
    for mount in design['mounts']:
        if mount['station'] == 'band-base':
            release(mount['screw'])
            remaining.discard(mount['screw'])
    floor = {key for key in remaining if instances[key]['layer'] == -1}
    under = operation('release underside with chassis')
    require(Counter(under['moving']) == Counter(floor), 'service underside moving population disagrees')
    travel_outcome(under)
    remaining -= floor | set(pack_spec.get('removed', []))
    for index in (0, 1):
        bridge = f'battery/battery-bridge{index}'
        for screw in (bridge+'0-screw', bridge+'1-screw'):
            release(screw)
            remaining.discard(screw)
        travel_outcome(operation(bridge+' removal'))
        remaining -= {bridge, bridge+'-pad'}

    pack = operation('disconnect pack and remove with both factory leads')
    pack_checks = [screw_outcome(row) if 'screw' in row else travel_outcome(row) for row in pack['checks']]
    samples = pack['samples']
    require(pack_checks and samples and all(type(row['pass']) is bool and (
        row['pass'] is False or not (row['collisions'] or row['errors'] or row['geometry_failures'])) for row in samples)
        and pack['pass'] is (all(pack_checks) and all(row['pass'] for row in samples)),
        'service pack release checks disagree')
    require(service['removed_pack'] == routing.get('pack_removed', []), 'service pack removal population differs')
    remaining -= set(service['removed_pack'])
    unplug = operation('roof unplug')
    check_roof_unplug(unplug, design, remaining)
    remaining -= set(unplug['removed'])
    for mount in design['mounts']:
        if mount['station'] == 'band-3':
            release(mount['screw'])
            remaining.discard(mount['screw'])
    lid = {key for key in remaining if instances[key]['layer'] in (3, 4) and not instances[key].get('lid_stationary')}
    roof = operation('roof assembly removal')
    require(Counter(roof['moving']) == Counter(lid), 'service roof moving population disagrees')
    travel_outcome(roof)
    remaining -= lid
    receiver = operation('release both ends of receiver harness and parked AUX')
    require(Counter(receiver['moving']) == Counter(routing.get('receiver_removed', [])),
            'service receiver moving population differs')
    travel_outcome(receiver)
    remaining -= set(receiver['moving'])
    lifts, covered, removed = service_lifts(design, remaining, operations)
    expected.update(lifts)
    pack_transition = operation('pack removal transitions to open rack')
    pack_missing = 'battery/BT1' not in service['removed_pack']
    require(pack_transition['missing_removal_record'] is pack_missing
            and pack_transition['pass'] is (not pack_missing), 'service pack transition disagrees')
    population = operation('independent service population')
    require(service['field_trays'] == list(FIELD_TRAYS) and population['missing'] == sorted(set(FIELD_TRAYS)-covered)
            and population['pass'] is (covered == set(FIELD_TRAYS))
            and Counter(service['passive_core']) == Counter(remaining - removed),
            'service field or passive population disagrees')
    require(set(operations) == expected and service['pass'] is all(row['pass'] for row in rows),
            'service operation population or verdict disagrees')


def check_tolerance(case):
    rows = case['fasteners']
    for row in rows:
        bore = row['raw_bore_mm']
        pocket = row['raw_pocket_af_mm']
        bore_ok = bore is not None and finite(bore) and bore >= row['shank_mm']
        pocket_ok = pocket is not None and finite(pocket) and pocket >= row['nut_af_mm']
        recorded_pocket = row['pocket_pass']
        require(row['bore_pass'] is bore_ok and (recorded_pocket is pocket_ok or
                (recorded_pocket is None and bool(row.get('pocket_exclusion'))))
                and row['pass'] is (bore_ok and recorded_pocket is not False),
                f'raw tolerance fastener verdict disagrees: {row["screw"]}')
    bore_failures = [row['screw'] for row in rows if not row['bore_pass']]
    pocket_failures = [row['screw'] for row in rows if row['pocket_pass'] is False]
    require(case['bore_failures'] == bore_failures and case['pocket_failures'] == pocket_failures,
            'raw tolerance failure lists disagree')
    for field in ('raw_bore_mm', 'raw_pocket_af_mm'):
        minimum = min((row[field] for row in rows if row[field] is not None), default=None)
        require(case[field.replace('raw_', 'raw_min_')] == minimum, f'raw tolerance minimum {field} disagrees')
    require(case['pass'] is (bool(rows) and not (case['assembly_spacing_failures'] or bore_failures or pocket_failures)),
            'raw tolerance verdict disagrees with recorded failure criteria')


def verdict(manifest, report, cases, design):
    require(set(report['cases']) == set(cases) == set(CASES), 'six-case coverage mismatch')
    for name, case in cases.items():
        require(canonical(report['cases'][name]) == canonical(summary_row(name, case)),
                f'{name} report summary disagrees with persisted case')
    nominal = cases['nominal-selected']
    checks = report['cases']['nominal-selected']['checks']
    require(set(checks) == NOMINAL_CHECKS and nominal['pass'] is all(checks.values()),
            'selected verdict disagrees with static subchecks')
    check_containment(nominal['containment'], design)
    clearance = nominal['clearance']
    require(clearance['limit_mm'] == 2 and clearance['failures'] ==
            [row for row in clearance['distance_tests'] if row['distance_mm'] < 2 - 1e-6]
            and clearance['pass'] is (not clearance['failures']), 'selected clearance evidence disagrees')
    original, reimport = nominal['pairs'], nominal['reimport']
    post = reimport['pair_report']
    require(original['pass'] is pair_outcome(original, full=True)
            and post['pass'] is pair_outcome(post) and post['solid_count'] == reimport['matched']
            and reimport['matched'] + len(reimport['missing']) == original['solid_count']
            and type(reimport['valid']) is bool, 'STEP reimport pair accounting disagrees')
    reimport_pass = reimport['valid'] and post['pass'] and not (reimport['missing'] or reimport['extra'])
    require(reimport['pass'] is reimport_pass, 'STEP reimport verdict disagrees')
    service = cases['service-extraction']
    check_service(service, design)
    check_tolerance(cases['worst-supplier-print-tolerance'])
    for name in COMPARISONS[:2]:
        case = cases[name]
        check_containment(case['containment'], design)
        check_containment(case['gross_exterior_envelope'], design)
        obstructions = case['obstructions']
        require(obstructions['pass'] is pair_outcome(obstructions, full=True)
                and case['pass'] is (case['containment']['pass'] and obstructions['pass']),
                f'{name} comparator verdict disagrees with containment or obstruction evidence')
    adverse = cases['larger-pack-adverse']
    withdrawal = travel_outcome(adverse['withdrawal'])
    require(type(adverse['mating_mismatch']) is bool and adverse['pass'] is (
        pair_outcome(adverse, full=True) and not adverse['mating_mismatch'] and withdrawal),
        'adverse pack verdict disagrees with pairs, withdrawal or connector mismatch')
    expected = dict(selected_static_pass=nominal['pass'], wired_service_pass=service['pass'],
                    fitted_screen_pass=nominal['pass'] and service['pass'])
    for key, flag in expected.items():
        require(report[key] is flag and manifest[key] is flag, f'final {key} disagreement')
    require(report['physical_acceptance'] is False and report['charging_enabled'] is False
            and type(report['pack_count']) is int and report['pack_count'] == 1,
            'report disagrees with modeled scope or selected pack count')
    return expected | dict(step_reimport_pass=reimport_pass, case_outcomes={name: row['pass'] for name, row in cases.items()},
                           physical_acceptance=False, charging_enabled=False)


def consumer(repo, git, commit):
    script = git_blob(repo, git, commit, SCRIPT)
    require(Path(__file__).read_bytes() == script, 'running audit differs from the pinned consumer blob')
    helper = git_blob(repo, git, commit, HELPER)
    scope = {'__name__': 'pinned_export_glb', '__file__': str(repo / HELPER)}
    exec(compile(helper, f'{commit}:{HELPER}', 'exec'), scope)
    return scope, {SCRIPT: digest(script), HELPER: digest(helper)}


class FeatureLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.sections = {}
        self.current = None

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == 'section':
            self.current = fields.get('id')
            require(self.current and self.current not in self.sections, 'missing or duplicate feature anchor')
            self.sections[self.current] = []
        if tag == 'a' and self.current:
            self.sections[self.current].append(fields.get('href'))

    def handle_endtag(self, tag):
        if tag == 'section':
            self.current = None


def check_svg(path, part=False):
    with decompressed(path) as source:
        svg = ET.parse(source).getroot()
    require(svg.tag == '{http://www.w3.org/2000/svg}svg' and 'viewBox' in svg.attrib,
            f'invalid SVG drawing: {path.name}')
    dimension = svg.find(".//*[@id='dimensions']")
    require(dimension is not None and sum(' mm' in (node.text or '') for node in dimension) == 2,
            f'SVG dimensions missing: {path.name}')
    if part:
        require(any(node.text == 'Feature datum D' for node in svg.iter()), f'SVG datum missing: {path.name}')


def manufacturing(root, names, design, native, schedule):
    drawing_roles = {'printed', 'board', 'carbon', 'padding', 'insulator', 'insulation', 'adhesive'}
    instances = design['instances']
    expected = {key for key, row in instances.items()
                if row['role'] in drawing_roles or row.get('cut_id') or row.get('stock_ref')}
    require(schedule.keys() == expected, 'manufacturing schedule differs from frozen custom-part population')
    plan = design['materials']
    supplied = {code: set() for code in plan['stocks']}
    require(plan['parts'].keys() <= expected, 'material cut missing from manufacturing schedule')
    for key, cut in plan['parts'].items():
        code = cut['stock']
        require(code in supplied and instances[key]['stock_ref'] == 'stock/' + code
                and instances[key]['stock_part'] == cut, f'material stock identity differs: {key}')
        supplied[code].add(key)
    for code, parts in supplied.items():
        row = design['inventory']['stock/' + code]
        require(parts and sorted(row['supplies']) == sorted(parts) and row['quantity'] == 0,
                f'stock inventory coverage differs: {code}')
    parser = FeatureLinks()
    parser.feed((root / 'features.html').read_text(encoding='utf-8'))
    parser.close()
    files = set()
    anchors = set()
    stems = set()
    printed = 0
    for key, row in schedule.items():
        stem = key.replace('/', '--')
        require(stem.casefold() not in stems, f'duplicate manufacturing file stem: {key}')
        stems.add(stem.casefold())
        anchor = 'features.html#' + stem
        anchors.add(stem)
        descriptor = instances[key]
        require(row['descriptor'] == descriptor and row['geometry'] == native[key]
                and row['role'] == descriptor['role'] and row['source'] == descriptor['source']
                and row['features'] == anchor, f'manufacturing identity differs: {key}')
        table = row['feature_table']
        require(table['datum_xyz_mm'] == descriptor['xyz'] and table['source'] == descriptor['source']
                and table['stock_ref'] == descriptor.get('stock_ref')
                and table['base']['id'] == 'P' and table['base']['operation'] == 'stock'
                and isinstance(table['features'], list), f'manufacturing feature datum differs: {key}')
        prefix = 'parts/' + stem
        links = [prefix + '.step', prefix + '-plan.svg', prefix + '-elevation.svg']
        require([row[field] for field in ('step', 'plan', 'elevation')] == links
                and parser.sections.get(stem) == links and set(links) <= names,
                f'manufacturing links differ: {key}')
        check_step(root / links[0])
        for link in links[1:]:
            check_svg(root / link, part=True)
        files.update(links)
        if row['role'] == 'printed':
            stl = prefix + '.stl'
            require(row['stl'] == stl and stl in names, f'printed STL link differs: {key}')
            check_stl(root / stl)
            files.add(stl)
            printed += 1
        else:
            require('stl' not in row, f'unexpected STL link: {key}')
    require(parser.sections.keys() == anchors, 'feature page anchor coverage differs')
    return files, dict(custom_parts=len(schedule), custom_part_roles=dict(Counter(r['role'] for r in schedule.values())),
                       printed_stls=printed, material_cuts=len(plan['parts']), material_stocks=len(supplied))


def assembly_glb(path, helper):
    doc, binary = helper['parse_glb'](path.read_bytes())
    for accessor in doc['accessors']:
        require(type(accessor['count']) is int and accessor['count'] > 0
                and accessor.get('byteOffset', 0) >= 0
                and 0 <= accessor['bufferView'] < len(doc['bufferViews']), 'invalid GLB accessor range')
    require(all(view.get('byteOffset', 0) >= 0 and view['byteLength'] > 0 for view in doc['bufferViews']),
            'invalid GLB buffer view')
    for mesh in doc['meshes']:
        require(mesh['primitives'], 'GLB contains an empty mesh')
        for primitive in mesh['primitives']:
            accessor = doc['accessors'][primitive['attributes']['POSITION']]
            require(accessor['componentType'] == 5126 and accessor['type'] == 'VEC3'
                    and len(accessor['min']) == len(accessor['max']) == 3
                    and all(map(finite, accessor['min'] + accessor['max'])), 'invalid GLB position accessor')
            if 'indices' in primitive:
                index = doc['accessors'][primitive['indices']]
                require(index['type'] == 'SCALAR' and index['componentType'] in (5121, 5123, 5125),
                        'invalid GLB index accessor')
    scene_index = doc.get('scene', 0)
    require(0 <= scene_index < len(doc['scenes']), 'invalid GLB default scene')
    todo = list(doc['scenes'][scene_index]['nodes'])
    visited = set()
    reached = set()
    while todo:
        node_index = todo.pop()
        require(type(node_index) is int and 0 <= node_index < len(doc['nodes']), 'invalid GLB node reference')
        if node_index in visited:
            continue
        visited.add(node_index)
        node = doc['nodes'][node_index]
        if 'mesh' in node:
            require(0 <= node['mesh'] < len(doc['meshes']), 'invalid GLB mesh reference')
            reached.add(node['mesh'])
        todo.extend(node.get('children', []))
    require(bool(reached) and reached == set(range(len(doc['meshes']))), 'GLB scene omits exported meshes')
    summary = helper['inspect_glb'](doc, binary)
    require(summary['triangle_count'] > 0, 'empty GLB topology')
    return summary


def executed_delivery(root, manifest, names, design, helper):
    case_paths = {name: 'cases/' + name + '.json' for name in CASES}
    comparison_paths = {name: 'cases/' + name + '.mesh.json.gz' for name in COMPARISONS}
    overview_paths = {f'{group}-{view}.svg.gz' for group in ('all', '0', '1', '2', '3')
                      for view in ('plan', 'elevation')}
    expected = {
        'design.json', 'inventory.json', 'wire-schedule.json', 'exterior.json', 'fastener-schedule.json',
        'stock-schedule.json', 'cut-schedule.json', 'unit-schedule.json', 'features.html',
        'wire-loads.json', 'runtime.json', 'runtime-coverage.json', 'native-properties.json',
        'assembly.glb', 'assembly.step.gz', 'mesh.json.gz', 'report.json',
        'cases/larger-pack-adverse.step.gz', *overview_paths, *case_paths.values(), *comparison_paths.values(),
    }
    require(expected <= names, f'missing executed deliveries: {sorted(expected-names)}')

    def read(name):
        return decode((root / name).read_bytes())

    copies = {'design.json': design, 'inventory.json': design['inventory'], 'wire-schedule.json': design['routing'],
              'exterior.json': design['exterior'], 'stock-schedule.json': design['materials']}
    copies['fastener-schedule.json'] = {
        'integrated': design['mounts'], 'hinge': design['exterior'].get('hinge_fasteners', []),
        'station_local': {key: row['mounts'] for key, row in design['local']['stations'].items()},
        'purchased': [row for row in design['inventory'].values() if row.get('description') == 'fastener'],
    }
    for name, source in copies.items():
        require(canonical(read(name)) == canonical(source), f'{name} differs from committed descriptor')
    require(set(design['required_native']) == design['instances'].keys()
            and set(design['required_refs']) <= design['inventory'].keys(), 'frozen identity coverage differs')
    for key, row in design['inventory'].items():
        require(row['reference'] == key and set(row['instances']) <= design['instances'].keys(),
                f'invalid inventory identity or native link: {key}')
    coverage = read('runtime-coverage.json')
    for label in ('descriptor', 'native'):
        row = coverage[label]
        require(row['pass'] is True and row['actual_shapes'] == len(design['instances'])
                and row['baseline_population'] == len(design['required_refs']),
                f'producer runtime {label} identity coverage disagrees')
    native = read('native-properties.json')
    properties = check_properties(design, native)
    report = read('report.json')
    require(report['schema_version'] == 1 and report['units'] == 'mm'
            and report['stage'] == design['stage'] == manifest['stage_id']
            and report['shell_mm'] == design['shell_mm']
            and report['outside_envelopes'] == native['outside_envelopes']
            and report['inventory_rows'] == len(design['inventory'])
            and report['reference_count'] == len(design['required_refs'])
            and report['station_count'] == len(design['placements']), 'report inventory or stage metadata disagrees')
    cases = {key: read(path) for key, path in case_paths.items()}
    result = verdict(manifest, report, cases, design)
    invalid_properties = sorted(key for key, item in properties.items() if not item['valid'] or item['volume_mm3'] <= 0)
    require(not (result['selected_static_pass'] and invalid_properties),
            'passing static report has invalid or nonpositive native properties')
    units = read('unit-schedule.json')
    if manifest['stage_id'] == 'mechanical-native-guide-055':
        expected_units = {'battery', 'ESC', 'GNSS', 'chassis', 'receiver', 'roof', 'interconnect',
                          *FIELD_TRAYS}
        require(units.keys() == expected_units, 'registered 055 standalone unit coverage differs')
    unit_files = partition(units, design['instances'].keys(), unit_members(design))
    require(unit_files <= names, f'missing standalone unit files: {sorted(unit_files-names)}')
    for path in unit_files | {'assembly.step.gz', 'cases/larger-pack-adverse.step.gz'}:
        check_step(root / path)
    check_mesh(root / 'mesh.json.gz', design['instances'], properties)
    comparison_meshes = {}
    for key, path in comparison_paths.items():
        labels = check_mesh(root / path)
        require(all(label.startswith('comparison/') for label in labels), f'invalid comparison mesh labels: {key}')
        comparison_meshes[key] = sorted(labels)
    adverse_id = 'comparison/' + design['selection']['adverse_battery_comparison']['mpn']
    require(comparison_meshes['larger-pack-adverse'] == [adverse_id], 'adverse body mesh identity differs')
    glb = assembly_glb(root / 'assembly.glb', helper)
    for path in overview_paths:
        check_svg(root / path)
    cut_schedule = read('cut-schedule.json')
    part_files, counts = manufacturing(root, names, design, properties, cut_schedule)
    require(report['parts'] == len(cut_schedule), 'report manufacturing population disagrees')
    require(names == expected | unit_files | part_files,
            f'unexpected executed deliveries: {sorted(names - expected - unit_files - part_files)}')
    return result | counts | dict(assembly_glb=glb, comparison_mesh_ids=comparison_meshes,
                                  unit_members={key: len(row['members']) for key, row in units.items()},
                                  native_properties=len(properties), invalid_native_properties=invalid_properties)


def audit_run(root, repo, git, producer_commit, consumer_commit, manifest_sha256, *, git_tree=False):
    repo = Path(repo)
    if git_tree:
        root = GitRun(repo, git, consumer_commit, str(root))
    else:
        root = Path(root)
        require(not root.is_symlink() and stat.S_ISREG((root / 'manifest.json').lstat().st_mode),
                'run manifest must be a regular file')
    hex_value(producer_commit, 40)
    hex_value(manifest_sha256, 64)
    manifest_bytes = (root / 'manifest.json').read_bytes()
    require(digest(manifest_bytes) == manifest_sha256, 'acquired manifest SHA-256 mismatch')
    manifest = decode(manifest_bytes)
    require(manifest['source_commit'] == producer_commit
            and manifest['source_repository'] == 'https://github.com/pwdel/autonomous-crawler-lab'
            and manifest['run_id'] == root.name, 'producer or run identity differs from acquisition pin')
    require(stamp(manifest['finished_at']) >= stamp(manifest['started_at']), 'run timestamps out of order')
    design, placement, input_count = verify_inputs(repo, git, manifest)
    require(digest(canonical(design)) == manifest['frozen_descriptor_canonical_sha256'],
            'canonical frozen descriptor SHA-256 mismatch')
    outputs = records(manifest['outputs'])
    verify_outputs(root, outputs)
    runtime = decode((root / 'runtime.json').read_bytes())
    require(canonical(runtime) == canonical({k: v for k, v in manifest.items() if k not in ('outputs', 'finished_at')}),
            'runtime provenance differs from final manifest')
    helper, consumer_hashes = consumer(repo, git, consumer_commit)
    status = manifest['status']
    if status == 'executed':
        delivery = executed_delivery(root, manifest, outputs.keys(), design, helper)
    else:
        require(status == 'execution_failed' and {'execution-failure.json', 'runtime-coverage.json'} <= outputs.keys(),
                'failed run requires execution traceback and runtime coverage records')
        failure = decode((root / 'execution-failure.json').read_bytes())
        coverage = decode((root / 'runtime-coverage.json').read_bytes())
        require(isinstance(failure, dict) and isinstance(failure.get('traceback'), str)
                and failure['traceback'].strip(), 'invalid execution traceback record')
        require(isinstance(coverage, dict) and coverage.keys() <= {'descriptor', 'native'}
                and ('native' not in coverage or 'descriptor' in coverage)
                and all(isinstance(row, dict) and type(row.get('pass')) is bool for row in coverage.values()),
                'invalid failed-run runtime coverage record')
        require(not any(key in manifest for key in ('selected_static_pass', 'wired_service_pass', 'fitted_screen_pass')),
                'execution failure declares completed fit verdicts')
        delivery = None
    return dict(audited_at=datetime.now(timezone.utc).isoformat(), audit_python=platform.python_version(),
                source_commit=producer_commit, consumer_commit=consumer_commit, consumer_sha256=consumer_hashes,
                original_manifest_sha256=manifest_sha256, stage_id=manifest['stage_id'], run_id=manifest['run_id'],
                status=status, producer_tools=manifest['tools'], started_at=manifest['started_at'],
                finished_at=manifest['finished_at'], placement=placement, verified_input_files=input_count,
                verified_output_files=len(outputs), verified_output_bytes=sum(row['bytes'] for row in outputs.values()),
                output_source='committed Git tree' if git_tree else 'acquired filesystem',
                delivery=delivery, audit_scope='Committed provenance and exported delivery; no CAD execution or physical qualification')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', help='Acquired directory, or committed repository-relative path with --git-tree')
    parser.add_argument('--git-tree', action='store_true', help='Read outputs exclusively from the consumer Git tree')
    parser.add_argument('--repo', type=Path, required=True)
    parser.add_argument('--git', default=DEFAULT_GIT)
    parser.add_argument('--producer-commit', required=True)
    parser.add_argument('--consumer-commit', required=True)
    parser.add_argument('--manifest-sha256', required=True)
    args = parser.parse_args()
    try:
        result = audit_run(args.run, args.repo, args.git, args.producer_commit,
                           args.consumer_commit, args.manifest_sha256, git_tree=args.git_tree)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, EOFError, ValueError, TypeError, KeyError, IndexError, OverflowError, struct.error,
            ET.ParseError) as exc:
        parser.exit(1, f'audit failed: {exc}\n')


if __name__ == '__main__':
    main()
