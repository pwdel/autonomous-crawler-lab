"""Verify the frozen Mechanical R2 populations and apply reference-preserving replacements."""

from collections.abc import Mapping
from copy import deepcopy
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import posixpath


ROOT = Path(__file__).resolve().parents[1]
SELECTION_PATH = Path("configs/mechanical-r2/selection.json")
PRESERVED_FIELDS = ("reference", "quantity", "quantity_unit", "included_in", "assembly")
MASS_AND_COST_FIELDS = (
    "mass", "mass_g", "unit_mass_g", "installed_mass_g", "cost", "price", "price_usd"
)
ACCOUNTING_FIELDS = (*MASS_AND_COST_FIELDS, "price_basis")
DIRECT_SOURCE_FIELDS = ("source", "product_url", "manufacturer_product_url",
                        "vendor_url", "manual_url", "technical_source")
LOCAL_PATH_FIELDS = ("path", "options_path", "decision_path", "repository_path",
                     "raw_archive_file", "source_ref", "source_basis",
                     "legacy_whole_vehicle_source_path")
RANGE_FIELDS = ("low", "nominal", "high")
MASS_RANGE_FIELDS = ("unit_mass_g", "installed_mass_g")
MASS_ROUNDING_TOLERANCE_G = 0.0005


def _unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"{key}: duplicate JSON key")
        result[key] = value
    return result


def load_selection(*, root=ROOT):
    """Load and preflight the frozen selection and its retained evidence for sizing."""
    selection = _read_json((root / SELECTION_PATH).read_bytes())
    verify_selection(selection, root=root)
    return selection


def _read_json(data):
    return json.loads(data, object_pairs_hook=_unique_json_object)


def _repository_path(root, reference):
    path_text = reference.partition("#")[0]
    path = Path(path_text)
    target = root / path
    if (not path_text or path.is_absolute() or path_text != path.as_posix()
            or ".." in path.parts or not target.resolve().is_relative_to(root.resolve())):
        raise ValueError(f"{reference}: expected a canonical repository-relative path")
    return target


def _verified_bytes(root, evidence):
    reference = evidence["path"]
    data = _repository_path(root, reference).read_bytes()
    if hashlib.sha256(data).hexdigest() != evidence["sha256"]:
        raise ValueError(f"{reference}: SHA-256 does not match the frozen input")
    if "bytes" in evidence and len(data) != evidence["bytes"]:
        raise ValueError(f"{reference}: byte count does not match the frozen input")
    return data


def _normalize_source_paths(value, base):
    """Translate paths in archived source records without changing their bytes."""
    if isinstance(value, list):
        return [_normalize_source_paths(item, base) for item in value]
    if not isinstance(value, dict):
        return value
    normalized = {}
    for key, item in value.items():
        if key in LOCAL_PATH_FIELDS and isinstance(item, str):
            path, separator, fragment = item.partition("#")
            normalized[key] = posixpath.normpath((base / path).as_posix()) + separator + fragment
        else:
            normalized[key] = _normalize_source_paths(item, base)
    return normalized


def _verify_embedded_evidence(root, value):
    if isinstance(value, list):
        for item in value:
            _verify_embedded_evidence(root, item)
    if not isinstance(value, dict):
        return
    if value.get("sha256"):
        _verified_bytes(root, value)
    if value.get("raw_archive_sha256"):
        _verified_bytes(root, {
            "path": value["raw_archive_file"],
            "sha256": value["raw_archive_sha256"],
        })
    for key, item in value.items():
        if key in LOCAL_PATH_FIELDS and isinstance(item, str):
            _repository_path(root, item)
        elif key == "source" and isinstance(item, str) and "#/" in item and "://" not in item:
            _repository_path(root, item)
        _verify_embedded_evidence(root, item)


def _match_fields(label, current, source):
    for field, value in source.items():
        if field not in current or current[field] != value:
            raise ValueError(f"{label}: {field} does not match verified source evidence")


def _linked_document(root, path, sha256):
    data = _verified_bytes(root, {"path": path, "sha256": sha256})
    content = _normalize_source_paths(_read_json(data), Path(path).parent)
    _verify_embedded_evidence(root, content)
    return content


