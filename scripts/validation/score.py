"""Score the extraction-validation workbooks.

Steps (run from the project root):
  1. python3 scripts/validation/score.py --adjudicate
       checks both workbooks, reports agreement on the double-annotated papers, and writes
       outputs/validation/adjudication.xlsx listing every disagreement. Fill its 'final' column together.
  2. python3 scripts/validation/score.py
       uses agreed labels, adjudicated labels and single-annotator labels to compute, per descriptor category:
         - field-level precision and recall of the extracted values
         - category-level precision and recall of the "category reported" call that drives the coverage statistics
         - coverage in the sample as extracted vs. as judged by the annotators
       95% CIs from a bootstrap over papers (fields within a paper are not independent).
       Writes outputs/validation/results/.

Labels: C correct, W wrong value, U unsupported (value extracted); N not reported, M missed (nothing extracted).
  precision = C / (C + W + U)       recall = C / (C + W + M)
A category counts as reported in the paper if any of its fields is labelled C, W or M, and as extracted
if any of its fields has a value (the same rule as the coverage statistics in the paper).
"""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

DIR = Path(__import__("os").environ.get("VALIDATION_DIR", "outputs/validation"))
ANNOTATORS = ["DG", "RW"]
LABELS = ["C", "W", "U", "N", "M"]
B, SEED = 5000, 0


def extracted(v):
    """Same rule as stats_lib.reported(); FALSE is how the workbook shows a boolean False. 0 is a value."""
    if v is None or v is False:
        return False
    if isinstance(v, str):
        return v.strip().lower() not in ("", "false", "null", "none", "n/a", "not reported")
    return True


def load(who):
    ws = load_workbook(DIR / f"validation_{who}.xlsx", read_only=True)["Annotate"]
    rows = list(ws.iter_rows(values_only=True))
    head = rows[0]
    out = {}
    for r in rows[1:]:
        d = dict(zip(head, r))
        if not d["paper_id"]:
            continue
        d["judgment"] = (d["judgment"] or "").strip().upper() or None
        out[(d["paper_id"], d["field"])] = d
    return out


def check(who, rows, other=None):
    problems = []
    for (pid, fld), d in rows.items():
        j, has = d["judgment"], extracted(d["extracted_value"])
        if j is None and other and (other.get((pid, fld)) or {}).get("judgment"):
            # double-annotated row the annotator could not decide: it is left out of the agreement statistics
            # and settled in adjudication
            problems.append(f"{who} {pid} {fld}: no judgment; left to adjudication (warning)")
        elif j is None:
            problems.append(f"{who} {pid} {fld}: no judgment")
        elif j not in LABELS:
            problems.append(f"{who} {pid} {fld}: unknown label {j!r}")
        elif has and j in ("N", "M"):
            problems.append(f"{who} {pid} {fld}: a value was extracted, so use C, W or U (got {j})")
        elif not has and j in ("C", "W", "U"):
            problems.append(f"{who} {pid} {fld}: nothing was extracted, so use N or M (got {j})")
        elif j in ("W", "M") and not d.get("paper_value"):
            problems.append(f"{who} {pid} {fld}: {j} needs the paper's value in 'paper_value' (warning)")
    return problems


def kappa(a, b):
    a, b = np.asarray(a), np.asarray(b)
    po = (a == b).mean()
    pe = sum((a == k).mean() * (b == k).mean() for k in LABELS)
    return float(po), float((po - pe) / (1 - pe)) if pe < 1 else 1.0


