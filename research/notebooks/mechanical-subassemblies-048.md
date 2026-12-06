# Complete source-sized removable equipment trays

Status: executed desktop CAD; retention hypothesis failed independent design review. No hardware acceptance.

## Question

Can every selected component be positively retained in complete removable subassemblies?

## Hypothesis

Source-sized populated equipment boards, explicit fasteners and service access can produce separately inspectable trays without omitted components. The original preregistration and frozen numerical acceptance criteria remain at producing commit [c152c4b](https://github.com/pwdel/autonomous-crawler-lab/tree/c152c4bd59ba59077ee8074d4962029718c9b552).

## Inputs and assumptions

The selected shared pack is one Gens ace GEA352S60X6GT / GA-A-60C-3500-2S1P-XT60-GT, 3500 mAh 2S, with supplier upper body 111 × 37 × 24 mm and retained 120 mm main / 65 mm balance leads. Charging remains inhibited. The 520-reference released harness inventory is frozen; included children, replacements and deferred integration references remain distinct.

The exact 138 committed inputs, tool versions and SHA-256 values are recorded in [the execution manifest](../../results/mechanical-r2/048-run-01/manifest.json). The placement freeze SHA-256 is `9243e6b37b655b466fb8d286acfad32a4cf21b29a669d125cfd16aba7beb56f6`. Current code can change for later studies; reproduce this first case from its producing commit. Finished nominal carrier dimensions are assumed. The raw printed nut pockets fail their gauge; proposed machining and trial fitting have not been demonstrated.

## Procedure

Hosted GitHub Actions [run 47549137035](https://github.com/pwdel/autonomous-crawler-lab/actions/runs/47549137035) executed `python -m experiments.mechanical_r2_subassembly_run results/mechanical-r2/048-run-01` from producing commit `c152c4bd59ba59077ee8074d4962029718c9b552`. The workflow gated project execution on the explicit execution commit subject. Ubuntu 24.04 used Python 3.11.15, build123d 0.13.0 and cadquery-ocp-novtk 8.0.1.1.0; the committed requirements lock records transitive packages. The seed is null because coordinates and checks are deterministic.

Execution began 2026-12-05T17:41:09.753959+00:00 and finished 17:41:46.251126+00:00. The runner built the exact frozen descriptors, checked the declared native pairs, operations and nominal fastener stacks, exported STEP/STL/GLB/native meshes and re-imported assembly STEP files. Kernel intersection threshold: 1e−6 mm³; AABB screening threshold: 1e−9 mm. These are numerical thresholds, not manufacturing tolerances.

## Observations and raw results

The recorded screen passed for 31 isolated stations, 1,244 native solids and 1,656 native boolean pairs. It reported zero invalid solids, unintended intersections, declared local service failures, failed nominal fastener checks or STEP count/volume round-trip failures. [Aggregate report](../../results/mechanical-r2/048-run-01/subassemblies/report.json) and station-specific files retain the actual outputs.

The ledger records 460 references assigned locally, 47 deferred for integration, eight included children, four replaced entries and one distributed solder entry. There are 159 existing wire cuts and 316 located endpoints; donor motor endpoints J1114.A/B remain deferred. This was an accounting result, not full vehicle fit or cable reach.

![Native screen and independent review outcomes](../evidence/mechanical-subassemblies-048/native-screen-summary.svg)

Figure: report-derived counts, mm/mm³ numerical thresholds and explicit review failure. [Derivation script](../evidence/mechanical-subassemblies-048/summarize-native-result.py) reads the unchanged raw reports; no CAD rerun.

![Actual first-case battery viewer](../evidence/mechanical-subassemblies-048/battery-desktop.png)

Separate actual replay screenshot: viewer source `3c5e1f8d26fc2c9b8132102e6f9e5bd63a760237`, `web/mechanical-r2/subassemblies.html`, captured 2026-12-05T18:12:45.854Z with isolated Chromium headless shell 149.0.7827.55 / Playwright 1.65.2, fresh temporary profile, sandbox enabled and local-server-only network. The screenshot is later than the native run. Software ANGLE/SwiftShader rendered the mesh with no context loss. [Capture metadata](../evidence/mechanical-subassemblies-048/headless-capture.json) and [31-station/control audit](../evidence/mechanical-subassemblies-048/headless-audit.json) retain provenance. Desktop PCB5/PCB8, exploded/sectioned Pi and mobile captures are retained alongside it. The independent [export audit](../../results/mechanical-r2/048-run-01/independent-export-audit.json) verified 138 input and 283 output hashes and 31 self-contained GLBs.

## Failures and exclusions

Independent review found five important defects: the three thermistors could escape; clearance envelopes sized several bearings and Micro-Fit datums incorrectly; the U706 module lacked physical host terminations; required connector/removal motions were omitted; and the runtime trusted a saved coverage verdict instead of independently recomputing membership. [Full review](../evidence/mechanical-subassemblies-048/independent-design-review.md). These findings reject the positive-retention hypothesis despite the declared numerical screen passing. The first case, outputs and captures remain unchanged.

An initial default GPU capture lost its WebGL context. Its failed-render PNG and metadata are retained as diagnostics and are excluded from required visual evidence. Software rendering subsequently produced the inspected captures. No omitted geometry, supplier dimension conflict or unmeasured hardware is treated as a physical pass.

## Interpretation

The first run establishes reproducible native modeling, local numerical checks and exports for the declared shapes. It does not establish complete retention or service access. Modeling a loose part without a collision does not prove attachment. The corrected design requires a separately registered, frozen and executed case.

## Limitations

Unrouted equipment-board capacity layouts do not prove functioning circuits. Supplier minima, latch profiles, delivered dimensions, contact pressure, connector mating, finish capability, insulation, soldering, thermal performance, creep, vibration, sealing and chassis payload remain unresolved qualification work. Global enclosure packing, neighboring trays, full harness reach, camera/coax service travel, suspension and loading were outside this local run. No rover was purchased, fabricated, energized, weighed or physically tested.

## Next steps

[Retention and service revision 051](mechanical-subassemblies-retention-051.md) addresses the five findings with source-sized bodies, positive retention, physical terminations, explicit staged motions and independent runtime coverage. Integrate only after that design and its native evidence pass review.

[Approved design](../../docs/superpowers/specs/2026-12-05-mechanical-r2-design.md) · [Implementation plan](../../docs/superpowers/plans/2026-12-05-mechanical-r2.md) · [Source baseline](../sources/mechanical-r2-2026-12-05/baseline-manifest.json)
