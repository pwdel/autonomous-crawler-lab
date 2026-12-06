"""Replay only the bore identity comparison on the preserved 053 JSON input."""
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import unittest

from experiments import mechanical_r2_population as pop
from experiments.mechanical_r2_routing import subpath

ROOT=Path(__file__).resolve().parents[1]
FREEZE='configs/mechanical-r2/system-placement-053-freeze.json'
SUCCESSOR='configs/mechanical-r2/system-placement-054-freeze.json'
STAGE='mechanical-system-portability-054'
CURRENT='configs/mechanical-r2/system-placement-055-freeze.json'
NEXT_STAGE='mechanical-native-guide-055'

def project_legacy(d):
    # Explicit projection of a newly decoded historical file for a test only.
    trees=list(d['routing']['retention']['trees'].values())
    trees.extend(t for p in d['instances'].values() for t in p.get('integral_guides',[]))
    for tree in trees:
        for row in tree['bores']:del row['path']
    return d

def successor(root,old,d,stage=STAGE):
    from experiments.mechanical_r2_study import runtime_coverage
    check=runtime_coverage(root,d,d['inventory'],d['instances'])
    matched=pop.exact(old['routing']['retention']['trees'],d['routing']['retention']['trees'])
    return dict(stage=d['stage'],canonical_trees_unchanged=matched,coverage=check,
                **{'pass':d['stage']==stage and matched and check['pass']})


def differences(a,b,field=()):
    if type(a) is type(b) and isinstance(a,list) and len(a)==len(b):
        for i,(u,v) in enumerate(zip(a,b)):yield from differences(u,v,(*field,i))
    elif type(a) is type(b) and isinstance(a,dict) and a.keys()==b.keys():
        for k in a:yield from differences(a[k],b[k],(*field,k))
    elif a!=b or type(a) is not type(b):
        row=dict(field=list(field),frozen=a,recomputed=b)
        if type(a) is float and type(b) is float:
            row.update(frozen_hex=a.hex(),recomputed_hex=b.hex(),delta=b-a,
                       ulp_delta=(b-a)/math.ulp(a))
        yield row

def report(root):
    files={name:(root/name).read_bytes()for name in (FREEZE,pop.GUIDES)}
    old=json.loads(files[FREEZE])
    parts=old['instances']
    plan=json.loads(files[pop.GUIDES])
    checks=[]
    rows=[];summary={};n=0;derived=0
    for parent,p in parts.items():
        for tree in p.get('integral_guides',[]):
            key=tree['id']
            for i,(frozen,src) in enumerate(zip(tree['bores'],plan['bores'].get(key,[]),strict=True)):
                wire,section,relief,*extent=src
                segment=parts[wire]['path'][section]
                path=subpath([segment],*extent) if extent else [segment]
                expected=dict(wire=wire,section=section,extent=extent,source_segment=segment,
                              diameter_mm=parts[wire]['od_mm']+2*relief,path=path)
                derived+=bool(extent)
                n+=1
                for change in differences(frozen,expected):
                    field=change['field']
                    group='.'.join(map(str,field[:1]))
                    if field[:1]==['path'] and len(field)==4:
                        group+='.'+['start_mm','unit_tangent','end_mm'][field[2]]
                    acc=summary.setdefault(group,dict(count=0,max_abs_delta=0.,max_abs_ulp=0.))
                    acc['count']+=1
                    acc['max_abs_delta']=max(acc['max_abs_delta'],abs(change.get('delta',0)))
                    acc['max_abs_ulp']=max(acc['max_abs_ulp'],abs(change.get('ulp_delta',0)))
                    rows.append(dict(parent=parent,id=key,bore_index=i,wire=wire,section=section,
                                     extent=extent,**change))
    legacy_ids=sorted({r['id']for r in rows})
    legacy_errors=[dict(error='wrong_bore_schedule',id=t['id'],parent=k)
                   for k,p in parts.items()for t in p.get('integral_guides',[])if t['id']in legacy_ids]
    project_legacy(old)
    checks=pop.functional_errors(root,old,old['inventory'],parts)
    current=None
    if (root/SUCCESSOR).exists() or os.environ.get('MECHANICAL_R2_FROZEN_054_REQUIRED')=='1':
        files[SUCCESSOR]=(root/SUCCESSOR).read_bytes()
        current=successor(root,old,json.loads(files[SUCCESSOR]))
    later=None
    if (root/CURRENT).exists() or os.environ.get('MECHANICAL_R2_FROZEN_055_REQUIRED')=='1':
        files[CURRENT]=(root/CURRENT).read_bytes()
        later=successor(root,old,json.loads(files[CURRENT]),NEXT_STAGE)
        legacy=json.loads(files[SUCCESSOR]);new=json.loads(files[CURRENT])
        legacy['stage']=NEXT_STAGE
        later['same_descriptor_except_stage']=pop.exact(legacy,new)
        later['pass']=later['pass'] and later['same_descriptor_except_stage'] and current['pass']
    return dict(actual_055=later,scope='Pure comparison of historical 053, its projected cutter inputs and saved successors. No native geometry.',
                projected_053_pass=not checks,actual_054=current,legacy_bore_errors=legacy_errors,
                platform=platform.platform(),libc=platform.libc_ver(),python=platform.python_version(),
                hashes={k:hashlib.sha256(v).hexdigest()for k,v in files.items()},total=n,
                derived=derived,summary=summary,guide_ids=legacy_ids,
                differences=rows,audit_errors=checks)

class FrozenBoreDiagnostic(unittest.TestCase):
    def test_preserved_descriptor(self):
        result=report(ROOT)
        if os.environ.get('MECHANICAL_R2_WRITE_DIAGNOSTIC')=='1' or os.environ.get('MECHANICAL_R2_REQUIRE_NATIVE')=='1':
            folder=ROOT/'.tools/mechanical-r2-runner'
            folder.mkdir(parents=True,exist_ok=True)
            (folder/'frozen-bore-diagnostic.json').write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
        info={k:v for k,v in result.items() if k not in ('differences','audit_errors','legacy_bore_errors','actual_054','actual_055')}
        info["actual_054_pass"]=result["actual_054"]["pass"] if result["actual_054"] else None
        info['actual_055_pass']=result['actual_055']['pass']if result['actual_055']else None
        print('Frozen bore diagnostic '+json.dumps(info,sort_keys=True),flush=True)
        self.assertFalse(result['audit_errors'],info)

        self.assertTrue(all(v['field'][0]=='path' and v['extent'] for v in result['differences']))
        if result['actual_054'] is not None:self.assertTrue(result['actual_054']['pass'],result['actual_054'])
        if result['actual_055'] is not None:self.assertTrue(result['actual_055']['pass'],result['actual_055'])
