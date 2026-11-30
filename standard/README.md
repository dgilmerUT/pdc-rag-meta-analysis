# PDC minimum reporting standard (proposed, v0.1)

This is a proposed checklist of what a paper on polymer-derived ceramics should report so that its results can be compared with other work and used to train models. The **Required** items are the minimum set argued for in the paper (Section 7). The **Recommended** items cover the descriptors whose absence most limits cross-study comparison in the 1,763-paper corpus.

Each item maps to fields of the extraction schema (`prompt/extraction_prompt.txt`). That mapping lets `scripts/standard_audit.py` measure how much of the existing literature already meets the standard.

## Required

| ID | Item | Report as | State also |
|---|---|---|---|
| R1 | Precursor identity | polymer family and trade name, or a synthesis reference | supplier and lot or batch, if commercial |
| R2 | Molecular weight | Mn and Mw (g/mol) and dispersity Đ | method (GPC, MALDI, etc.), solvent and calibration standard |
| R3 | Crosslinking | method (thermal, UV, catalytic, chemical) and conditions (temperature, time, atmosphere, initiator or catalyst and loading) | a measure of extent with units (gel fraction, FTIR band conversion %, or another), or a statement that none was measured |
| R4 | Pyrolysis schedule | peak temperature (°C), heating rate (°C/min), hold time (min) | furnace type and cooling rate |
| R5 | Pyrolysis atmosphere | gas and flow rate, or vacuum level | purity |
| R6 | Ceramic yield | mass retained (wt%) at a stated temperature | whether it comes from TGA or bulk samples |
| R7 | Phase identity | XRD phases, or "X-ray amorphous", for each processing temperature reported | instrument and reference patterns |
| R8 | One mechanical property | hardness, modulus or strength with its value | test method and loading mode, specimen geometry, number of specimens, scatter (SD or CI) |

## Recommended

| ID | Item | Report as |
|---|---|---|
| A1 | Elemental composition of the ceramic | at% or wt% of Si, C, N, O (and H, B, other) with method (combustion analysis, XPS, EDS); free-carbon content where estimated |
| A2 | Bonding and functional groups | FTIR/NMR assignments for the precursor and after crosslinking (Si–H, Si–vinyl, N–H, etc.) |
| A3 | Backbone architecture | linear, branched, cyclic, hyperbranched or network, for the precursor as received |
| A4 | Microstructure | crystallite size (with method), grain size, porosity (open/closed, method) and density |
| A5 | Dimensional change | linear or volumetric shrinkage on conversion |
| A6 | Replication | number of batches and specimens behind each reported value |

## Files

| File | Contents |
|---|---|
| `pdc_report_template.json` | Fillable template, one entry per item, with `value`, `unit`, `method` and `notes`. |
| `pdc_report.schema.json` | JSON Schema (draft 2020-12) for a completed report. Required items must be present and non-empty. |
| `../scripts/check_report.py` | Checks a completed report and lists missing Required items. |
| `../scripts/standard_audit.py` | Measures how many papers in an extracted corpus report each Required item, and all of them together. |

## Mapping to the extraction schema (used by the audit)

| ID | Counts as reported when the extraction has |
|---|---|
| R1 | `polymer_type` or `polymer_name` |
| R2 | `molecular_weight.Mn_g_per_mol` or `Mw_g_per_mol` |
| R3 | `crosslink_density.crosslinking_method` |
| R4 | `thermal_pyrolysis.pyrolysis_temp_C`, `heating_rate_C_per_min` and `hold_time_min` (all three) |
| R5 | `thermal_pyrolysis.pyrolysis_atmosphere` |
| R6 | `thermal_pyrolysis.ceramic_yield_pct` |
| R7 | `conformation_crystallinity.xrd_phases_identified`, or `crystallinity_state` |
| R8 | `mechanical_properties.hardness_GPa`, `modulus_GPa` or `strength_MPa` |

The audit can't see the "State also" details (calibration standards, specimen counts), so it gives an upper bound on how many papers meet the standard in full.
