# Mechanical revision R2: complete rover packaging proposal

Date: 2026-12-05. Status: approved by the user on 2026-12-05. User additionally requires larger-capacity batteries because the marginal cost is low. Implementation and the requested research/website publication may proceed. No new CAD fit, hardware test or purchase is claimed by this approval.

## Objective and baseline

Develop a newer complete rover assembly from the original solar carriage, using the latest interconnect population, with source-sized components, removable trays, internal separators and positive retention. Size the subassemblies before selecting the enclosure. Expand the box if necessary, while checking whether the original crawler can actually carry and clear it. Maintain a complete inventory/BOM with manufacturer part numbers, vendor/manual links and evidence for dimensions. Publish the resulting native CAD, visual experiment records and interactive website through the installed Research Workflow and Engineering Story plugins; refresh the configured Research MCP after publication.

The supplied original reference is https://pwdel.github.io/autonomous-crawler-docs/showcase/archive/pre-afton-57c2622/engineering/solar-cad.html . The electrical starting point is https://pwdel.github.io/autonomous-crawler-docs/engineering/interconnect/index.html#parts . Its accepted junction release is stage 046 run 05, rather than the superseded schematic-level physical allowances. The isolated lab branch starts at `cb2caa57f730e6ac19ad6888ab3803cc6668a5c9`; current docs publication starts at `fcbbf05f1bf59898b4d723ec53ba5460af673c90`.

The frozen source manifest and released 520-reference harness / 509-reference carrier BOMs are under `research/sources/mechanical-r2-2026-12-05/`. These describe candidate installed populations, not purchased stock. Earlier solar geometry informs mast, panel, antenna, lead routing and mounting intent; it cannot establish fit for the later electronics. The live MCP snapshot was queried for that lineage and its returned payload hash is recorded separately. Repository source commits take precedence over older searchable summaries.

## Approaches and recommendation

1. **Custom light enclosure with removable mechanical subassemblies — recommended.** Preserve the original solar-roof/camera-mast/antenna arrangement and chassis coordinate convention. Use cut or machined insulating trays, printed locating rails/guards and purchased threaded standoffs, screws and screw-mounted harness anchors. The shell is sized around the assembled trays and actual connector access. This allows a smaller and lighter result, but print tolerances, creep, sealing and custom-part fabrication require explicit review.
2. **Commercial polycarbonate enclosure with the same subassemblies.** Screen Hammond 1554VA2GY/1554VB2GY or a better sourced candidate after tray sizing. The verified VB drawing is 240 × 160 × 120 mm externally; its section dimensions are not an unobstructed rectangular cavity. Compare bosses, gasket, fastener columns, wall mounting and mass. Its 0.61 kg shipping weight and the compatible steel panel's 0.38 kg shipping weight make mass a concern; neither number is an installed weighing. Do not choose the large box merely because airspace is available.
3. **Dense single-volume layout using adhesive tie bases or snap supports.** Retain as a rejected control: lower initial hardware count, poorer access, uncertain vibration retention and greater chance of cable loads reaching electronics. Adhesives and hook-and-loop may supplement positively located assemblies, but do not serve as the sole structural load path.

Proceed with approach 1 as the primary design and approach 2 as a documented comparator/fallback. Enclosure dimensions and tray pitches remain design outputs. The old 190 × 130 × 100 mm shell is a comparison case, not a mandatory size. Do not silently enlarge or replace the chassis: retain the original unconfirmed Redcat Ascent-18 reference, show overhang and suspension/steering/load implications, and present a source-backed larger-platform option if the complete payload cannot be supported realistically.

## Larger battery selection after approval

Use the Gens ace GEA352S60X6GT (GA-A-60C-3500-2S1P-XT60-GT) 3500 mAh 2S pack as the primary R2 CAD input. The selected US specification gives a maximum body envelope of 111 × 37 × 24 mm, before padding, connectors and factory leads; nominal whole-pack mass is 171 g. Preserve the 120 mm main lead and 65 mm balance lead. Compared with the current 2200 mAh reference, it adds 9.62 Wh and 64 g nominal for an observed $6.30 sale or $7.00 regular-price premium. Record regional specification and UPC conflicts without transferring unconfirmed charging guidance. Factory connector identity and mating remain unverified; keep research pack charging inhibited. See the frozen battery selection and source review for exact hashes and limits.

