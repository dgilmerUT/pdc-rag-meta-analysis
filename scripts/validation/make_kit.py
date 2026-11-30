"""Build the extraction-validation kit: a random sample of PDC-tier papers and one annotation
workbook per annotator, pre-filled with the extracted values and search hints.

Sampling frame: PDC-tier records that Crossref confirms as journal articles and whose PDF is on hand
(books, theses and reports are excluded so each paper can be read in one sitting).
The first N_OVERLAP sampled papers go to both annotators (agreement); the rest alternate.

Usage (from the project root):  python3 scripts/validation/make_kit.py
Output: outputs/validation/  (sample.csv, validation_<initials>.xlsx, pdfs/ - the PDFs stay local)
"""
import csv
import json
import random
import re
import shutil
from collections import defaultdict
from pathlib import Path

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

SEED = 20261130
N_PAPERS, N_OVERLAP = 30, 8
ANNOTATORS = ["DG", "RW"]
OUT = Path("outputs/validation")

# the schema fields, grouped into the eleven descriptor categories used in the paper
CATEGORIES = [
    ("Polymer identity", ["polymer_type", "polymer_name"]),
    ("Elemental composition", [f"elemental_composition.{k}" for k in
                               ("Si_atomic_pct", "C_atomic_pct", "N_atomic_pct", "O_atomic_pct", "H_atomic_pct", "other_elements")]),
    ("Bonding environment", [f"bonding_structure.{k}" for k in
                             ("Si_H_present", "Si_CH3_present", "N_H_present", "Si_N_present", "Si_O_present", "Si_C_present", "other_bonds")]),
    ("Functional groups", [f"functional_groups.{k}" for k in ("vinyl", "methyl", "amine", "hydride", "other")]),
    ("Thermal / pyrolysis", [f"thermal_pyrolysis.{k}" for k in
                             ("ceramic_yield_pct", "pyrolysis_temp_C", "pyrolysis_atmosphere", "heating_rate_C_per_min", "hold_time_min", "tga_notes")]),
    ("Crosslinking", [f"crosslink_density.{k}" for k in ("reported", "value", "crosslinking_method")]),
    ("Molecular weight", [f"molecular_weight.{k}" for k in ("Mn_g_per_mol", "Mw_g_per_mol", "PDI", "measurement_method")]),
    ("Backbone architecture", [f"backbone_architecture.{k}" for k in ("type", "description")]),
    ("Microstructural phase", [f"microstructural.{k}" for k in ("ceramic_phase", "phase_composition_notes", "grain_size_nm", "porosity_pct")]),
    ("Mechanical properties", [f"mechanical_properties.{k}" for k in ("hardness_GPa", "modulus_GPa", "strength_MPa", "other_mechanical")]),
    ("Crystallinity", [f"conformation_crystallinity.{k}" for k in ("crystallinity_state", "xrd_phases_identified", "crystallite_size_nm")]),
]

# search hints for fields the extraction left empty (the annotator still reads the paper)
HINTS = {
    "elemental_composition": r"at\.?\s?%|atomic\s*%|wt\.?\s?%|elemental\s+analysis|XPS|EDS|EDX|composition",
    "bonding_structure": r"Si[–-]H|Si[–-]CH|N[–-]H|Si[–-]N|Si[–-]O|Si[–-]C|FTIR|NMR|cm[-−]1",
    "functional_groups": r"vinyl|methyl|amine|hydride|Si[–-]H|allyl|phenyl",
    "thermal_pyrolysis.ceramic_yield_pct": r"ceramic\s+yield|mass\s+retention|residual\s+mass|weight\s+loss",
    "thermal_pyrolysis.pyrolysis_temp_C": r"pyroly\w+\s+(at|to)\s+\d|°C|℃",
    "thermal_pyrolysis.pyrolysis_atmosphere": r"argon|\bAr\b|nitrogen|\bN2\b|vacuum|ammonia|\bNH3\b|air",
    "thermal_pyrolysis.heating_rate_C_per_min": r"°C\s*/\s*min|K\s*/\s*min|heating\s+rate|℃/min",
    "thermal_pyrolysis.hold_time_min": r"held|dwell|hold|for\s+\d+\s*(h|min)",
    "thermal_pyrolysis.tga_notes": r"\bTGA\b|thermogravimetr",
    "crosslink_density": r"cross-?link|cur(e|ing)|gel",
    "molecular_weight": r"\bM[nw]\b|molecular\s+weight|molar\s+mass|g\s*/\s*mol|GPC|PDI|dispersity|polydispersity",
    "backbone_architecture": r"linear|branched|cyclic|network|hyperbranched|ladder|cage",
    "microstructural.ceramic_phase": r"SiOC|SiCN|SiBCN|SiC\b|Si3N4|Si₃N₄|phase",
    "microstructural.phase_composition_notes": r"free\s+carbon|phase\s+separation|composition",
    "microstructural.grain_size_nm": r"grain\s+size",
    "microstructural.porosity_pct": r"porosity|porous|density",
    "mechanical_properties.hardness_GPa": r"hardness|Vickers|nanoindent",
    "mechanical_properties.modulus_GPa": r"modulus|Young",
    "mechanical_properties.strength_MPa": r"strength|MPa",
    "mechanical_properties.other_mechanical": r"toughness|creep|MPa|GPa",
    "conformation_crystallinity.crystallinity_state": r"amorphous|crystalline|crystalliz",
    "conformation_crystallinity.xrd_phases_identified": r"XRD|diffraction|β-SiC|reflection",
    "conformation_crystallinity.crystallite_size_nm": r"crystallite\s+size|Scherrer",
    "polymer": r"poly\w*silazane|poly\w*siloxane|polycarbosilane|polyborosilazane|silsesquioxane|carbodiimide|Durazane|Ceraset|SMP-|HTT|PCS",
}


