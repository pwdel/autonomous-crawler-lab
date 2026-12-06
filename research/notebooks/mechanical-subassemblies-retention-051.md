# Source-sized cassette retention and service revision

Status: completed desktop native CAD. Declared local checks and independent production review pass for the fitted model. No physical acceptance.

## Question

Can corrected nominal bodies, captive sensors, local terminations and staged service checks close the five independent review findings from [048](mechanical-subassemblies-048.md)?

## Hypothesis

A revised local cassette design will satisfy every independently required station/reference, bearing interface, electrical landing provision and staged removal operation. Before execution, freeze all exact descriptors, source hashes and tool versions in the committed execution protocol. Accept the declared local model only if all criteria below pass; preserve any failures as evidence.

- Exactly 520 released references reconciled against the separately frozen baseline/configuration, including quantities and included/replaced/deferred dispositions. Both descriptors and actual built native labels must agree. No missing station may pass with a stale saved verdict.
- Zero invalid solids or unintended native pair intersections above 1e−6 mm³; AABB screening threshold 1e−9 mm. Allow only preregistered named-pair bounded contacts. These thresholds are numerical, not manufacturing tolerances.
- Every required bearing has its stated gap bound and obstructs its directed escape perturbation with native common volume above the kernel threshold. Ordinary bearings use ≤1e−6 mm gap and 0.05 mm perturbation. Sensor-pod screw arrest separately permits ≤0.1 mm play and uses 0.15 mm perturbation. Delete-keeper and gap fixtures must fail.
- Every required local motion, access sweep and removal prerequisite exists once and passes against the remaining modeled solids. Translations use no more than 0.5 mm between native samples and continuous-travel AABB broad phase. Record sampling limits and the exact prerequisite list; a blocker fixture must fail. Global neighboring trays and harness slack remain outside this case.
- All expected drilled bores are represented and clear; absence of a holes field does not exempt a bore. Native export/reimport counts and volumes agree.
- The U706 regulator has physical VIN/GND/VOUT connections, host lands and lead geometry rather than only an empty capacity allocation. This checks packaging provision, not routed electrical functionality.

## Inputs and assumptions

One shared Gens ace 3500 mAh 2S pack remains selected, with unchanged factory lead lengths. Charging is inhibited. Preserve supplier body dimensions, unknown minima/tolerances, free-space reservations and fitted liner geometry separately. Current official family Micro-Fit mated length is 24.77 mm; the old 40 mm proxy is rejected. Archived historical manufacturer leaflets supplement nominal cross sections without supplying missing latch profiles or overriding newer exact-part specifications.

Semitec 103AT-2 body maxima are 3.7 × 2.4 × 4.0 mm; there is no sourced minimum body. Square 0.5 mm short leads, 2.54 ±0.25 mm pitch and 17 ±1.5 mm overall nose-to-end length apply. No lead trim or bend is selected. Keep solder at least 5 mm from the head, with supplier solder/handling limits in [retention source observations](../sources/mechanical-r2-2026-12-05/retention-revision-observations.json). Delivered-part measurement, fitted compliant liners and physical gauges are conditions of fabrication, not inferred supplier minima.

All equipment capacity layouts remain unrouted. Proposed finished PETG pockets, insulating liners, actual-part fitting and fastener gauges have not been fabricated. Raw print expansion remains separate from finished dimensions; raw nut pockets fail. Do not use a max-size envelope alone to claim capture of every possible smaller delivered part.

## Procedure

Run covering synthetic/native unit fixtures first; these are tool/code checks, not a project result. Complete source/descriptor preparation, commit the planned stage and freeze, and only then request native production with a unique execution commit marker. Use a fresh `results/mechanical-r2/051-run-01` destination; refuse existing outputs. Python 3.11.15, build123d 0.13.0 and cadquery-ocp-novtk 8.0.1.1.0 are the intended locked producer versions. The manifest records the three native tool versions, producing commit, times, seed, units and input/output hashes. The [hosted OS evidence](../evidence/mechanical-subassemblies-retention-051/producer-environment/runner-os-evidence.txt) records Ubuntu 24.04.5; [command/result transcript](../evidence/mechanical-subassemblies-retention-051/producer-environment/execution-command-result.log) records execution; the archived [dependency list](../evidence/mechanical-subassemblies-retention-051/producer-environment/requirements-lock.txt) records the actual installed packages. These are separate provenance records. No random seed applies.

The runner independently recomputes coverage before building and again from actual native assembly labels. It records per-pair intersections, required bearings, service motions, nominal fastener stacks, physical termination capacity and export round trips. Freeze exact operation names, coordinates, samples, prerequisites and the complete input closure in the protocol before executing. Failure outputs and tracebacks remain under their new run path. Any later project execution requires a newly registered stage.

## Observations and raw results