## Assembly architecture

Design these at 1:1 scale before the shell:

- **Battery cradle:** one selected larger-capacity 2S pack, at least 2200 mAh, with the 3500 mAh class screened as the primary candidate, dimensional upper bounds, untouched factory leads/connectors, removable restraint and soft nonconductive bearing surfaces. End/side stops carry inertial loads; straps retain vertically. No screw or sharp edge bears on the pack. Preserve removal and connector-hand access.
- **Energy tray:** pack protection and solar/power-path equipment boards PCB2/PCB1, fuse access, raw-cell sense segregation, insulated bus and protected-return boundaries. Do not bridge CELL_N to protected GND through fasteners or shields.
- **Reserve tray:** all eight Eaton cells, PCB3/PCB4/PCB7/PCB8, insulated busbars, sensors, strain-relieved sense leads and service cover. Locate cell bodies with a split holder or supported cradle. Keep vents unobstructed and prevent cable or tray forces reaching capacitor leads.
- **Compute tray:** PCB5, Pi Zero 2 W and PCB9 stackthrough fanout, microSD, native power input, thermal allowance and the full 500 mm CSI route to the mast. Cover the long fanout terminals and preserve connector latches and unplug travel.
- **Control/navigation tray:** PCB6, ESP32-S3 v1.1/PCB11 and MAX-M10S breakout. Provide controller antenna keepout, access to buttons and USB during the prescribed isolated service mode, SMA mating space and the complete 200 mm coax route. Keep noisy power routing away from RF and sensitive sense conductors.
- **Harness spine and drive/service brackets:** every retained signal junction, wire bundle, ESC, PCB10, stop operator with both selected contact blocks, PV disconnect, cable glands and external motor/servo interfaces. Mechanical partitions define cable corridors and protected bays. Connectors remain individually identified and accessible.
- **Roof/external assemblies:** P126 panel and full supplier lead, antenna bulkhead/antirotation feature, hinged/folding camera mast and tether, original chassis attachment concept and a structural carrier frame. Internal trays do not carry mast/panel impact loads through electronics.

The final BOM crosswalk must assign every released reference exactly once to a physical assembly, included parent, external donor function, replaced item or intentionally excluded spare. Include small electrical parts on their equipment board; mounting a populated board does not charge its child masses a second time. A generic box cannot stand in for omitted power electronics.

## Sizing and sourcing rules

Retain supplier nominal, tolerance/maximum and engineering clearance as separate fields. Use actual hardware revision and drawing provenance, locally hashed source bytes when obtainable, and native CAD when provided. Record unavailable source/CAD explicitly. Source classification remains manufacturer specification, distributor observation, calculated geometry or design assumption; never relabel an allocation as measurement.

Initial verified observations include battery upper body 97.8 × 33.8 × 19.6 mm before leads, 80 mm factory 12 AWG main leads and 65 mm balance leads; reserve-cell maximum diameter 10.5 mm and body height 31.5 mm; 25 mm threaded spacer candidates in distinct M3 and M2.5 families; and screw-mounted Panduit TM2S6-C harness anchors. Vector 169P84WE is a candidate copper-free FR4 tray stock, not a finished structural tray. The full observation register carries source links and caveats.

For custom equipment PCBs, the old 1.0 mm outline allocations remain provisional until actual component footprints, pad/edge clearances, solder lands, mounting bores and route/thermal space are laid out. Fit requires represented populated-board height, connectors, underside solder, headers and insulation. A footprint capacity layout alone does not establish an electrically routed or thermally qualified board; show this boundary visibly.

Purchased parts and custom parts have separate identities. A custom tray or printed separator receives a drawing revision, material, manufacturing process, quantity, source stock, tolerance and native STEP/STL/DXF as applicable. Purchased fasteners receive exact MPNs, thread/length/head/washer/nut details, vendor/manual links and quantity. Do not use incompatible metric and imperial hardware or assumed universal mounting holes.

## Fit, assembly and retention acceptance

