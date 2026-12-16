# PDC RAG meta-analysis: code and data

Code and extracted data for:

> Gilmer D, Walker R. *Mapping the Polymer to Ceramic Design Space: A Retrieval-Augmented Meta-Analysis of Preceramic Polymer Architecture and Microstructural Evolution.* (journal and DOI to be added)

Preprint v1: ChemRxiv, doi:[10.26434/chemrxiv.15006390/v1](https://doi.org/10.26434/chemrxiv.15006390/v1) (949-paper corpus).
This repository covers the expanded, deduplicated 1,763-paper corpus used in the journal version.

## What is here

| Path | Contents |
|---|---|
| `outputs/descriptors.json` | The descriptor dataset: one record per paper (1,763), extracted by Claude from the paper text. This is the reference dataset for every statistic in the paper. |
| `outputs/descriptors.csv` | The same table flattened to one column per field. |
| `outputs/sources.csv` | Source list: the record key (`source`), tier and title of every paper, with the DOI and bibliographic details for 1,462 of the 1,763 (83%), so most of the corpus can be reassembled. See "Source list" below. |
| `prompt/extraction_prompt.txt` | The extraction schema and prompt, verbatim. |
| `outputs/dedup_2026-10-28/` | First deduplication round (shared chunk text): the records and files removed, the duplicate groups, and the pre-deduplication descriptor table (its first 949 records are the v1 preprint corpus). |
| `outputs/dedup_2026-11-16/` | Second round: 11 duplicate records found through shared DOIs, with the copy kept for each. |
| `outputs/manuscript_v2/` | Manuscript figures, `numbers.json` (every number quoted in the text), and `mech_by_method.json` (strength and hardness split by test method). |
| `data/chunk_counts.csv` | Number of text chunks per paper (the chunk text itself is not distributed). |
| `data/residual_duplicate_groups.json` | Record pairs that still share most of their chunk text after deduplication (reported in the paper). |
| `scripts/` | The pipeline: retrieval, PDF parsing, chunking, embedding, extraction, deduplication, search. |
| `scripts/analysis/` | Statistics (`stats_lib.py`) and figure generation (`make_figures.py`). |
| `scripts/coverage.py` | Reporting-coverage audit for any extraction schema (see "Reusing the pipeline"). |
| `standard/` | Proposed minimum reporting standard for PDC papers: checklist, fillable template, JSON Schema. |
| `scripts/standard_audit.py`, `scripts/check_report.py` | Audit a corpus against the standard; check a single completed report. |
| `outputs/validation/`, `scripts/validation/` | Extraction validation: protocol, sample, both annotators' labels (`annotations_DG.csv`, `annotations_RW.csv`), agreement, adjudication, the log of recoded labels (`recode_log.csv`) and results by category (`results/`). |

The full-text corpus (PDFs, parsed text, chunks and the vector index) is not included because the papers are under publisher copyright.

## Reproducing the statistics and figures

Needs Python 3.12 and only the light dependencies:

```bash
pip install -r requirements-analysis.txt
PYTHONPATH=scripts/analysis python3 scripts/analysis/make_figures.py
```

This rewrites `outputs/manuscript_v2/` from `outputs/descriptors.json`. The resulting `numbers.json` matches the deposited one exactly.

## Running the full pipeline

The full pipeline needs the papers themselves, assembled from `outputs/sources.csv`, plus `pip install -r requirements.txt` and an Anthropic API key in `ANTHROPIC_API_KEY`. Run the scripts from the repository root in this order:

1. `scripts/retrieve.py`: OpenAlex search and open-access download (set `UNPAYWALL_EMAIL`). Most of the corpus was collected by hand from Web of Science, Scopus and citation chaining, as described in the paper.
2. `scripts/parse_pdfs.py`: PDF to structured JSON with Docling, into `data/parsed/`. The tier comes from the folder a PDF sits in (`pdfs`, `conventional_ceramics`, `applications`, `alternative_routes`, ...).
3. `scripts/chunk.py`: 250-word chunks with a 50-word overlap, into `data/chunks.json`.
4. `scripts/ingest.py`: SciBERT (`allenai/scibert_scivocab_uncased`) embeddings into ChromaDB (`vector_store/chroma_db`).
5. `scripts/extract.py`: for each paper, the 40 highest-priority chunks (up to 60,000 characters) are sent to `claude-sonnet-4-6` with the prompt in `prompt/`; the JSON answers go to `outputs/descriptors.json`.
6. `scripts/dedup.py` (shared chunk text) and `scripts/remove_records.py` (a list of records, used for the DOI duplicates): remove records and log them so `scripts/undo_dedup.py` can restore them.
7. `scripts/analysis/make_figures.py`: statistics and figures.

`scripts/query.py` searches the vector index from the command line. `scripts/build_sources.py` builds `outputs/sources.csv`.

LLM extraction is not deterministic: re-running step 5 gives slightly different values. The deposited `descriptors.json` is the reference dataset.

## Reusing the pipeline on another literature

Nothing in the pipeline is specific to polymer-derived ceramics except the extraction prompt.

1. **Corpus.** Put the PDFs in `data/raw/<tier>/`. To label tiers, edit `SOURCE_TYPE_MAP` in `scripts/chunk.py` so it maps folder names to tier names.
2. **Parse, chunk and embed.** Run `scripts/parse_pdfs.py`, `scripts/chunk.py` and `scripts/ingest.py` (steps 2–4 above).
3. **Write the schema.** Copy `prompt/extraction_prompt.txt` and replace the JSON template with your own descriptors. Nested objects become categories and their keys become fields. Keep the instruction to return null for anything not clearly stated.
4. **Extract.** Run `python3 scripts/extract.py --prompt my_prompt.txt --out outputs/my_descriptors.json`. Options: `--model`, `--max-chunks`, `--max-chars`, `--db`, `--collection`.
5. **Audit reporting coverage.** Run `python3 scripts/coverage.py my_prompt.txt outputs/my_descriptors.json --out coverage/`. It writes category and field coverage by tier; with the paper's prompt and data it reproduces Table 3.
6. **Validate before trusting the numbers.** `scripts/validation/make_kit.py` draws a random sample and builds annotation workbooks. `scripts/validation/score.py` gives precision, recall, agreement and the accuracy of the category coverage call. Change `CATEGORIES` in `make_kit.py` to match your schema.

## Proposed reporting standard

`standard/README.md` lists 8 Required and 6 Recommended items for PDC papers, with units and what to state alongside each. Authors can fill in `standard/pdc_report_template.json` and check it with `python3 scripts/check_report.py my_report.json`. `scripts/standard_audit.py` measures how much of an extracted corpus already meets the standard; the result for this corpus is in `outputs/manuscript_v2/standard_audit.json`.

## Descriptor fields

Each record has these categories, with the sub-fields given in `prompt/extraction_prompt.txt`: `polymer_type`, `polymer_name`, `elemental_composition`, `bonding_structure`, `functional_groups`, `thermal_pyrolysis`, `crosslink_density`, `molecular_weight`, `backbone_architecture`, `microstructural`, `mechanical_properties`, `conformation_crystallinity`, `notes`, plus `source` (the record key) and `source_type` (tier; missing means `pdc`).

Tiers: `pdc` 1,327 papers, `conventional_ceramic` 343, `application` 86, `alternative_route` 7.

Two unpublished documents (research proposals) were in earlier versions of the corpus, including the v1 preprint, and were removed in the second round. They are withheld from every file here; in the round-one pre-deduplication table their records are replaced by empty placeholders, so v1-corpus comparison values recomputed from this repository differ slightly from the preprint.

A field counts as reported unless it is null, false or empty. The `notes` and free-text `description` fields are model-written summaries of the paper, not quotations.

Extraction accuracy was measured on a random sample of 30 PDC-tier journal articles annotated by the two authors, eight of them by both (`outputs/validation/`, protocol in `PROTOCOL.md`). Field-level precision was 95.8% (95% CI 94–97%) and recall 92.2% (88–95%); agreement before adjudication was κ = 0.87 for field labels and κ = 1.0 for category calls. Results by category are in `outputs/validation/results/validation_by_category.csv`. Values outside the sample have not been checked by hand.

The annotators' workbooks contained some labels entered on the wrong branch of the protocol (for example C, correct, for a field the model rightly left empty, where the protocol label is N). `scripts/validation/recode.py` recodes these to their equivalent and lists every change, with its rule or the authors' reason, in `recode_log.csv`; `adjudication.csv` gives the final label for every disagreement on the doubly annotated papers. The annotations CSVs hold every label as scored. The workbooks themselves are not distributed, because their evidence columns quote the papers.

## Source list

`outputs/sources.csv` columns: `source`, `tier`, `title_guess` (from the filename or title page), `doi`, `title`, `authors`, `year`, `container`, `type`, `match`, `title_similarity`, `doi_candidate`, `title_candidate`.

Every DOI in the `doi` column is a confirmed match. Unconfirmed guesses are kept apart in `doi_candidate` and `title_candidate`.

`match` says how the bibliographic data was found:
- `doi_in_text`: a DOI printed on the paper, confirmed on Crossref with a matching title.
- `title_search`: a Crossref title search with a close title match.
- `check`: a probable match, not confirmed; `doi` is blank and the guess is in `doi_candidate` / `title_candidate`.
- `manual`: entered by hand (books, theses, reports, patents).
- `none`: no match found. These are mostly books, theses, government reports and patents, which often have no DOI; `title_guess` still identifies the paper.

## Licenses

Code: MIT (`LICENSE`). Data and figures: CC BY 4.0 (`LICENSE-DATA.md`).

## Citation

See `CITATION.cff`, or cite the paper above and the Zenodo archive (doi to be added).
