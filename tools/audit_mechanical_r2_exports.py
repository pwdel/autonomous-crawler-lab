"""Verify a recorded mechanical run's bytes and independently inspect exported GLBs.

This uses only the standard library. It does not execute CAD or change raw outputs.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pcb.export_glb import inspect_glb, parse_glb


def digest(data):
    return hashlib.sha256(data).hexdigest()


def audit(run):
    run = Path(run).resolve()
    manifest_path = run / 'manifest.json'
    manifest = json.loads(manifest_path.read_text())
    for entry in manifest['inputs']:
        data = subprocess.check_output(['git', 'show', f"{manifest['source_commit']}:{entry['path']}"], cwd=ROOT)
        if digest(data) != entry['sha256']:
            raise ValueError('Committed input mismatch: ' + entry['path'])
    for entry in manifest['outputs']:
        data = (run / entry['path']).read_bytes()
        if digest(data) != entry['sha256'] or len(data) != entry['bytes']:
            raise ValueError('Recorded output mismatch: ' + entry['path'])
    report = json.loads((run / 'subassemblies/report.json').read_text())
    stations = {}
    for station in report['stations']:
        p = run / 'subassemblies' / station / 'assembly.glb'
        data = p.read_bytes()
        doc, binary = parse_glb(data)
        stations[station] = dict(inspect_glb(doc, binary), sha256=digest(data))
    return dict(audit_scope='Post-download committed-input/output verification and independent GLB binary/scene audit; no new CAD execution',
                audited_at=datetime.now(timezone.utc).isoformat(), python=platform.python_version(),
                auditor_source='pcb/export_glb.py', auditor_sha256=digest((ROOT/'pcb/export_glb.py').read_bytes()),
                audit_script_source='tools/audit_mechanical_r2_exports.py', audit_script_sha256=digest(Path(__file__).read_bytes()),
                source_commit=manifest['source_commit'], original_manifest_sha256=digest(manifest_path.read_bytes()),
                verified_output_files=len(manifest['outputs']), verified_input_files=len(manifest['inputs']),
                glb_count=len(stations), station_reports=stations)


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('Usage: python tools/audit_mechanical_r2_exports.py RUN_DIRECTORY NEW_AUDIT_JSON')
    output = Path(sys.argv[2])
    if output.exists():
        raise SystemExit('Refusing to replace an existing audit')
    result = audit(sys.argv[1])
    with output.open('x') as f:
        json.dump(result, f, indent=2, allow_nan=False)
        f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k != 'station_reports'}))
