# Larger battery and complete mechanical sourcing

Documentation outcome: source selection and released-population accounting complete. The separate browser capture and registry amendment are recorded below. Observations date to **2026-12-05**; this closure verifies retained bytes and calculations, rather than taking a new supplier quote. No CAD fit, mechanical load, bench or field result is claimed by 047.

## Question

Which larger single shared 2S pack is supported by the retained manufacturer/vendor records, and can its source selection preserve the released mechanical population and included-parent accounting? Which separator, spacer, enclosure and anchor candidates are documented before later geometry and retention work?

## Hypothesis

The selected 3500 mAh class can add nominal stored energy at low marginal dated price without increasing voltage, installing a second pack, reverting to the donor 750 mAh spare, deleting references or charging included parts twice. Documentation acceptance requires exactly 520 harness references and 509 alternative carrier references, unchanged quantities/units/included parents/assembly membership, exactly one selected BT1 per reconciled population, and retained source hashes. It does not require or establish complete native fit or successful physical operation.

## Inputs and assumptions

The population baseline is stage 046 run 05 at lab commit `cb2caa57f730e6ac19ad6888ab3803cc6668a5c9`. Its [manifest](../sources/mechanical-r2-2026-12-05/baseline-manifest.json) pins both BOMs and the six original source files. The [placement register](../sources/mechanical-r2-2026-12-05/baseline-placement-register.csv) records quantity units and groupings. Harness is primary; carrier is an alternative population, not an additional installed assembly.

The [candidate comparison](../sources/mechanical-r2-2026-12-05/battery-options.json), [decision](../sources/mechanical-r2-2026-12-05/battery-decision.md) and [selection](../../configs/mechanical-r2/selection.json) preserve manufacturer specifications, vendor observations, arithmetic and engineering assumptions separately. Dimensions are millimetres, factory lead lengths millimetres, nameplate capacity mAh, energy Wh, mass g and dated US prices USD per pack before tax/shipping/hazmat. No mass or dimension here is a delivered-part measurement. Seed is inapplicable to deterministic source accounting.

Closure checks read these files byte-for-byte at source commit `15ca65b8045374e4a72f43c596324d7aa10eab65`. Current assemblies are recorded for chronology: revision R2-B belongs to later station refinement, not an assertion that 047 source candidates are final hardware. Full input hashes, source pins, closure timestamps and software are in [source-record.json](../evidence/mechanical-sourcing-047/source-record.json).

| Retained input | SHA-256 |
| --- | --- |
| `research/sources/mechanical-r2-2026-12-05/battery-options.json` | `22311e89785514b84dabc58fd1e92b4c50e6b49673928c0bc6450cf467046f95` |
| `research/sources/mechanical-r2-2026-12-05/battery-decision.md` | `4e1c4b94f3d2a8d58b4fa1351d785dff6fbb6970b10e4609f34f74aed7673a76` |
| `research/sources/mechanical-r2-2026-12-05/baseline-manifest.json` | `ed43aef5f438a4206594cce61331a406d4f2d4dfed8fb79fa61b70a619698dbc` |
| `research/sources/mechanical-r2-2026-12-05/baseline-harness-bom.json` | `26d454bffb4023d9cd5589921a1b63939fbf6b233f84f3d58b075297026f73fc` |
| `research/sources/mechanical-r2-2026-12-05/baseline-carrier-bom.json` | `2dce29cfec1b22fcc4cd8558f26dbd41bf3cfce7de046f3f5fefc0c468dd322e` |
| `research/sources/mechanical-r2-2026-12-05/sourcing-observations.json` | `912dc6b20813f0bb3eba83bfe493dc5075c6881ffa32d222a5a53a5330cd7cc9` |
| `configs/mechanical-r2/selection.json` | `e65e5b15cde9cc340c14b61206f3526ee077e30a70ef49be94d8cb2f8e696620` |
| `configs/mechanical-r2/assemblies.json` | `ffb955aed87ced5dfc6fb0a5916d2173f7eb72920225bcfd00e7755f56d31aa1` |

## Procedure

1. Read the approved design and implementation plan; retain the single 7.4 V 2S battery direction and all source boundaries.
2. Run the existing source preflight through `load_selection`: verify nested source hashes, all six declared baseline files, exact candidate identity, off-vehicle comparators, pack accounting and JP201/open charge boundary. Reconcile both populations with the existing helper; compare reference sets, quantity, unit, included parent and assembly fields before/after replacement.
3. Run `python3 -B -m unittest discover -s tests -p test_mechanical_r2_inventory.py -v`. Preserve its actual output, including adverse accounting controls, in [inventory-tests.txt](../evidence/mechanical-sourcing-047/inventory-tests.txt).
4. Generate the comparison figure directly from retained candidate JSON, verifying energy and body-bound arithmetic: `python3 -B research/evidence/mechanical-sourcing-047/build_figure.py`. The combined reproduction command `python3 -B research/evidence/mechanical-sourcing-047/verify_record.py` also regenerates the documentation verification record and focused test output; do not overwrite a published evidence edition when reproducing.
5. Prepare the [repository source viewer](../../web/mechanical-r2/sourcing.html) and [capture script](../../tools/capture_mechanical_r2_sourcing.cjs). The integration owner commits consumer bytes before isolated headless Chromium capture. Capture must operate comparison/search/parent controls, inspect desktop/mobile output, and verify every served byte against that consumer HEAD. This browser replay is separate from historical source retrieval and native project execution.

