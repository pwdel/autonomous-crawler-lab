"""Rebuild the historical source comparison figure; no network or physics execution."""
import hashlib
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
SOURCE = ROOT / "research/sources/mechanical-r2-2026-12-05/battery-options.json"

def main():
    data = json.loads(SOURCE.read_text())
    ids = ["GEA222S60X76GT", "GEA352S60X6GT", "GEA402S60DGT"]
    rows = [next(x for x in data["candidates"] if x["mpn"] == key) for key in ids]
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="710" viewBox="0 0 1200 710" role="img" aria-labelledby="title desc"><title id="title">Mechanical R2 historical source comparison</title><desc id="desc">2026-12-05 manufacturer specifications and dated USD listings for the baseline 2200, selected 3500 and adverse 4000 mAh packs. No fit or physical measurement.</desc><rect width="1200" height="710" fill="#f7f5ef"/><style>text{font-family:Arial,sans-serif;fill:#182c32}.small{font-size:17px}.body{font-size:20px}.head{font-size:18px;font-weight:bold}</style>']
    def text(x,y,value,cls="body"):
        parts.append(f'<text x="{x}" y="{y}" class="{cls}">{html.escape(str(value))}</text>')
    text(38,48,"ONE SHARED 2S PACK / SOURCING RECORD", "head")
    text(38,86,"3500 mAh selected: +9.62 Wh / +64 g / +$6.30 dated sale")
    text(38,119,"Observed 2026-12-05 · manufacturer specifications + arithmetic · no CAD fit or bench result", "small")
    columns=[(38,"Pack / source role"),(365,"Capacity / energy"),(580,"Whole-pack mass"),(800,"Upper body L×W×H"),(1040,"USD sale")]
    for x,s in columns:text(x,171,s,"head")
    for i,c in enumerate(rows):
        y=207+i*103;s=c["manufacturer_specification"];calc=c["calculated"];v=c["vendor_observation"]
        assert round(s["capacity_mah"]/1000*s["nominal_voltage_v"],2)==calc["nominal_energy_wh"]
        assert [a+b for a,b in zip(s["nominal_body_lwh_mm"],s["body_tolerance_plus_minus_lwh_mm"])]==calc["body_max_lwh_mm"]
        parts.append(f'<rect x="28" y="{y-22}" width="1144" height="91" rx="5" fill="{("#dfebe4" if i==1 else "#ebeae4")}"/>')
        text(38,y,c["mpn"],"head");text(38,y+29,["2200 reference / not installed","3500 selected / single BT1","4000 Deans adverse / not selected"][i],"small")
        text(365,y,f'{s["capacity_mah"]} mAh');text(365,y+30,f'{calc["nominal_energy_wh"]:g} Wh')
        text(580,y,f'{s["whole_pack_net_mass_g"]} ± {s["net_mass_tolerance_plus_minus_g"]} g')
        text(800,y," × ".join(f"{x:g}" for x in calc["body_max_lwh_mm"]),"small");text(800,y+29,"mm, body only","small")
        text(1040,y,f'${v["displayed_price"]:.2f}')
        parts.append(f'<rect x="365" y="{y+45}" width="{calc["nominal_energy_wh"]*12}" height="8" fill="{("#23705a" if i==1 else "#6b7c82")}"/>')
    text(38,544,"E [Wh] = capacity [mAh] ÷ 1000 × 7.4 V. Energy bars share a zero origin and scale.","small")
    text(38,574,"Body upper = nominal + supplier tolerance per axis; excludes leads, plugs, pads and service access.","small")
    text(38,604,"Mass is listed whole-pack net mass, not delivered weighing. Price excludes tax, shipping and hazmat.","small")
    text(38,634,"Selected factory leads: 120 mm main / 14 AWG; 65 mm balance. Interface identity remains unresolved.","small")
    text(38,664,"Raw source: research/sources/mechanical-r2-2026-12-05/battery-options.json","small")
    text(38,689,"SHA-256: "+hashlib.sha256(SOURCE.read_bytes()).hexdigest(),"small")
    parts.append("</svg>")
    OUT.joinpath("battery-comparison.svg").write_text("".join(parts)+"\n")

if __name__ == "__main__":
    main()
