# Full rover enclosure, routing and original-form integration

## Question
Can the reviewed 051 local cassettes, explicit cables and original solar roof, folding camera mast and provisional donor chassis form a complete, removable native assembly with the selected larger battery?

## Hypothesis
Preregistered before project execution: the selected nominal 310 × 210 × 210 mm enclosure will retain all 520 released references, with exactly one Gens ace GEA352S60X6GT 3500 mAh 2S pack and JP201 open. Every frozen native object must be valid, required instances must be present, and no unapproved assembled intersection may exceed 1e−6 mm³. Native STEP export/reimport must preserve every solid within the stated centroid, bounds and volume tolerances and repeat the interference check. These criteria predict a nominal geometric pass, not physical qualification.

The service case predicts collision-free sampled release of the populated PCB/GNSS/ESC trays and the pack using declared disconnects, retained cable lengths and explicit clearance volumes. Passive Micro-Fit carriers, XT60 carrier, switch and stop belong to one wired rack service unit; individual passive carrier repair follows lead disconnection on the bench. A rigid-only removal does not establish wired service. No ghost wiring, desoldering or shortened factory battery leads may be substituted for the declared sequence.

The same frozen study includes four expected adverse outcomes: the untreated print/tolerance case, unchanged population in the original box, unchanged population in the sourced Hammond comparator, and the larger 4000 mAh adverse pack with a different connector. Failure of a fixed layout in a comparator rejects that layout only. It does not establish that no alternative packing can fit.

## Inputs and assumptions
Units are mm, mm³ and central volume inertia mm⁵. Exact descriptors, routes, contact regions, connector pairing and input SHA-256 hashes will be committed in the system placement freeze and protocol before execution. Preparation of descriptors and synthetic fixture checks do not execute the project CAD study. No random optimization is rerun by the production wrapper.

The 051 frozen design supplies reviewed nominal local parts and fitted retainers. The released BOM and 051 original instance labels are independently reread for descriptor and native coverage; saved candidate summaries are not accepted as proof. Quantity, included-parent, identity, replacement, wire-cut and required physical-object checks remain distinct. A source compound's factory-internal intersections are listed separately and cannot exempt overlaps with another installed object.

The selected battery supplier body upper dimensions are 111 × 37 × 24 mm before leads and padding. Factory main and balance leads retain their stated 120 and 65 mm lengths. Unknown lead OD, exit location and manufacturing minima remain engineering reservations. The 4000 mAh control uses its separately sourced 143 × 50 × 24 mm upper body and incompatible Deans plug; it is not a silent selected-pack substitution.

P126 uses retained manufacturer STEP geometry with its factory junction box and plug. Tensility 10-02875 is the separate panel-mount jack pigtail; its 305 +50/−0 mm drawing datum is not the P126 factory tail length. Exact jack center-pin projection and functional engagement remain unverified. A nominal conditional mating depth and full-depth interference diagnostic must be reported separately from a verified electrical mate.

Selected Adafruit 5820 camera cable remains reserved at 16 mm swept width. Raspberry Pi PCN36 is family comparison evidence only, with no verified equivalence to this SKU. Cable thickness, bend radius, connector length datum and delivered revision require inspection. Siretta ASMA020X174S11 is a sourced 200 mm RG174 assembly, but exact length datum and bend qualification are not inferred from another manufacturer's cable.

Mill-Max 3111-2 pins use a controlled swage process and catalog drawing dimensions. Their 7.62 mm A dimension and 0.508 mm collar are separate. 6116 and 3305 socket properties do not qualify the paired assembly, aggregate insertion force, contact heating, PCB attachment or service life. Those need bench evidence. Source-typical force curves are not maximum strength allowables.

The Hammond 1554VB2GY comparator is a dimensioned-drawing reconstruction with explicit conservative obstruction reservations. Direct factory STEP retrieval failed; no exact factory solid is claimed. The actual section is not an empty rectangular box. Unknown boss diameters, taper and gasket details remain declared assumptions, and rejection of the unchanged 310 mm candidate does not depend on these assumptions because it exceeds the 240 mm exterior length.

Carbon pultrusion and adhesive data are representative typical source properties. The carbon TDS bands are not guaranteed minimum/maximum values. Uncured DP420 density is a mass proxy, not a cured density measurement; no advertised bond strength for other substrates becomes a PETG/carbon allowable. Original donor geometry, mount locations, suspension and payload capacity remain provisional and are assessed separately in the loaded-platform successor.

## Procedure
The guarded command, from the repository root, is:

```sh
python -m experiments.mechanical_r2_system_run results/mechanical-r2/052-run-01
```

Execution is permitted only after the protocol is frozen, all inputs match committed bytes and hashes, the stage is registered as planned, and the frozen cases/source closure agree. The wrapper consumes frozen JSON rather than regenerating routes or layout arithmetic. The exporter refuses an existing output directory. The workflow requests project execution only from the exact registered execution commit subject; ordinary commits run synthetic tests only.

The intended hosted runtime is Ubuntu 24.04, Python 3.11.15, build123d 0.13.0 and cadquery-ocp-novtk 8.0.1.1.0 with the complete dependency lock. Actual OS, package versions, source commit, start/end times and input/output digests must accompany the native output. A start record is retained under `.tools/mechanical-r2-runner` even if execution is interrupted before export.

