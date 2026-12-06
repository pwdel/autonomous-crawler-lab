# Portable retained-rover assembly and service audit

## Question
Can the source-defined bore schedule reproduce across preparation and execution platforms and support all six integrated native assembly screens?

## Hypothesis
The 053 failure arose from exact comparison of redundant drawing coordinates. Removing those fields should reproduce the canonical cutters across platforms. Wire identity, integer section, source segment, interval and diameter remain exact. The correction must preserve all 1,678 cutter definitions and every native geometry, material, retention, service and negative-control requirement.

## Inputs and assumptions
The approved selection remains one Gens ace GEA352S60X6GT, 3500 mAh, standard 2S LiPo. The proposed enclosure remains 310 × 210 × 210 mm, with 3,402 object records and 823 inventory rows. Preserve the original roof, mast, antenna and chassis intent. The exact owned Redcat donor, material properties, preformed-wire reference state, terminal/frame motion allocation and physical qualification remain unresolved as described in the [053 notebook](mechanical-system-retention-053.md). Keep charging disabled and JP201 open.

The [054 descriptor](../../configs/mechanical-r2/system-placement-054-freeze.json) has SHA-256 `6e1419fb3e0bb34b2d8a3c7a703d709a50bf95b133871d3e1ea8d09c756836d3`. After deleting only redundant bore paths from a freshly decoded predecessor, the entire descriptor differs solely in stage identity and addition of the digest-pinned prior descriptor as an independent wire-diameter source. No physical parameter changed. This is preparation evidence, not a native assembly result.

## Procedure
First compare the preserved 053 JSON against source recomputation on Darwin arm64 and Linux x86_64, retaining each differing scalar and file hash. This pure diagnostic performs no native construction or project solve. Review the correction and require full native fixtures before freezing the committed source closure.

Execute a fresh `results/mechanical-r2/054-run-01` only from the exact marker in the frozen protocol. Run the six cases: nominal selected assembly, supplier/print tolerance, wired service extraction, historical box negative control, commercial comparator and larger-pack adverse control. Require independent descriptor/native population coverage, unchanged input descriptors, connected valid solids, native collision/retention/ligament checks and STEP reimport. The protocol records predictions separately from observed outcomes. Preserve any failure or timeout; do not overwrite or rerun this ID after a changed design.

## Observations and raw results
The original [053 attempt](../../results/mechanical-r2/053-run-01/manifest.json) stopped at the descriptor audit before construction. Its raw files and separate [failure replay](../../web/mechanical-r2/trials/053.html) remain unchanged.

The first [Linux diagnostic](../evidence/mechanical-system-portability-054/development-checks/b819987-frozen/acquisition.json) found 54 affected trees, 61 bores and 101 scalar differences. All were redundant shortened-path coordinates or tangent components. Coordinates differed by at most 2.842170943040401 × 10⁻¹⁴ mm. Canonical source segments, intervals, diameters and identifiers did not differ.

The saved 054 descriptor passed the [required-file Linux comparison](../evidence/mechanical-system-portability-054/development-checks/3ed41c0-frozen/acquisition.json) at source `3ed41c0cd6b51ce884f2a157d956cf1eae9a7c52`. The independent [portability review](../evidence/mechanical-system-portability-054/pre-freeze-portability-review-05.md) cleared specification and code quality after 43 focused tests without skips, coordinated diameter mutations across 176 wires and eight capture-contract checks. The [isolated native probe](../evidence/mechanical-system-portability-054/development-checks/3ed41c0-probe/acquisition.json) passed 14 methods in 180.195 seconds, including all 603 resin bands and failure controls. The [full native suite](../evidence/mechanical-system-portability-054/development-checks/3ed41c0/acquisition.json) then passed all 322 tests in 772.139 seconds without skips at the same source. No registered 054 integration result is claimed.

## Failures and exclusions
Do not change or rerun the 053 trial. Do not relax identity, population, wall, resin, jacket, collision, service or export requirements to hide an audit error. The wire-diameter reference describes the approved scenario; the failed 053 attempt did not validate the hardware. A missing or altered reference, simultaneous omission of direct source files, coordinated diameter edits and capture-run mismatches fail closed.

## Interpretation
The numerical discrepancy is isolated to redundant descriptive fields. Physical geometry was not relaxed. The corrected preparation evidence supports a new registered integration attempt; it establishes no assembly fit or physical performance.

## Limitations
Supplier tolerances, fitted print dimensions, resin and PETG properties, wire preforming, cure effects, joint behavior, frame/terminal motion, current capacity and donor mounting remain conditional. The 1 g wire/guide model is a declared scenario. `wire-loads.json` is exported before STEP reimport, so its `selected_static_pass` describes that earlier state. A load-study handoff must require the final manifest, report, nominal/service case verdicts and STEP outcomes; the earlier flag alone cannot authorize it. Loaded-platform analysis and physical qualification are subsequent gates.

## Next steps
Retain full native fixture evidence, freeze the committed source closure and execute 054 once. Review all integrated outcomes and native exports, then inspect the recorded viewer and actual isolated headless captures before Task 5.


## Registered 054 execution
The actual producer was `ed31e0e960c112d75b6cf6d2f11b14a23084271f`, [hosted job 47593226410](https://github.com/pwdel/autonomous-crawler-lab/actions/runs/47593226410). All 322 covering checks passed in 1051.723 seconds. The registered attempt started at 2026-12-06T01:46:59.993461Z and stopped at 01:48:43.165125Z. Its 468 input hashes and three raw output hashes/sizes were independently checked against the producing Git objects and downloaded artifact.

The independent descriptor audit passed with 520 released references and 3,402 proposed object records. Native construction then returned `InvalidResult: Invalid OCCT cut result` in `mechanical_r2_routing_support.cast`, called while constructing guide posts. The failure occurred before a complete assembly, six-case outcomes or native exports. No static fit, wired service, STEP reimport or loaded-platform result follows from this attempt. The [raw manifest](../../results/mechanical-r2/054-run-01/manifest.json), [coverage](../../results/mechanical-r2/054-run-01/runtime-coverage.json), [exception](../../results/mechanical-r2/054-run-01/execution-failure.json) and [separate actual replay](../../web/mechanical-r2/trials/054.html) preserve the observations.

The exact guide identifier was not included in the original exception. The separately planned [055 successor](mechanical-native-guide-055.md) will compare individual source-defined casts in installed and parent coordinates, with cached and fresh tools, before any correction or new full assembly execution. Preserve this failed attempt unchanged.