The closure environment actually used Python 3.15.2 and Node.js v26.13.1 on macOS-26.6.2-arm64-arm-64bit-Mach-O. SVG generation uses the Python standard library. No CAD producer, solver, native runtime probe, browser or physical test produced this documentation check. Browser/Playwright versions, source commit and screenshot times are intentionally left for the later actual capture audit. The source record's timestamps describe this documentation verification, not the original 2026-12-05 listing observation.

## Observations and raw results

The approved sourcing candidate is **Gens ace GEA352S60X6GT / GA-A-60C-3500-2S1P-XT60-GT**, one 3500 mAh 2S1P pack. [Manufacturer/vendor](https://www.genstattu.com/gens-ace-g-tech-3500mah-2s-7-4v-60c-lipo-battery-pack-with-xt60-plug/) · [family operating instructions, public revision unmarked](https://genstattu.com/content/instock/Lipo-Manual.pdf) · [retained US HTML](../sources/mechanical-r2-2026-12-05/battery-gea352s60x6gt-manufacturer.html) · [retained manual](../sources/mechanical-r2-2026-12-05/battery-family-operating-instructions.pdf).

| Source property | 2200 mAh reference | Selected 3500 mAh | 4000 mAh adverse comparison |
| --- | --- | --- | --- |
| SKU | GEA222S60X76GT | GEA352S60X6GT | GEA402S60DGT |
| Manufacturer part | GA-B-60C-2200-2S1P-HardCase-76-GT | GA-A-60C-3500-2S1P-XT60-GT | GA-B-60C-4000-2S1P-HardCase-8-GT |
| Nominal energy | 16.28 Wh | 25.90 Wh | 29.60 Wh |
| Nominal body | 92.8 × 31.8 × 17.6 mm | 106 × 35 × 22 mm | 138 × 48 × 22 mm |
| Supplier upper body | 97.8 × 33.8 × 19.6 mm | 111 × 37 × 24 mm | 143 × 50 × 24 mm |
| Listed whole-pack mass | 107 ± 20 g | 171 ± 20 g | 240 ± 20 g |
| Main / balance lead | 80 / 65 mm | 120 / 65 mm | 100 / unspecified mm |
| Listed main connector | XT60; descriptive conflict retained | XT60; exact mating unverified | Deans; distinct interface |
| Dated USD sale / regular | $25.19 / $27.99 | $31.49 / $34.99 | $33.38 / $37.09 |

Nominal energy is `capacity_mAh / 1000 × 7.4 V`; body upper is nominal plus the stated positive tolerance on each axis. Against the same-day 2200 reference, the selected pack adds **9.62 Wh, 64 g nominal and $6.30 sale / $7.00 regular**. This is a source-price arithmetic comparison, not a runtime forecast or live shopping recommendation. The 4000 mAh Deans pack is retained under its own identity and is not selected. All eight retained candidate records, including excluded transmitter and regional/bullet-interface comparisons, remain unchanged in the raw JSON.

![Dated battery specification and price comparison](../evidence/mechanical-sourcing-047/battery-comparison.svg)

Figure: generated from the hashed candidate JSON, showing capacity, calculated nominal energy, listed whole-pack mass, supplier upper body and dated sale price. All sizes are body-only and the energy bars use a common zero/scale. [Full-size SVG](../evidence/mechanical-sourcing-047/battery-comparison.svg) · [figure source](../evidence/mechanical-sourcing-047/build_figure.py). This plot is not a screenshot.

Actual focused verification passed **32 tests**. Reconciliation preserved 520/520 harness and 509/509 carrier references, including 20 included-child references in each population. Reference sets, quantities, units, parents and assembly membership were unchanged. BT1 is the single selected pack; J1103 remains included in BT1 with no independent mass/cost. Its exact factory housing, polarity and mating remain unresolved. No other pack is installed, and the donor 750 mAh pack remains an off-vehicle spare.

The [mechanical source register](../sources/mechanical-r2-2026-12-05/sourcing-observations.json) documents candidates with product/vendor/manual links and observation dates. It includes Vector 169P84WE perforated copper-free FR4 stock, Wuerth 970250354 M3 and 970250154 M2.5 standoffs, Panduit TM2S6-C screw anchors, and Hammond 1554VB2GY / 1554VAPL enclosure/panel comparisons. These are initial 047 sourcing candidates; later 051–055 records refine actual sheet/stock/retention. In particular, R2-B uses proposed printed PETG floors rather than silently treating the 047 Vector stock as the final structural tray. Neither retained stock specifications nor catalog dimensions provide a supplier strength rating.

Actual screenshot coverage: **CAPTURED AND INSPECTED**. Consumer `4e8ea7cada1948bdb45dbc7817c173f33a060e12` was captured separately from the historical source observation. [Desktop reference](../evidence/mechanical-sourcing-047/capture-04/sourcing-reference-desktop.png), [desktop adverse comparator](../evidence/mechanical-sourcing-047/capture-04/sourcing-adverse-desktop.png), and [390 × 844 mobile](../evidence/mechanical-sourcing-047/capture-04/sourcing-reference-mobile.png) show the actual DOM. All five comparison/search/included-child controls passed; all nine served resources matched committed bytes; mobile document width equals 390 px. [Capture audit](../evidence/mechanical-sourcing-047/capture-04/capture-audit.json) records actual timestamps and Node/Playwright/Chromium versions. Fresh sandboxed headless Chromium used localhost only; no user browser/profile. The first attempt retained a stopped local server failure; the second found source-hash text overflow, corrected in consumer HTML; the third identified absent HTTP UTF-8 charset metadata affecting Chromium response decoding. The final localhost server explicitly advertised UTF-8 and all exact-byte gates passed; no raw input bytes were changed. Failed attempts remain retained. The source-record.json pending flag describes its earlier pre-capture verification edition.

## Failures and exclusions

US selected-pack HTML has conflicting UPC fields (`889551121804` metadata versus `889551120500` Specs). EU source text for the same SKU reports approximate 109 × 34 × 22 mm / 173 g and different application/charge-rate copy; revision equivalence remains unconfirmed. Keep the selected US geometry/mass and no transferred EU charging approval. The baseline 2200 product's XT60/Deans wording conflict and selected US descriptive balance-heading conflict remain in the retained notes.

The M2.5 standoff individual drawing gives 10 mm internal depth while the older family drawing gives 8 mm; 8 mm is the conservative candidate basis until delivered-part/supplier confirmation. Original raw-source acquisition failures (HTTP 403) remain named gaps in the observation register; no unavailable raw bytes were invented. The Hammond section dimensions are not an unobstructed rectangular cavity, and its listed shipping masses are not installed weighing. Perforations/notches and actual removed stock must enter later structural/mass work.

No failed CAD/load trial is overwritten by this closure. Original source findings remain historical preparation records. A native unit/runtime probe, if cited elsewhere, is preparation and does not demonstrate real component fit. The 4000 Deans pack and off-vehicle 750 spare remain distinct from the selected pack.

## Interpretation

047 completes the baseline source-selection and reference-accounting documentation outcome. It supplies a traceable larger-pack choice and candidate mechanical-source register for downstream design; it does not establish a complete final installed BOM or acceptance of fit, fasteners, service access, routing, load retention, chassis capacity or physical operation. Later registered work owns those questions, including the preserved failed trials. This narrower documentation outcome is independent of whether 055 native integration later executes or passes.

## Limitations

Factory lead/plug exit geometry, connector mating/release envelopes, wire OD/bend radius/length tolerance, delivered revision and exact pack mass scope remain unresolved. Listed discharge C and nameplate energy do not measure available energy, voltage sag, lead heating or current capability in this vehicle. Both complete factory leads, padding, restraint, thermal space and service travel still require represented geometry and hardware checks.

JP201 stays **open** and research-pack charging **inhibited**. The selected US page provides no applicable pack-specific charge exception or unattended installed solar-charge authorization. The manufacturer family instructions and regional source conflicts are preserved. Protection, polarity, cell taps, isolation, thermal behavior, sealing, vibration, fatigue and mechanical strength require separate physical qualification. The original Redcat chassis remains unconfirmed; source accounting is not a chassis payload rating.

## Next steps

The source-record consumer was committed before capture; actual desktop/mobile screenshots were inspected and their separate provenance appended through the research amendment CLI. Visual/hash/graph/build validation follows this amendment. Publication routing, homepage/software reconciliation and the later Research MCP handoff remain with the integration owner. Continue later 051–055 stock/retention/native integration work under their own evidence boundaries and retain every adverse case.

[Approved design](../../docs/superpowers/specs/2026-12-05-mechanical-r2-design.md) · [Implementation plan](../../docs/superpowers/plans/2026-12-05-mechanical-r2.md) · [Source findings, unchanged historical preparation](../sources/mechanical-r2-2026-12-05/findings.md)
