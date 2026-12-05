"""Execute the committed stage-048 case only after its explicit input freeze."""
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
from pathlib import Path
import platform
import sys
import traceback

from experiments.packaging_cad import committed_snapshot, require_fresh_output

ROOT=Path(__file__).resolve().parents[1]


def dump(path, data):
    path.write_text(json.dumps(data,indent=2,allow_nan=False)+'\n')


def preflight(root, protocol_path):
    root=Path(root).resolve()
    protocol_path=Path(protocol_path).resolve()
    protocol=json.loads(protocol_path.read_text())
    config=protocol.get('subassembly_execution',{})
    if config.get('status')!='frozen':
        raise ValueError('Subassembly execution requires a frozen protocol')
    paths=config['commit_required_paths']
    relative=protocol_path.relative_to(root).as_posix()
    if len(paths)!=len(set(paths)) or relative not in paths:
        raise ValueError('Protocol must be included once in the committed input set')
    snapshot=committed_snapshot(root,paths)
    registry=json.loads((root/'research/registry.json').read_text())
    if config['stage_id'] not in {n['id'] for n in registry['nodes']}:
        raise ValueError('Stage must be registered before execution')
    actual={row['path']:row['sha256'] for row in snapshot['inputs']}
    frozen=config['source_inputs']
    if (len(frozen)!=len({r['path'] for r in frozen})
            or {r['path'] for r in frozen}!=set(paths)-{relative}):
        raise ValueError('Frozen digests must cover every non-protocol input exactly once')
    for row in frozen:
        if actual[row['path']]!=row['sha256']:
            raise ValueError('Input digest mismatch: '+row['path'])
    return config,snapshot


def run(output, protocol_path=ROOT/'configs/mechanical-r2/protocol.json'):
    output=Path(output)
    require_fresh_output(output)
    config,snapshot=preflight(ROOT,protocol_path)
    tools={'python':platform.python_version(),**{name:importlib.metadata.version(name)
            for name in ['build123d','cadquery-ocp-novtk']}}
    if tools!=config['expected_tools']:
        raise RuntimeError(f'Frozen native runtime mismatch: {tools}')
    from experiments import mechanical_r2_cad as cad
    started=datetime.now(timezone.utc).isoformat()
    output.mkdir(parents=True)
    manifest=dict(stage_id=config['stage_id'],run_id=config['run_id'],case=config['case'],
                  source_repository='https://github.com/pwdel/autonomous-crawler-lab',
                  source_commit=snapshot['commit'],inputs=snapshot['inputs'],tools=tools,
                  started_at=started,seed=None,units={'length':'mm','volume':'mm3'},
                  scope='Native modeled subassemblies and declared envelopes; no physical qualification')
    dump(output/'runtime.json',manifest)
    try:
        design=cad.design(ROOT,case=config['case'])
        dump(output/'design.json',design)
        if not design['coverage']['pass']:
            raise RuntimeError('Independent reference/station coverage failed; see design.json')
        result=cad.build_subassemblies(design)
        report=cad.export_subassemblies(result,output/'subassemblies')
        manifest['status']='executed'
        manifest['station_screen_pass']=report['station_screen_pass']
        print(json.dumps({'stage_id':config['stage_id'],'source_commit':snapshot['commit'],
                          'stations':len(design['stations']),
                          'station_screen_pass':report['station_screen_pass']}))
    except Exception:
        manifest['status']='execution_failed'
        dump(output/'execution-failure.json',{'traceback':traceback.format_exc()})
        raise
    finally:
        manifest['finished_at']=datetime.now(timezone.utc).isoformat()
        manifest['outputs']=[{'path':p.relative_to(output).as_posix(),
                              'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'bytes':p.stat().st_size}
                             for p in sorted(output.rglob('*')) if p.is_file()]
        dump(output/'manifest.json',manifest)


if __name__=='__main__':
    if len(sys.argv)!=2:
        raise SystemExit('Usage: python -m experiments.mechanical_r2_subassembly_run NEW_OUTPUT_DIRECTORY')
    run(Path(sys.argv[1]))
