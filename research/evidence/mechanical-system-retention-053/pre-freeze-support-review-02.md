# Independent re-review of wire retention for 053

## Decision

**Methods and specification pass for the proposed conditional 1g calculation. Code quality passes for the next hosted validation. No remaining Critical or Important finding in the reviewed methods.** The six findings in the [first review](pre-freeze-support-review-01.md) are addressed. I identified an additional inconsistency in the load export during this review. The integration owner fixed it and I verified the final tests. The mathematical model supports a prediction of incremental displacement for one set of properties and boundary conditions. The actual 053 clearance verdict still requires successful hosted native checks and the registered study. No physical qualification follows.

I reviewed the [held guide input](https://github.com/pwdel/autonomous-crawler-lab/blob/f28a37c5fa83518879e29e388f69db0574585663/configs/mechanical-r2/routing-retention-053.json), held source and test files listed below. I ran numerical fixtures and source-derived isolated ligament checks. I did not run whole-project FEM, native CAD, service, historical cases, export or a browser. I made no changes to the implementation or its inputs. Results reported for earlier development plans do not describe this plan.

## Disposition of the original findings

1. **Previously missed guide collisions are covered.** `nearby_sections` examines every wire class independently of the bore list. Along arcs sampled at intervals ≤0.8 mm the nearest sample is at most 0.4 mm of arclength from a point. The 0.401 mm padding plus jacket radius, both movement allowances, 0.10 mm finish error and 0.50 mm reserve is sufficient for the broad phase against each containing block. `rib_clearance` computes the distance to the actual bored rib for each candidate outside its own assigned bearing interval. Cut ends and unbored faces participate. The same 60 mm receiver fixture with 0.010 mm nominal gap and 0.05676 mm modeled motion has no scheduled bore but now enters the clearance candidates. Its native rejection test awaits the host. The reported minimum is over measured candidate intervals. The nominal narrow bore covers at most ±5 mm, and the clearance exemption extends to ±8 mm on its own tree. Additional contact outside the 1.25 mm tack may change load sharing and requires a contact model if found in proof tests. Other equipment is held at its nominal position.

2. **The wire, post and split guide calculations now refine.** Every post is subdivided between sockets. The 4/2 mm comparison covers wire and post surface motion including radius times rotation. The 1/0.5 mm comparison covers the split wire's gravity and guide play. Both enter the 0.01 mm peak-change gate. Tack proof compares directional force and moment matrices with explicit limits and padding. The independent 58 mm post fixture now converges to the previous reference, as shown below. The allowance of 5% plus twice the observed change remains an engineering estimate. Its scope explicitly excludes a rigorous continuous error bound.

3. **The equilibrium gate now rejects the zero solution.** The checks sum applied loads and only constrained reactions, including the two wire ends. They include moments with lever arms about the world origin, and gate free residual forces in N and moments in N mm separately on both meshes. Injecting a zero sparse solution on the 58 mm post with a 60 mm wire failed both meshes. The fine force imbalance was 0.01187705 N, moment imbalance 0.44127381 N mm and maximum free residual force 0.00031119 N. Pin compatibility is checked independently, since one terminal reaction is recovered by statics.

4. **The interface and load path have independent geometric checks.** The revised native check requires a continuous 0.50 mm PETG shell outside the full band, the prescribed resin volume in position and a 0.050 mm shell on the jacket side. Missing volume tolerance is 10⁻⁷ mm³. The native negative fixtures cover a detached ring, slit, short engagement, 0.49 mm wall, shifted band and undersized jacket. These tests are pending locally. The ligament method supplements shell containment by finding a 0.50 mm diameter material path from each eye to the substrate. On the 0.25 mm grid, each accepted center carries an inscribed ball of radius at least √(0.25² + 0.125²) mm. A radius-0.25 mm disk normal to a grid edge fits within the nearer ball everywhere along that edge. The final connection to the mid-wall point uses the same argument over at most half a pitch, with its endpoint ball checked separately. The virtual transition boxes remain inside the union of stock. Finite-bore centerline distances with rounded end caps conservatively exclude cuts. Root witnesses use a native cylinder entering the parent by 0.50 mm, and alternatives must belong to the same connected component. The pure source test passed all 464 trees after the root relocation. This supports a nominal geometric path at the stated tolerances. Finite grid resolution can reject a viable ligament. The native root witness and native shell still need verification on the final geometry.

5. **The initial state and restraint assumptions are explicit.** The model starts with stress-free curved wires at the exact installed length and fixes six degrees of freedom at terminals and roots. Its proof demands are incremental gravity loads. The record calls for released-shape, springback, cure shrinkage and preload measurements at the actual terminations, including OEM, donor and parked AUX. If those initial loads are appreciable, the model requires revision and combined proof. The 0.012 mm frame and 0.010 mm residual play budgets apply to their contributions along the entire path, including differential rotation. No claim is made that the actual frame satisfies those limits. The split guide's displacement allowance includes transverse play. Its exported reactions assume zero offset. Actual unilateral contact and allocation between halves need separate evaluation.

6. **The material assumptions describe a single scenario.** Bulk and coupon source values remain identifiable. The assembled wire, post, branch and tack properties are stated as effective assumptions that require measurement and recalculation. The post inertia factor based on retained volume cannot predict the weakest section's rigidity. The separate ligament check has a dimensional purpose. It gives no evidence of print strength, creep resistance or stiffness. The mass per tack and gross post weights are explicitly distinguished from net installed mass. The per-site proof loads, including a factor of three, stay within the scope of local coupon tests. The vehicle 3g calculation remains outstanding.

## Load transfer and a reporting correction

The exported matrices give the force and couple exerted on each restraint by the network. Columns correspond to world +X, +Y and +Z gravity directions. Terminal, guide-root and split sites have independent source coordinates and identity checks. Transfer totals include the free couple and the moment of the force about the enclosure origin. The instructions distinguish local transfer to the base from inventory mass of the complete fused assembly. This keeps modeled wire, band and rib weight from being counted twice. For a measured vehicle, the scenario mass and actual mass must still be reconciled.

During re-review, `wire-loads.json` could mark conditional retention successful if the separate ligament check failed. The aggregate nominal case already rejected this condition. The final `mechanical_r2_loads.report` now includes `printed_ligaments_pass` and requires it for `conditional_retention_pass`. The negative fixture for both missing and failed ligament results passed in my final run.

## Independent numerical evidence

Python 3.11.15, NumPy 2.4.6 and SciPy 1.17.1 came from the existing read-only cache. I used one numerical thread and disabled bytecode. After the reporting correction the command below ran **41 tests in 7.862 s, with 31 passed and 10 native tests skipped**. The source-derived tests prepare descriptors and check individual material paths. They invoke no project structural solve or native project construction.

```sh
python3.11 -B -m unittest tests.test_mechanical_r2_routing_support tests.test_mechanical_r2_loads tests.test_mechanical_r2_ligaments -q
```

The independent post fixture has a 58 × 3.45 × 3.45 mm post and an 8 mm clamped wire crossing at z = 56 mm. The reference in the first review was 0.00151605 mm of centerline motion and 0.00362018 N mm of tack moment at 0.5 mm subdivision. I ran the held implementation at four mesh sizes.

| Step (mm) | Nodes | Peak post center (mm) | Peak post surface (mm) | Tack moment (N mm) |
|---|---|---|---|---|
| 4 | 19 | 0.001513400 | 0.001524891 | 0.003595053 |
| 2 | 35 | 0.001515416 | 0.001532916 | 0.003614200 |
| 0.5 | 134 | 0.001516046 | 0.001533782 | 0.003620183 |
| 0.25 | 266 | 0.001516078 | 0.001533844 | 0.003620482 |

I also independently tested a split pin at the join of two orthogonal quarter circles of radius 20 mm. Endpoints were (31,17,4), (51,37,4) and (51,57,24) mm. Initial tangents were +X and +Y. The mass was 0.033 g/mm, rigidity 400 N mm², jacket radius 1.75 mm and play 0.125√2 mm. The exact centroid is (41 + 20/π, 37, 14 − 20/π) mm. The total exported force agreed with the analytical weight to <7 × 10⁻¹⁸ N per matrix entry. Maximum moment error about the world origin decreased from 1.30 × 10⁻⁵ to 3.35 × 10⁻⁶ to 2.10 × 10⁻⁷ N mm at steps of 1, 0.5 and 0.125 mm. Combined motion was 0.24357141, 0.24348555 and 0.24344852 mm. Cyclic permutation of axes and translation by (87,−19,165) mm preserved peak displacement to 9 × 10⁻¹⁷ mm. Rotated terminal matrix entries agreed within 2.5 × 10⁻¹⁵ in their respective units. This exercises three-dimensional pin statics, couple signs and coordinate conventions independently of the straight-span tests.

## Source identities and outstanding evidence

The plan contains 599 square blocks, 464 trees, 15 parents, 603 sites and 1,676 cutter sections. I checked the block order and parent graph independently. Each tree has one external root followed by branches whose parents have already appeared. There were no missing parent references, repeated branch IDs within a tree or nonsquare sections above 10⁻⁷ mm discrepancy. The reader now verifies the wire path hash. The previous tree 125 is absent from the held input. The source record describes its replacements and preserves the earlier generation history.

| Held file | SHA-256 |
|---|---|
| `configs/mechanical-r2/routing-retention-053.json` | `20f11ba9f0cfb38717ebba9f0258266543200ab34344de5e415959eed656b225` |
| `experiments/mechanical_r2_routing_support.py` | `1425f8c961e3a3b24ccad786a925ac0f06a7ed27d8a01955d80aa208738f00f2` |
| `tests/test_mechanical_r2_routing_support.py` | `fe8c455ba0d47a3fcc17589148675bcbe30a6b925bf123b3d5f43ff634cd9d06` |
| `experiments/mechanical_r2_ligaments.py` | `1bb35f963301866a6b27266ae85ab251db8274fa0b37a6064e0c9ad0e5505713` |
| `tests/test_mechanical_r2_ligaments.py` | `67c0c3d47b0e76a730ae66c1104eb5a1f72fc3def6dc968ce2fdc3edded1f062` |
| `experiments/mechanical_r2_loads.py` | `71134ccceb119d27b1ebead7ab441ddfe29739ea1d7b386a3db6956806e26d36` |
| `tests/test_mechanical_r2_loads.py` | `aea51622470ce5f53b1bb2d08054f87c34781ba87d1830511e94075758665e49` |

The remaining evidence gates are the hosted native fixtures for this input, then registered whole-assembly results with actual minima, failure records and exported loads. Assembly and dispensing access, preforming and release, effective joint properties, printing and finishing, terminal compliance, frame movement and service behavior require physical validation. The historical failed 052 study and earlier diagnostic failures remain separate.

Publication copy changes relative link targets only. Original reviewer report SHA-256: `e0cb7bb0b22b4d47dee61e154249f36fc0e66c770f83d832d5fb2ba5aa34a46b`.
