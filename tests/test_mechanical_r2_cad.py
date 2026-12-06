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
        cad.add(u,'PCB8',[0,0,0],[30,20,1],reference='PCB8',holes=[[7.5,10,.8],[12.5,10,.8]])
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


class MeshEncoding(unittest.TestCase):
    def test_gzip_is_stable_without_timestamp_or_filename(self):
        import gzip
        import json
        payload={"station":"fixture","objects":[]}
        a=cad.encode_mesh(payload)
        self.assertEqual(a,cad.encode_mesh(dict(reversed(list(payload.items())))))
        self.assertEqual(a[4:8],bytes(4))
        self.assertEqual(a[3]&8,0)
        self.assertEqual(json.loads(gzip.decompress(a)),payload)

    @unittest.skipUnless(NATIVE,"local runtime lacks build123d")
    def test_export_preserves_native_frame_and_instances(self):
        import gzip
        import json
        u=cad.station('fixture','fixture')
        cad.add(u,'offset',[2,-5,7],[3,4,6],reference='R1',source='fixture body')
        cad.add(u,'plate',[-5,1,-3],[2,2,1],role='printed')
        with TemporaryDirectory() as directory:
            output=Path(directory)/'run'
            cad.export_subassemblies(cad.build_subassemblies({'stations':{'fixture':u}}),output)
            data=(output/'fixture/mesh.json.gz').read_bytes()
            self.assertEqual(data[4:8],bytes(4))
            mesh=json.loads(gzip.decompress(data))
            self.assertEqual(mesh['station'],'fixture')
            self.assertEqual(mesh['units'],'mm')
            self.assertEqual(mesh['up'],'+Z')
            self.assertEqual([o['id'] for o in mesh['objects']],['offset','plate'])
            for o in mesh['objects']:
                p=u['instances'][o['id']]
                for key in ('role','reference','source'):
                    self.assertEqual(o[key],p[key])
                for i,values in enumerate(zip(*o['vertices'])):
                    lo,hi=p['xyz'][i],p['xyz'][i]+p['size'][i]
                    self.assertAlmostEqual(min(values),lo)
                    self.assertAlmostEqual(max(values),hi)
                    self.assertAlmostEqual(o['bounds_mm'][0][i],lo,places=5)
                    self.assertAlmostEqual(o['bounds_mm'][1][i],hi,places=5)
                self.assertEqual(len(o['triangles']),12)
                for tri in o['triangles']:
                    self.assertEqual(len(set(tri)),3)
                    self.assertTrue(all(0<=i<len(o['vertices']) for i in tri))
            for file in ('assembly.glb','assembly.step'):
                self.assertGreater((output/'fixture'/file).stat().st_size,0)


def mock_pi():
    fp={k:{'bounds':[0,0,5,51]} for k in ['J1301','J1302']}
    return cad.pi(fp,[],[],{})


def mock_esp():
    return cad.esp({"PCB11":{'bounds':[0,0,9,45],'lands':[]}},[])


def mock_bank():
    fp={k:{'bounds':[0,0,6,4]} for k in ['R310','R311','R312','R501','R503','R506']}
    return cad.bank(fp,[],[],{})


def mock_regulator():
    u=cad.station('PCB6','control')
    cad.mount(u,'PCB6',[60,42],cad.corners(60,42))
    cad.add(u,'U706',[8,8,10],[37,23,15],reference='U706')
    cad.regulator(u)
    return u


def mock_microfit():
    es={k:[dict(pin=k+'.1')] for k in ['J1','J2']}
    return cad.microfit('J1','J2','spine',es)