def clean(v):
    """Make a value safe for an Excel cell: lists/dicts as JSON, control characters removed."""
    if isinstance(v, (list, dict)):
        v = json.dumps(v, ensure_ascii=False)
    return ILLEGAL_CHARACTERS_RE.sub("", v) if isinstance(v, str) else v


def get(r, path):
    for k in path.split("."):
        r = r.get(k) if isinstance(r, dict) else None
    return r


def reported(v):
    if v is None or v is False:
        return False
    return not (isinstance(v, str) and v.strip().lower() in ("", "null", "none", "n/a", "not reported"))


def hint_rx(field):
    for key in (field, field.split(".")[0]):
        if key in HINTS:
            return HINTS[key]
    return HINTS["polymer"] if field.startswith("polymer") else None


def snippet(text, m, width=170):
    a, b = max(0, m.start() - width), min(len(text), m.end() + width)
    return ("…" if a else "") + text[a:b].replace("\n", " ") + ("…" if b < len(text) else "")


def evidence(chunks, value):
    """Up to two passages containing the extracted value (numbers in several spellings, text by key words)."""
    if isinstance(value, bool):
        return ""
    if isinstance(value, (int, float)):
        v = float(value)
        forms = {f"{v:g}", f"{v:.1f}", f"{v:,.0f}" if v >= 1000 else f"{v:g}"}
        rx = r"(?<![\d.])(" + "|".join(re.escape(f) for f in forms) + r")(?![\d])"
    else:
        words = [w for w in re.findall(r"[A-Za-z0-9₀-₉]{3,}", str(value)) if w.lower() not in
                 {"the", "and", "with", "for", "from", "was", "were", "not", "are", "this", "that"}][:4]
        if not words:
            return ""
        rx = r"\b(" + "|".join(re.escape(w) for w in words) + r")\b"
    out = []
    for c in chunks:
        m = re.search(rx, c, re.I)
        if m:
            out.append(snippet(c, m))
            if len(out) == 2:
                break
    return "  ||  ".join(out) if out else "(not found by text search; check the PDF)"


def hints(chunks, field):
    rx = hint_rx(field)
    if not rx:
        return ""
    out = []
    for c in chunks:
        m = re.search(rx, c, re.I)
        if m:
            out.append(snippet(c, m, 120))
            if len(out) == 2:
                break
    return "  ||  ".join(out)


def main():
    D = json.load(open("outputs/descriptors.json"))
    S = {r["source"]: r for r in csv.DictReader(open("outputs/sources.csv", encoding="utf-8"))}
    pdfs = defaultdict(list)
    for p in Path("data/raw").rglob("*.pdf"):
        if p.relative_to("data/raw").parts[0] != "_skipped":
            pdfs[p.stem].append(p)
    frame = sorted((r for r in D if (r.get("source_type") or "pdc") == "pdc"
                    and S[r["source"]]["type"] == "journal-article" and pdfs.get(r["source"])),
                   key=lambda r: r["source"])
    sample = random.Random(SEED).sample(frame, N_PAPERS)
    assign = {}
    for i, r in enumerate(sample):
        assign[r["source"]] = ANNOTATORS if i < N_OVERLAP else [ANNOTATORS[(i - N_OVERLAP) % 2]]

    chunks = defaultdict(list)
    want = {r["source"] for r in sample}
    for c in json.load(open("data/chunks.json")):
        if c["source"] in want:
            chunks[c["source"]].append(c["text"])

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "pdfs").mkdir(exist_ok=True)
    rows = []
    for i, r in enumerate(sample, 1):
        pid = f"P{i:02d}"
        src = r["source"]
        pdf = pdfs[src][0]
        dest = OUT / "pdfs" / f"{pid}.pdf"
        if not dest.exists():
            shutil.copy2(pdf, dest)
        rows.append({"paper_id": pid, "source": src, "doi": S[src]["doi"], "title": S[src]["title"],
                     "year": S[src]["year"], "annotators": "+".join(assign[src]), "pdf": f"pdfs/{pid}.pdf"})
    with open(OUT / "sample.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    json.dump({"seed": SEED, "frame_size": len(frame), "n_papers": N_PAPERS, "n_overlap": N_OVERLAP,
               "frame": "PDC tier, Crossref type journal-article, PDF on hand"},
              open(OUT / "sample_meta.json", "w"), indent=1)

    by_src = {r["source"]: r for r in sample}
    for who in ANNOTATORS:
        build_workbook(who, [x for x in rows if who in x["annotators"].split("+")], by_src, chunks)
    print(f"frame {len(frame)} papers; sampled {N_PAPERS} (seed {SEED}); "
          f"{sum(1 for x in rows if '+' in x['annotators'])} double-annotated; kit in {OUT}")


