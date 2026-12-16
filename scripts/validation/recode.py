"""Turn the submitted annotation workbooks into the scored ones, with a log of every change.

The annotators' workbooks are kept unchanged in outputs/validation/submitted/. This script copies them to
outputs/validation/validation_{DG,RW}.xlsx and recodes labels that were given to the wrong branch of the
protocol (a value-branch label on a field the model left empty or FALSE). The authors agreed on these rules
on 2026-12-15:

  empty/FALSE field, label C  -> N   ("the blank is correct": the paper does not report the field)
  empty/FALSE field, label U  -> N   (U means the paper does not report the field)
  empty/FALSE field, label W, paper_value given -> M   (the paper reports it and the model missed it)

Rows it cannot settle (no judgment, or N/M on an extracted value) go to to_resolve_{who}.xlsx for that
annotator. Once they fill its 'new_judgment' column (and 'paper_value' for W or M), run with --merge.

  python3 scripts/validation/recode.py            # recode, write the log and the to_resolve lists
  python3 scripts/validation/recode.py --merge    # also apply the annotators' answers from to_resolve_*.xlsx
Every run starts again from submitted/, so it can be repeated.
"""
import argparse
import csv
import shutil
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from score import ANNOTATORS, LABELS, extracted

# corrections the authors made after reviewing a row; applied last and logged with the reason
P28 = "author correction (DG, 2026-12-16): the paper gives formula subscripts (e.g. C20-C42), not atomic %"
OVERRIDES = {
    ("RW", "P28", "elemental_composition.C_atomic_pct"): ("N", P28),
    ("RW", "P28", "elemental_composition.O_atomic_pct"): ("N", P28),
    ("RW", "P28", "elemental_composition.H_atomic_pct"): ("N", P28),
}
NET = ("author correction (DG, 2026-12-16): RW read the 'network' architecture label too narrowly; "
       "W on backbone_architecture.type -> C")
for _p in ("P18", "P28", "P30"):          # RW-only papers; P04 and P05 were settled in adjudication
    OVERRIDES[("RW", _p, "backbone_architecture.type")] = ("C", NET)

DIR = Path("outputs/validation")
SUB = DIR / "submitted"
SUBMITTED = {"DG": "validation_DG_2026-12-15.xlsx", "RW": "validation_RW_2026-12-15.xlsx"}


def rule(value, j, paper_value):
    """New label and rule name, or (None, reason) when the row needs the annotator."""
    has = extracted(value)
    if j is None:
        return None, "no judgment"
    if j not in LABELS:
        return None, f"unknown label {j!r}"
    if not has and j == "C":
        return "N", "C on an empty/FALSE field -> N"
    if not has and j == "U":
        return "N", "U on an empty/FALSE field -> N"
    if not has and j == "W":
        if paper_value not in (None, ""):
            return "M", "W on an empty/FALSE field with the paper's value -> M"
        return None, "W on an empty/FALSE field with no paper value"
    if has and j in ("N", "M"):
        return None, f"{j} on an extracted value: use C, W or U"
    return j, None


def answers(who):
    p = DIR / f"to_resolve_{who}.xlsx"
    if not p.exists():
        return {}
    rows = list(load_workbook(p, read_only=True)["To resolve"].iter_rows(values_only=True))
    h = rows[0]
    out = {}
    for r in rows[1:]:
        d = dict(zip(h, r))
        j = (d["new_judgment"] or "").strip().upper() or None
        if d["paper_id"] and j:
            out[(d["paper_id"], d["field"])] = (j, d["paper_value"], d["comment"])
    return out


def write_to_resolve(who, rows):
    wb = Workbook()
    ws = wb.active
    ws.title = "To resolve"
    head = ["paper_id", "field", "extracted_value", "judgment", "problem", "new_judgment", "paper_value", "comment"]
    ws.append(head)
    for r in rows:
        ws.append(r)
    dv = DataValidation(type="list", formula1='"C,W,U,N,M"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(f"F2:F{max(2, ws.max_row)}")
    for c in ws[1]:
        c.font = Font(bold=True)
    for row in ws.iter_rows(min_row=2, min_col=6, max_col=7):
        for c in row:
            c.fill = PatternFill("solid", fgColor="FFF2CC")
    for col, w in zip("ABCDEFGH", (8, 40, 45, 9, 34, 13, 30, 40)):
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws2 = wb.create_sheet("How to")
    for line in ("Each row needs a label in new_judgment (yellow). Look at the paper again.",
                 "extracted_value empty or FALSE: N if the paper does not report the field, M if it does.",
                 "extracted_value present: C correct, W different value, U the paper does not report the field.",
                 "For W or M, put the paper's value in paper_value."):
        ws2.append([line])
    ws2.column_dimensions["A"].width = 100
    wb.save(DIR / f"to_resolve_{who}.xlsx")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--merge", action="store_true", help="apply the answers in to_resolve_*.xlsx")
    a = ap.parse_args()
    log = []
    for who in ANNOTATORS:
        src = SUB / SUBMITTED[who]
        dst = DIR / f"validation_{who}.xlsx"
        shutil.copy2(src, dst)
        wb = load_workbook(dst)
        ws = wb["Annotate"]
        head = [c.value for c in ws[1]]
        col = {k: head.index(k) for k in ("paper_id", "field", "extracted_value", "judgment", "paper_value", "comment")}
        fixes = answers(who) if a.merge else {}
        pending = []
        for row in ws.iter_rows(min_row=2):
            pid, fld = row[col["paper_id"]].value, row[col["field"]].value
            if not pid:
                continue
            val = row[col["extracted_value"]].value
            raw = row[col["judgment"]].value
            j = str(raw).strip().upper() or None if raw is not None else None
            pv = row[col["paper_value"]].value
            if (pid, fld) in fixes:
                nj, npv, ncom = fixes[(pid, fld)]
                if npv not in (None, ""):
                    row[col["paper_value"]].value = npv
                if ncom not in (None, ""):
                    row[col["comment"]].value = ncom
                row[col["judgment"]].value = nj
                log.append([who, pid, fld, val, j, nj, "annotator's answer in to_resolve"])
                j, pv = nj, row[col["paper_value"]].value
            new, why = rule(val, j, pv)
            if (who, pid, fld) in OVERRIDES:
                new, why = OVERRIDES[(who, pid, fld)]
            if new is None:
                pending.append([pid, fld, val, j, why, None, pv, row[col["comment"]].value])
            elif new != j:
                row[col["judgment"]].value = new
                log.append([who, pid, fld, val, j, new, why])
        wb.save(dst)
        if pending:
            tr = DIR / f"to_resolve_{who}.xlsx"
            if tr.exists():
                print(f"{who}: {len(pending)} rows still need the annotator; {tr} exists and was left alone")
            else:
                write_to_resolve(who, pending)
                print(f"{who}: {len(pending)} rows still need the annotator ({tr})")
        else:
            print(f"{who}: every row has a valid label")
    with open(DIR / "recode_log.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["annotator", "paper_id", "field", "extracted_value", "submitted_label", "scored_label", "rule"])
        w.writerows(log)
    print(f"{len(log)} labels changed; see {DIR / 'recode_log.csv'}")


if __name__ == "__main__":
    main()