def verify_selection(selection, *, root=ROOT):
    """Check evidence hashes, release identity and coherent pack/charge inputs."""
    if selection["local_path_base"] != "repository_root":
        raise ValueError("selection paths must be relative to the repository root")
    _verify_embedded_evidence(root, selection)

    frozen = selection["baseline"]
    populations = frozen["populations"]
    if set(populations) != {"harness", "carrier"}:
        raise ValueError("selection requires both harness and carrier populations")
    if frozen["primary_variant"] != "harness":
        raise ValueError("primary variant must be the harness")
    manifest = _read_json(_verified_bytes(root, frozen["manifest"]))
    _match_fields("baseline manifest", manifest, {"baseline_commit": frozen["source_commit"]})
    released = {entry["path"]: entry for entry in manifest["source_files"]}
    for source in released.values():
        _match_fields("baseline source", source, {
            "commit": frozen["source_commit"], "repository": frozen["source_repository"],
        })
        _verified_bytes(root, source)
    for variant, population in populations.items():
        original_path = f"results/junction-carrier/run-05/{variant}/complete-bom.json"
        source = released[original_path]
        _match_fields(variant, population, {
            "reference_count": manifest[f"{variant}_rows"],
            "repository_path": original_path, "sha256": source["sha256"], "bytes": source["bytes"],
        })

    battery = selection["battery"]
    _verified_bytes(root, {"path": battery["decision_path"], "sha256": battery["decision_sha256"]})
    options = _linked_document(root, battery["options_path"], battery["options_sha256"])
    by_mpn = {row["mpn"]: row for row in options["candidates"]}
    _match_fields("BT1", battery, by_mpn[options["preferred_design_candidate"]])
    for role in ("battery_comparison", "adverse_battery_comparison"):
        candidate = selection[role]
        if candidate.get("installed") is not False:
            raise ValueError(f"{role} must be marked as not installed")
        _match_fields(role, candidate, by_mpn[candidate["mpn"]])
    _match_fields("battery_comparison", selection["battery_comparison"], {"mpn": options["compared_to"]})
    _match_fields("adverse_battery_comparison", selection["adverse_battery_comparison"],
                  {"mpn": "GEA402S60DGT"})
    _match_fields("marginal_vs_released_pack", selection["marginal_vs_released_pack"],
                  options["preferred_vs_2200"])
    _match_fields("charging_boundary", selection["charging_boundary"],
                  {**options["charging_boundary"], "charge_enable_link": "JP201",
                   "charge_enable_link_state": "open"})

    mechanical = selection["mechanical_source_register"]
    observations = _linked_document(root, mechanical["path"], mechanical["sha256"])
    observed = {row["mpn"]: row for row in observations["items"]}
    for item in (*selection["hardware"].values(), *selection["enclosure_comparator"].values()):
        if isinstance(item, dict) and "mpn" in item:
            _match_fields(item["mpn"], item, observed[item["mpn"]])
    _verify_pack_accounting(selection)
    known_pack_identifiers = {
        row[key].casefold() for row in options["candidates"]
        for key in ("mpn", "manufacturer_part_number") if row.get(key)
    }
    _verify_pack_population(selection, known_pack_identifiers, root)


def _verify_pack_population(selection, known_pack_identifiers, root):
    spares = selection["excluded_spares"]
    donor = [item for item in spares if item.get("replacement_catalog_mpn") == "RER31100"]
    if len(donor) != 1 or any(item.get("installed") is not False for item in spares):
        raise ValueError("the donor 750 mAh spare must be recorded once and marked as not installed")
    _match_fields("750 mAh donor spare", donor[0], {
        "capacity_mah": 750, "configuration": "2S", "source_parent": "MECH1",
        "included_in_donor_purchase": True,
        "source": "configs/interconnect/construction.json#/factory_contents/MECH1",
    })

    known_pack_identifiers.add("rer31100")
    selected_mpn = selection["battery"]["mpn"]
    for variant in selection["baseline"]["populations"]:
        baseline = load_baseline(selection, variant, root=root)
        rows = reconcile(baseline, selection["replacements"])
        packs = [(row["reference"], row["mpn"], row["quantity"]) for row in rows
                 if row["mpn"].strip().casefold() in known_pack_identifiers
                 or (row.get("assembly") == "shared-pack" and row.get("included_in") is None)]
        if packs != [("BT1", selected_mpn, 1)]:
            raise ValueError(f"{variant}: expected exactly one selected pack at BT1")
        connector = next(row for row in rows if row["reference"] == "J1103")
        _match_fields(f"{variant} J1103", connector, {"included_in": "BT1", "quantity": 1})


