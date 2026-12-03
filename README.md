# Document Parser

Local PDF-to-JSON extraction and a reproducible 60-document synthetic benchmark. No API keys or cloud inference. The citation checker and localhost demo verify extracted numbers against the source PDF.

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

## Citation checker

The checker uses the original PDF and a version 1.0 parser result. It checks each submitted amount and quantity against the cited location, associates the evidence with a label or table row, and reconciles the document with decimal arithmetic. The checker rebuilds observations from PDF characters and rendered pixels. Parser page text, raw text, OCR confidence, and benchmark answers cannot establish verification.

```sh
docparse check outputs/dataset/invoice-001.pdf outputs/parser-results/invoice-001.json --output work/check
docparse serve --host 127.0.0.1 --port 8000
docparse check-benchmark --output outputs/checker-reports
```

Open [the local demo](http://127.0.0.1:8000). Select a sample and a planted error, or upload a PDF with its matching JSON. For a quick demonstration, choose `invoice-001` and **Change amounts while preserving arithmetic**. Both modified amounts fail their citations even though the submitted equations reconcile.

`check` writes JSON, standalone HTML, page images, and evidence crops. Exit codes are 0 (pass), 1 (fail), 2 (needs review), and 3 (processing error). A hash mismatch stops the run. A bad individual citation is reported and the checker continues with the other fields. The report schema and benchmark are in `outputs/checker-reports/`.

### Reports and HTTP API

- **Verified** means the printed number, currency when applicable, and source label or row support the claim. For supported documents, the checker also requires completeness and passing equations for the overall pass.
- **Failure** indicates a definite discrepancy. An equation is marked as a source inconsistency only when its operands and the source rows are verified. An equation may reconcile even when its inputs fail their citations.
- **Needs review** preserves uncertainty about layout, currency, number formatting, OCR, missing values, or unsupported evidence. Results for degraded scans are especially likely to require review.

`GET /api/documents` lists samples. `GET /api/documents/{id}/scenarios` lists applicable mutations. Submit multipart form data to `POST /api/jobs` with `document_id` and `scenario`, or `pdf` and `claims` for uploads. Poll `GET /api/jobs/{id}` for status, then fetch `/api/jobs/{id}/report.json` or `report.html`. Check artifacts and uploaded documents are stored locally under `work/checker-runs/`; job status is held in memory until the server restarts.

The supported profile is the existing English invoice, statement, and services-contract layouts. The checker requires at least 90% containment after a two-point allowance and flags boxes larger than four times the observed number. Whole-page OCR corroborates native PDF text. Scans also use two Tesseract segmentation modes on enlarged citation crops; the same OCR engine can repeat a mistake. Rotated crop coordinates are supported, while reading upside-down or sideways layouts may require review. The checker uses the displayed decimal convention, supported currencies and round-half-up at the currency precision. It cannot certify arbitrary layouts, reconstruct split numbers, or infer missing tax or discount operands.

Run the automated and browser checks with the demo running for the browser command:

```sh
pip install -e '.[test]'
pytest -q
python -m playwright install chromium
python scripts/checker_browser_smoke.py
```
