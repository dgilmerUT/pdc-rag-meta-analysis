"""Check a completed PDC reporting-standard file (standard/pdc_report_template.json, filled in) against
standard/pdc_report.schema.json and list what is missing.

  python3 scripts/check_report.py my_paper_report.json
Needs the `jsonschema` package (pip install jsonschema).
"""
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

SCHEMA = Path(__file__).resolve().parent.parent / "standard" / "pdc_report.schema.json"


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    report = json.load(open(sys.argv[1]))
    v = Draft202012Validator(json.load(open(SCHEMA)))
    errors = sorted(v.iter_errors(report), key=lambda e: list(e.path))
    if not errors:
        print("All Required items are reported.")
        return
    missing = {}
    for e in errors:
        path = [str(p) for p in e.path]
        item = path[1] if len(path) > 1 else (path[0] if path else "report")
        if e.validator == "anyOf":
            msg = "needs Mn or Mw as a number"
        elif e.validator == "required":
            msg = f"missing {e.message.split()[0]}"
        else:
            field = ".".join(p for p in path[2:] if not p.isdigit()) or item
            msg = f"{field} is missing or invalid"
        missing.setdefault(item, []).append(msg)
    print(f"{len(missing)} Required item(s) incomplete:")
    for item, msgs in missing.items():
        print(f"  {item}: {'; '.join(dict.fromkeys(msgs))}")
    sys.exit(1)


if __name__ == "__main__":
    main()
