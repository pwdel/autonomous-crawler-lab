# Mechanical R2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `$subagent-driven-development` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver the complete revised solar rover CAD with a larger shared battery, source-sized removable subassemblies, positively retained separators, verified modeled fit, full inventory/BOM and published visual research.

**Architecture:** Freeze the accepted 046 run-05 harness population, replace one battery and the old enclosure/mount hardware explicitly, then size trays before the shell. Separate component/source bookkeeping, deterministic geometry checks, native CAD/export and mechanical/load analysis. Keep the original solar roof, camera mast, GNSS arrangement and unconfirmed Redcat chassis as the baseline, with adverse controls and mass/clearance limits preserved.

**Tech Stack:** Python 3.11, standard-library data/geometry checks, existing build123d/OpenCascade CAD patterns, source native Eagle/KiCad geometry, local Three.js viewer assets, existing Research Workflow/Engineering Story builders, GitHub Actions for native production if local storage cannot support the CAD runtime.

## Global Constraints

- The user approved the proposal on 2026-12-05 and explicitly directed larger-capacity batteries because the marginal cost is low.
- Keep one shared 2S pack: do not increase voltage or add a second installed pack.
- Do not use native Google Chrome or user browser profiles. Use isolated headless Chromium with fresh temporary profiles for browser checks.
- Do not select the old 750 mAh alternative to reduce packaging work.
- Every released reference is accounted exactly once as installed, included in a parent, replaced or excluded; no silent subsystem deletion.
- Retain supplier nominal, tolerance/maximum and engineering clearance as separate fields.
- Keep CELL_N isolated from protected GND through hardware, shields and return paths.
- Define subassemblies before selecting shell dimensions; the old 190 × 130 × 100 mm shell is a control.
- Require zero unintended native solid intersections and containment failures for the selected candidate, with explicit pair-level intentional contacts.
- Preserve exact purchased lead/cable lengths or list sourced replacements; represent bundle volume, connector service access and fastener engagement.
- Custom equipment board dimensions require actual footprint/land/mount capacity layouts; an empty allocation box is insufficient.
- A geometry/layout pass does not qualify circuit stability, charge use, physical retention, ingress, thermal behavior or chassis payload capacity.
- Register new stages and freeze input/source hashes before executing new CAD/model cases; preserve earlier failures and versions.
- One integration owner writes the registry and docs hierarchy. Preserve legacy URLs/showcase bytes. Refresh MCP only after committed publication.
- Existing source files are hard-linked for read-only historical validation; never regenerate or overwrite old result paths.

## File responsibilities and interfaces

`configs/mechanical-r2/selection.json` owns selected battery, hardware, materials and source evidence. `configs/mechanical-r2/assemblies.json` owns physical instances, reference membership, coordinates and exact source/tolerance envelopes. `configs/mechanical-r2/protocol.json` owns frozen cases, margins, load cases and expected versions.

`experiments/mechanical_r2_inventory.py` loads the frozen baseline and reconciles replacement/parent/reference ownership. `experiments/mechanical_r2_geometry.py` contains finite dimension/tolerance, containment/intersection, screw-stack and cable-budget checks. `experiments/mechanical_r2_cad.py` builds native subassemblies and the integrated system and exports part-native assets. `experiments/mechanical_r2_analysis.py` aggregates mass/CG/inertia and declared mechanical load cases. `experiments/mechanical_r2_study.py` executes only the preregistered cases and emits hashes/manifests.

`results/mechanical-r2/` contains the new execution evidence only. `web/mechanical-r2/` displays recorded, source-linked evidence and exports. Detailed notes live in `notes/mechanical-r2.md`; stable stages are 047 sourcing, 048 subassemblies, 049 full CAD and 050 retention/load review. Proposed IDs become official only after the workflow CLI successfully registers them.

### Task 1: Larger-pack and separator selection, complete source inventory

**Files:** `research/sources/mechanical-r2-2026-12-05/battery-options.json`, `battery-decision.md`, `configs/mechanical-r2/selection.json`, `experiments/mechanical_r2_inventory.py`, `tests/test_mechanical_r2_inventory.py`; integration owner registers planned 047–050 and source-map entries.

**Consumes:** frozen 520-reference harness and 509-reference carrier populations, current construction notes, manufacturer battery/mechanical evidence and approved spec.

**Produces:** selected 2S pack, exact MPN/vendor/manual/maximum-envelope records, explicit old-to-new component replacements, immutable input hashes and preregistered notebook metadata.

- [ ] Read the accepted full BOM and retain `reference`, `mpn`, `quantity`, quantity unit and `included_in` without dropping small parts. Record battery results using current manufacturer prices and whole-pack masses, not bare-cell values.
- [ ] Compare 2200 mAh with at least one practical larger 2S pack and a heavy adverse comparator. Compute nominal Wh, incremental USD/Wh and incremental g/Wh; retain sale/regular price and tolerance uncertainty. Select the practical larger pack, preserving charge-use restrictions.
- [ ] Write tests before inventory implementation, including this complete replacement invariant:

