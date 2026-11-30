# Extraction validation protocol

This protocol checks the descriptors that the language model extracted from each paper against the paper itself. It gives precision and recall for each of the eleven descriptor categories. It also measures how often the model's "this category is reported" call is right, because that call drives every coverage statistic in the paper.

## Sample

- **Sampling frame:** PDC-tier records that Crossref confirms as journal articles and whose PDF is on hand. That is 1,006 of the 1,327 PDC-tier papers. Books, theses, reports and conference papers are left out so that each paper can be read in one sitting.
- **Draw:** 30 papers, chosen by simple random sampling with seed 20261130 (`scripts/validation/make_kit.py`). The list is in `sample.csv`.
- **Annotators:** the two authors, DG and RW. The first 8 sampled papers (P01–P08) are annotated by both of them, to measure agreement. The other 22 papers alternate between DG and RW. Each annotator judges 19 papers.
- **Independence:** annotators work independently and don't discuss any paper until both workbooks are complete.

## What is judged

Each paper has 46 rows, one for every schema field in the eleven categories. Free-text fields the model added inside a category, if any, get rows too, because they count toward coverage. The overall `notes` field is not judged.

The annotator reads the full PDF: main text, tables and figure captions. Separate supplementary files aren't included, because the pipeline never saw them. Each row then gets one label:

| Extraction | Label | Meaning |
|---|---|---|
| value present | **C** correct | The paper reports this value for this field. Rounding counts as correct, and so does a range reported as its midpoint (the prompt's rule). |
| value present | **W** wrong | The paper reports this field, but with a different value, unit or sample condition. The annotator records the paper's value. |
| value present | **U** unsupported | The paper doesn't report this field at all. |
| empty or FALSE | **N** not reported | The paper doesn't report this field. |
| empty or FALSE | **M** missed | The paper reports this field. The annotator records the value. |

Rules for particular cases:

- **Several samples or conditions.** The pipeline keeps one record per paper. A value counts as correct if it matches any condition the paper reports. An empty field counts as missed if the paper reports it for any condition.
- **Bond and group presence (booleans).** TRUE is correct if the paper shows the bond or group, through spectra, a structure drawing or the text. FALSE is treated like an empty field, as it is in the coverage statistics.
- **Free-text fields** (descriptions, TGA notes, phase notes). They're correct if what is written is supported by the paper, and unsupported if it isn't.
- **Workbook aids.** The `evidence` column shows passages containing the extracted value. The `hints` column shows passages that may hold a value the model missed. Both come from searching the parsed text and can be wrong or incomplete. Judgments are always made from the PDF.

## Agreement and adjudication

On the eight double-annotated papers, `score.py --adjudicate` reports:
- percent agreement and Cohen's κ for the field labels
- percent agreement and Cohen's κ for the category-reported call

It also lists every disagreement in `adjudication.xlsx`. The two annotators settle each one together by checking the PDF again, and record the final label. These agreement figures are computed before adjudication.

## Measures

For each category, and for all fields together:

- **Precision** = C / (C + W + U): the share of extracted values that are correct.
- **Recall** = C / (C + W + M): the share of the values the paper reports that were extracted correctly.
- **Category-call precision and recall.** A category counts as *extracted* if any of its fields has a value; this is the rule used for coverage in the paper. It counts as *reported* if any of its fields is labelled C, W or M. Comparing the two gives the precision and recall of the coverage call itself.
- **Coverage in the sample**, as extracted and as judged. The difference between them estimates the bias in the corpus coverage percentages.

95% confidence intervals come from 5,000 bootstrap resamples of papers, because fields within one paper aren't independent.

## Files

| File | Contents |
|---|---|
| `sample.csv`, `sample_meta.json` | The sampled papers, the seed and the sampling frame. |
| `validation_DG.xlsx`, `validation_RW.xlsx` | The annotation workbooks. |
| `adjudication.xlsx` | Disagreements and their final labels. |
| `agreement.json` | Agreement statistics. |
| `results/validation_by_category.csv` and `.md` | Precision, recall, category-call accuracy and coverage, with CIs. |
| `pdfs/` | The sampled papers. They are copyrighted, so they are not deposited. |
