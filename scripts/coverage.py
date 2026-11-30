"""Reporting-coverage audit for any extraction schema.

Reads the JSON template inside an extraction prompt (the block from the first line that is only "{" to
the last line that is only "}") to learn the schema, then reports for a descriptor file:
  - category coverage: share of papers with at least one reported field in each nested category
  - field coverage: share of papers reporting each field
optionally split by tier (the `source_type` field; missing means the default tier).

A value counts as reported unless it is null, false or an empty / "not reported" string, the rule used in
the paper. Nothing here is specific to preceramic polymers: swap the prompt and descriptor file to audit
another literature.

  python3 scripts/coverage.py prompt/extraction_prompt.txt outputs/descriptors.json
  python3 scripts/coverage.py my_prompt.txt my_descriptors.json --tier pdc --out coverage/
"""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path


def schema_from_prompt(text):
    lines = text.splitlines()
    start = next(i for i, l in enumerate(lines) if l.strip() == "{")
    end = max(i for i, l in enumerate(lines) if l.strip() == "}")
    return json.loads("\n".join(lines[start:end + 1]))


def reported(v):
    if v is None or v is False:
        return False
    if isinstance(v, str):
        return v.strip().lower() not in ("", "null", "none", "n/a", "not reported")
    return True


def coverage(records, schema, skip=("notes",)):
    cats = [k for k, v in schema.items() if isinstance(v, dict)]
    fields = [(k,) for k, v in schema.items() if not isinstance(v, dict) and k not in skip]
    fields += [(c, f) for c in cats for f in schema[c]]
    n = len(records)
    cat_cov = {c: sum(1 for r in records if isinstance(r.get(c), dict) and any(reported(v) for v in r[c].values()))
               for c in cats}
    fld_cov = {}
    for path in fields:
        k = 0
        for r in records:
            v = r
            for p in path:
                v = v.get(p) if isinstance(v, dict) else None
            k += reported(v)
        fld_cov[".".join(path)] = k
    return n, cat_cov, fld_cov


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("prompt")
    ap.add_argument("descriptors")
    ap.add_argument("--tier", help="only this source_type (records without one count as --default-tier)")
    ap.add_argument("--default-tier", default="pdc")
    ap.add_argument("--out", help="directory for coverage_categories.csv and coverage_fields.csv")
    a = ap.parse_args()

    schema = schema_from_prompt(Path(a.prompt).read_text(encoding="utf-8"))
    recs = json.load(open(a.descriptors))
    groups = defaultdict(list)
    for r in recs:
        groups[r.get("source_type") or a.default_tier].append(r)
    tiers = [a.tier] if a.tier else sorted(groups)

    cat_rows, fld_rows = [], []
    for t in tiers:
        n, cc, fc = coverage(groups[t], schema)
        cat_rows += [{"tier": t, "papers": n, "category": c, "reporting": k, "percent": round(100 * k / n)}
                     for c, k in sorted(cc.items(), key=lambda x: -x[1])]
        fld_rows += [{"tier": t, "papers": n, "field": f, "reporting": k, "percent": round(100 * k / n)}
                     for f, k in sorted(fc.items(), key=lambda x: -x[1])]

    for t in tiers:
        print(f"\n{t} ({len(groups[t])} papers): category coverage")
        for r in cat_rows:
            if r["tier"] == t:
                print(f"  {r['percent']:3d}%  {r['category']}")
    if a.out:
        out = Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        for name, rows in (("coverage_categories.csv", cat_rows), ("coverage_fields.csv", fld_rows)):
            with open(out / name, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0]))
                w.writeheader()
                w.writerows(rows)
        print(f"\nwritten to {out}/")


if __name__ == "__main__":
    main()