Before execution, freeze numerical design margins and cases in a new protocol. Require zero unintended solid intersections and zero containment failures for the selected complete assembled candidate, checked against native solids where available, maximum component envelopes and local tolerance stacks. List intentional mating/bearing contacts explicitly; do not blanket-exempt all mounting hardware or all objects in one assembly.

Check hardware and access, not only component boxes: fastener-head seating, thread engagement, opposing screw-tip clearance, wrench/screwdriver approach, connector withdrawal/latch travel, lid removal, removable-tray extraction and battery removal. Cable routes retain exact purchased lengths or explicitly sourced replacements, bend allowances and strain-relief points. Reserve volume for wire bundles from actual conductor counts/OD and reasonable packing; a line or zero-thickness ribbon cannot establish fit. The 500 mm FPC and 200 mm coax must not disappear into an unspecified void.

Check separators, cell holders, tray spans, screw/boss loads, chassis mounts and mast/roof load paths using a declared acceleration/impact screen, material properties and uncertainty. Report calculated deflection/stress and the limiting failure mode; do not invent a manufacturer load rating. Retention calculations and CAD do not prove resistance to real vibration or branch impacts. Keep physical torque, pull, vibration, heat, ingress and cable-fatigue checks as named future acceptance gates.

Recompute complete mass/CG/inertia with the enclosure, separator stock removed by cutting, all fasteners, wires, ties, packing and imported components once. Identify installed mass versus shipping mass and estimated density. Show nominal/high sensitivities, chassis-frame coordinates and the updated loaded-vehicle consequences. The existing 1.59 kg harness whole-vehicle estimate is a comparison baseline, not a payload rating or a new physics result.

## Research stages and deliverables

047, sourcing and completeness: freeze the current populations, old-CAD comparison and source register; reconcile all component/manual/size uncertainties and retain the rationale for selected separator hardware.

048, subassemblies: create native individual trays/cradles/partitions and full component placements, exact mount and fastener schedules, local wiring and assembly/service drawings. Inspect each assembly before boxing it.

049, full-system CAD: select/resize the shell from the proven subassemblies; integrate panel, camera, antenna, glands, chassis mount and entire harness; export native parameterized source, STEP assembly, part STEP/STL/DXF where applicable, interactive assembled/exploded/section views, fit reports and complete inventory/BOM.

050, mechanical and load review: independently check the assembled geometry and mass bookkeeping, tolerance/service cases, retention calculations and updated loaded-platform implications; preserve adverse cases. Physical tests remain distinct planned stages until hardware exists.

Use new stable IDs and keep historical failed runs unchanged. Register before new CAD/model execution. Capture exact producing tools and source/input/result hashes. Provide readable result figures and separate actual screenshots with capture source/commit/path, timestamp and tool version. The active agent assumes visual-recorder duties unless the role is delegated under applicable instructions.

Publish lab evidence from committed inputs, then import the committed lab snapshot into docs. Associate with the authoritative vehicle/mechanical and power-interface milestones, preserve existing URLs and old showcase editions, review homepage demos/software usage, run source/hash/visual/graph/site checks and desktop/mobile interaction review, and deploy/verify the live site. Delegate the post-publication catalog refresh to the configured research_mcp_maintainer as required by workspace AGENTS.md, preserving the docs-selected lab import; report export, installed bytes and active client payload hash separately.

## Review and completion boundary

The user approved the modular-tray architecture and complete comparative sizing/publication study, and explicitly directed use of larger-capacity batteries. Keep one shared 2S pack: do not increase voltage or add a second installed pack. Do not select the old 750 mAh alternative to reduce packaging work. Compare higher-capacity candidates with the 2200 mAh reference and select on marginal price, energy, mass and fit. Routine dimension, separator, hardware and box choices within this scope proceed without repeated permission requests. Actual fit, mass, retention calculations, website deployment and catalog activation require direct verification before this goal can be complete.

Self-review: all requested electronics, original-form intent, trays/separators, vendor/MPN/manual inventory, realistic fit, potentially larger enclosure, experimental records and websites remain in scope. No fictitious owned inventory, source-backed strength, physical test or CAD success has been inserted. The unresolved chassis/qualified power-board/pack-use constraints remain visible without redefining the requested system as a smaller deliverable.
