# Mechanical R2: source and inventory preparation

Observed 2026-12-05. This is preparatory research. No new CAD fit, mechanical load test, purchase or website publication is claimed.

## Population and inventory

The released stage 046 run 05 BOMs contain 520 harness references and 509 carrier references. Both are preserved byte-for-byte from the committed source identified in [baseline-manifest.json](baseline-manifest.json). The [placement register](baseline-placement-register.csv) preserves every harness reference, MPN, quantity, included parent and available vendor link.

All 520 references now have proposed mechanical groupings. They remain unplaced in CAD, with coordinates, component envelopes and retention unresolved. Assignments identify intended assemblies; they do not establish that the assemblies fit. Wire stock quantities are labelled in millimetres, and MAT046 uses nominal solder deposit equivalents. Purchased cables remain counted as pieces.

Use this newer population before the older solar-envelope allocations. Eleven equipment/fanout board outlines remain provisional. The separate routed junction is 94 × 66 × 1.6 mm, but its published 3D model omits connector bodies. The harness is the primary one-rover candidate; the carrier remains an alternative.

## Sizing findings

- Selected larger pack GEA352S60X6GT is 3500 mAh 2S, 106 × 35 × 22 mm nominal with 111 × 37 × 24 mm supplier upper body bounds before connectors, leads and padding. Retain its 120 mm main and 65 mm balance leads. The former 2200 mAh reference remains a comparison, with 97.8 × 33.8 × 19.6 mm upper bounds, 80 mm main and 65 mm balance leads. See [battery decision](battery-decision.md) for current prices, regional source conflicts and charging restrictions.
- Each of the eight Eaton reserve cells needs a 10.5 mm maximum diameter and 31.5 mm body height, plus terminals, buses, insulation and vent clearance.
- The SparkFun native Eagle source gives a 38.1 × 30.48 mm PCB with an SMA edge notch and four 3.302 mm mounting holes. The approximate 44.196 mm assembled length includes the SMA overhang. Hole centres and outline wires are retained in [native source extraction](sparkfun-native-mechanical-evidence.json).
- Camera Module 3 Standard drawing RP-008153-DS-1 gives a 25 × 23.862 mm board, four 2.2 mm mounting holes and 11.3 mm depth. The central circular lens feature is not a fifth mounting hole.
- The 1554VAPL drawing specifies a 1.50 mm steel panel. Its 226.82 × 145.50 mm outline includes notches and holes; the filled rectangle overstates its material.
- The newer individual drawing for M2.5 spacer 970250154 states 10 mm internal thread depth, while the older family drawing states 8 mm. Preserve both observations and use 8 mm conservatively until the delivered part or supplier resolves the disagreement. M3 part 970250354 is a distinct part.

The [observation register](sourcing-observations.json) separates supplier facts, approximate descriptions and unresolved dimensions. Source documents were inspected; none establishes strength, chassis capacity, thermal performance or actual manufactured fit.

## Candidate vendor and manual register

Candidates are neither installed selections nor owned-stock claims.

