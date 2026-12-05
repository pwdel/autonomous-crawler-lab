"""Synthetic geometry only. Project execution requires a separate frozen run."""
from importlib.util import find_spec
import math
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from experiments import mechanical_r2_cad as cad

NATIVE = find_spec("build123d") is not None
if os.getenv("MECHANICAL_R2_REQUIRE_NATIVE") == "1" and not NATIVE:
    raise RuntimeError("Native suite requires build123d")


class Layout(unittest.TestCase):
    def test_rotated_pad_outside_courtyard_controls_size(self):
        f = cad.footprint('(footprint "fixture" (pad "1" smd rect (at 4 0 90) (size 8 2)) (fp_rect (start -2 -2) (end 2 2) (layer "F.CrtYd")))')
        for a,b in zip(f["bounds"], [-2,-4,5,4]):
            self.assertAlmostEqual(a,b)
        self.assertEqual(f["lands"][0]["number"],"1")

    def test_shelf_grows_and_keeps_each_land_inside(self):
        data = {str(i): [7,4] for i in range(8)}
        (l,w), xy = cad.shelf(data, 24, margin=3, gap=2)
        self.assertEqual(len(xy),8)
        self.assertGreater(w,12)
        for i,(x,y) in xy.items():
            self.assertTrue(3<=x<=l-10 and 3<=y<=w-7)
            for j,(u,v) in xy.items():
                if i!=j:
                    self.assertTrue(abs(u-x)>=9 or abs(v-y)>=6)

    def test_missing_required_station_or_reference_fails(self):
        unit=cad.station("one","fixture")
        cad.add(unit,"R1",[0,0,0],[1,1,1],reference="R1")
        self.assertFalse(cad.coverage({"one":unit},["one","two"],["R1"])["pass"])
        self.assertFalse(cad.coverage({"one":unit},["one"],["R1","R2"])["pass"])
        self.assertTrue(cad.coverage({"one":unit},["one"],["R1"])["pass"])

    def test_battery_tolerance_resizes_pocket(self):
        a=cad.cradle([60,25,10],[0,0,0])
        b=cad.cradle([60,25,10],[4,2,1])
        self.assertEqual(b["instances"]["BT1"]["size"],[64,27,11])
        for i,delta in enumerate([4,2,1]):
            self.assertAlmostEqual(b["pocket_mm"][i]-a["pocket_mm"][i],delta)

    def test_wire_terminations_preserve_both_ends_and_multiplicity(self):
        wires=[dict(segment_id="w1",from_pin="U1.1",to_pin="U2.1",awg="20"),
               dict(segment_id="w2",from_pin="U1.1",to_pin="J2.1",awg="24")]
        ends=cad.terminations(wires,{"U1":"PCB1","U2":"PCB2"})
        self.assertEqual(len(ends["PCB1"]),2)
        self.assertEqual(ends["PCB2"][0]["pin"],"U2.1")


@unittest.skipUnless(NATIVE, "local runtime lacks build123d")
class Native(unittest.TestCase):
    def test_drilled_volume(self):
        shape=cad.native(dict(xyz=[10,20,3],size=[20,10,2],holes=[[5,5,3],[15,5,3]]))
        self.assertTrue(shape.is_valid)
        self.assertAlmostEqual(shape.volume,400-9*math.pi)

    def test_axes_pass_through_board_and_tray(self):
        unit=cad.station("fixture","fixture")
        axes=[[3,3,3],[23,3,3]]
        z=cad.mount(unit,"board",[26,12],axes)
        for x,y,_ in axes:
            probe=cad.native(dict(xyz=[x-1,y-1,-1],size=[2,2,z+4],kind="cylinder"))
            for key in ["board","fixture-tray"]:
                self.assertLess(cad.intersection(probe,cad.native(unit["instances"][key])),1e-7)
        self.assertTrue(cad.inspect(unit)["report"]["local_intersection_pass"])

    def test_region_exempts_only_allowed_overlap(self):
        u=cad.station("fixture","fixture")
        cad.add(u,"a",[0,0,0],[3,3,3])
        cad.add(u,"b",[2,0,0],[2,3,3])
        cad.contact(u,"a","b",[2,0,0],[1,2,3],"fixture")
        report=cad.inspect(u)["report"]
        self.assertAlmostEqual(report["collisions"][0]["outside_mm3"],3)

    def test_battery_travel_detects_obstacle(self):
        u=cad.cradle([60,25,10],[1,1,1])
        self.assertTrue(cad.inspect(u)["report"]["service_pass"])
        cad.add(u,"intruder",[10,10,30],[4,4,4])
        self.assertFalse(cad.inspect(u)["report"]["service_pass"])

    def test_export_and_import(self):
        import build123d as b
        u=cad.station("fixture","fixture")
        cad.add(u,"fixture-part",[0,0,0],[2,3,4],role="printed")
        with TemporaryDirectory() as directory:
            output=Path(directory)/"run"
            cad.export_subassemblies(cad.build_subassemblies({"stations":{"fixture":u}}), output)
            self.assertAlmostEqual(b.import_step(output/"fixture/assembly.step").volume,24)
            self.assertGreater((output/"fixture/fixture-part.stl").stat().st_size,0)