def _verify_pack_accounting(selection):
    battery = selection["battery"]
    _match_fields("BT1", battery, {"reference": "BT1", "installed_count_per_vehicle": 1})
    pack = selection["replacements"]["BT1"]
    _match_fields("BT1", pack, {"mpn": battery["mpn"], "quantity": 1,
                                "source": battery["manufacturer_product_url"]})
    spec = battery["manufacturer_specification"]
    low, high = battery["calculated"]["whole_pack_net_mass_range_g"]
    mass = {"low": low, "nominal": spec["whole_pack_net_mass_g"], "high": high}
    _match_fields("BT1 mass", pack["mass"], {
        "mpn": battery["mpn"], "installed_quantity": 1,
        "unit_mass_g": mass, "installed_mass_g": mass,
    })
    _match_fields("BT1 mass provenance", pack["mass"]["provenance"], {
        "source_kind": spec["source_kind"], "source": battery["manufacturer_product_url"],
        "observed_date": battery["observed_date"],
    })
    listing = battery["vendor_observation"]
    sale, regular = listing["displayed_price"], listing["regular_price_if_identified"]
    _match_fields("BT1 cost", pack["cost"], {"low": sale, "nominal": sale, "high": regular})
    _match_fields("BT1 price_basis", pack["price_basis"], {
        "source_kind": listing["source_kind"], "source": battery["vendor_url"],
        "currency": listing["currency"],
        "observed_date": battery["observed_date"], "seller_sku": battery["mpn"],
    })
    connector = selection["replacements"]["J1103"]
    _match_fields("J1103", connector, {
        "mpn": "factory-fitted XT60, exact part number unresolved",
        "source": battery["manufacturer_product_url"],
    })
    factory = connector["factory_connector"]
    _match_fields("J1103", factory, {
        "series_listed": spec["main_connector"], "manufacturer_part_number": None,
        "gender": None, "polarity_verified": False, "mating_verified": False,
    })


def load_baseline(selection, variant, *, root=ROOT):
    """Load one frozen population and attach the released units by reference."""
    frozen = selection["baseline"]
    population = frozen["populations"][variant]
    rows = _read_json(_verified_bytes(root, population))
    if len(rows) != population["reference_count"]:
        raise ValueError(f"{variant}: reference count does not match the frozen input")

    register = _verified_bytes(root, frozen["quantity_units"]["placement_register"]).decode("utf-8")
    units = {
        row["reference"]: row["quantity_unit"]
        for row in csv.DictReader(io.StringIO(register))
    }
    for unit, references in population.get("additional_quantity_units", {}).items():
        for reference in references:
            if reference in units:
                raise ValueError(f"{reference}: duplicate quantity unit annotation")
            units[reference] = unit
    for row in rows:
        reference = row["reference"]
        if not units.get(reference):
            raise ValueError(f"{reference}: missing quantity unit in {variant} population")
        row["quantity_unit"] = units[reference]
    return rows


def _is_nonnegative_number(value):
    return (type(value) in (int, float)
            and (isinstance(value, int) or math.isfinite(value))
            and value >= 0)


def _validate_quantity(reference, quantity):
    if not _is_nonnegative_number(quantity):
        raise ValueError(f"{reference}: quantity must be a finite nonnegative number")


def _validate_range(label, value):
    if not isinstance(value, Mapping):
        if _is_nonnegative_number(value):
            return
        raise ValueError(f"{label} must be a finite nonnegative number or accounting range")
    if "nominal" not in value or not set(value) <= set(RANGE_FIELDS):
        raise ValueError(f"{label} must contain a nominal value and optional low/high endpoints")
    endpoints = [value[field] for field in RANGE_FIELDS if field in value]
    if not all(map(_is_nonnegative_number, endpoints)) or endpoints != sorted(endpoints):
        raise ValueError(f"{label} endpoints must be finite, nonnegative and ordered")


