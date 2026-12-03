# Extraction benchmark

All expected values are the denominator; missing and ambiguous values count as incorrect. Rows match by reading-order IDs. Field precision measures field identification, not correct values. Bounding-box IoU is conditional on extracted fields.

| Group | Documents | Numerical accuracy | Field recall | Cell accuracy | Mean box IoU |
|---|---:|---:|---:|---:|---:|
| all | 60 | 89.2% | 89.3% | 89.0% | 0.713 |
| native | 36 | 100.0% | 100.0% | 100.0% | 0.673 |
| development | 44 | 88.9% | 89.3% | 88.5% | 0.710 |
| invoice | 30 | 89.7% | 89.9% | 89.8% | 0.703 |
| development/native | 27 | 100.0% | 100.0% | 100.0% | 0.673 |
| clean_scan | 12 | 99.4% | 100.0% | 99.6% | 0.798 |
| development/clean_scan | 9 | 99.3% | 100.0% | 99.5% | 0.788 |
| degraded_scan | 12 | 44.7% | 43.9% | 42.6% | 0.784 |
| development/degraded_scan | 8 | 32.1% | 35.8% | 31.2% | 0.803 |
| held_out | 16 | 90.2% | 89.3% | 90.7% | 0.725 |
| held_out/degraded_scan | 4 | 67.9% | 60.1% | 65.4% | 0.760 |
| held_out/native | 9 | 100.0% | 100.0% | 100.0% | 0.673 |
| held_out/clean_scan | 3 | 100.0% | 100.0% | 100.0% | 0.836 |
| statement | 20 | 88.0% | 88.2% | 87.8% | 0.731 |
| contract | 10 | 90.0% | 90.0% | 90.0% | 0.714 |

Targets: native ≥95%, clean scans ≥85%. Degraded scans are stress cases.

Limitations: bounded English label vocabulary; EUR implies decimal comma; rotated raster pages are not automatically deskewed; arbitrary clauses remain full text. No production-generalization claim.
