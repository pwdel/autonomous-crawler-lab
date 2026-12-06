"""Execute exact committed system descriptors after the registered input freeze."""
from contextlib import nullcontext
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
from pathlib import Path
import platform
import sys
import traceback

from experiments import mechanical_r2_checkpoints as cp
from experiments.packaging_cad import committed_snapshot, require_fresh_output

ROOT=Path(__file__).resolve().parents[1]
CASES=['nominal-selected','worst-supplier-print-tolerance','service-extraction',
       'old-box-negative-control','commercial-comparator','larger-pack-adverse']
MANDATORY={
    'research/registry.json','research/sources/mechanical-r2-2026-12-05/baseline-harness-bom.json',
    'results/mechanical-r2/051-run-01/design.json','pcb/export_glb.py',
    'experiments/packaging_cad.py','experiments/solar_revision.py','experiments/solar_packaging.py',
    'experiments/mechanics.py','configs/mechanical-r2/retention-population.json',
    'configs/mechanical-r2/routing-retention-053.json',
    'results/junction-carrier/run-05/harness/wire-cut-list.csv',
    'configs/mechanical-r2/routing-paths.json',
    'configs/mechanical-r2/system-placement-053-freeze.json',
    'research/sources/mechanical-r2-materials-2026-12-05/solder-stock.json',
    'research/sources/mechanical-r2-routing-053/routing-materials.json',
    'research/sources/mechanical-r2-routing-053/routing-epotek-301.pdf',
    'research/sources/mechanical-r2-materials-2026-12-05/materials.json',
    'research/sources/mechanical-r2-system-2026-12-05/sheet-stock.json',
    *('experiments/mechanical_r2_'+n+'.py' for n in
      ('system_run','checkpoints','study','system_cad','cad','docking','exterior','routing','geometry','inventory','population','features','material_plan','routing_support','loads','ligaments','boolean')),
    *('results/solar-routed-clearance/revision-P126-camera100-upright/'+n+'.step' for n in ('base','lid','tray'))}


def canonical_paths(root, paths):
    if len(paths)!=len(set(paths)):raise ValueError('Every dependency must be listed exactly once')
    for p in paths:
        q=Path(p)
        if not p or q.is_absolute() or '..' in q.parts or q.as_posix()!=p or not (root/q).resolve().is_relative_to(root):
            raise ValueError('Inputs must be canonical repository-relative paths')



def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False)


def dump(path, data):
    path.write_text(json.dumps(data,indent=2,allow_nan=False)+'\n')


def preflight(root, protocol_path):
    root=Path(root).resolve()
    protocol_path=Path(protocol_path).resolve()
    config=json.loads(protocol_path.read_text()).get('system_execution',{})
    if config.get('status')!='frozen':
        raise ValueError('System execution requires a frozen protocol')
    if type(config.get('checkpoints',False)) is not bool:
        raise ValueError('Frozen checkpoints flag must be a JSON boolean')
    relative=protocol_path.relative_to(root).as_posix()
    paths=config['commit_required_paths']
    if len(paths)!=len(set(paths)) or paths.count(relative)!=1:
        raise ValueError('Protocol and inputs must be included exactly once')
    canonical_paths(root,paths)
    if MANDATORY-set(paths):raise ValueError('Missing mandatory execution inputs: '+str(sorted(MANDATORY-set(paths))))
    snapshot=committed_snapshot(root,paths)
    registry=json.loads((root/'research/registry.json').read_text())
    nodes=[n for n in registry['nodes'] if n['id']==config['stage_id']]
    if len(nodes)!=1 or nodes[0]['status']!='planned':
        raise ValueError('Stage must be registered as planned before execution')
    frozen=config['source_inputs']
    if len(frozen)!=len({r['path'] for r in frozen}) or {r['path'] for r in frozen}!=set(paths)-{relative}:
        raise ValueError('Frozen digests must cover every non-protocol input exactly once')
    actual={r['path']:r['sha256'] for r in snapshot['inputs']}
    if any(actual[r['path']]!=r['sha256'] for r in frozen):
        raise ValueError('Frozen input digest mismatch')
    placement=config['placement_freeze_path']
    if placement not in paths:raise ValueError('Frozen design dependency absent from committed inputs')
    design=json.loads((root/placement).read_text())
    if design['stage']!=config['stage_id']:raise ValueError('Frozen design stage differs from protocol')
    if design['cases']!=config['cases'] or config['cases']!=CASES:raise ValueError('Frozen design cases differ from the exact registered case set')
    dependencies=design['source_paths']
    canonical_paths(root,dependencies)
    consumed=[design['exterior']['panel_spec']['path']]
    if design.get('comparator',{}).get('path'):consumed.append(design['comparator']['path'])
    canonical_paths(root,consumed)
    if (set(dependencies)|set(consumed))-set(paths):raise ValueError('Frozen design dependency absent from committed inputs')
    return config,snapshot,design



