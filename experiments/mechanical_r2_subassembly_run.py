"""Execute the committed local subassembly case only after its explicit input freeze."""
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


def recompute(design, config, baseline, components, executed=None):
    """Reconcile independently supplied requirements with actual station contents.

    For post-build verification, executed maps station IDs to lists of labels
    read from the native assembly. Restrict the second audit to those solids.
    """
    from collections import Counter
    from experiments import mechanical_r2_cad as cad
    stations = design['stations']
    required = set(config['stations']) | set(config['additional_stations'])
    known = {r['reference'] for r in baseline}
    assignments = cad.assignments({k:v for k,v in components.items() if k in known})
    reqrefs = set(config['required_refs']) | assignments.keys()
    mismatches = []
    if executed is not None:
        for key in set(stations) | set(executed):
            expected = stations.get(key, {}).get('instances', {})
            if Counter(expected.keys()) != Counter(executed.get(key, [])):
                mismatches.append(key)
        stations = {k:dict(stations[k],instances={n:p for n,p in stations[k]['instances'].items() if n in ids})
                    for k,ids in executed.items() if k in stations}
    audit = cad.coverage(stations, required, reqrefs)
    ledger = cad.crosswalk(baseline, stations)
    checks = {}
    for key, field in (('required_motion','motions'), ('required_bearings','bearings'),('required_access','sweeps')):
        checks[key] = {}
        for s, operations in config.get(key,{}).items():
            names = [e['name'] for e in stations.get(s,{}).get(field,[])]
            missing = [name for name in operations if names.count(name)!=1]
            if missing: checks[key][s]=missing
    if 'PCB6' in required:
        checks['missing_regulator_interface'] = not cad.regulator_audit(stations.get('PCB6',{}))['pass']
    checks.update(
        native_instance_mismatches=sorted(mismatches),
        unexpected_stations=sorted(set(stations)-required),
        unknown_refs=sorted({p['reference'] for s in stations.values() for p in s['instances'].values()
                             if p['reference'] and p['reference'] not in known}),
        identity_errors=[k for k,u in stations.items() if u['id']!=k or any(n!=p['id'] for n,p in u['instances'].items())],
        misplaced=[k for k,s in assignments.items() if ledger[k]['instances'] and
                   any(st!=s for st,_ in ledger[k]['instances'])],
        unresolved=[k for k,v in ledger.items() if v['status']=='unresolved'],
        quantities=[k for k,v in ledger.items() if v['status']=='native' and v['quantity']!=len(v['instances'])],
        ledger_difference=sorted(k for k in set(ledger)|set(design.get('crosswalk',{}))
                                 if ledger.get(k)!=design.get('crosswalk',{}).get(k)))
    audit['pass'] = audit['pass'] and not any(checks.values())
    return dict(audit, **checks, reference_count=len(ledger), station_count=len(stations),
                statuses=dict(Counter(r['status'] for r in ledger.values())))


def independent_inputs(root, config):
    from experiments import mechanical_r2_cad as cad
    paths = [cad.CFG/'assemblies.json', cad.SRC/'baseline-harness-bom.json', Path('configs/interconnect/model.json')]
    required = [*paths, Path(config['placement_freeze_path'])]
    missing = [p.as_posix() for p in required if p.as_posix() not in config['commit_required_paths']]
    if missing: raise ValueError('Independent coverage inputs absent from freeze: '+str(missing))
    settings, baseline, model = [json.loads((root/p).read_text()) for p in paths]
    return settings, baseline, {p['reference']:p for p in model['components']}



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
        # Execute the exact preregistered descriptors, avoiding platform-dependent
        # re-evaluation of the input-preparation layout arithmetic.
        design=json.loads((ROOT/config['placement_freeze_path']).read_text())
        if design['case']!=config['case']:
            raise ValueError('Frozen placement case differs from the protocol')
        dump(output/'design.json',design)
        requirements=independent_inputs(ROOT,config)
        coverage=recompute(design,*requirements)
        dump(output/'descriptor-coverage.json',coverage)
        if not coverage['pass'] or not design['coverage']['pass']:
            raise RuntimeError('Reference/station coverage failed; see descriptor-coverage.json')
        result=cad.build_subassemblies(design)
        labels={k:[p.label for p in unit['assembly'].children] for k,unit in result['units'].items()}
        coverage=recompute(design,*requirements,executed=labels)
        shape_maps={k:list(unit['shapes']) for k,unit in result['units'].items()}
        if {k:sorted(v) for k,v in labels.items()}!={k:sorted(v) for k,v in shape_maps.items()}:
            coverage.update({'pass':False,'native_shape_map_differs':True})
        dump(output/'native-coverage.json',coverage)
        if not coverage['pass']:
            raise RuntimeError('Native reference/station coverage failed; see native-coverage.json')
        result['runtime_coverage']=coverage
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
    if len(sys.argv) not in (2,3):
        raise SystemExit('Usage: python -m experiments.mechanical_r2_subassembly_run NEW_OUTPUT_DIRECTORY [PROTOCOL_PATH]')
    run(Path(sys.argv[1]), *map(Path,sys.argv[2:]))