Run nominal per-solid interference, containment, specified pair clearances, retention/support and connector engagement checks. Sample straight removal motion with no more than 0.5 mm step and preserve explicit pre-release and boundary wiring checks. The frozen exterior and routing descriptors define the fold, wheel-travel, cable and plug release states and their counts. Report each subcheck and actual sample count; do not infer continuous safety between finite samples. Test all six cases within this single frozen execution, export native properties, per-part STEP/manufacturing files and installed assembly STEP/GLB, then independently reimport and compare solids.

The current viewer will present installed, exploded, section, layer, part and comparison views using actual exported geometry. Actual isolated headless Chromium screenshots are captured only after the producing native result exists and viewer bytes are committed. Screenshot source/time/tool metadata remains separate from native execution provenance. Figures and screenshots are separate artifacts.

## Observations and raw results
The actual native execution **failed during construction** at `PCB2/PCB2-tray`, before any of the six requested cases produced a result. The 200 covering tests passed with zero skips in 191.026 seconds in [job 47567990319](https://github.com/pwdel/autonomous-crawler-lab/actions/runs/47567990319). The project wrapper then ran from `2026-12-05T20:57:58.181303+00:00` to `2026-12-05T20:58:04.121997+00:00` with source commit `ed665dc16c6b91c9a9619502ea1856c31746be51`.

The [producer manifest](../../results/mechanical-r2/052-run-01/manifest.json), [descriptor audit](../../results/mechanical-r2/052-run-01/runtime-coverage.json) and [exception](../../results/mechanical-r2/052-run-01/execution-failure.json) remain unchanged. All 227 input hashes were checked against the producing Git objects; all three retained output files match their recorded sizes and hashes. The descriptor audit returned a pass with 520 released references, 1,524 original local objects and 2,799 proposed objects. Independent review found that this checker omitted some custom-population requirements, so that pass does not establish complete BOM coverage.

The actual runtime was Ubuntu 24.04.5 LTS, Python 3.11.15, build123d 0.13.0 and cadquery-ocp-novtk 8.0.1.1.0. Retained [OS evidence](../evidence/mechanical-system-cad-052/producer-environment/os-release.txt), [package lock](../evidence/mechanical-system-cad-052/producer-environment/requirements-lock.txt), [start record](../evidence/mechanical-system-cad-052/producer-environment/052-run-01-start.json) and [command/result transcript](../evidence/mechanical-system-cad-052/producer-environment/execution-command-result.txt) are separate from the manifest.

The [actual-record summary figure](../evidence/mechanical-system-cad-052/construction-failure.svg) distinguishes verified inputs, the returned audit status, construction failure and unevaluated cases. It contains no rendered CAD geometry. The [failure record replay](../../web/mechanical-r2/trials/052.html) reads the actual retained JSON. The separate [actual desktop capture](../evidence/mechanical-system-cad-052/capture-01/construction-failure-desktop.png) and [capture audit](../evidence/mechanical-system-cad-052/capture-01/capture-audit.json) record that replay from consumer commit `77b2a0b587eba10b4b531bd7e5e6fad93dabf08b` at `2026-12-05T21:12:45.658Z`. Both desktop and 390 px mobile captures were visually inspected. Chromium headless shell 149.0.7827.55, Playwright 1.65.2 and Node 26.13.1 ran on Darwin 25.6.0 arm64, separately from the Ubuntu native producer. No user Chrome profile was accessed.

Frozen system descriptor SHA-256: `0d1695a608bf0d55083897f70a118b8cab0f725e176b0b691b3c791735d5e5d6`. No assembly STEP, GLB, service verdict or reimport exists for this trial.

## Failures and exclusions
The native single-solid check rejected the PCB2 tray. The [independent review](../evidence/mechanical-system-cad-052/independent-review.md) traced the defect to a through-slot that removed the entire attachment root of the raw-terminal insulation barrier, leaving a detached tab. The single-solid requirement must remain in force.

The same review found an obstructed ESP-tray driver, missing complete screw withdrawal checks, unsupported conductor spans, incomplete custom BOM closure and manufacturing/material schedules, double-counted included receiver hardware and an adverse-pack inspector that borrowed nominal identity. These are substantive revisions for a separate registered successor. They are not silently corrected in the 052 source snapshot or raw outputs.

Automatic approval review rejected archiving standalone routing optimizer files outside the delegated file scope. No optimizer source is copied through another path. Native reproduction from the frozen route coordinates remains distinct from reproducing the exploratory planning search.

## Interpretation
The integrated hypothesis is not demonstrated. Construction stopped before any selected or adverse case was evaluated. This failure provides no evidence that the rest of the assembly is collision-free or serviceable. The retained descriptor audit and 200 passing fixtures did not detect the severed barrier; isolated regression checks and stronger inventory/service checks are required before the successor execution.

## Limitations
This study checks the listed native geometry and finite declared motions. It does not validate electrical layout, powered mating, charging, thermal behavior, EMC/RF, optical performance, printed strength, adhesive durability, ingress or field safety. Fitted pockets and shoulders require finishing and measurement. The unconfirmed small donor must not be silently replaced by a larger platform or assigned an invented payload rating.

## Next steps
Preserve 052 as a failed computational trial. Register the integrated retention successor after this stage, resolve the complete independent review in one coordinated fix wave, rerun covering synthetic/native fixtures and freeze new inputs before another project execution. Only a reviewed integrated outcome advances to loaded-platform analysis and publication.
