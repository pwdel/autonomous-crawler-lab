"""Independent frozen physical-identity checks for checkpoint-only successor056."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
OLD='configs/mechanical-r2/system-placement-055-freeze.json'
NEW='configs/mechanical-r2/system-placement-056-freeze.json'
OLD_SHA='b6790901cd051e741b01b738eb16b39fb3c097c951f76f87a17142d412be38ff'


def physical(data):
    return {k:v for k,v in data.items() if k not in ('stage','source_paths')}


def canonical(data):
    return json.dumps(data,sort_keys=True,separators=(',',':'),allow_nan=False)


class CheckpointSuccessorIdentity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw=(ROOT/OLD).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=OLD_SHA:
            raise AssertionError('The executed055 descriptor changed')
        cls.old=json.loads(raw)
        cls.new=json.loads((ROOT/NEW).read_bytes())

    def test_every_physical_field_matches_executed_source(self):
        self.assertEqual(self.new['stage'],'mechanical-checkpointed-system-056')
        self.assertEqual(canonical(physical(self.new)),canonical(physical(self.old)))
        self.assertEqual(len(self.new['instances']),3402)
        self.assertEqual(len(self.new['inventory']),823)

    def test_frozen_source_paths_add_only_the_checkpoint_module(self):
        checkpoint='experiments/mechanical_r2_checkpoints.py'
        self.assertEqual(self.new['source_paths'],sorted(self.old['source_paths']+[checkpoint]))
        self.assertEqual(self.new['source_paths'].count(checkpoint),1)

    def test_missing_or_resized_component_fails_independent_identity(self):
        changed=deepcopy(self.new)
        changed['instances'].pop('battery/BT1')
        self.assertNotEqual(canonical(physical(changed)),canonical(physical(self.old)))
        changed=deepcopy(self.new)
        changed['instances']['battery/BT1']['size'][0]+=.01
        self.assertNotEqual(canonical(physical(changed)),canonical(physical(self.old)))

    def test_registered_configuration_keeps_the_exact_cases_and_opt_in(self):
        config=json.loads((ROOT/'configs/mechanical-r2/protocol.json').read_bytes())['system_execution']
        self.assertEqual(config['stage_id'],self.new['stage'])
        self.assertEqual(config['run_id'],'056-run-01')
        self.assertEqual(config['cases'],self.old['cases'])
        self.assertIs(config['checkpoints'],True)
        self.assertEqual(config['placement_freeze_path'],NEW)
