"""Source-derived standalone primitive construction without an installed scene.

Each object is checked at an artificial origin, one shape at a time.
No pair, assembly, containment, service, or export is performed.
"""
from collections import defaultdict
from pathlib import Path
import hashlib
import importlib.util
import json
import os
import unittest
from experiments import mechanical_r2_cad as cad
from experiments import mechanical_r2_study as st
from experiments import mechanical_r2_system_cad as nc

ROOT=Path(__file__).resolve().parents[1]
SCOPE='Source-derived topology fixtures at synthetic origin. Primitive solids only. No installed fit or service evaluation.'

def fixtures(parts):
    families=defaultdict(list)
    for key,p in sorted(parts.items()):
        if p['kind'] not in ('box','hex','cylinder'):continue
        if not nc.has_drawing(p) and not any(name in p for name in ('holes','cuts','union','drill_y')):continue
        geom={field:p[field] for field in ('kind','size','holes','cuts','union') if field in p}
        if 'drill_y' in p:
            geom['drill_y']=[[a-b for a,b in zip(hole,p['xyz'])]+hole[3:] for hole in p['drill_y']]
        geom['xyz']=[0.,0.,0.]
        families[json.dumps(geom,sort_keys=True,separators=(',',':'))].append(key)
    return families

class Topology(unittest.TestCase):
    def test_local_y_axis_feature(self):
        p=cad.primitive([10,20,30],[15,2,12],role='printed')
        p['drill_y']=[[13,21,36,1.5,5]]
        family,=fixtures({'plate':p})
        self.assertEqual(json.loads(family)['drill_y'],[[3,1,6,1.5,5]])

    def test_fixture_family_tracks_all_labels_and_dimensions(self):
        p=cad.primitive([10,20,30],[15,2,12],role='printed')
        q=dict(p,xyz=[100,200,300])
        r=dict(p,holes=[[2,1,.2]])
        group=fixtures({'old':p,'new':q,'changed':r})
        self.assertEqual({tuple(ids) for ids in group.values()},{('new','old'),('changed',)})
        self.assertTrue(all(json.loads(s)['xyz']==[0,0,0]for s in group))

    @unittest.skipUnless(importlib.util.find_spec('build123d'),'Pinned native toolchain required')
    def test_isolated_primitive_topology(self):
        # Pure descriptor preparation followed only by individual part
        # fixtures. Byte-identical local constructions share one result.
        p=st.design(ROOT)['instances']
        families=fixtures(p)
        failures=[]
        rows=[]
        for geom,labels in families.items():
            r=dict(sha256=hashlib.sha256(geom.encode()).hexdigest(),source_ids=labels)
            try:
                shape=cad.native(dict(json.loads(geom),id='fixture '+labels[0]))
                for x,y,z,diam,span in json.loads(geom).get('drill_y',[]):
                    from experiments.solar_revision import tube_between
                    shape=shape.cut(tube_between([x,y-span/2,z],[x,y+span/2,z],diam,0))
                r.update(valid=bool(shape.is_valid),solids=len(shape.solids()),volume_mm3=shape.volume)
                r['pass']=r['valid'] and r['solids']==1 and shape.volume>1e-6
                del shape
            except Exception as e:
                r.update(error=str(e))
                r['pass']=False
            rows.append(r)
            if not r['pass']:failures.append(r)
        report=dict(scope=SCOPE,origin_mm=[0,0,0],labels=sum(len(v) for v in families.values()),
                    unique_fixtures=len(families),results=rows,failures=failures)
        print(SCOPE,report['labels'],'part IDs;',len(families),'unique constructions;',len(failures),'failed')
        if os.environ.get('MECHANICAL_R2_REQUIRE_NATIVE')=='1':
            folder=ROOT/'.tools/mechanical-r2-runner'
            folder.mkdir(parents=True,exist_ok=True)
            (folder/'isolated-topology.json').write_text(json.dumps(report,separators=(',',':'))+'\n')
        self.assertGreater(report['labels'],300)
        self.assertEqual(failures,[])