```python
baseline = [{"reference": "BT1", "mpn": "old", "quantity": 1},
            {"reference": "U1", "mpn": "chip", "quantity": 1}]
revised = reconcile(baseline, {"BT1": {"mpn": "larger", "quantity": 1}})
assert len(revised) == 2
assert sum(x["reference"] == "BT1" for x in revised) == 1
assert next(x for x in revised if x["reference"] == "U1")["mpn"] == "chip"
```

- [ ] Run `python3 -m unittest discover -s tests -p test_mechanical_r2_inventory.py -v`; initially require a missing implementation failure. Implement `reconcile(baseline, replacements)` with unknown-reference/duplicate-reference/changed-quantity rejection, then require passing tests including deletion, duplicate and included-child controls.
- [ ] Register the planned stages through `tools/research-workflow/scripts/research.py`; fill question, hypothesis, thresholds, tools, evidence boundary and next steps. Run registry validate before committing the source/selection task. Do not mark sourcing complete without required visual/provenance coverage.

### Task 2: Deterministic fit, fastener and cable checks

**Files:** `experiments/mechanical_r2_geometry.py`, `tests/test_mechanical_r2_geometry.py`, `configs/mechanical-r2/protocol.json`.

**Consumes:** millimetre envelopes, signed coordinate frame, explicit tolerances, purchased screw/standoff dimensions and exact cable budgets.

**Produces:** pure `bounds_min_max`, `overlap_mm3`, `contains`, `screw_stack` and `route_budget` checks; no project run on module import.

- [ ] Write synthetic tests for touching versus positive-volume intersection, worst-case tolerance expansion, containment crossing one wall, too-long opposing screws, insufficient engagement, impossible wire length and a closed/zero-length route segment.

```python
assert overlap_mm3(([0,0,0],[10,10,10]), ([10,0,0],[20,10,10])) == 0
assert overlap_mm3(([0,0,0],[10,10,10]), ([9,0,0],[20,10,10])) == 100
assert contains(([0,0,0],[10,10,10]), ([1,1,1],[9,9,9]))
assert not contains(([0,0,0],[10,10,10]), ([1,1,1],[11,9,9]))
```

- [ ] Run the named tests and observe failures, implement only the pure mathematical checks, rerun and inspect dimensions/units. Reject NaN, nonpositive sizes and negative clearances. Keep intentional-contact exceptions outside the primitive intersection function.
- [ ] Freeze deterministic clearance and tolerance scenarios before native execution: nominal selected assembly, worst-case supplier envelope, service/extraction sweeps, old-box negative control and larger-pack adverse layout control. Seed is inapplicable to deterministic geometry and is explicitly recorded.
- [ ] Commit tested helpers, protocol and explanatory constraints together.

### Task 3: Complete equipment and tray subassemblies

**Files:** `configs/mechanical-r2/assemblies.json`, `experiments/mechanical_r2_cad.py`, `tests/test_mechanical_r2_cad.py`, new 048 outputs after source freeze.

**Consumes:** all released references and source geometry, selected battery, 11 equipment/fanout PCB allocations, module/header/connector heights and purchased retention hardware.

**Produces:** native battery cradle, energy/reserve/compute/control trays, drive/service brackets and harness spine, with reference-to-native-instance crosswalk and exact fastener/cut schedules.

- [x] Inspect actual KiCad footprint extents and lands for populated custom equipment boards; produce capacity layouts with mounting holes, edge clearance and explicit routing/thermal reservations. Expand board/tray dimensions when needed. Keep unrouted circuit status visible.
- [x] Add synthetic native tests before the builder: tray native volume equals solid-minus-holes, a module hole pattern reaches its intended spacer axes, a removed required assembly fails coverage, and battery tolerance changes resize the cradle rather than shrinking the battery.
- [x] Build each subassembly using build123d and the existing export helpers. Include every connector body/envelope, fuse access, cell vent, bus insulation and long header tails. Split structural contacts from accidental intersections at pair level.
- [x] Freeze and commit the complete 048 input/protocol/source, then execute the exact registered case with version and input hashes. Save native STEP/part STL where appropriate, assembly drawings and result reports. Inspect native validity, per-solid intersections, extraction/tool access and actual exports.
- [x] Capture a result figure and separate actual viewer screenshot with immutable capture-source provenance. Review the complete crosswalk and counts before integration.

### Task 4: Enclosure, full routing and original-form integration

**Files:** `experiments/mechanical_r2_study.py`, `web/mechanical-r2/{index.html,app.js,style.css}`, 049 outputs, complete inventory/BOM and `notes/mechanical-r2.md`.

**Consumes:** verified subassemblies, native original P126 panel, complete FPC/coax/PV leads, chassis/mast/antenna intent and commercial enclosure drawings.

**Produces:** selected full native assembly, dimensioned custom-part set, commercial comparator and failed old-box control; source-backed full inventory and an interactive recorded review.

