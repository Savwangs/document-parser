# Format verification

Reviewed 60 documents / 77 clean-original pages using Poppler-rendered contact sheets. Reviewed the final raster variants and revised continuation pages in a second 41-page contact-sheet pass.

Found and corrected: continuation table shading overlapped the continuation label. Moved continuation table headers down 15 points and regenerated documents, ground truth, extraction outputs and benchmarks. Final review found no unintended clipping, overlapping columns, or broken pagination. Degraded cases intentionally have lower contrast, blur, JPEG artifacts and (for six documents) upside-down pages.

Invoice content includes parties, addresses, identifiers, dates, item descriptions, quantities, unit prices, discounts, tax and totals. Statements include account metadata, period, signed transactions, running balances and summaries. Contracts include scope, parties, fees, payment schedules, acceptance, confidentiality, termination and signature lines. See references.json for per-family source attribution and intentional departures.

These are original reference-informed synthetic forms in a shared house style, not exact replicas or jurisdiction-certified documents. Layout diversity is modest: accent/margin/label variants, one reordered invoice table, and milestone versus installment wording. Carry-forward summary rows and separate debit/credit sections are not included in this first corpus. All table continuation pages repeat their column headers.

All 60 source documents pass arithmetic invariants in the automated suite. Private answer coordinates are derived from rendering font metrics and transformed with raster rotation. Full clean originals remain reproducible under work/clean; only final PDFs are delivered in dataset/.
