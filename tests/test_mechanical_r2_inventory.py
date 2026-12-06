from copy import deepcopy
import hashlib
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from experiments import mechanical_r2_inventory as inventory
from experiments.mechanical_r2_inventory import load_baseline, load_selection, reconcile


ROOT = Path(__file__).resolve().parents[1]
PACK_MPN = "GEA352S60X6GT"


def component(reference, mpn="part", quantity=1, **fields):
    return {"reference": reference, "mpn": mpn, "quantity": quantity, **fields}


class InventoryTests(unittest.TestCase):
    def test_replaces_exactly_one_pack_without_removing_other_references(self):
        baseline = [component("BT1", "old"), component("U1", "chip")]
        revised = reconcile(baseline, {"BT1": {"mpn": "larger", "quantity": 1}})
        self.assertEqual(
            revised, [component("BT1", "larger"), component("U1", "chip")]
        )

    def test_rejects_deleting_a_reference_with_null_replacement(self):
        with self.assertRaisesRegex(ValueError, "BT1.*replacement"):
            reconcile([component("BT1")], {"BT1": None})

    def test_rejects_deleting_a_part_number(self):
        with self.assertRaisesRegex(ValueError, "BT1.*mpn"):
            reconcile([component("BT1")], {"BT1": {"mpn": None}})

    def test_rejects_unknown_replacement_reference(self):
        with self.assertRaisesRegex(ValueError, "BT2.*unknown"):
            reconcile([component("BT1")], {"BT2": {"mpn": "larger"}})

    def test_rejects_duplicate_baseline_reference(self):
        with self.assertRaisesRegex(ValueError, "BT1.*duplicate"):
            reconcile([component("BT1"), component("BT1")], {})

    def test_rejects_edits_to_reference_quantity_units_and_included_parent(self):
        baseline = [
            component("BT1"),
            component("J1", quantity_unit="piece", included_in="BT1"),
        ]
        for field, value in (
            ("reference", "J2"),
            ("quantity", 2),
            ("quantity_unit", "mm"),
            ("included_in", None),
        ):
            with self.subTest(field=field):
                with self.assertRaisesRegex(ValueError, f"J1.*{field}"):
                    reconcile(baseline, {"J1": {field: value}})

    def test_rejects_missing_malformed_nonfinite_and_negative_quantities(self):
        for value in ("1", None, True, float("nan"), float("inf"), float("-inf"), -1):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "BT1.*quantity"):
                    reconcile([component("BT1", quantity=value)], {})
                with self.assertRaisesRegex(ValueError, "BT1.*quantity"):
                    reconcile([component("BT1")], {"BT1": {"quantity": value}})
        with self.assertRaisesRegex(ValueError, "BT1.*quantity"):
            reconcile([{"reference": "BT1", "mpn": "pack"}], {})

    def test_rejects_missing_included_parent(self):
        with self.assertRaisesRegex(ValueError, "J1.*BT1"):
            reconcile([component("J1", included_in="BT1")], {})

    def test_rejects_a_cycle_of_included_children(self):
        for baseline in (
            [component("J1", included_in="J1")],
            [component("J1", included_in="J2"), component("J2", included_in="J1")],
        ):
            with self.subTest(baseline=baseline):
                with self.assertRaisesRegex(ValueError, "cycle"):
                    reconcile(baseline, {})

    def test_retains_included_child_and_parent_mass_boundary(self):
        child = component("J1", included_in="BT1", mass=None, cost=None)
        baseline = [component("BT1"), child]
        revised = reconcile(baseline, {"BT1": {"mpn": "larger"}})
        self.assertEqual(revised[1], child)
        with self.assertRaisesRegex(ValueError, "J1.*included.*mass"):
            reconcile(baseline, {"J1": {"mass": {"nominal": 3}}})

    def test_copies_unmodified_fields_and_replacement_fields_deeply(self):
        baseline = [component("BT1", drawing={"dimensions": [1]})]
        replacements = {"BT1": {"new_drawing": {"dimensions": [2]}}}
        revised = reconcile(baseline, replacements)
        revised[0]["drawing"]["dimensions"].append(3)
        revised[0]["new_drawing"]["dimensions"].append(4)
        self.assertEqual(baseline[0]["drawing"]["dimensions"], [1])
        self.assertEqual(replacements["BT1"]["new_drawing"]["dimensions"], [2])

    def test_rejects_unreplaced_mass_price_and_price_provenance_on_mpn_change(self):
        baseline = [component("BT1", "old", mass={"mpn": "old", "nominal": 107},
                              price=22.39, price_basis={"source": "old-source"})]
        updated = {"mpn": "larger", "mass": {"mpn": "larger", "nominal": 171},
                   "price": 31.49, "price_basis": {"source": "new-source"}}
        for field in ("mass", "price", "price_basis"):
            with self.subTest(field=field):
                incomplete = updated.copy()
                del incomplete[field]
                with self.assertRaisesRegex(ValueError, f"BT1.*{field}"):
                    reconcile(baseline, {"BT1": incomplete})
        stale = {**updated, "mass": baseline[0]["mass"]}
        with self.assertRaisesRegex(ValueError, "BT1.*mass"):
            reconcile(baseline, {"BT1": stale})
        stale = {**updated, "price_basis": baseline[0]["price_basis"]}
        with self.assertRaisesRegex(ValueError, "BT1.*price_basis"):
            reconcile(baseline, {"BT1": stale})
        self.assertEqual(reconcile(baseline, {"BT1": updated})[0]["price"], 31.49)

    def test_reports_explicitly_cleared_mass_and_cost_when_mpn_changes(self):
        baseline = [component("BT1", "old", mass={"nominal": 107}, cost=22.39)]
        revised = reconcile(baseline, {"BT1": {"mpn": "larger", "mass": None, "cost": None}})
        self.assertIsNone(revised[0]["mass"])
        self.assertIsNone(revised[0]["cost"])
        self.assertEqual(set(revised[0]["unresolved_sources"]), {"mass", "cost"})

    def test_rejects_copying_old_sourced_mass_without_an_embedded_mpn(self):
        old_mass = {"nominal": 107, "provenance": {"source": "old-product"}}
        baseline = [component("BT1", "old", mass=old_mass)]
        with self.assertRaisesRegex(ValueError, "BT1.*mass"):
            reconcile(baseline, {"BT1": {"mpn": "larger", "mass": old_mass}})

    def test_replaces_an_unresolved_source_when_evidence_is_supplied_later(self):
        baseline = [component("BT1", "old", mass=107, price=22.39)]
        revised = reconcile(
            baseline, {"BT1": {"mpn": "larger", "mass": None, "price": None}}
        )
        completed = reconcile(revised, {"BT1": {"mass": 171}})
        self.assertEqual(completed[0]["mass"], 171)
        self.assertEqual(set(completed[0]["unresolved_sources"]), {"price"})
        completed = reconcile(completed, {"BT1": {"price": 31.49}})
        self.assertFalse(completed[0].get("unresolved_sources"))

    def test_rejects_missing_and_stale_sources_for_each_frozen_pack_population(self):
        selection = load_selection()
        for variant in ("harness", "carrier"):
            baseline = load_baseline(selection, variant)
            original = next(row for row in baseline if row["reference"] == "BT1")
            for field in ("source", "mass", "price_basis"):
                for mode in ("missing", "stale"):
                    with self.subTest(variant=variant, field=field, mode=mode):
                        patch = deepcopy(selection["replacements"]["BT1"])
                        if field == "source" and mode == "missing":
                            del patch["source"]
                        elif field == "source":
                            patch["source"] = original["source"]
                        elif field == "mass":
                            patch["mass"]["provenance"] = (
                                None if mode == "missing"
                                else {**original["mass"]["provenance"], "observed_date": "2026-12-05"}
                            )
                        elif mode == "missing":
                            del patch["price_basis"]["source"]
                        else:
                            patch["cost"] = deepcopy(original["cost"])
                            patch["price_basis"] = {
                                **original["price_basis"], "observed_date": "2026-12-05"
                            }
                        with self.assertRaisesRegex(ValueError, f"BT1.*{field}"):
                            reconcile(baseline, {"BT1": patch})

    def test_accepts_a_shared_family_source_explicitly_verified_for_the_new_part(self):
        family = "https://maker.example/family-data.pdf"
        initial_attribution = {
            "source_scope": "manufacturer_family",
            "verified_for_mpn": "old",
            "basis": "Product table lists the old part.",
        }
        verified_for_new = {
            "source_scope": "manufacturer_family",
            "verified_for_mpn": "larger",
            "basis": "Product table also lists the replacement and its mass.",
        }
        baseline = [
            component("BT1", "old", source=family,
                      source_attribution={"source": initial_attribution},
                      mass={"nominal": 107, "provenance": {"source": family, **initial_attribution}})
        ]
        patch = {
            "mpn": "larger",
            "source": family,
            "source_attribution": {"source": verified_for_new},
            "mass": {"nominal": 171, "provenance": {"source": family, **verified_for_new}},
        }
        revised = reconcile(baseline, {"BT1": patch})
        self.assertEqual(revised[0]["mass"]["provenance"]["verified_for_mpn"], "larger")
        stale = deepcopy(patch)
        stale["mass"]["provenance"]["verified_for_mpn"] = "old"
        with self.assertRaisesRegex(ValueError, "BT1.*mass"):
            reconcile(baseline, {"BT1": stale})
        stale = deepcopy(patch)
        stale["source_attribution"]["source"]["verified_for_mpn"] = "old"
        with self.assertRaisesRegex(ValueError, "BT1.*source"):
            reconcile(baseline, {"BT1": stale})

    def test_rejects_outdated_attribution_even_when_the_source_url_changes(self):
        old_attribution = {
            "source_scope": "manufacturer_family",
            "verified_for_mpn": "old",
            "basis": "Family drawing documents the old part.",
        }
        baseline = [component("BT1", "old", source="https://maker.example/family",
                              source_attribution={"source": old_attribution})]
        replacement = {"mpn": "larger", "source": "https://maker.example/larger"}
        with self.assertRaisesRegex(ValueError, "BT1.*source.*mpn"):
            reconcile(baseline, {
                "BT1": {**replacement, "source_attribution": {"source": old_attribution}}
            })
        revised = reconcile(baseline, {"BT1": replacement})
        self.assertFalse(revised[0].get("source_attribution"))

    def test_can_explicitly_clear_the_previous_product_source(self):
        baseline = [component("BT1", "old", source="https://maker.example/old")]
        revised = reconcile(baseline, {"BT1": {"mpn": "larger", "source": None}})
        self.assertIsNone(revised[0]["source"])
        self.assertIn("source", revised[0]["unresolved_sources"])

    def test_validates_edited_accounting_before_reconciling(self):
        selection = load_selection()
        baseline = load_baseline(selection, "harness")
        invalid = [
            ("mass", float("nan")),
            ("mass", {"installed_quantity": 2, "installed_mass_g": {"nominal": 171}}),
            ("mass", {"installed_quantity": True, "installed_mass_g": {"nominal": 171}}),
            ("mass", {"unit_mass_g": {"low": 151, "nominal": 171, "high": float("inf")}}),
            ("mass", {"unit_mass_g": {"low": 191, "nominal": 171, "high": 151}}),
            ("mass", {"unexpected": 171}),
            ("mass_g", -1),
            ("cost", {"nominal": -1}),
            ("cost", {"nominal": "31.49"}),
            ("cost", {}),
            ("price", True),
            ("price_usd", [-1]),
            ("price_basis", "unknown"),
        ]
        for field, value in invalid:
            with self.subTest(field=field, value=value):
                patch = deepcopy(selection["replacements"]["BT1"])
                patch[field] = value
                with self.assertRaisesRegex(ValueError, f"BT1.*{field}"):
                    reconcile(baseline, {"BT1": patch})

    def test_canonical_local_paths_resolve_from_repository_root(self):
        selection = load_selection()
        self.assertEqual(selection["local_path_base"], "repository_root")
        local_paths = (
            selection["battery"]["regional_observations"][0]["retained_current_snapshot"]["path"],
            selection["battery_comparison"]["retained_current_snapshot"]["path"],
            selection["charging_boundary"]["manual_source_snapshot"]["path"],
            selection["hardware"]["insulating_tray_stock"]["raw_archive_file"],
            selection["battery_comparison"]["additional_evidence"]["path"],
            selection["marginal_vs_released_pack"]["legacy_whole_vehicle_source_path"],
            selection["charging_boundary"]["previous_solar_model"]["source_ref"],
        )
        for reference in local_paths:
            path = Path(reference.partition("#")[0])
            with self.subTest(reference=reference):
                self.assertFalse(path.is_absolute())
                self.assertNotIn("..", path.parts)
                self.assertTrue((ROOT / path).is_file())

    def test_preflight_verifies_nested_source_hashes(self):
        for evidence_path, hash_field in (
            (("battery", "regional_observations", 0, "retained_current_snapshot"), "sha256"),
            (("battery_comparison", "retained_current_snapshot"), "sha256"),
            (("charging_boundary", "manual_source_snapshot"), "sha256"),
            (("hardware", "insulating_tray_stock"), "raw_archive_sha256"),
            (("enclosure_comparator", "box"), "raw_archive_sha256"),
        ):
            with self.subTest(evidence_path=evidence_path):
                selection = load_selection()
                record = selection
                for key in evidence_path:
                    record = record[key]
                record[hash_field] = "0" * 64
                with self.assertRaisesRegex(ValueError, "SHA-256"):
                    inventory.verify_selection(selection)

    def test_preflight_rejects_charge_and_pack_accounting_drift(self):
        for path, replacement, label in (
            (("charging_boundary", "research_pack_charge_default"), "enabled", "charging_boundary"),
            (("charging_boundary", "charge_enable_link_state"), "closed", "charging_boundary"),
            (("battery", "installed_count_per_vehicle"), 2, "BT1"),
            (("replacements", "BT1", "mass", "installed_mass_g", "nominal"), 170, "BT1.*mass"),
            (("replacements", "BT1", "cost", "nominal"), 32, "BT1.*cost"),
            (("replacements", "J1103", "factory_connector", "mating_verified"), True, "J1103"),
            (("replacements", "J1103", "mpn"), "XT60-F", "J1103"),
            (("replacements", "J1103", "cost"), 1, "J1103.*cost"),
        ):
            with self.subTest(path=path):
                selection = load_selection()
                mapping = selection
                for key in path[:-1]:
                    mapping = mapping[key]
                mapping[path[-1]] = replacement
                with self.assertRaisesRegex(ValueError, label):
                    inventory.verify_selection(selection)

    def test_preflight_rejects_an_additional_installed_battery(self):
        selection = load_selection()
        for mpn in (PACK_MPN, "RER31100", "GEA222S60X76GT", "GEA402S60DGT"):
            with self.subTest(mpn=mpn):
                candidate = deepcopy(selection)
                candidate["replacements"]["J1104"] = {
                    "mpn": mpn, "mass": None, "cost": None, "price_basis": None, "source": None,
                }
                with self.assertRaisesRegex(ValueError, "harness.*pack"):
                    inventory.verify_selection(candidate)

    def test_preflight_requires_both_population_roles_and_off_vehicle_comparators(self):
        selection = load_selection()
        for role in ("battery_comparison", "adverse_battery_comparison"):
            with self.subTest(role=role):
                candidate = deepcopy(selection)
                candidate[role]["installed"] = True
                with self.assertRaisesRegex(ValueError, f"{role}.*installed"):
                    inventory.verify_selection(candidate)
        candidate = deepcopy(selection)
        candidate["excluded_spares"][0]["installed"] = True
        with self.assertRaisesRegex(ValueError, "750 mAh.*installed"):
            inventory.verify_selection(candidate)
        for variant in ("harness", "carrier"):
            with self.subTest(variant=variant):
                candidate = deepcopy(selection)
                del candidate["baseline"]["populations"][variant]
                with self.assertRaisesRegex(ValueError, "harness.*carrier"):
                    inventory.verify_selection(candidate)
        candidate = deepcopy(selection)
        candidate["baseline"]["primary_variant"] = "carrier"
        with self.assertRaisesRegex(ValueError, "primary.*harness"):
            inventory.verify_selection(candidate)

    def test_accounting_checks_the_installed_mass_of_each_matching_endpoint(self):
        baseline = [component("X", "old", quantity=2)]
        for unit, installed in (
            ({"nominal": 171}, {"nominal": 1}),
            ({"low": 151, "nominal": 171, "high": 191},
             {"low": 1, "nominal": 342, "high": 382}),
        ):
            with self.subTest(unit=unit, installed=installed):
                mass = {"installed_quantity": 2, "unit_mass_g": unit, "installed_mass_g": installed}
                with self.assertRaisesRegex(ValueError, "X.*installed_mass_g.*quantity"):
                    reconcile(baseline, {"X": {"mpn": "new", "mass": mass}})

        rounded = {"unit_mass_g": {"nominal": 171.1234}, "installed_mass_g": {"nominal": 342.247}}
        result = reconcile(baseline, {"X": {"mpn": "new", "mass": rounded}})
        self.assertEqual(result[0]["mass"], rounded)

    def test_preflight_rejects_parallel_mass_with_conflicting_values(self):
        for field in ("mass_g", "unit_mass_g", "installed_mass_g"):
            with self.subTest(field=field):
                selection = load_selection()
                selection["replacements"]["BT1"][field] = 1
                with self.assertRaisesRegex(ValueError, f"BT1.*{field}.*mass"):
                    inventory.verify_selection(selection)

    def test_preflight_rejects_manufacturer_evidence_reported_as_measurement(self):
        for field in ("mass", "price_basis"):
            with self.subTest(field=field):
                selection = load_selection()
                record = selection["replacements"]["BT1"][field]
                if field == "mass":
                    record = record["provenance"]
                record["source_kind"] = "measured"
                with self.assertRaisesRegex(ValueError, f"BT1.*{field}.*source_kind"):
                    inventory.verify_selection(selection)

    def test_load_selection_verifies_all_six_declared_baseline_files(self):
        selection = load_selection()
        manifest = json.loads((ROOT / selection["baseline"]["manifest"]["path"]).read_bytes())
        self.assertEqual(len(manifest["source_files"]), 6)
        read_bytes = Path.read_bytes
        for source in manifest["source_files"]:
            with self.subTest(source=source["path"]):
                def mutated_bytes(path):
                    data = read_bytes(path)
                    return data + b" " if path == ROOT / source["path"] else data

                with patch.object(Path, "read_bytes", mutated_bytes):
                    with self.assertRaisesRegex(ValueError, f"{source['path']}.*SHA-256"):
                        load_selection()

    def test_source_populations_reconcile_to_one_pack_with_every_reference(self):
        selection = load_selection()
        for variant, expected_count in (("harness", 520), ("carrier", 509)):
            with self.subTest(variant=variant):
                baseline = load_baseline(selection, variant)
                revised = reconcile(baseline, selection["replacements"])
                self.assertEqual(len(revised), expected_count)
                self.assertEqual(
                    [(r["reference"], r["quantity"], r["quantity_unit"], r["included_in"]) for r in baseline],
                    [(r["reference"], r["quantity"], r["quantity_unit"], r["included_in"]) for r in revised],
                )
                before = {r["reference"]: r for r in baseline}
                after = {r["reference"]: r for r in revised}
                self.assertEqual(set(before), set(after))
                self.assertEqual(set(selection["replacements"]), {"BT1", "J1103"})
                for reference in set(before) - set(selection["replacements"]):
                    self.assertEqual(before[reference], after[reference])
                self.assertEqual(before["BT1"]["mpn"], "GEA222S60X76GT")
                self.assertEqual(after["BT1"]["mpn"], PACK_MPN)
                self.assertEqual(after["BT1"]["mass"]["installed_mass_g"],
                                 {"low": 151, "nominal": 171, "high": 191})
                self.assertEqual(after["BT1"]["cost"]["nominal"], 31.49)
                self.assertEqual(after["J1103"]["included_in"], "BT1")
                self.assertIsNone(after["J1103"]["factory_connector"]["manufacturer_part_number"])
                self.assertIsNone(after["J1103"]["factory_connector"]["gender"])
                self.assertFalse(after["J1103"]["factory_connector"]["mating_verified"])
                self.assertEqual(after["J1103"]["factory_connector"]["previous_release_mpn"], "XT60-F")
                self.assertNotEqual(after["J1103"]["mpn"], "XT60-F")
                self.assertIsNone(after["J1103"]["mass"])
                self.assertEqual(sum(row["mpn"] == PACK_MPN for row in revised), 1)
                self.assertFalse({"GEA222S60X76GT", "RER31100"} & {r["mpn"] for r in revised})
                self.assertEqual(after["MAT046"]["quantity_unit"], "nominal solder deposit equivalent")
                if variant == "carrier":
                    self.assertEqual(after["W1601"]["quantity_unit"], "mm of wire stock")
                    self.assertEqual(after["FIX046A"]["quantity_unit"], "piece")

    def test_refuses_wrong_baseline_digest(self):
        selection = load_selection()
        selection["baseline"]["populations"]["harness"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "baseline-harness-bom.json.*SHA-256"):
            load_baseline(selection, "harness")

    def test_selection_carries_exact_manufacturer_evidence_and_charge_boundary(self):
        selection = load_selection()
        battery = selection["battery"]
        source = ROOT / battery["options_path"]
        evidence = json.loads(source.read_bytes())
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), battery["options_sha256"])
        decision = (ROOT / battery["decision_path"]).read_bytes()
        self.assertEqual(hashlib.sha256(decision).hexdigest(), battery["decision_sha256"])
        baseline = selection["baseline"]
        manifest_record = baseline["manifest"]
        manifest_data = (ROOT / manifest_record["path"]).read_bytes()
        self.assertEqual(hashlib.sha256(manifest_data).hexdigest(), manifest_record["sha256"])
        self.assertEqual(json.loads(manifest_data)["baseline_commit"], baseline["source_commit"])
        register_record = selection["mechanical_source_register"]
        register_data = (ROOT / register_record["path"]).read_bytes()
        self.assertEqual(hashlib.sha256(register_data).hexdigest(), register_record["sha256"])
        selected = next(row for row in evidence["candidates"] if row["mpn"] == PACK_MPN)
        for field in (
            "mpn", "manufacturer_part_number", "manufacturer_product_url", "vendor_url",
            "manual_url", "product_guide_url", "observed_date", "manufacturer_specification",
            "vendor_observation", "calculated",
        ):
            with self.subTest(field=field):
                self.assertEqual(battery[field], selected[field])
        capture = battery["additional_evidence"]
        self.assertEqual(hashlib.sha256((ROOT / capture["path"]).read_bytes()).hexdigest(),
                         capture["sha256"])
        self.assertEqual(battery["installed_count_per_vehicle"], 1)
        self.assertFalse(selection["battery_comparison"]["installed"])
        self.assertEqual(selection["excluded_spares"][0]["source_parent"], "MECH1")
        self.assertFalse(selection["excluded_spares"][0]["installed"])
        self.assertEqual(selection["charging_boundary"]["research_pack_charge_default"], "inhibited")
        self.assertFalse(selection["charging_boundary"]["unattended_installed_solar_charging_admissible"])
        self.assertTrue(selection["charging_boundary"]["supervised_off_model_charge_only"])


if __name__ == "__main__":
    unittest.main()
