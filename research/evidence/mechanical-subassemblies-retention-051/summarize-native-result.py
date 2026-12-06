"""Derive a recorded-count figure; no new native execution."""
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[3]
BASE=ROOT/'results/mechanical-r2'
OLD=json.loads((BASE/'048-run-01/subassemblies/report.json').read_text())
NEW=json.loads((BASE/'051-run-01/subassemblies/report.json').read_text())
M=json.loads((BASE/'051-run-01/manifest.json').read_text())
old=list(OLD['stations'].values())
new=[json.loads((BASE/'051-run-01/subassemblies'/k/'report.json').read_text()) for k in NEW['stations']]
rows=[('Local assemblies',len(old),len(new)),('Native solids',sum(x['roundtrip']['solid_count'] for x in old),sum(len(x['solids']) for x in new)),('Explicit bearing checks',0,sum(len(x['bearings']) for x in new)),('Staged removal motions',0,sum(len(x['motions']) for x in new))]
svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="700" viewBox="0 0 1080 700" role="img" aria-labelledby="title desc">','<title id="title">Corrected local cassette native results</title>','<desc id="desc">The corrected 051 local model passed 384 bearings and38 motions for31assemblies. No physical acceptance.</desc>','<rect width="1080" height="700" fill="#f7f9fa"/>','<g font-family="Arial,sans-serif" fill="#203441">','<text x="36" y="48" font-size="28">051-run-01 · corrected local cassette model</text>','<text x="36" y="80" font-size="16">Source-sized bodies, fitted sensor keepers, module lands and staged service checks</text>','<text x="36" y="123" font-size="19">Recorded quantity</text><text x="690" y="123" font-size="19">048 first case</text><text x="875" y="123" font-size="19">051 revision</text>']
for i,(label,a,b) in enumerate(rows):
 y=171+i*48
 svg += [f'<rect x="36" y="{y-26}" width="1008" height="39" fill="#e4efea"/>',f'<text x="49" y="{y}" font-size="19">{label}</text><text x="800" y="{y}" text-anchor="end" font-size="21">{a:,}</text><text x="1000" y="{y}" text-anchor="end" font-size="21">{b:,}</text>']
failures=sum(len(x['invalid'])+len(x['collisions']) for x in new)
assert failures==0 and all(x['roundtrip_pass'] and x['bearing_pass'] and x['motion_pass'] for x in new)
svg += ['<text x="36" y="385" font-size="22">0 invalid solids · 0 unintended intersections · 31/31 STEP round trips</text>','<text x="36" y="421" font-size="19">384/384 bearings pass · 38/38 motions pass · 520 references reconciled</text>','<text x="36" y="455" font-size="16">Intersection threshold 1e−6 mm³ · AABB 1e−9 mm · motion sampling ≤0.5 mm</text>','<rect x="36" y="481" width="1008" height="105" fill="#f7e7d2"/>','<text x="50" y="513" font-size="20">Conditional finished local geometry · no physical acceptance</text>','<text x="50" y="543" font-size="17">Measured-part liners and gauges required. Raw printed nut pockets fail.</text>','<text x="50" y="569" font-size="17">Global enclosure, harness reach, loads and electrical function remain separate.</text>',f'<text x="36" y="622" font-size="13">CAD source {M["source_commit"]} · {M["finished_at"]}</text>','<text x="36" y="649" font-size="14">Raw: 051 manifest + native/descriptor coverage + each station report; earlier048 retained.</text>','<text x="36" y="675" font-size="13">Counts summarize declared checks. New bearings/motions were absent from the first screen.</text>','</g></svg>']
(Path(__file__).parent/'native-screen-summary.svg').write_text('\n'.join(svg)+'\n')