def adjudicate(data):
    shared = sorted(set(data["DG"]) & set(data["RW"]))
    paired = [k for k in shared if data["DG"][k]["judgment"] and data["RW"][k]["judgment"]]
    a = [data["DG"][k]["judgment"] for k in paired]
    b = [data["RW"][k]["judgment"] for k in paired]
    po, k = kappa(a, b)
    # agreement on the category-reported call
    cat_a, cat_b = defaultdict(bool), defaultdict(bool)
    for key in paired:
        pid, cat = key[0], data["DG"][key]["category"]
        cat_a[(pid, cat)] |= data["DG"][key]["judgment"] in ("C", "W", "M")
        cat_b[(pid, cat)] |= data["RW"][key]["judgment"] in ("C", "W", "M")
    ck = sorted(cat_a)
    cpo, ckap = kappa(["C" if cat_a[x] else "N" for x in ck], ["C" if cat_b[x] else "N" for x in ck])
    agree = {"double_annotated_papers": len({x[0] for x in shared}), "fields": len(paired),
             "fields_left_out_one_label_missing": len(shared) - len(paired),
             "field_percent_agreement": round(100 * po, 1), "field_cohen_kappa": round(k, 3),
             "category_percent_agreement": round(100 * cpo, 1), "category_cohen_kappa": round(ckap, 3)}
    json.dump(agree, open(DIR / "agreement.json", "w"), indent=1)

    wb = Workbook()
    ws = wb.active
    ws.title = "Disagreements"
    ws.append(["paper_id", "field", "extracted_value", "DG", "DG_value", "DG_comment", "RW", "RW_value",
               "RW_comment", "final", "final_value", "note"])
    n = 0
    for key in shared:
        x, y = data["DG"][key], data["RW"][key]
        if x["judgment"] != y["judgment"]:
            ws.append([key[0], key[1], x["extracted_value"], x["judgment"], x["paper_value"], x["comment"],
                       y["judgment"], y["paper_value"], y["comment"], None, None, None])
            n += 1
    dv = DataValidation(type="list", formula1='"C,W,U,N,M"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(f"J2:J{max(2, ws.max_row)}")
    for c in ws[1]:
        c.font = Font(bold=True)
    for row in ws.iter_rows(min_row=2, min_col=10, max_col=11):
        for c in row:
            c.fill = PatternFill("solid", fgColor="FFF2CC")
    for col, w in zip("ABCDEFGHIJKL", (8, 38, 30, 5, 18, 28, 5, 18, 28, 7, 18, 28)):
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    out = DIR / "adjudication.xlsx"
    if out.exists():
        raise SystemExit(f"{out} already exists; move it aside before regenerating")
    wb.save(out)
    print(json.dumps(agree, indent=1))
    print(f"{n} disagreements written to {out}")


def final_labels(data):
    labels = {}
    adj = {}
    path = DIR / "adjudication.xlsx"
    if path.exists():
        ws = load_workbook(path, read_only=True)["Disagreements"]
        for r in list(ws.iter_rows(values_only=True))[1:]:
            if r[0]:
                adj[(r[0], r[1])] = (r[9] or "").strip().upper() or None
    missing = []
    for who in ANNOTATORS:
        for key, d in data[who].items():
            other = data[ANNOTATORS[1 - ANNOTATORS.index(who)]].get(key)
            if other is None or other["judgment"] == d["judgment"]:
                labels[key] = (d["category"], d["extracted_value"], d["judgment"])
            elif adj.get(key) in LABELS:
                labels[key] = (d["category"], d["extracted_value"], adj[key])
            else:
                missing.append(key)
    if missing:
        raise SystemExit(f"{len(set(missing))} disagreements have no final label; run --adjudicate and fill "
                         f"adjudication.xlsx first")
    wrong = [f"{k[0]} {k[1]}: final {j} on {'an extracted value' if extracted(v) else 'an empty field'}"
             for k, (cat, v, j) in labels.items()
             if (extracted(v) and j in ("N", "M")) or (not extracted(v) and j in ("C", "W", "U"))]
    if wrong:
        raise SystemExit("final labels on the wrong branch of the protocol:\n  " + "\n  ".join(wrong))
    return labels


def metrics(labels, papers):
    """Per-category counts for the given list of papers (papers may repeat, for the bootstrap)."""
    by_paper = defaultdict(list)
    for (pid, fld), (cat, val, j) in labels.items():
        by_paper[pid].append((cat, val, j))
    f = defaultdict(lambda: np.zeros(5))           # C W U N M
    c = defaultdict(lambda: np.zeros(4))           # TP FP FN TN of the category-reported call
    for pid in papers:
        cat_true, cat_ext = defaultdict(bool), defaultdict(bool)
        for cat, val, j in by_paper[pid]:
            f[cat][LABELS.index(j)] += 1
            f["All fields"][LABELS.index(j)] += 1
            cat_true[cat] |= j in ("C", "W", "M")
            cat_ext[cat] |= extracted(val)
        for cat in cat_true:
            t, e = cat_true[cat], cat_ext[cat]
            c[cat][0 if t and e else 1 if e else 2 if t else 3] += 1
    return f, c


def ratios(f, c):
    out = {}
    for cat in f:
        C, W, U, N, M = f[cat]
        tp, fp, fn, tn = c.get(cat, np.zeros(4))
        n = tp + fp + fn + tn
        out[cat] = {
            "precision": C / (C + W + U) if C + W + U else np.nan,
            "recall": C / (C + W + M) if C + W + M else np.nan,
            "cat_precision": tp / (tp + fp) if tp + fp else np.nan,
            "cat_recall": tp / (tp + fn) if tp + fn else np.nan,
            "coverage_extracted": (tp + fp) / n if n else np.nan,
            "coverage_true": (tp + fn) / n if n else np.nan,
        }
    return out


def score(data):
    labels = final_labels(data)
    papers = sorted({k[0] for k in labels})
    f, c = metrics(labels, papers)
    point = ratios(f, c)
    rng = np.random.default_rng(SEED)
    boots = defaultdict(lambda: defaultdict(list))
    for _ in range(B):
        bf, bc = metrics(labels, list(rng.choice(papers, size=len(papers), replace=True)))
        for cat, d in ratios(bf, bc).items():
            for k, v in d.items():
                boots[cat][k].append(v)
    res = DIR / "results"
    res.mkdir(exist_ok=True)
    order = [cat for cat, _ in __import__("make_kit").CATEGORIES] + ["All fields"]
    rows = []
    for cat in order:
        if cat not in f:
            continue
        C, W, U, N, M = (int(x) for x in f[cat])
        r = {"category": cat, "papers": len(papers), "fields_judged": C + W + U + N + M,
             "correct": C, "wrong": W, "unsupported": U, "not_reported": N, "missed": M}
        for k, v in point[cat].items():
            lo, hi = np.nanpercentile(boots[cat][k], [2.5, 97.5]) if not np.isnan(v) else (np.nan, np.nan)
            r[k] = round(100 * v, 1) if not np.isnan(v) else ""
            r[k + "_ci"] = f"{100 * lo:.0f}-{100 * hi:.0f}" if not np.isnan(v) else ""
        rows.append(r)
    with open(res / "validation_by_category.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    md = ["| Category | Values extracted | Precision % (95% CI) | Recall % (95% CI) | Category call precision % | "
          "Category call recall % | Coverage extracted / judged % |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r['category']} | {r['correct'] + r['wrong'] + r['unsupported']} | {r['precision']} ({r['precision_ci']}) | "
                  f"{r['recall']} ({r['recall_ci']}) | {r['cat_precision']} | {r['cat_recall']} | "
                  f"{r['coverage_extracted']} / {r['coverage_true']} |")
    (res / "validation_by_category.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


def main():
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    ap = argparse.ArgumentParser()
    ap.add_argument("--adjudicate", action="store_true")
    a = ap.parse_args()
    data = {who: load(who) for who in ANNOTATORS}
    problems = [p for i, who in enumerate(ANNOTATORS) for p in check(who, data[who], data[ANNOTATORS[1 - i]])]
    hard = [p for p in problems if not p.endswith("(warning)")]
    for p in problems[:40]:
        print(p)
    if hard:
        raise SystemExit(f"{len(hard)} rows need fixing before scoring")
    adjudicate(data) if a.adjudicate else score(data)


if __name__ == "__main__":
    main()