class RetentionMetadata(unittest.TestCase):
    def test_mated_exit_datums(self):
        u=mock_microfit()
        self.assertAlmostEqual(u['endpoints'][1]['xyz'][0]-u['endpoints'][0]['xyz'][0],24.77)
        self.assertAlmostEqual(cad.bounds(u['instances']['J1'])[1][0]-cad.bounds(u['instances']['J1'])[0][0],14)
        self.assertAlmostEqual(u['instances']['J2']['size'][0],16.89)

    def test_regulator_has_five_terminal_lands_on_host(self):
        u=mock_regulator()
        p=u['instances']['U706']
        self.assertEqual(p['size'],[17.78,17.78,8.89])
        term=u['regulator_landing']['terminals']
        self.assertEqual([e['name'] for e in term],['EN','VIN','GND','GND','VOUT'])
        self.assertTrue(cad.regulator_audit(u)['pass'])
        u['instances']['PCB6']['holes'].pop()
        self.assertFalse(cad.regulator_audit(u)['pass'])

    def test_service_lists_include_actual_required_movements(self):
        pi=mock_pi()
        self.assertIn('J1403 USB service',[s['name'] for s in pi['sweeps']])
        for u,names in [(pi,['remove tail guard','lift Pi fanout']),
                        (mock_esp(),['remove ESP bridge','lift ESP']),
                        (mock_bank(),['lift bank collar'])]:
            self.assertTrue(set(names)<={m['name'] for m in u['motions']})

    def test_missing_all_bores_rejected(self):
        fp=cad.footprint('(footprint "fixture" (pad "1" thru_hole circle (at 0 0) (size 1 1) (drill 0.8)))')
        u=cad.station('PCB8','reserve')
        cad.add(u,'PCB8',[0,0,0],[30,20,1],reference='PCB8')
        cad.add(u,'C301',[5,5,1],[10,10,31.5],reference='C301')
        self.assertFalse(cad.special_layout(u,{'C301':fp})['capacity_pass'])


@unittest.skipUnless(NATIVE,"local runtime lacks build123d")
class NativeCaptureAndMotion(unittest.TestCase):
    def test_gap_and_deleted_keeper_fail_capture(self):
        u=mock_microfit()
        self.assertTrue(cad.inspect(u)['report']['bearing_pass'])
        clip=u['instances']['J1-clip']
        clip['xyz'][2]+=1
        self.assertFalse(cad.inspect(u)['report']['bearing_pass'])
        del u['instances']['J1-clip']
        self.assertFalse(cad.inspect(u)['report']['bearing_pass'])

    def test_regulator_and_esc_nominal_seats(self):
        from collections import defaultdict
        for u in [mock_regulator(),cad.esc(defaultdict(list),[27,20,16])]:
            r=cad.inspect(u)['report']
            self.assertTrue(r['local_intersection_pass'],r['collisions'])
            self.assertTrue(r['bearing_pass'],r['bearings'])

    def test_pack_and_cell_sensors_cannot_escape_but_removal_is_possible(self):
        u=cad.cradle([60,25,22],[1,1,1])
        cad.pad_sensor(u,'TH101',28,[])
        for station,ref in [(u,'TH101'),(mock_bank(),'TH301')]:
            r=cad.inspect(station)['report']
            self.assertTrue(r['local_intersection_pass'],r['collisions'])
            self.assertTrue(r['bearing_pass'],r['bearings'])
            self.assertTrue(r['motion_pass'],r['motions'])
            del station['instances'][ref+'-backing']
            self.assertFalse(cad.inspect(station)['report']['bearing_pass'])

    def test_staged_motion_fails_on_intermediate_blocker(self):
        for u,key,where in [(mock_pi(),'lift Pi fanout',[28,39,33]),
                            (mock_esp(),'lift ESP',[13,15,34]),
                            (mock_bank(),'lift bank collar',[20,8,50])]:
            before=cad.inspect(u)['report']
            self.assertTrue(before['motion_pass'],before['motions'])
            cad.add(u,'blocker',where,[1,1,.5])
            r=cad.inspect(u)['report']
            stage=next(m for m in r['motions'] if m['name']==key)
            self.assertTrue(any(x['obstacle']=='blocker' for x in stage['failures']),stage)


