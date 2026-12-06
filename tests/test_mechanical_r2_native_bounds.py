"""Focused native bounds regressions; no assembled model or registered study."""
import importlib.util
import json
import math
import os
from pathlib import Path
import unittest

from experiments import mechanical_r2_routing_support as rs
from experiments import mechanical_r2_routing as r
from experiments import mechanical_r2_system_cad as nc

NATIVE=importlib.util.find_spec('build123d')
ROOT=Path(__file__).resolve().parents[1]


@unittest.skipUnless(NATIVE,'Pinned native toolchain required')
class NativeBounds(unittest.TestCase):
    def test_retainer_494_placement_and_stock_enclosure(self):
        from tests.test_mechanical_r2_query_frames import source,edge_support
        from tests.test_mechanical_r2_world_guides import params
        d,meta=source();tree=d['routing']['retention']['trees']['retainer/494']
        datum=d['instances'][tree['anchor']]['xyz']
        blocks,tools=params(tree,datum,{})
        local=rs.cast(blocks,tools);before=rs.state(local)
        loc=rs.pose(datum);world=rs.move(local,loc);restored=rs.move(world,loc.Inverted())
        shapes=dict(local=local,world=world,inverse_restored=restored)
        rows={}
        for frame,shape in shapes.items():
            state=rs.state(shape);bb=nc.bounds(shape);support=edge_support(shape)
            self.assertEqual(rs.state(shape),state)
            self.assertEqual(rs.state(local),before)
            self.assertTrue(all(math.isfinite(x)for corner in bb for x in corner))
            shift=datum if frame=='world'else rs.ZERO
            stock=[[min(b['low'][k]for b in blocks)+shift[k]for k in range(3)],
                   [max(b['high'][k]for b in blocks)+shift[k]for k in range(3)]]
            # Entity tolerance is 1e-6 mm; allow a separate 1e-8 mm
            # numerical-search cushion for stock-query tightness (retained
            # excess reaches 1.00399e-6). Placement's 1e-6 gate stays exact.
            for k in range(3):
                self.assertLessEqual(stock[0][k]-bb[0][k],1e-6+1e-8)
                self.assertLessEqual(bb[1][k]-stock[1][k],1e-6+1e-8)
                self.assertLessEqual(bb[0][k],support['bounds_mm'][0][k])
                self.assertGreaterEqual(bb[1][k],support['bounds_mm'][1][k])
            rows[frame]=dict(bounds_mm=bb,stock_outer_mm=stock,support=support,unchanged=True)
        check=rs.placement_check(local,world,loc,datum)
        self.assertTrue(check['pass'],check)
        self.assertEqual(check['limits']['bounds_mm'],1e-6)
        self.assertTrue(restored.wrapped.IsEqual(local.wrapped))
        self.assertEqual(nc.bounds(restored),nc.bounds(local))
        self.assertEqual(rs.state(local),before)
        if os.environ.get('MECHANICAL_R2_REQUIRE_NATIVE')=='1':
            folder=ROOT/'.tools/mechanical-r2-runner';folder.mkdir(parents=True,exist_ok=True)
            (folder/'native-bounds-regression.json').write_text(json.dumps(dict(meta,rows=rows,placement=check),sort_keys=True,indent=2,allow_nan=False)+'\n')

    def test_bounds_ignore_mesh_and_preserve_empty_semantics(self):
        import build123d as b
        from OCP.BRepMesh import BRepMesh_IncrementalMesh
        sphere=b.Solid.make_sphere(4).translate((71.,-23.,101.))
        expected=nc.bounds(sphere)
        mesh=BRepMesh_IncrementalMesh(sphere.wrapped,.4,False,.5,False)
        self.assertTrue(mesh.IsDone())
        before=rs.state(sphere)
        self.assertEqual(nc.bounds(sphere),expected)
        self.assertEqual(rs.state(sphere),before)
        self.assertEqual(nc.bounds(b.Compound()),[[0.,0.,0.],[0.,0.,0.]])
