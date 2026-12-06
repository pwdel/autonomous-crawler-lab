import importlib.util
from pathlib import Path
import unittest
from experiments import mechanical_r2_study as st
if importlib.util.find_spec('experiments.mechanical_r2_docking'):
    from experiments import mechanical_r2_docking as dk
else:dk=None
ROOT=Path(__file__).resolve().parents[1]

class Dock(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(dk,'Underside contact design is absent')
        self.d=st.frame_design(ROOT)

    def test_solder_rows_become_stationary_terminals(self):
        d=self.d
        expected={(e['segment_id'],e['end'])for k,u in d['local']['stations'].items()
                  if k.startswith('PCB')for e in u['endpoints'] if 'drill_mm' in e}
        self.assertEqual(len(expected),199)
        for seg,end in expected:
            row=d['dock_endpoints'][seg][end]
            self.assertIn(row['id'],d['instances'])
            self.assertGreater(row['insertion_mm'],1)
            self.assertGreaterEqual(row['insulated_mm'],0)
            self.assertIn(row['xyz'][2],[71,130])

    def test_plates_have_positive_attachment_and_both_contact_sides(self):
        d=self.d
        self.assertEqual(sum(k.startswith('dock/PCB') for k in d['docking']['plates']),11)
        for row in d['docking']['contacts']:
            for key in ('pin','socket','plate','board'):
                self.assertIn(row[key],d['instances'])
            self.assertGreater(row['mated_mm'],2.33)
            self.assertLess(row['mated_mm'],3.81)
            self.assertGreater(row['pitch_clearance_mm'],0)
            self.assertNotEqual(d['instances'][row['pin']]['group'],d['instances'][row['socket']]['group'])

    def test_provisional_pin_does_not_silently_qualify(self):
        spec=dict(dk.DEFAULT_PIN,source_status='provisional')
        self.assertFalse(dk.spec_check(spec)['pass'])


    def test_native_depth_uses_geometry_and_rejects_eccentricity(self):
        # Artificial measured bounds; caller derives them from native solids.
        r=dict(pin='male',socket='female',board='board',plate='strip',mated_mm=3.05)
        b={'male':[[-1,-1,0],[1,1,8]],'female':[[-1,-1,-4],[1,1,3.05]],
           'board':[[-3,-3,7],[3,3,8.6]],'strip':[[-3,-3,1],[3,3,2.6]]}
        self.assertTrue(dk.engagement(r,b)['pass'])
        b['female']=[[-.9,-1,-4],[1.1,1,3.05]]
        self.assertFalse(dk.engagement(r,b)['pass'])

    def test_driver_and_moving_wire_assignment(self):
        from experiments import mechanical_r2_system_cad as nc
        rec={'t':{'group':'PCB8'},'wire':{'group':'loom','travels_with':'PCB8'},'fixed':{'group':'loom'}}
        self.assertEqual(nc.carried(rec,set(rec),['PCB8']),['t','wire'])

    def test_independent_field_service_population(self):
        from experiments import mechanical_r2_system_cad as nc
        self.assertEqual(len(nc.FIELD_TRAYS),14)
        self.assertEqual(set(nc.FIELD_TRAYS),{'battery','ESC','GNSS',*('PCB'+str(n) for n in range(1,12))})