class FittedPod(unittest.TestCase):
    def test_smaller_head_adjusts_pocket_and_backing(self):
        u=cad.cradle([60,25,22],[1,1,1])
        cad.pad_sensor(u,'TH101',28,[],measured=[3.5,3.4,2])
        head=u['instances']['TH101']
        self.assertEqual(head['size'],[3.5,3.4,2])
        self.assertEqual(head['supplier_max_mm'],[3.7,4,2.4])
        self.assertIsNone(head['supplier_min_mm'])
        self.assertAlmostEqual(head['xyz'][1]+head['size'][1],5)
        self.assertAlmostEqual(u['instances']['TH101-backing']['size'][1],1.6)
        self.assertGreaterEqual(head['solder_from_head_min_mm'],5)
        self.assertTrue(any(b['name']=='TH101 keeper travel stop' for b in u['bearings']))

    @unittest.skipUnless(NATIVE,"local runtime lacks build123d")
    def test_undersize_body_requires_refit(self):
        u=cad.cradle([60,25,22],[1,1,1])
        cad.pad_sensor(u,'TH101',28,[])
        head=u['instances']['TH101']
        head['xyz'][1]+=.6
        head['size'][1]-=.6
        self.assertFalse(cad.inspect(u)['report']['bearing_pass'])
        fixed=cad.cradle([60,25,22],[1,1,1])
        cad.pad_sensor(fixed,'TH101',28,[],measured=[3.5,3.4,2])
        r=cad.inspect(fixed)['report']
        self.assertTrue(r['local_intersection_pass'],r['collisions'])
        self.assertTrue(r['bearing_pass'],[b for b in r['bearings'] if not b['pass']])

    @unittest.skipUnless(NATIVE,"local runtime lacks build123d")
    def test_native_projection_has_frame_axes_and_ear(self):
        from xml.etree.ElementTree import fromstring
        u=cad.cradle([60,25,22],[1,1,1])
        shapes=cad.inspect(u)['shapes']
        svg=cad.projected_plan(u,cad.station_mesh(u,shapes))
        root=fromstring(svg)
        self.assertIn('Frame axis (-5.00',svg)
        self.assertIn('Frame axis (76.00',svg)
        paths=[el for el in root.iter() if el.tag.endswith('}path')]
        self.assertTrue(any('-10.00,' in el.get('d','') for el in paths))


class HousingSections(unittest.TestCase):
    def test_molex_front_heights_are_separate_from_fitted_stock(self):
        u=mock_microfit()
        self.assertEqual(u['instances']['J1']['supplier_nominal_mm'][2],6.86)
        self.assertEqual(u['instances']['J2']['supplier_nominal_mm'][2],6.85)
        self.assertIsNone(u['connector_datums']['ear_maximum_mm'])
        self.assertEqual(u['instances']['J1-latch']['xyz'][0],0)
        for v in u['instances'].values():
            if v['id'].startswith('J1-seattop'):
                self.assertFalse(cad.intersects(cad.bounds(v),cad.bounds(u['instances']['J1-latch'])))


class ServiceEnvelope(unittest.TestCase):
    def test_installed_static_moving_and_virtual_bounds(self):
        u=cad.station('fixture','demo')
        cad.add(u,'pod',[0,0,0],[3,4,5],union=[cad.primitive([-1,0,0],[1,2,2])])
        cad.access(u,'static',[0,0,-3],[1,1,3])
        cad.motion(u,'slide',['pod'],[-2,-14,8])
        u['service_tools']={'tool':cad.primitive([15,7,1],[1,2,3])}
        cad.motion(u,'tool travel',['tool'],[-4,2,18])
        self.assertEqual(cad.envelope(u),[[-1,0,0],[3,4,5]])
        # Min X includes the tab, max X the initial tool, max Z its end.
        self.assertEqual(cad.envelope(u,service=True),[[-3,-14,-3],[16,11,22]])