def validate_export(result,report,path,stage,design):
    cases=result['cases']
    def normalized(value):return json.loads(json.dumps(value,allow_nan=False))
    copies={'design.json':design,'inventory.json':design['inventory'],
            'wire-schedule.json':design.get('routing',{}),'exterior.json':design['exterior'],
            'stock-schedule.json':design.get('materials',{})}
    for name,value in copies.items():
        if canonical(json.loads((path/name).read_text()))!=canonical(value):
            raise ValueError('Persisted frozen descriptor copy disagrees: '+name)
    if set(cases)!=set(CASES) or set(report.get('cases',{}))!=set(CASES) or report.get('stage')!=stage:
        raise ValueError('Exported stage or cases disagree with execution')
    for key in CASES:
        if type(cases[key].get('pass')) is not bool or report['cases'][key].get('pass') is not cases[key]['pass']:
            raise ValueError('Exported case outcome disagreement: '+key)
        if canonical(json.loads((path/'cases'/(key+'.json')).read_text()))!=canonical(normalized(cases[key])):
            raise ValueError('Persisted case outcome disagreement: '+key)
    static=cases['nominal-selected']['pass'];service=cases['service-extraction']['pass']
    if any(canonical(report.get(k))!=canonical(v) for k,v in {'selected_static_pass':static,'wired_service_pass':service,
            'fitted_screen_pass':static and service,'physical_acceptance':False,'charging_enabled':False,'pack_count':1}.items()):
        raise ValueError('Exported summary disagrees with case outcomes or scope')
    if canonical(json.loads((path/'report.json').read_text()))!=canonical(normalized(report)):
        raise ValueError('Persisted report disagrees with returned summary')