- [ ] Add tests proving every required physical assembly is represented, battery replacement is counted once and deleting both a BOM row and matching native object still fails against the independent required-reference list.
- [ ] Integrate the shell around tray extraction and populated heights; do not force components into the old envelope. Model actual walls/bosses/mounts, partitions, screw heads, service clearances and structural paths. Check the commercial comparator using its actual obstructed cavity, not exterior dimensions.
- [ ] Route full-length factory leads, exact 500 mm CSI and 200 mm coax with insulation/bend allowance and anchors. Give bundled conductors a volume derived from count/OD/packing. Update every changed wire cut and connector mate in the new BOM.
- [ ] Freeze source and run all 049 cases. Require native validity and zero unintended native component collisions/containment failures for the selected candidate; preserve all negative outcomes and their full reports. Run per-solid boolean checks and reimport final STEP for an independent geometry audit.
- [ ] Build a viewer with assembled/exploded/section and assembly visibility controls, item inspection, dimensions, evidence classification, native downloads, inventory/MPN/vendor/manual links and clear failed-case states. Use the existing pinned Three.js assets; represent recorded results accurately.
- [ ] Capture desktop/mobile views and operate representative controls. Record screenshot source independently from production manifests.

### Task 5: Retention, mass and loaded-platform review

**Files:** `experiments/mechanical_r2_analysis.py`, `tests/test_mechanical_r2_analysis.py`, 050 results, updated notebook and notes.

**Consumes:** actual native part volumes/centres, full row-total inventory, material/source uncertainty and declared chassis poses/load cases.

**Produces:** checked mass/CG/inertia, tray/span/fastener/mount load calculations and loaded-platform sensitivity; exact limits and physical qualification gaps.

- [ ] Test equal two-mass CG, translated parallel-axis inertia, no double-counted included children, a zero-span/invalid-material rejection, cubic beam-deflection scaling and screw-stack failure controls before implementation.
- [ ] Compute native custom material masses from net volume and declared density. Preserve supplier mass versus measured versus estimated fields. Replace the old enclosure/battery once, retain donor exclusions and distinguish shipping weight.
- [ ] Freeze load cases, material properties and supported-span/attachment assumptions. Calculate tray deflection/stress, screw/boss reactions, battery/cell retention and mast/chassis moments with adverse controls; no invented supplier load rating.
- [ ] Re-evaluate chassis/wheel/steering clearance and loaded model consequences using the new payload handoff. If the original platform fails, preserve that result and provide the dimension/load requirements for a larger platform; do not claim the entire vehicle works because the box closes.
- [ ] Review native geometry, bookkeeping and analytical limiting cases independently; retain all failures. Capture result figures, raw inputs/results and actual review screenshots.

### Task 6: Publication, whole-goal audit and MCP activation

**Files:** lab registry/notebooks/source map, docs importer/builders/hierarchy/pages/showcase, configured MCP catalog through its maintainer handoff.

**Consumes:** committed verified 047–050 sources/results/captures and the docs-selected lab snapshot.

**Produces:** live system-organized CAD/BOM/research pages, preserved history and verified active research retrieval.

- [ ] Run covering unit/native checks, `run_all.py` where related shared inputs changed, registry validate/visual-audit/build and Git-object hash audit. Include exact commands/output in task reports. Keep unknown and failed physical gates pending.
- [ ] Commit/push lab evidence, import the clean committed snapshot in docs, update authoritative system associations and routes, preserve outgoing showcase assets and reconcile software usage. Run docs build/check/hash/link/HTML and desktop/mobile viewer checks before publish.
- [ ] Deploy the authorized website update and inspect live CAD/BOM/native downloads and representative interactions. A local build alone does not satisfy publication.
- [ ] Hand off catalog upkeep to `.codex/agents/research_mcp_maintainer.toml` using mcp-catalog; compare published refs, preserve the docs import pin, validate deterministic candidate, keep rollback and atomically install. Verify the active client or documented connected fallback using its returned payload hash and a new record fetch.
- [ ] Review every original user requirement and approved-spec deliverable against direct evidence. Mark the goal complete only after full verified delivery; any unfinished CAD, fit, inventory, publication or MCP activation remains explicit work.

## Durable progress

Track task base/head, test outputs, review findings and exact execution manifests in `.superpowers/sdd/progress.md`. The integration owner serializes registry and website changes. Use fresh task agents and task-scoped reviewers; do not redispatch completed tasks after compaction.

## Plan self-review

All approved architecture, larger battery, small-parts completeness, positive mechanical retention, subassemblies-first sizing, source-dimension rules, native CAD fit, full-length routing, mass/load consequences, visual records, websites and installed MCP lifecycle have assigned tasks. Sourcing records are not executed geometry. Source recovery restored global registry validation without changing historical bytes. Local disk limits are handled by reusing hard-linked evidence and, if required, a source-pinned remote native execution rather than skipping the native checks.
