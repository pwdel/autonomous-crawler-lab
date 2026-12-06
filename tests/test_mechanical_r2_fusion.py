"""Pure fusion-boundary regressions; no CAD installation required."""
from contextlib import ExitStack
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from experiments import mechanical_r2_routing_support as rs
from experiments import mechanical_r2_boolean as bo
from experiments import mechanical_r2_study as st


def solid(volume):
    q=SimpleNamespace(is_valid=True,volume=volume,revision=0)
    q.solids=lambda:[q]
    return q


class FusionBoundary(unittest.TestCase):
    def setUp(self):
        self.base=solid(8.)
        self.posts=[solid(2.),
                    solid(3.)]
        self.fused=solid(8.)
        self.parent=dict(id='parent/example',xyz=[11.,23.,37.],integral_guides=[
            dict(id=f'retainer/{i}',blocks=[],bores=[]) for i in range(2)])
        self.stack=ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(st.cad,'native',return_value=self.base))
        self.stack.enter_context(patch.object(rs,'cast',side_effect=self.posts))
        self.stack.enter_context(patch.object(rs,'integrated',return_value=self.fused))
        self.stack.enter_context(patch.object(rs,'state',side_effect=lambda q:(id(q),q.revision)))

    def difference(self):
        return SimpleNamespace(is_valid=True,volume=0.)

    def test_valid_fuse_cannot_silently_omit_a_source_post(self):
        def cut(source,fused):
            return SimpleNamespace(is_valid=True,volume=source.volume if source is self.posts[0] else 0.)
        with patch.object(bo,'cut',side_effect=cut):
            with self.assertRaisesRegex(ValueError,'Missing native material.*parent/example.*retainer/0'):
                rs.local_parent(self.parent)

    def test_empty_differences_cover_substrate_and_every_post(self):
        calls=[]
        def cut(source,fused):
            calls.append((source,fused))
            return self.difference()
        with patch.object(bo,'cut',side_effect=cut):
            result=rs.local_parent(self.parent)
        self.assertEqual([id(a) for a,b in calls],list(map(id,[self.base,*self.posts])))
        self.assertTrue(all(b is self.fused for a,b in calls))
        self.assertEqual(set(result.retention_coverage),{'base/parent/example','retainer/0','retainer/1'})
        self.assertTrue(all(v['pass'] for v in result.retention_coverage.values()))

    def test_existing_volume_tolerance_boundary_is_accepted(self):
        with patch.object(bo,'cut',return_value=SimpleNamespace(is_valid=True,volume=rs.VOLUME_TOL)):
            result=rs.local_parent(self.parent)
        self.assertTrue(all(v['missing_mm3']==rs.VOLUME_TOL for v in result.retention_coverage.values()))

    def test_invalid_or_unphysical_differences_fail_closed(self):
        for valid,volume in [(False,0.),(True,float('nan')),(True,float('inf')),
                             (True,-1e-12),(True,rs.VOLUME_TOL*1.01)]:
            with self.subTest(valid=valid,volume=volume):
                with patch.object(bo,'cut',return_value=SimpleNamespace(is_valid=valid,volume=volume)):
                    with self.assertRaisesRegex(ValueError,'Missing native material.*parent/example.*base/parent/example'):
                        rs.local_parent(self.parent)
                # cast's iterator must be reset for the next parent attempt.
                rs.cast.side_effect=self.posts

    def test_invalid_native_operands_fail_closed(self):
        for operand in (self.base,self.fused):
            for valid,volume in [(False,8.),(True,0.),(True,-1.),(True,float('nan'))]:
                with self.subTest(operand=id(operand),valid=valid,volume=volume):
                    operand.is_valid,operand.volume=valid,volume
                    with patch.object(bo,'cut',return_value=self.difference()) as query:
                        with self.assertRaisesRegex(ValueError,'Missing native material'):
                            rs.local_parent(self.parent)
                        query.assert_not_called()
                    rs.cast.side_effect=self.posts
            operand.is_valid,operand.volume=True,8.

    def test_query_failure_identifies_parent_and_member(self):
        with patch.object(bo,'cut',side_effect=RuntimeError('native query failed')):
            with self.assertRaisesRegex(ValueError,'Missing native material.*parent/example.*base/parent/example.*native query failed'):
                rs.local_parent(self.parent)

    def test_query_must_leave_both_native_inputs_unchanged(self):
        for operand in ('source','fused'):
            with self.subTest(operand=operand):
                def cut(source,fused):
                    target=source if operand=='source' else fused
                    target.revision+=1
                    return self.difference()
                with patch.object(bo,'cut',side_effect=cut):
                    with self.assertRaisesRegex(ValueError,'Missing native material.*inputs changed'):
                        rs.local_parent(self.parent)
                rs.cast.side_effect=self.posts


if __name__=='__main__':
    unittest.main()