def build_workbook(who, papers, by_src, chunks):
    wb = Workbook()
    ins = wb.active
    ins.title = "Instructions"
    lines = [
        f"Extraction validation - annotator {who}",
        "",
        "Read each paper's full PDF (pdfs/P##.pdf) and judge every row for that paper on the 'Annotate' sheet.",
        "Do not discuss papers with the other annotator until both workbooks are finished.",
        "",
        "If the 'extracted_value' column has a value, choose one judgment:",
        "  C  correct      - the paper reports this value for this field (within rounding; a range reported as its midpoint counts)",
        "  W  wrong        - the paper reports this field, but with a different value, unit or sample condition; enter the right value",
        "  U  unsupported  - the paper does not report this field at all",
        "If 'extracted_value' is empty or FALSE, choose one judgment:",
        "  N  not reported - the paper does not report this field",
        "  M  missed       - the paper reports it; enter the value in 'paper_value'",
        "",
        "Rules: the paper is the PDF as given (main text, tables, figure captions; ignore separate supplementary files).",
        "For papers with several samples or conditions, a value is correct if it matches any condition the paper reports;",
        "for an empty field, M means the paper reports it for at least one condition.",
        "Booleans (bond and group presence): TRUE is correct if the paper shows the bond or group (spectra, structure or text).",
        "Free-text fields (descriptions, notes): C if what is written is supported by the paper, U if not.",
        "'evidence' and 'hints' are text-search aids taken from the parsed paper. They can be wrong or incomplete;",
        "always judge from the PDF. Use 'comment' for anything uncertain; it is read during adjudication.",
        "",
        "Full protocol: PROTOCOL.md in this folder.",
    ]
    for i, t in enumerate(lines, 1):
        ins.cell(i, 1, t)
    ins["A1"].font = Font(bold=True, size=13)
    ins.column_dimensions["A"].width = 130

    pp = wb.create_sheet("Papers")
    pp.append(["paper_id", "pdf", "doi", "title", "year", "minutes_spent"])
    for x in papers:
        pp.append([clean(c) for c in (x["paper_id"], x["pdf"], x["doi"], x["title"] or x["source"], x["year"], None)])
    for col, wdt in zip("ABCDEF", (9, 14, 34, 90, 7, 14)):
        pp.column_dimensions[col].width = wdt
    pp.freeze_panes = "A2"

    ws = wb.create_sheet("Annotate")
    head = ["paper_id", "category", "field", "extracted_value", "judgment", "paper_value", "comment", "evidence", "hints"]
    ws.append(head)
    for x in papers:
        rec, ch = by_src[x["source"]], chunks[x["source"]]
        for cat, fields in CATEGORIES:
            # keys the model added inside a category also count toward the paper's coverage statistic
            group = fields[0].split(".")[0] if "." in fields[0] else None
            extra = [f"{group}.{k}" for k in (rec.get(group) or {}) if f"{group}.{k}" not in fields] if group else []
            for fld in fields + extra:
                v = get(rec, fld)
                has = reported(v)
                shown = "" if v is None else ("TRUE" if v is True else "FALSE" if v is False else v)
                ws.append([clean(c) for c in (x["paper_id"], cat, fld, shown, None, None, None,
                           evidence(ch, v) if has else "", "" if has else hints(ch, fld))])
    dv = DataValidation(type="list", formula1='"C,W,U,N,M"', allow_blank=True,
                        error="Use C, W, U (value extracted) or N, M (empty)", showErrorMessage=True)
    ws.add_data_validation(dv)
    dv.add(f"E2:E{ws.max_row}")
    fill = PatternFill("solid", fgColor="FFF2CC")
    for row in ws.iter_rows(min_row=2, min_col=5, max_col=7):
        for c in row:
            c.fill = fill
    for col, wdt in zip("ABCDEFGHI", (8, 20, 40, 34, 9, 22, 30, 70, 60)):
        ws.column_dimensions[col].width = wdt
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    for c in ws[1]:
        c.font = Font(bold=True)
    ws.freeze_panes = "E2"
    ws.auto_filter.ref = f"A1:I{ws.max_row}"
    wb.active = wb.sheetnames.index("Annotate")
    wb.save(OUT / f"validation_{who}.xlsx")


if __name__ == "__main__":
    main()
