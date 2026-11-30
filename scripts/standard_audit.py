"""Audit an extracted corpus against the proposed PDC minimum reporting standard (standard/README.md).

For each Required item (R1-R8) it counts the papers whose extraction reports it, then the papers that report
all of them. The audit sees only what the extraction schema captures, so the "all items" figure is an upper
bound on full compliance.

  python3 scripts/standard_audit.py outputs/descriptors.json --tier pdc
"""
import argparse
import json
from collections import Counter


def reported(v):
    if v is None or v is False:
        return False
    if isinstance(v, str):
        return v.strip().lower() not in ("", "null", "none", "n/a", "not reported")
    return True


def g(r, *path):
    for p in path:
        r = r.get(p) if isinstance(r, dict) else None
    return r


ITEMS = {
    "R1 Precursor identity": lambda r: reported(r.get("polymer_type")) or reported(r.get("polymer_name")),
    "R2 Molecular weight": lambda r: reported(g(r, "molecular_weight", "Mn_g_per_mol")) or reported(g(r, "molecular_weight", "Mw_g_per_mol")),
    "R3 Crosslinking": lambda r: reported(g(r, "crosslink_density", "crosslinking_method")),
    "R4 Pyrolysis schedule": lambda r: all(reported(g(r, "thermal_pyrolysis", k)) for k in
                                           ("pyrolysis_temp_C", "heating_rate_C_per_min", "hold_time_min")),
    "R5 Pyrolysis atmosphere": lambda r: reported(g(r, "thermal_pyrolysis", "pyrolysis_atmosphere")),
    "R6 Ceramic yield": lambda r: reported(g(r, "thermal_pyrolysis", "ceramic_yield_pct")),
    "R7 Phase identity": lambda r: reported(g(r, "conformation_crystallinity", "xrd_phases_identified")) or
                                   reported(g(r, "conformation_crystallinity", "crystallinity_state")),
    "R8 Mechanical property": lambda r: any(reported(g(r, "mechanical_properties", k)) for k in
                                            ("hardness_GPa", "modulus_GPa", "strength_MPa")),
}


def audit(records):
    n = len(records)
    per = {k: sum(1 for r in records if f(r)) for k, f in ITEMS.items()}
    met = Counter(sum(f(r) for f in ITEMS.values()) for r in records)
    return n, per, met


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("descriptors")
    ap.add_argument("--tier", default="pdc", help="source_type to audit ('all' for every record)")
    ap.add_argument("--json", help="write the results to this file")
    a = ap.parse_args()
    recs = json.load(open(a.descriptors))
    if a.tier != "all":
        recs = [r for r in recs if (r.get("source_type") or "pdc") == a.tier]
    n, per, met = audit(recs)
    print(f"{n} papers ({a.tier})")
    for k, v in per.items():
        print(f"  {100 * v / n:5.1f}%  {v:5d}  {k}")
    k_items = len(ITEMS)
    print(f"  all {k_items} Required items: {met[k_items]} papers ({100 * met[k_items] / n:.1f}%)")
    print("  papers by number of Required items reported:", dict(sorted(met.items())))
    if a.json:
        json.dump({"papers": n, "tier": a.tier, "per_item": per, "items_met_distribution": dict(sorted(met.items())),
                   "all_required": met[k_items]}, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
