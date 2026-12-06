"""Render only retained execution timing; no geometry or load calculation."""
from datetime import datetime
import hashlib
import html
import json
from pathlib import Path
import re

BASE=Path(__file__).resolve().parent
raw=BASE/'producer-environment'
start=json.loads((raw/'055-run-01-start.json').read_bytes())
job=json.loads((raw/'raw-job-metadata.json').read_bytes())
acquisition=json.loads((BASE/'interruption-acquisition.json').read_bytes())
aggregate=json.loads((BASE/'native-validation/aggregate/native-checks.json').read_bytes())
log=(raw/'raw-job-log.txt').read_text()
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def stamp(text):return datetime.fromisoformat(text.replace('Z','+00:00'))
def marker(text):
 rows=[line.split(' ',1)[0] for line in log.splitlines() if line.endswith(text)]
 assert len(rows)==1,(text,rows)
 return rows[0]
build=marker('Building registered native assembly')
selected=marker('Checking selected per-solid interference and supports')
timeout=[line for line in log.splitlines() if "has timed out after 90 minutes." in line]
assert len(timeout)==1
stopped=timeout[0].split(' ',1)[0]
step=next(row for row in job['steps'] if row['name']=='Execute an explicitly requested registered system study')
assert job['conclusion']=='failure' and step['conclusion']=='failure'
assert acquisition['actual_result_files']==0 and acquisition['verified_inputs']==len(start['inputs'])==475
assert aggregate['status']=='PASS' and aggregate['count']==349 and aggregate['context']['source_sha']==start['source_commit']
summary=dict(stage_id=start['stage_id'],run_id=start['run_id'],source_commit=start['source_commit'],status='interrupted',reason='Declared 90 minute step limit',step_started_at=step['started_at'],step_completed_at=step['completed_at'],build_and_helpers_started_at=build,selected_audit_block_reached_at=selected,timeout_log_at=stopped,verified_inputs=475,native_fixture_methods_passed=349,requested_cases=len(start['cases']),persisted_final_case_records=0,actual_result_files=0,archive_sha256=acquisition['archive_sha256'],tools=start['tools'],boundary='The first interval includes construction and helper audits. The exact selected subaudit active at timeout is unknown. No final fit, service, reimport, manufacturing or load verdict exists.',source_files=[])
for path in [raw/'055-run-01-start.json',raw/'raw-job-metadata.json',raw/'raw-job-log.txt',BASE/'interruption-acquisition.json',BASE/'native-validation/aggregate/native-checks.json',Path(__file__)]:
 summary['source_files'].append(dict(path=path.relative_to(BASE).as_posix(),sha256=digest(path),bytes=path.stat().st_size))
(BASE/'interruption-summary.json').write_text(json.dumps(summary,indent=2,allow_nan=False)+'\n')
a=(stamp(selected)-stamp(build)).total_seconds()/60
b=(stamp(stopped)-stamp(selected)).total_seconds()/60
scale=880/(a+b)
svg=f'''<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="470" viewBox="0 0 1120 470" role="img" aria-labelledby="title desc"><title id="title">055 native study interrupted</title><desc id="desc">349 prerequisite tests passed and 475 frozen inputs were verified. Construction and helper audits ran for {a:.2f} minutes before the selected audit block. The job timed out {b:.2f} minutes later. No final result files were retained.</desc><rect width="1120" height="470" fill="#f4f5f2"/><g font-family="Arial,sans-serif" fill="#18323e"><text x="36" y="48" font-size="27" font-weight="700">055 · Native study interrupted at its 90-minute limit</text><text x="36" y="82" font-size="17">Recorded execution timing · no final fit or service verdict</text><text x="36" y="127" font-size="20" font-weight="700">349 prerequisite methods passed</text><text x="416" y="127" font-size="20" font-weight="700">475 frozen hashes verified</text><text x="790" y="127" font-size="20" font-weight="700">0 final case records</text><text x="36" y="178" font-size="16">Construction and helper audits</text><rect x="36" y="192" width="{a*scale:.3f}" height="48" rx="4" fill="#2f7b8d"/><rect x="{36+a*scale:.3f}" y="192" width="{b*scale:.3f}" height="48" rx="4" fill="#b56843"/><text x="48" y="221" font-size="17" fill="white">{a:.2f}min</text><text x="{48+a*scale:.3f}" y="221" font-size="17" fill="white">{b:.2f}min</text><text x="{36+a*scale:.3f}" y="267" font-size="16">Selected audit block reached</text><text x="36" y="306" font-size="15">{html.escape(build)} start</text><text x="36" y="332" font-size="15">{html.escape(stopped)} timeout recorded</text><text x="36" y="381" font-size="17">The exact active selected subaudit is unknown. No final native export packet exists.</text><text x="36" y="410" font-size="15">Geometry, routing lengths and acceptance thresholds are unchanged for successor preparation.</text><text x="36" y="441" font-size="13">Producer {start['source_commit']} · actual retained job log and metadata</text></g></svg>'''
(BASE/'native-study-interruption.svg').write_text(svg+'\n')
print(json.dumps(dict(run=start['run_id'],construction_and_helpers_minutes=a,selected_block_until_timeout_minutes=b,persisted_final_case_records=0)))
