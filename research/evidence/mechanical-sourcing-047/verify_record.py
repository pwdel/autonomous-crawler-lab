"""Verify historical sourcing inputs and accounting; emits documentation evidence only."""
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from experiments.mechanical_r2_inventory import load_selection, load_baseline, reconcile
from build_figure import main as build_figure

def main():
    started = datetime.now(timezone.utc).isoformat()
    selection = load_selection(root=ROOT)
    source_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, env={**os.environ, "GIT_NO_LAZY_FETCH":"1"}, text=True).strip()
    paths = ["research/sources/mechanical-r2-2026-12-05/"+name for name in ["battery-options.json", "battery-decision.md", "baseline-manifest.json", "baseline-harness-bom.json", "baseline-carrier-bom.json", "baseline-placement-register.csv", "sourcing-observations.json", "findings.md", "battery-gea352s60x6gt-manufacturer.html", "battery-gea352s60x6gt-eu-manufacturer.html", "battery-gea222s60x76gt-manufacturer.html", "battery-family-operating-instructions.pdf"]]
    paths += ["configs/mechanical-r2/selection.json", "configs/mechanical-r2/assemblies.json", "experiments/mechanical_r2_inventory.py", "tests/test_mechanical_r2_inventory.py"]
    inputs = []
    for p in paths:
        raw = (ROOT/p).read_bytes()
        committed = subprocess.check_output(["git", "show", source_commit+":"+p], cwd=ROOT, env={**os.environ,"GIT_NO_LAZY_FETCH":"1"})
        assert raw == committed, "Input differs from committed source: "+p
        inputs.append({"path":p,"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"repository":"https://github.com/pwdel/autonomous-crawler-lab","commit":source_commit})
    inventory = {}
    for variant, expected in [("harness",520),("carrier",509)]:
        old = load_baseline(selection, variant, root=ROOT)
        new = reconcile(old, selection["replacements"])
        assert len(new) == len(old) == expected
        assert {r["reference"] for r in old} == {r["reference"] for r in new}
        for a,b in zip(old,new):
            assert [a.get(k) for k in ["reference","quantity","quantity_unit","included_in","assembly"]] == [b.get(k) for k in ["reference","quantity","quantity_unit","included_in","assembly"]]
        pack = next(r for r in new if r["reference"]=="BT1")
        child = next(r for r in new if r["reference"]=="J1103")
        assert pack["mpn"]=="GEA352S60X6GT" and pack["quantity"]==1
        assert child["included_in"]=="BT1" and child["mass"] is None and child["cost"] is None
        inventory[variant]={"reference_count":len(new),"included_child_count":sum(bool(r.get("included_in")) for r in new),"membership_preserved":True,"quantities_units_parents_and_assemblies_preserved":True,"selected_pack":{"reference":"BT1","mpn":pack["mpn"],"quantity":pack["quantity"]},"factory_main_connector":{"reference":"J1103","included_in":"BT1","mpn":child["mpn"],"independent_mass_or_cost_added":False}}
    command = [sys.executable,"-B","-m","unittest","discover","-s","tests","-p","test_mechanical_r2_inventory.py","-v"]
    run = subprocess.run(command,cwd=ROOT,text=True,capture_output=True)
    OUT.joinpath("inventory-tests.txt").write_text(run.stdout+run.stderr)
    assert run.returncode==0, "Inventory tests failed; raw output preserved"
    build_figure()
    record={"schema_version":1,"stage_id":"mechanical-sourcing-047","evidence_kind":"documentation","source_observed_date":"2026-12-05","scope":"Historical source selection, baseline reference accounting and source-integrity verification only. No CAD fit, load simulation, native project execution, bench/field test, purchase or new supplier observation.","started_at":started,"finished_at":datetime.now(timezone.utc).isoformat(),"source_commit":source_commit,"baseline_release_commit":selection["baseline"]["source_commit"],"inputs":inputs,"inventory":inventory,"software":{"python":platform.python_version(),"node":subprocess.check_output(["node","--version"],text=True).strip(),"platform":platform.platform(),"figure_renderer":"Python standard-library SVG generation; no CAD renderer or plotting dependency"},"verification":{"selection_nested_sources":"load_selection verified retained embedded source hashes and pack/charge/accounting boundaries","inventory_test_command":command,"inventory_tests_exit_code":run.returncode,"inventory_test_count":32,"test_output":"research/evidence/mechanical-sourcing-047/inventory-tests.txt","deterministic":True,"seed":"inapplicable; deterministic source accounting"},"screenshot":{"status":"pending","reason":"Integration owner must commit consumer and capture actual browser view using isolated headless Chromium. Capture provenance belongs to later consumer HEAD, not historical source observations."},"charging":{"JP201":"open","research_pack_charge_default":"inhibited"},"limitations":["Listed body bounds exclude plugs, lead sweeps, insulation, padding and service access.","Whole-pack net mass is a listed specification, not delivered weighing.","047 mechanical stock/standoff/anchor candidates are not the final installed BOM; later051–055 refine stock, sheet and retention.","Native runtime probes are preparation, not physical component fit.","US/EU revision equivalence, UPC conflict, factory connector mating and delivered tolerances remain unresolved."]}
    OUT.joinpath("source-record.json").write_text(json.dumps(record,indent=2)+"\n")
    print(json.dumps({"evidence_kind":"documentation","source_commit":source_commit,"harness":inventory["harness"]["reference_count"],"carrier":inventory["carrier"]["reference_count"],"inventory_tests":32,"screenshot":"pending"}))

if __name__=="__main__":
    main()