class BoardFixtures(unittest.TestCase):
    def test_component_and_termination_bores_follow_placement(self):
        fp=cad.footprint('(footprint "fixture" (pad "1" thru_hole circle (at 4 5) (size 2 2) (drill 1)))')
        rules=dict(mount_keepin_mm=7,gap_mm=1,thermal_extra_per_side_mm=1,thermal_regex="U",
                   termination_pitch_mm=4,land_diameter_mm=2.5,land_drill_mm=1.3,route_aisle_mm=3,
                   body_height_mm={"default":4})
        unit=cad.equipment("PCB1","energy",30,{"U1":{"footprint":"test"}},{"test":fp},
                           [dict(segment_id="w",pin="U1.1",end="to_pin")],rules,{})
        holes=unit['instances']['PCB1']['holes']
        x,y,z=unit['instances']['U1']['xyz']
        self.assertIn([x+1,y+1,1],holes)
        a,b,c=unit['endpoints'][0]['xyz']
        self.assertIn([a,b,1.3],holes)
        self.assertGreater(b,y+2)
        self.assertTrue(unit['layout']['capacity_pass'])
        self.assertFalse(unit['layout']['routed'])

    def test_custom_polygon_and_hash_extent(self):
        fp=cad.footprint('(footprint "u" (pad "1" smd custom (at 0 0) (size 1 1) (primitives (gr_poly (pts (xy 0 0) (xy 3 0) (xy 2 2)) (width 0.2)))))')
        self.assertAlmostEqual(fp['bounds'][2],3.1)


class CrosswalkFixtures(unittest.TestCase):
    def test_unknown_reference_is_reported(self):
        data=cad.crosswalk([dict(reference='new',quantity=1,mpn='new',included_in=None)],{})
        self.assertEqual(data['new']['status'],'unresolved')

    def test_junction_retains_each_contact(self):
        from collections import defaultdict
        u=cad.junction("J1","J2","spine",[20,10,12],defaultdict(list))
        cad.crimps(u,"J1","C1",3,False)
        self.assertEqual(sum(p['reference']=='C1' for p in u['instances'].values()),3)
        self.assertEqual(sum('J1' in c['pair'] for c in u['contacts']),3)


@unittest.skipUnless(NATIVE,"local runtime lacks build123d")
class RetentionFixtures(unittest.TestCase):
    def test_junction_can_lift_after_removing_clip(self):
        from collections import defaultdict
        u=cad.junction("J1","J2","spine",[20,10,12],defaultdict(list))
        cad.crimps(u,"J1","C1",3,False)
        r=cad.inspect(u)['report']
        self.assertTrue(r["local_intersection_pass"],r["collisions"])
        self.assertTrue(r["service_pass"],r["service"])

    def test_mated_header_shield_keeps_all_terminals(self):
        fps={k:{'bounds':[0,0,5,51]} for k in ['J1301','J1302']}
        u=cad.pi(fps,[],[],{})
        pins=[v for k,v in u['instances'].items() if k.startswith("J1301-tail")]
        self.assertEqual(len(pins),40)
        self.assertTrue(all(x['size'][2]>=12.19 for x in pins))
        r=cad.inspect(u)['report']
        self.assertTrue(r['local_intersection_pass'],r['collisions'])
        self.assertTrue(r['service_pass'],r['service'])

    def test_cell_lips_fully_retain_eight_bodies(self):
        fps={k:{'bounds':[0,0,6,4]} for k in ['R310','R311','R312','R501','R503','R506']}
        u=cad.bank(fps,[],[],{})
        self.assertEqual(sum(p['role']=='cell' for p in u['instances'].values()),8)
        r=cad.inspect(u)['report']
        self.assertTrue(r['local_intersection_pass'],r['collisions'])
        self.assertTrue(r['service_pass'],r['service'])


class FinishingTests(unittest.TestCase):
    def test_slot_retains_smallest_nut_and_accepts_largest_only_after_finishing(self):
        r=cad.nut_fit(5.2,0.05,0.5,4.82,5)
        self.assertTrue(r['finished_pass'])
        self.assertFalse(r['as_printed_pass'])
        self.assertLess(r['raw_clearance_mm'],0)
        self.assertFalse(cad.nut_fit(5.8,0.05,0.5,4.82,5)['finished_pass'])

    def test_cap_lands_use_both_original_drill_positions(self):
        fp=cad.footprint('(footprint "fixture" (pad "1" thru_hole circle (at 0 0) (size 1 1) (drill 0.8)) (pad "2" thru_hole circle (at 5 0) (size 1 1) (drill 0.8)))')
        u=cad.station('PCB8','reserve')
        cad.add(u,'PCB8',[0,0,0],[30,20,1],reference='PCB8')
        cad.add(u,'C301',[4.75,4.75,1],[10.5,10.5,31.5],reference='C301')
        d=cad.special_layout(u,{'C301':fp})
        self.assertEqual(d['lands']['C301'],[[7.5,10.0],[12.5,10.0]])
        self.assertEqual(d["reservations"]["C301"],[7.0,9.5,6.0,1.0])
        self.assertTrue(d['capacity_pass'])


class InsulationTests(unittest.TestCase):
    def test_raw_and_protected_lands_separated(self):
        r=[{'net':k} for k in ['GND','CELL_N','PACK_P','PACK_THERM','CELL_P']]
        positions=cad.raw_lands(r,20)
        for p,(x,y) in zip(r,positions):
            self.assertLess(x,15) if p['net'] in ['CELL_N','PACK_THERM','CELL_P'] else self.assertGreater(x,21)

    def test_solder_tail_under_wire_land(self):
        u=cad.station('test','test')
        cad.add(u,'board',[0,0,8],[20,20,2],holes=[])
        cad.landing(u,'board',{'segment_id':'s'},8,9,dict(land_drill_mm=1,land_diameter_mm=2))
        self.assertEqual(u['instances']['test-solder-1']['xyz'][2],6)

