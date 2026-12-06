# Task 4 checkpoint successor preparation

Prepared source against `3dfcb0ebdeb5ba1a17c4e03702f82a57668034c1`. The actual 055 producer was `eea2bd399004cbd0d8715f96a84a1cbf0f180a35`, workflow run 47616985741 and job 145989727030. The raw log records assembly start at 06:57:12Z and selected interference and support checks at 07:59:39Z. At 08:27:21Z the 90-minute step limit interrupted the study. The 475 committed inputs and 349 native preflight checks were verified for 055. The surviving archive and log establish an interrupted attempt without a completed native result, final manifest, selected fit verdict or wired service verdict. The first log interval included native shape construction and the helper audits. The exact operation last entered by 055 is unknown.

The acquisition, frozen-input audit and raw log inspected for this handoff have SHA-256 values `e07fbfd29ab8b94aa634354e5d9f4af8e4a523e008be900122370f874c120ca7`, `1fa31d3c98e06ddcb9174f64332c146f58a1a091c8029629b46a832dbd144c0b` and `ed50f56cd00858d41b0d40e94e864d9ce52571d97902c6d7d1cde20fde00e8b2`, respectively.

## Integration contract

The frozen system execution request enables evidence with literal JSON `"checkpoints": true`. Preflight rejects a present flag of any other type. Absence or literal false leaves ordinary operation with no journal writes. Include `experiments/mechanical_r2_checkpoints.py` in the committed frozen inputs. The runner imports this module for both modes and enforces that source dependency. In the workflow, after committed preflight and before creating the execution reservation, call `require_fresh_checkpoint(checkpoint_path(root, request['run_id']))` when enabled. The runner rechecks freshness and disjoint paths before writing its start record, and the checkpoint directory is created exclusively before descriptor coverage or model work. Existing directories and dangling final-component symlinks are refused.

The artifact directory is `.tools/mechanical-r2-runner/<run>-checkpoints`. Include it in runner evidence acquisition, independently of the final results tree. `binding.json` records source commit, stage, run, canonical frozen descriptor digest, opt-in flag and SHA-256 of the existing exclusive runner start record. Numbered `journal-*.jsonl` files are append-only within chunks of at most 4 MiB. Each record is flushed. Interpret complete JSON lines in chunk order. An interrupted last chunk can end with a partial line. A start without a matching end identifies entered work whose completion was unobserved. Pair entries use exact object IDs and solid indices after the existing candidate filter, and the start record is flushed before the original operands and native Boolean. A caught pair-query error remains an error in the original scientific result and is recorded as such in the journal.

Completed audit and case snapshots are serialized and atomically linked under create-only `partial-*.json` filenames. An orphan `.pending-*` file is raw interruption evidence. Snapshot data retain their local audit `pass` values and are explicitly scoped `PRE-EXPORT/PARTIAL` or, for the reimport snapshot, `EXPORT/PARTIAL`. Every snapshot declares `eligible_final_verdict: false`. The final results closure and manifest format are unchanged. Only the separate start record gains the enabled flag. The selected pre-STEP case and the reimport audit are partial evidence. Task 5 eligibility still requires the verified executed manifest and successful reconciled final static and wired case files and report, including STEP reimport.

## Source scope and exact hashes

| Path | SHA-256 |
| --- | --- |
| `experiments/mechanical_r2_system_cad.py` | `449753f98e930d96d2990e71280525e4e12278bdc9d803402c8fbfca9781df83` |
| `experiments/mechanical_r2_system_run.py` | `df6c435c8911433e097ce636cd2d35e4a9d96b0c5a5c1a2af7f80e18b5e5e709` |
| `experiments/mechanical_r2_checkpoints.py` | `5d000391763ff5cca5fe8f65c5fc5ab190b350f6272d749f3f06f7716ce247e5` |
| `tests/test_mechanical_r2_checkpoints.py` | `7575157bbe65e76cbfd4becf97b79d69e30c11798b6dfd25ced7f201e8111dea` |

The existing system runner guard suite is `tests/test_mechanical_r2_system_run.py`. It required no edits. The other source, protocol, workflow, geometry inputs and research records were outside this handoff and remained with the integration owner.

## Local verification

Run from the repository root with temporary-directory write access.

```sh
PYTHONDONTWRITEBYTECODE=1 GIT_NO_LAZY_FETCH=1 PATH="/Library/Developer/CommandLineTools/usr/bin:$PATH" /private/tmp/electrical-audit-venv/bin/python -m unittest discover -s tests -p 'test_mechanical_r2_checkpoints.py'
PYTHONDONTWRITEBYTECODE=1 GIT_NO_LAZY_FETCH=1 PATH="/Library/Developer/CommandLineTools/usr/bin:$PATH" /private/tmp/electrical-audit-venv/bin/python -m unittest discover -s tests -p 'test_mechanical_r2_system_run.py'
GIT_NO_LAZY_FETCH=1 /Library/Developer/CommandLineTools/usr/bin/git diff --check -- experiments/mechanical_r2_system_cad.py experiments/mechanical_r2_system_run.py
```

The initial checkpoint test command reported six missing-module errors before the helper existed. After adding the helper, the remaining RED controls exposed an empty pair journal, missing nominal and runner evidence, failure to reject stale evidence, and absence of a writer failure at the query boundary. Expanded tests also caught a final-output path nested under the checkpoint directory and an enabled flag leaking into the final manifest. GREEN reported `Ran 12 tests in 0.064s / OK` for the checkpoint controls and `Ran 24 tests in 18.709s / OK` for the existing guard. The scoped whitespace check produced no output.

The source comparison parsed the baseline and working native module with `ast`. It stripped journal-only phase context managers, pair events and their error metadata, snapshots and helper timing wrappers. The result was `44 native function ASTs unchanged after removing observation`. The remaining function, `build_system`, was checked with synthetic call-order controls through an injected later-case failure. Tests used fake native query inputs and verified admitted pair identities, exact query order and operand identities, native return equality, visibility of an entered pair before a simulated interruption, existing native query error behavior, journal rotation, start-record binding, create-only behavior, propagated writer errors, coverage publication and partial reimport evidence after later GLB failure.

No project CAD or native model ran, and no native stack was installed. Journal flushing was verified by reading a live file before an injected interruption. Pair events are flushed to the operating system and do not use a per-event fsync. Atomic publication and fsync apply to complete snapshot contents. No crash-durable filesystem guarantee, native-case performance gain, resume capability or acceptance finding follows from the synthetic checks. Hosted native validation, the actual registered successor, output acquisition and visual review remain integration gates.
