"""Actual installed child ownership regressions; no assembly or registered run."""
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import patch
import importlib.util
import json
from pathlib import Path
import unittest

from experiments import mechanical_r2_routing as r
from experiments import mechanical_r2_routing_support as rs

NATIVE=importlib.util.find_spec('build123d')
ROOT=Path(__file__).resolve().parents[1]


class JacketBoundary(unittest.TestCase):
    """Native query substitutes exercise caller ownership and failure contracts."""
    def setUp(self):
        self.wire=dict(od_mm=1.6,path=[[[0,0,0],[1,0,0],[5,0,0]],[[5,0,0],[1,0,0],[12,0,0]]])
        self.material=SimpleNamespace(is_valid=True,revision=0)
        self.children=[SimpleNamespace(is_valid=True,index=i,revision=0)for i in range(2)]
        self.probes=[];self.calls=[];self.per_sector_deficit=0.;self.failure=None;self.mutate=False
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(rs,'_jacket_children',return_value=self.children))
        self.stack.enter_context(patch.object(rs,'state',side_effect=lambda q:(id(q),q.revision)))
        def interval(v,a,b,od,inner=0.,offset=rs.ZERO):
            q=SimpleNamespace(wrapped=None,revision=0,index=0 if v['a'][0]==0 else 1,
                volume=__import__('math').pi*(b-a)*(od*od-inner*inner)/4,
                outer=(od==1.6),shell=inner>0,free=True)
            q.Free=lambda value:setattr(q,'free',value)
            q.wrapped=q;self.probes.append(q);return q
        self.stack.enter_context(patch.object(rs,'interval_solid',side_effect=interval))
        self.stack.enter_context(patch.object(rs,'checked_volume',side_effect=lambda q:q.volume))
        def query(probe,child,operation):
            self.calls.append((probe.index,child.index,operation))
            if self.failure:raise RuntimeError(self.failure)
            if self.mutate:child.revision+=1
            if operation=='cut':return self.per_sector_deficit
            if child.index!=probe.index:return 0.
            return probe.volume-(self.per_sector_deficit if probe.outer else 0.)
        self.stack.enter_context(patch.object(rs,'boolean_volume',side_effect=query))

    def test_source_owned_queries_never_choose_the_neighbor(self):
        result=rs.jacket_engaged(self.material,self.wire,5.,detail=True)
        self.assertTrue(result['pass'],result)
        self.assertEqual([v['source_index']for v in result['ownership']['sectors']],[0,1])
        self.assertTrue(all(source==child for source,child,operation in self.calls))
        self.assertEqual([child for source,child,op in self.calls if op=='common'],[0,0,1,1])
        self.assertTrue(all(not q.free for q in self.probes if not q.outer and not q.shell))
        self.assertTrue(all(q.free for q in self.probes if q.outer or q.shell))

    def test_sum_of_small_sector_deficits_must_meet_original_total_limit(self):
        self.per_sector_deficit=.75*rs.VOLUME_TOL
        result=rs.jacket_engaged(self.material,self.wire,5.,detail=True)
        self.assertFalse(result['pass'],result)
        self.assertGreater(result['missing_mm3'],rs.VOLUME_TOL)
        self.assertEqual(result['volume_tolerance_mm3'],1e-7)

    def test_native_query_errors_and_operand_mutations_fail_closed(self):
        self.failure='native query failed'
        result=rs.jacket_engaged(self.material,self.wire,5.,detail=True)
        self.assertFalse(result['pass'],result)
        self.assertTrue(any('native query failed'in error['reason']for error in result['errors']))
        self.assertTrue(all(source==child for source,child,op in self.calls))
        self.failure=None;self.mutate=True
        result=rs.jacket_engaged(self.material,self.wire,5.,detail=True)
        self.assertFalse(result['pass'],result)
        self.assertFalse(result['ownership']['children_unchanged'])


