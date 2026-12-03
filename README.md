# Document Parser

Local PDF-to-JSON extraction and a reproducible 60-document synthetic benchmark. No API keys or cloud inference. The independent verification checker and localhost UI are the next phase.

## Setup

Python 3.11+ and Tesseract with English data are required. Poppler is used for visual QA.

```sh
brew install tesseract poppler
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.lock.txt
pip install -e .
```

## Run

```sh
docparse parse outputs/dataset/invoice-001.pdf --output work/example.json
docparse batch outputs/dataset --output outputs/parser-results
docparse generate
docparse schema
docparse benchmark
pytest -q
```

`generate` overwrites the deterministic fixture dataset and private answers. Run commands from the repository root. `parse` and `batch` accept PDFs from any directory and never import the generator or benchmark. Batch results include per-file status and a summary.

## Outputs

- `outputs/dataset/`: 30 invoices, 20 statements, 10 contracts; public manifest.
- `outputs/ground-truth/`: rendering-derived answers; benchmark runner only. These are private to the evaluation process, not secret from repository readers.
- `outputs/parser-results/`: extracted document envelopes, tables, values and full positioned page text.
- `outputs/schema.json`: Pydantic-generated JSON Schema.
- `outputs/reports/`: benchmark, reference provenance and visual QA.

Money is a decimal string. Pages are 1-based. Bounding boxes are normalized top-left coordinates on the visible page. Missing/ambiguous values are null with status; successful values retain raw text, evidence and source method. Table IDs and row IDs distinguish repeated numbers. OCR confidence is engine metadata, not a probability. No numerical correction using totals is performed.

## Evaluation boundaries

The manifest marks 44 development documents and 16 held-out-layout documents. A preliminary full-corpus run was inspected during development, so this split is **not a blind generalization test**. The final report records the frozen parser source hash. Use fresh externally authored templates for a genuinely blind assessment.

Templates are reference-informed synthetic business forms, not reproductions or certified jurisdiction-compliant invoices. Layout variation includes accents, margins, wording and an invoice column reorder; this is a bounded baseline rather than a broad sample of real-world design diversity. USD fixtures use non-taxable services; GBP/EUR/JPY fixtures use explicit illustrative tax rates. All names, registrations and addresses are fictional.

Known limitations: English labels; EUR decimal-comma assumption; no arbitrary-clause structuring; no scan deskew/orientation repair; OCR can produce plausible wrong numbers; unrecognized fields can be omitted without a warning. A `complete` result means supported required fields and a table were extracted, not independently verified. Full text preserves unsupported material. Ground-truth boxes reflect font metrics and differ from OCR ink boxes. Evaluation uses row-order alignment, which penalizes downstream shifts after missing rows.

Never treat this parser as the future checker: confidence, numerical correctness and source-document consistency require independent verification.

## Reference and visual QA reproduction

`python scripts/build_provenance.py` writes source attribution per template family. After generation, `python scripts/render_review.py` uses Poppler to render every clean original and produces review contact sheets under `work/`. Scan images are derived from these originals with exact 180-degree ground-truth transformations where applicable.
