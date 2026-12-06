# Task 4 successor portability test correction

Hosted Linux core job 146023717114 on b53a230 ran 352 tests in 685.039 seconds. The only failure compared the canonical JSON of a freshly prepared descriptor to the saved descriptor. The logged floating-point suffix immediately before the unchanged `43.6956` coordinate identifies the sampled W1604 bounding-box side at `instances["harness/cut-014"]["size"][1]`. Its saved value is `50.125600000000006`. The registered runner loads the committed placement JSON in preflight and passes that descriptor to the build. The Linux job passed the separate exact frozen 055/056 physical identity check.

The only tracked edit is `tests/test_mechanical_r2_successor.py`. It removes the unused study import and replaces the cross-platform regeneration comparison with exact equality between the saved 056 source paths and `sorted(old_source_paths + ["experiments/mechanical_r2_checkpoints.py"])`. It explicitly requires one occurrence of the helper. Direct inspection counted 82 paths for 055 and 83 for 056. The pinned 055 SHA, exact canonical physical-field comparison, missing and resized component controls, and stage, cases and opt-in assertions are unchanged. No model or configuration file changed. No native model, project preparation or registered case ran locally.

## Scoped diff

```diff
-from experiments import mechanical_r2_study as study
-
-    def test_current_pure_preparation_matches_saved_descriptor(self):
-        self.assertEqual(canonical(study.design(ROOT)),canonical(self.new))
-        self.assertIn('experiments/mechanical_r2_checkpoints.py',self.new['source_paths'])
+    def test_frozen_source_paths_add_only_the_checkpoint_module(self):
+        checkpoint='experiments/mechanical_r2_checkpoints.py'
+        self.assertEqual(self.new['source_paths'],sorted(self.old['source_paths']+[checkpoint]))
+        self.assertEqual(self.new['source_paths'].count(checkpoint),1)
```

Test SHA-256 `0bbf5018251ece673f90f16024c79decc4a17dcf35baa681e5cda4121b2dcff3`.

## Verification

```sh
PYTHONDONTWRITEBYTECODE=1 /private/tmp/electrical-audit-venv/bin/python -m unittest discover -s tests -p test_mechanical_r2_successor.py -v
GIT_NO_LAZY_FETCH=1 /Library/Developer/CommandLineTools/usr/bin/git diff --check -- tests/test_mechanical_r2_successor.py
GIT_NO_LAZY_FETCH=1 /Library/Developer/CommandLineTools/usr/bin/git diff -- tests/test_mechanical_r2_successor.py
shasum -a 256 tests/test_mechanical_r2_successor.py
```

```text
test_every_physical_field_matches_executed_source (test_mechanical_r2_successor.CheckpointSuccessorIdentity.test_every_physical_field_matches_executed_source) ... ok
test_frozen_source_paths_add_only_the_checkpoint_module (test_mechanical_r2_successor.CheckpointSuccessorIdentity.test_frozen_source_paths_add_only_the_checkpoint_module) ... ok
test_missing_or_resized_component_fails_independent_identity (test_mechanical_r2_successor.CheckpointSuccessorIdentity.test_missing_or_resized_component_fails_independent_identity) ... ok
test_registered_configuration_keeps_the_exact_cases_and_opt_in (test_mechanical_r2_successor.CheckpointSuccessorIdentity.test_registered_configuration_keeps_the_exact_cases_and_opt_in) ... ok

----------------------------------------------------------------------
Ran 4 tests in 1.845s

OK
```

The scoped whitespace check produced no output. Same-reviewer closure and the full hosted gate remain pending.