@unittest.skipUnless(NATIVE,'Pinned native toolchain required')
class JacketOwnership(unittest.TestCase):
    def test_actual_source_join_uses_both_owning_children(self):
        # This exact source site failed against its whole installed Compound.
        from tests.test_mechanical_r2_query_frames import source
        d,meta=source();wire=d['instances']['harness/cut-144']
        seat=next(s for t in d['routing']['retention']['trees'].values()
            for s in t['wire_seats']if s['bond']=='tack/cut-144-0')
        installed=r.tube(wire);before=rs.state(installed)
        result=rs.jacket_engaged(installed,wire,seat['at'],detail=True)
        self.assertTrue(result['pass'],result)
        self.assertEqual(len(result['ownership']['sectors']),2)
        indices=[v['source_index']for v in result['ownership']['sectors']]
        self.assertEqual(indices,[indices[0],indices[0]+1])
        self.assertTrue(result['ownership']['source_unchanged'])
        self.assertEqual(rs.state(installed),before)
        if __import__('os').environ.get('MECHANICAL_R2_REQUIRE_NATIVE')=='1':
            folder=ROOT/'.tools/mechanical-r2-runner';folder.mkdir(parents=True,exist_ok=True)
            (folder/'jacket-owning-child.json').write_text(json.dumps(dict(meta,bond=seat['bond'],result=result),indent=2,sort_keys=True,allow_nan=False)+'\n')

    def test_wrong_order_duplicate_and_removed_actual_children_fail(self):
        import build123d as b
        from OCP.TopoDS import TopoDS_Iterator
        # Distinct straight pieces make using the wrong source index observable.
        wire=dict(id='diagnostic/owned-seam',od_mm=1.6,path=[
            [[156,78,92],[1,0,0],[161,78,92]],
            [[161,78,92],[1,0,0],[168,78,92]]])
        original=r.tube(wire);iterator=TopoDS_Iterator(original.wrapped,True,True)
        members=[]
        while iterator.More():
            members.append(b.Compound.cast(iterator.Value()));iterator.Next()
        good=rs.jacket_engaged(original,wire,5.,detail=True)
        self.assertTrue(good['pass'],good)
        # Every occurrence needs its own Python tree node. The native payload
        # remains the actual original child; duplicate geometry is not rebuilt.
        def wrappers(indices):
            return [b.Compound.cast(members[i].wrapped)for i in indices]
        def duplicate_fixture():
            duplicate_nodes=wrappers([0,0])
            self.assertIsNot(duplicate_nodes[0],duplicate_nodes[1])
            duplicate=b.Compound(children=duplicate_nodes)
            iterator=TopoDS_Iterator(duplicate.wrapped,True,True);direct=[]
            while iterator.More():
                direct.append(iterator.Value());iterator.Next()
            self.assertEqual(len(direct),2)
            self.assertTrue(direct[0].IsPartner(direct[1]))
            self.assertTrue(all(q.IsEqual(members[0].wrapped)for q in direct))
            self.assertEqual(len(duplicate.solids()),1)
            return duplicate
        source_before=rs.state(original)
        member_before=[rs.state(member)for member in members]
        for name,construct in [
            ('reordered',lambda:b.Compound(children=wrappers([1,0]))),
            ('duplicated',duplicate_fixture),
            ('removed',lambda:b.Compound(children=wrappers([0]))),
            ('extra',lambda:b.Compound(children=[*wrappers([0,1]),b.Solid.make_box(1,1,1)]))]:
            with self.subTest(name=name):
                bad=construct()
                self.assertEqual(rs.state(original),source_before)
                self.assertEqual([rs.state(member)for member in members],member_before)
                before=rs.state(bad)
                result=rs.jacket_engaged(bad,wire,5.,detail=True)
                self.assertFalse(result['pass'],result)
                self.assertEqual(rs.state(bad),before)
                self.assertTrue(result['ownership']['source_unchanged'])
                self.assertEqual(rs.state(original),source_before)
                self.assertEqual([rs.state(member)for member in members],member_before)
        # A source path reorder is equally disallowed: no neighbor fallback.
        before=rs.state(original)
        result=rs.jacket_engaged(original,dict(wire,path=list(reversed(wire['path']))),5.,detail=True)
        self.assertFalse(result['pass'],result)
        self.assertEqual(rs.state(original),before)


    def test_curved_owned_inner_probe_initialization_preserves_exact_query_state(self):
        import hashlib
        from build123d.persistence import serialize_shape
        from tests.test_mechanical_r2_query_frames import raw_probe_fields,field_changes,save
        from tests.test_mechanical_r2_routing_support import curve
        def raw(shape):
            return dict(binary=hashlib.sha256(serialize_shape(shape.wrapped)).hexdigest(),
                        fields=raw_probe_fields(shape.wrapped))
        def compact(record):
            return dict(binary_sha256=record['binary'],raw_fields_sha256=hashlib.sha256(
                json.dumps(record['fields'],sort_keys=True,allow_nan=False).encode()).hexdigest())
        original_interval=rs.interval_solid;original_query=rs.boolean_volume
        proofs=[]
        for radius in (17.416,175.525,5155.256):
            with self.subTest(radius=radius):
                wire=dict(path=curve(radius),od_mm=1.6256)
                installed=r.tube(wire);before=raw(installed);created=[];queries=[]
                def construct(v,a,b,od,inner=0.,offset=rs.ZERO):
                    probe=original_interval(v,a,b,od,inner,offset)
                    created.append(dict(probe=probe,initial=raw(probe),inner=(od==wire['od_mm']-.10 and inner==0.)))
                    return probe
                def query(probe,child,operation):
                    saved=raw(probe),raw(child)
                    result=original_query(probe,child,operation)
                    after=raw(probe),raw(child)
                    self.assertEqual(after,saved)
                    queries.append(dict(operation=operation,probe_free=probe.wrapped.Free(),
                        before=[compact(q)for q in saved],after=[compact(q)for q in after],
                        raw_field_change_counts=[len(field_changes(a['fields'],b['fields']))for a,b in zip(saved,after,strict=True)],unchanged=True))
                    return result
                with patch.object(rs,'interval_solid',side_effect=construct),patch.object(rs,'boolean_volume',side_effect=query):
                    result=rs.jacket_engaged(installed,wire,18.765,detail=True)
                self.assertTrue(result['pass'],result)
                self.assertEqual(raw(installed),before)
                self.assertEqual(len(created),3)
                self.assertEqual(len(queries),3)
                self.assertTrue(result['ownership']['source_unchanged'])
                self.assertTrue(result['ownership']['children_unchanged'])
                construction=[]
                for row in created:
                    final=raw(row['probe'])
                    construction.append(dict(inner_probe=row['inner'],initial=compact(row['initial']),
                        final=compact(final),field_changes=field_changes(row['initial']['fields'],final['fields'])))
                    if row['inner']:
                        self.assertFalse(row['probe'].wrapped.Free())
                        self.assertEqual(field_changes(row['initial']['fields'],final['fields']),
                            [dict(path='root',field='flags.Free',before=True,after=False)])
                    else:self.assertEqual(final,row['initial'])
                proofs.append(dict(radius_mm=radius,result=result,queries=queries,construction=construction,
                    source_before=compact(before),source_after=compact(raw(installed)),source_unchanged=True))
        if __import__('os').environ.get('MECHANICAL_R2_REQUIRE_NATIVE')=='1':
            save('jacket-probe-initialization.json',dict(scope='Only three existing curved native fixtures; owned inner root Free initialized before exact state baselines.',
                radii_mm=[17.416,175.525,5155.256],results=proofs))