| MPN | Role | Vendor or product | Technical source |
| --- | --- | --- | --- |
| GEA222S60X76GT | former 2200 mAh comparison pack | [Part](https://www.genstattu.com/gens-ace-2200mah-2s-60c-7-4v-hardcase-g-tech-lipo-battery-pack-with-xt60-plug/) | [Reference](https://www.genstattu.com/gens-ace-2200mah-2s-60c-7-4v-hardcase-g-tech-lipo-battery-pack-with-xt60-plug/) |
| HV1030-2R7106-R | retained eight-cell reserve bank | [Part](https://www.eaton.com/gb/en-gb/skuPage.HV1030-2R7106-R.html) | [Reference](https://www.eaton.com/content/dam/eaton/products/electronic-components/resources/data-sheet/eaton-hv-supercapacitors-cylindrical-cells-data-sheet.pdf) |
| 1554VB2GY | commercial enclosure comparator, not selected | [Part](https://www.digikey.com/en/products/detail/hammond-manufacturing/1554VB2GY/6816976) | [Reference](https://www.hammfg.com/files/parts/pdf/1554VB2GY.pdf) |
| 1554VAPL | compatible steel inner panel comparator, not selected | [Part](https://www.digikey.com/en/products/detail/hammond-manufacturing/1554VAPL/5189678) | [Reference](https://www.hammfg.com/files/parts/pdf/1554VAPL.pdf) |
| 970250354 | M3 threaded tray standoff candidate | [Part](https://www.digikey.com/en/models/9488585) | [Reference](https://www.we-online.com/components/products/datasheet/970250354.pdf) |
| 970250154 | M2.5 module standoff candidate | [Part](https://www.digikey.com/en/products/detail/w%C3%BCrth-elektronik/970250154/9488583) | [Reference](https://www.we-online.com/components/products/datasheet/970250154.pdf) |
| TM2S6-C | screw-retained harness anchor candidate | [Part](https://www.digikey.com/en/products/detail/panduit-corp/TM2S6-C/1306626) | [Reference](https://media.digikey.com/pdf/Data%20Sheets/Panduit%20PDFs/Cable_Ties_Wiring_Accessories_Cat.pdf) |
| 169P84WE | insulating tray stock candidate, not finished tray | [Part](https://www.digikey.com/en/products/detail/vector-electronics/169P84WE/38869) | [Reference](https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/996/Vectorbord.pdf) |
| GPS-18037 | retained GNSS board | [Part](https://www.sparkfun.com/sparkfun-gnss-receiver-breakout-max-m10s-qwiic.html) | [Reference](https://docs.sparkfun.com/SparkFun_u-blox_MAX-M10S/hardware_overview/) |
| ESP32-S3-DevKitC-1-N8R8 | retained primary controller | [Part](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-devkitc-1/user_guide_v1.1.html) | [Reference](https://dl.espressif.com/dl/DXF_ESP32-S3-DevKitC-1_V1_20210312CB.pdf) |
| 5657 | retained Camera Module3 Standard | [Part](https://www.adafruit.com/product/5657) | [Reference](https://pip-assets.raspberrypi.com/categories/1207-design-files/documents/RP-008153-DS-1-camera-module-3-standard-mechanical-drawing.pdf) |

## Source preservation

Seven original files are retained with byte counts, SHA-256 hashes and retrieval provenance in [raw-source-manifest.json](raw-source-manifest.json). Three direct downloads returned HTTP 403 and remain named acquisition gaps. Online inspection is distinguished from locally archived bytes. The retained SparkFun board declares Eagle file-format version 9.6.2; reading its XML did not execute Eagle.

The enclosure and camera PDFs were rendered and visually inspected using pdftoppm 26.11.0. [Source-inspection provenance](source-inspection-manifest.json) hashes the originals and previews. These previews are manufacturer-source evidence, not actual experiment screenshots.

## Execution and registration gates

The original Redcat Ascent-18 chassis remains unconfirmed. An enclosure airspace check cannot establish wheel clearance, payload capacity, mounting retention, cooling or ingress protection. Keep the latest pack-use and reserve-margin failures visible; earlier solar conclusions do not override them.

Initial registration failed because the sparse checkout lacked historical evidence. Restoring unchanged historical artifacts by hard link allowed the standard CLI to register stages 047–050 as planned; registry validation passed with 88 nodes and 132 edges. Registration is not execution. The pinned hosted native-CAD runtime has passed a synthetic STEP round-trip check; no R2 project fit case has run yet.

Cloud-placeholder Git files in the original workspace return timeouts. Isolated source clones are now preserved under the Codex worktree directory. The clone-local commit-graph workaround did not change shared Git or MCP configuration. A failed task-owned fetch pack was removed after disk exhaustion; user files and historical evidence were left intact. Roughly 240 MB was available before this small source bundle was added.

The user approved the design on 2026-12-05 and explicitly directed use of larger batteries. Next: finish component dimensional coverage, freeze exact subassembly inputs, execute registered cases, select the enclosure, verify whole-system fit and retention, then publish evidence and refresh MCP through its maintainer workflow.