def _validate_accounting_value(reference, field, value, mpn, quantity):
    label = f"{reference}: {field}"
    if field == "price_basis":
        if not isinstance(value, Mapping) or not value:
            raise ValueError(f"{label} must be a nonempty provenance mapping")
        if value.get("mpn", mpn) != mpn:
            raise ValueError(f"{label} mpn does not match the replacement")
    elif field == "mass" and isinstance(value, Mapping):
        if value.get("mpn", mpn) != mpn:
            raise ValueError(f"{label} mpn does not match the replacement")
        if "installed_quantity" in value:
            installed = value["installed_quantity"]
            if not _is_nonnegative_number(installed) or installed != quantity:
                raise ValueError(f"{label} installed_quantity must match preserved quantity")
        if "provenance" in value and not isinstance(value["provenance"], Mapping):
            raise ValueError(f"{label} provenance must be a mapping")
        ranges = {key: item for key, item in value.items()
                  if key not in ("mpn", "installed_quantity", "provenance")}
        if ranges and set(ranges) <= set(MASS_RANGE_FIELDS):
            for key, mass in ranges.items():
                _validate_range(f"{label}.{key}", mass)
        else:
            _validate_range(label, ranges)
    else:
        _validate_range(label, value)


def _mass_endpoints(value):
    if isinstance(value, Mapping):
        return {field: value[field] for field in RANGE_FIELDS if field in value}
    return {} if value is None else {"nominal": value}


def _merge_mass_ranges(reference, sources):
    values = {}
    for field, source in sources:
        for endpoint, value in _mass_endpoints(source).items():
            if endpoint in values and abs(values[endpoint] - value) > MASS_ROUNDING_TOLERANCE_G:
                raise ValueError(f"{reference}: {field} conflicts with other mass accounting")
            values.setdefault(endpoint, value)
    return values


def _validate_mass_totals(reference, row):
    mass = row.get("mass")
    if isinstance(mass, Mapping) and any(field in mass for field in MASS_RANGE_FIELDS):
        unit, installed = (mass.get(field) for field in MASS_RANGE_FIELDS)
    else:
        unit, installed = mass, None
    unit = _merge_mass_ranges(reference, (
        ("mass.unit_mass_g", unit), ("unit_mass_g", row.get("unit_mass_g")),
        ("mass_g", row.get("mass_g")),
    ))
    installed = _merge_mass_ranges(reference, (
        ("mass.installed_mass_g", installed), ("installed_mass_g", row.get("installed_mass_g")),
    ))
    for endpoint in unit.keys() & installed.keys():
        expected = unit[endpoint] * row["quantity"]
        if (not _is_nonnegative_number(expected)
                or abs(expected - installed[endpoint]) > MASS_ROUNDING_TOLERANCE_G):
            raise ValueError(
                f"{reference}: installed_mass_g {endpoint} must equal unit_mass_g times quantity"
            )


def _validate_mpn(reference, mpn):
    if not isinstance(mpn, str) or not mpn.strip():
        raise ValueError(f"{reference}: mpn must be a nonempty string")


def _validate_parents(rows_by_reference):
    for reference, row in rows_by_reference.items():
        parent = row.get("included_in")
        if parent is None:
            continue
        if not isinstance(parent, str) or parent not in rows_by_reference:
            raise ValueError(f"{reference}: included parent {parent!r} is missing")
        for field in MASS_AND_COST_FIELDS:
            if row.get(field) is not None:
                raise ValueError(f"{reference}: included child must use its parent's {field} accounting")

    checked = set()
    for reference in rows_by_reference:
        chain = set()
        while reference is not None and reference not in checked:
            if reference in chain:
                raise ValueError(f"{reference}: cycle in included parent chain")
            chain.add(reference)
            reference = rows_by_reference[reference].get("included_in")
        checked.update(chain)


def _part_source(row, field):
    value = row.get(field)
    if field in DIRECT_SOURCE_FIELDS:
        attribution = row.get("source_attribution", {}).get(field, {})
        return value, attribution
    if field == "mass" and isinstance(value, Mapping):
        value = value.get("provenance")
    if isinstance(value, Mapping):
        return value.get("source"), value
    return None, {}


def _verified_family_source(previous, current, mpn):
    return (previous.get("source_scope") == current.get("source_scope") == "manufacturer_family"
            and current.get("verified_for_mpn") == mpn
            and isinstance(current.get("basis"), str) and bool(current["basis"].strip()))