Hosted [run 47556533302](https://github.com/pwdel/autonomous-crawler-lab/actions/runs/47556533302) passed 106 covering tests with no skips, then executed this registered case from producing commit `856e82429ca4d898054d16ff6342e30bb44756a9`. The exact command was `python -m experiments.mechanical_r2_subassembly_run results/mechanical-r2/051-run-01`. The immutable [producing preregistration](https://github.com/pwdel/autonomous-crawler-lab/blob/856e82429ca4d898054d16ff6342e30bb44756a9/research/notebooks/mechanical-subassemblies-retention-051.md) predates execution. Python 3.11.15, build123d 0.13.0 and cadquery-ocp-novtk 8.0.1.1.0 ran on Ubuntu 24.04.5. Native execution began 2026-12-05T18:59:33.230399+00:00 and finished 19:01:55.756548+00:00. See the exact 153 inputs and 297 output hashes in [the manifest](../../results/mechanical-r2/051-run-01/manifest.json).

All 31 stations and 1,524 solids passed the declared native screen: 2,191 native boolean pairs, zero invalid solids, zero unintended intersections, 384/384 directional bearing checks, 38/38 staged motions and 31/31 STEP count/volume round trips. The [aggregate report](../../results/mechanical-r2/051-run-01/subassemblies/report.json) links conceptually to the station directories; each station's report retains the individual pair/bearing/motion outcomes. [Descriptor coverage](../../results/mechanical-r2/051-run-01/descriptor-coverage.json) and [actual native-label coverage](../../results/mechanical-r2/051-run-01/native-coverage.json) independently reconcile all 520 released references: 460 local, 47 deferred for integration, eight included children, four replaced and one distributed-solder entry.

The service envelopes now include moving solids and virtual tools: battery minimum Y −47 mm; PCB8 minimum Y −43.25 mm and maximum Z 85.5 mm; PCB9 minimum Y −41 mm and maximum Z 61.99 mm. These are isolated station-local service bounds, not vehicle coordinates. The purchased local hardware schedule contains 95 SSCF-M2.5-10-A2 screws, two SSCF-M2.5-16-A2 screws and 97 HPN-M2.5-A2 nuts. Frame attachment hardware belongs to integration.

![Corrected native local checks](../evidence/mechanical-subassemblies-retention-051/native-screen-summary.svg)

Figure: actual report-derived counts and declared mm/mm³ thresholds, comparing the retained first screen with this corrected case. [Derivation script](../evidence/mechanical-subassemblies-retention-051/summarize-native-result.py). No new CAD execution occurs during figure derivation.

The independent [export audit](../../results/mechanical-r2/051-run-01/independent-export-audit.json) verified all 153 committed input and 297 recorded output digests and independently inspected 31 self-contained GLBs. It used the unchanged standard-library GLB parser, separately from native execution. [Download provenance](../evidence/mechanical-subassemblies-retention-051/download-provenance.json) retains the hosted artifact identity and archive digest.

![Actual corrected battery replay](../evidence/mechanical-subassemblies-retention-051/capture-01/battery-desktop.png)

Separate actual replay screenshot captured 2026-12-05T19:06:54.235Z from viewer commit `e1c4e42996f7dcd7fb469e4c847459ffe99930b0`, `web/mechanical-r2/subassemblies.html?run=051-run-01`. Isolated Chromium headless shell 149.0.7827.55 / Playwright 1.65.2 / Node 26.13.1 used a fresh temporary profile, sandbox and localhost-only network. The captured review label was pending at that time. Subsequent independent review accepted this fitted local case. [Capture audit](../evidence/mechanical-subassemblies-retention-051/capture-01/capture-audit.json) verifies 73 served files against Git, all 31 stations, six captures, rendered explode/section/carrier changes, inspector updates and a 390 × 844 mobile view without horizontal overflow or context loss. Desktop battery, reserve, regulator, exploded/sectioned Pi and mobile images are retained; the mobile top viewport clips the model below the fold. No user Chrome profile or native app was accessed.

[Independent production review](../evidence/mechanical-subassemblies-retention-051/independent-production-review.md) found no critical or important issues. It independently verified the committed and on-disk hashes, all local outcomes, native/mesh/GLB/STL counts, service extents and the actual screenshots. This accepts the declared fitted local geometry for integration; it does not establish hardware qualification.

## Failures and exclusions

The first case and its five findings remain unchanged in 048. No delivered sensor minimum, latch profile, preload, wire reach, tolerance capability or actual thermal contact is invented to obtain a pass. Record every failed revision and explicit excluded operation.

## Interpretation

The declared finished local model passes its frozen numerical criteria, including independently checked coverage, directional bearings and sampled operations. Delivered-part fitting remains conditional. The result does not establish physical retention strength, electrical performance or complete vehicle fit.

## Limitations

Missing supplier extrema and detailed profiles require delivered-part inspection. Compliant contact pressure, sensor response, solder workmanship, material creep, vibration, insulation and finishing capability remain bench gates. Local motion checks do not prove clearance between samples or with neighboring trays/global wires. All sources, limits and negative fixtures must remain visible.

## Next steps

Integrate the reviewed subassemblies with the shell, original solar roof/mast/chassis, sourced routes and vehicle controls. Carry the sensor pod internal 10 mm wire allowance into new cut lengths. U706 first-pin origin remains photo-estimated; actual connector profiles, liners and module lands require gauging before fabrication. The earlier integration/load IDs 049/050 are unexecuted planning records. Register successors after 051 for actual integrated and load cases so dependency chronology remains truthful.
