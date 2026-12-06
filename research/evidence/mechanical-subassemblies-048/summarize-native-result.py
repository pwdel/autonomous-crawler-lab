"""Derive a figure from immutable 048-run-01 reports; no CAD execution."""
from pathlib import Path
import hashlib
import json
from xml.sax.saxutils import escape
ROOT = Path(__file__).resolve().parents[3]
RUN = ROOT / 'results/mechanical-r2/048-run-01'
OUT = Path(__file__).parent / 'native-screen-summary.svg'
r = json.loads((RUN / 'subassemblies/report.json').read_text())
m = json.loads((RUN / 'manifest.json').read_text())
stations = list(r['stations'].values())
checks = [('Invalid native solids', sum(len(s['invalid']) for s in stations)),
          ('Unintended intersections', sum(len(s['collisions']) for s in stations)),
          ('Declared service-check failures', sum(not s['service_pass'] for s in stations)),
          ('Nominal fastener-check failures', sum(not s['fasteners_pass'] for s in stations)),
          ('STEP round-trip failures', sum(not s['roundtrip_pass'] for s in stations))]
lines = ['<svg xmlns="http://www.w3.org/2000/svg" width="1040" height="650" viewBox="0 0 1040 650" role="img" aria-labelledby="title desc">',
 '<title id="title">First native cassette screen and independent review</title>',
 '<desc id="desc">31 local assemblies and 1244 solids passed declared numerical screens. Five engineering review findings prevent retention acceptance.</desc>',
 '<rect width="1040" height="650" fill="#f7f9fa"/>',
 '<g font-family="Arial,sans-serif" fill="#203441">',
 '<text x="36" y="48" font-size="27">048-run-01 · first native cassette screen</text>',
 '<text x="36" y="78" font-size="16">Recorded native CAD, isolated stations · dimensions mm · volumes mm³</text>',
 f'<text x="36" y="118" font-size="22">{len(stations)} assemblies · {sum(s["roundtrip"]["solid_count"] for s in stations):,} solids · {sum(s["native_pair_count"] for s in stations):,} boolean pairs</text>']
for i,(name,n) in enumerate(checks):
 y=167+i*43
 lines += [f'<rect x="36" y="{y-24}" width="968" height="35" fill="#e4efea"/>',f'<text x="50" y="{y}" font-size="18">{escape(name)}</text>',f'<text x="950" y="{y}" font-size="20" text-anchor="end">{n}</text>']
lines += ['<text x="36" y="400" font-size="16">Intersection threshold: 1e−6 mm³ · AABB threshold: 1e−9 mm</text>',
 '<rect x="36" y="423" width="968" height="122" fill="#f7e7d2"/>',
 '<text x="50" y="453" font-size="23">Five important review findings · retention hypothesis remains failed</text>',
 '<text x="50" y="482" font-size="17">Loose sensors; incorrect clamp bodies; missing regulator landing;</text>',
 '<text x="50" y="508" font-size="17">incomplete removal motions; coverage verdict trusted instead of recomputed.</text>',
 '<text x="36" y="576" font-size="17">No physical acceptance. Finished carriers assumed; raw printed nut pocket fails.</text>',
 f'<text x="36" y="605" font-size="13">CAD source {m["source_commit"]} · {m["finished_at"]}</text>',
 '<text x="36" y="629" font-size="13">Raw evidence: manifest.json + subassemblies/report.json; review: independent-design-review.md</text>', '</g></svg>']
OUT.write_text('\n'.join(lines)+'\n')
print(OUT.relative_to(ROOT), hashlib.sha256(OUT.read_bytes()).hexdigest())