def run(output, protocol_path=ROOT/'configs/mechanical-r2/protocol.json'):
    output=Path(output)
    require_fresh_output(output)
    if Path.cwd().resolve()!=ROOT.resolve():raise ValueError('Execution working directory must be repository root')
    config,snapshot,design=preflight(ROOT,protocol_path)
    if output.name!=config['run_id']:
        raise ValueError('Output directory must have the frozen run ID')
    tools={'python':platform.python_version(),**{name:importlib.metadata.version(name)
            for name in ['build123d','cadquery-ocp-novtk','numpy','scipy']}}
    if tools!=config['expected_tools']:raise RuntimeError(f'Frozen native runtime mismatch: {tools}')
    from experiments import mechanical_r2_study as study
    frozen_digest=hashlib.sha256(canonical(design).encode()).hexdigest()
    def unchanged(phase,*others):
        for value in [design,*others]:
            actual=hashlib.sha256(canonical(value).encode()).hexdigest()
            if actual!=frozen_digest:raise ValueError('Frozen descriptor mutated during '+phase)
    manifest=dict(frozen_descriptor_canonical_sha256=frozen_digest,stage_id=config['stage_id'],run_id=config['run_id'],cases=config['cases'],
                  source_repository='https://github.com/pwdel/autonomous-crawler-lab',
                  source_commit=snapshot['commit'],inputs=snapshot['inputs'],tools=tools,
                  started_at=datetime.now(timezone.utc).isoformat(),seed=None,
                  units={'length':'mm','volume':'mm3','central_volume_inertia':'mm5'},
                  scope='Native modeled assembly and wired service screens; no physical qualification')
    checkpoint_dir=None
    start_record=manifest
    if config.get('checkpoints',False):
        checkpoint_dir=cp.checkpoint_path(ROOT,config['run_id'])
        cp.require_fresh_checkpoint(checkpoint_dir)
        checkpoint_location=checkpoint_dir.resolve()
        final_location=output.resolve()
        if checkpoint_location.is_relative_to(final_location) or final_location.is_relative_to(checkpoint_location):
            raise ValueError('Runner checkpoints must be outside the final output tree')
        start_record=dict(manifest,checkpoints=True)
    # The exporter requires a fresh target. Preserve a start record separately
    # so even a runner interruption before export retains the producing inputs.
    log=ROOT/'.tools/mechanical-r2-runner'
    log.mkdir(parents=True,exist_ok=True)
    start=log/(config['run_id']+'-start.json')
    with start.open('x') as f:json.dump(start_record,f,indent=2,allow_nan=False)
    # Atomic exclusive reservation. Never finalize another invocation's output.
    output.mkdir(parents=True,exist_ok=False)
    audits={}
    try:
        evidence=cp.recording(checkpoint_dir,start,start_record) if checkpoint_dir else nullcontext()
        with evidence:
            with cp.phase('coverage/descriptor'):
                audits['descriptor']=study.runtime_coverage(ROOT,design,design['inventory'],design['instances'])
                unchanged('descriptor coverage')
                cp.snapshot('coverage/descriptor',audits['descriptor'])
            if not audits['descriptor']['pass']:raise RuntimeError('Independent descriptor coverage failed')
            if study.CASES!=CASES:raise ValueError('Native case definitions disagree with guard')
            with cp.phase('build'):
                result=study.build_system(design)
                unchanged('native build',result.get('design'))
                if result.get('design')!=design or set(result.get('cases',{}))!=set(CASES):
                    raise ValueError('Built design or cases disagree with frozen request')
            with cp.phase('coverage/native'):
                audits['native']=study.runtime_coverage(ROOT,design,design['inventory'],result['shapes'])
                unchanged('native coverage',result.get('design'))
                cp.snapshot('coverage/native',audits['native'])
            if not audits['native']['pass']:raise RuntimeError('Independent native coverage failed')
            payload=output/'payload'
            with cp.phase('export'):
                report=study.export_system(result,payload)
                unchanged('native export',result.get('design'))
                validate_export(result,report,payload,config['stage_id'],design)
        for p in payload.iterdir():p.rename(output/p.name)
        payload.rmdir()
        manifest.update(status='executed',selected_static_pass=report['selected_static_pass'],
                        wired_service_pass=report['wired_service_pass'],fitted_screen_pass=report['fitted_screen_pass'])
        print(json.dumps({k:manifest[k] for k in ('stage_id','source_commit','selected_static_pass','wired_service_pass')}))
    except Exception:
        output.mkdir(parents=True,exist_ok=True)
        manifest['status']='execution_failed'
        dump(output/'execution-failure.json',{'traceback':traceback.format_exc()})
        raise
    finally:
        output.mkdir(parents=True,exist_ok=True)
        dump(output/'runtime-coverage.json',audits)
        dump(output/'runtime.json',{k:v for k,v in manifest.items() if k not in ('outputs',)})
        manifest['finished_at']=datetime.now(timezone.utc).isoformat()
        manifest['outputs']=[{'path':p.relative_to(output).as_posix(),
                              'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'bytes':p.stat().st_size}
                             for p in sorted(output.rglob('*')) if p.is_file()]
        dump(output/'manifest.json',manifest)


if __name__=='__main__':
    if len(sys.argv) not in (2,3):
        raise SystemExit('Usage: python -m experiments.mechanical_r2_system_run NEW_OUTPUT_DIRECTORY [PROTOCOL_PATH]')
    run(Path(sys.argv[1]),*map(Path,sys.argv[2:]))