def _validate_source_change(reference, field, row, edits, mpn):
    previous_source, previous_attribution = _part_source(row, field)
    current_source, current_attribution = _part_source(edits, field)
    if previous_source and not current_source:
        raise ValueError(f"{reference}: {field} needs a source for the replacement mpn")
    if current_source is not None and (
            not isinstance(current_source, str) or not current_source.strip()):
        raise ValueError(f"{reference}: {field} source must be a nonempty string")
    if current_attribution.get("verified_for_mpn", mpn) != mpn:
        raise ValueError(f"{reference}: {field} source attribution names a different mpn")
    if not current_source:
        return
    for old_field in (*DIRECT_SOURCE_FIELDS, "mass", "price_basis"):
        source, attribution = _part_source(row, old_field)
        if source == current_source and not _verified_family_source(
                previous_attribution if old_field == field else attribution, current_attribution, mpn):
            raise ValueError(f"{reference}: {field} source still describes the previous mpn")


def _update_accounting_and_sources(reference, row, edits, mpn):
    changed_mpn = mpn != row["mpn"]
    unresolved = deepcopy(row.get("unresolved_sources", {}))
    for field in (*DIRECT_SOURCE_FIELDS, *ACCOUNTING_FIELDS):
        previous = row.get(field)
        if field not in edits:
            if changed_mpn and previous is not None:
                raise ValueError(f"{reference}: update or explicitly clear {field} when the mpn changes")
            continue
        value = edits[field]
        if value is None:
            if previous is not None or field in unresolved:
                unresolved[field] = f"Replacement {mpn} requires a source for {field}."
            continue
        if field in ACCOUNTING_FIELDS:
            _validate_accounting_value(reference, field, value, mpn, row["quantity"])
        if changed_mpn:
            _validate_source_change(reference, field, row, edits, mpn)
            if field in ("mass", "price_basis") and isinstance(value, Mapping) and value == previous:
                raise ValueError(f"{reference}: {field} still describes the previous mpn")
        unresolved.pop(field, None)
    if unresolved or "unresolved_sources" in row:
        edits["unresolved_sources"] = unresolved


def _apply_replacement(reference, row, patch):
    if not isinstance(patch, Mapping):
        raise ValueError(f"{reference}: replacement must be a mapping")
    if "quantity" in patch:
        _validate_quantity(reference, patch["quantity"])
    for field in PRESERVED_FIELDS:
        if field in patch and patch[field] != row.get(field):
            raise ValueError(f"{reference}: replacement changes {field}")

    edits = {field: value for field, value in patch.items() if field not in PRESERVED_FIELDS}
    mpn = edits.get("mpn", row["mpn"])
    _validate_mpn(reference, mpn)
    if mpn != row["mpn"] and "source_attribution" in row and "source_attribution" not in edits:
        edits["source_attribution"] = {}
    _update_accounting_and_sources(reference, row, edits, mpn)
    row.update(deepcopy(edits))
    _validate_mass_totals(reference, row)


def reconcile(baseline, replacements):
    """Return an independent BOM with identical reference, quantity and parent identities.

    For a changed MPN, supply each populated source and accounting field for
    the new part. An explicit null clears a field and records its unresolved
    source. Reusing a source requires a previous family classification and an
    explicit family attribution with verified_for_mpn and basis for the new part.
    """
    rows = {}
    for original in baseline:
        if not isinstance(original, Mapping):
            raise ValueError("baseline row must be a mapping")
        reference = original.get("reference")
        if not isinstance(reference, str) or not reference.strip():
            raise ValueError("baseline reference must be a nonempty string")
        if reference in rows:
            raise ValueError(f"{reference}: duplicate baseline reference")
        _validate_mpn(reference, original.get("mpn"))
        _validate_quantity(reference, original.get("quantity"))
        rows[reference] = deepcopy(dict(original))

    if not isinstance(replacements, Mapping):
        raise ValueError("replacements must be a mapping keyed by reference")
    for reference, patch in replacements.items():
        if reference not in rows:
            raise ValueError(f"{reference}: unknown replacement reference")
        _apply_replacement(reference, rows[reference], patch)

    _validate_parents(rows)
    return list(rows.values())
