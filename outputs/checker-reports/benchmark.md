# Citation checker benchmark

Controls use private answer boxes. The actual-parser track uses the 60 existing results. Both tracks supply only PDF and parser JSON to the checker. These are development fixtures.

| Group | Pass | Fail | Review | Error | Expected failure code | Incorrect pass |
|---|---:|---:|---:|---:|---:|---:|
| control/native | 36 | 0 | 0 | 0 | 0 | 0 |
| control/clean_scan | 6 | 0 | 6 | 0 | 0 | 0 |
| control/degraded_scan | 4 | 0 | 8 | 0 | 0 | 0 |
| changed_digit | 0 | 1 | 0 | 0 | 1 | 0 |
| shifted_decimal | 0 | 1 | 0 | 0 | 1 | 0 |
| dropped_sign | 0 | 1 | 0 | 0 | 1 | 0 |
| wrong_currency | 0 | 1 | 0 | 0 | 1 | 0 |
| wrong_page | 0 | 1 | 0 | 0 | 1 | 0 |
| shifted_box | 0 | 1 | 0 | 0 | 1 | 0 |
| oversized_box | 0 | 1 | 0 | 0 | 1 | 0 |
| out_of_bounds | 0 | 1 | 0 | 0 | 1 | 0 |
| repeated_amount | 0 | 1 | 0 | 0 | 1 | 0 |
| swapped_totals | 0 | 1 | 0 | 0 | 1 | 0 |
| omitted_row | 0 | 1 | 0 | 0 | 1 | 0 |
| duplicated_row | 0 | 1 | 0 | 0 | 1 | 0 |
| duplicate_identifier | 0 | 1 | 0 | 0 | 1 | 0 |
| wrong_hash | 0 | 1 | 0 | 0 | 1 | 0 |
| balanced_change | 0 | 1 | 0 | 0 | 1 | 0 |
| source_inconsistency | 0 | 1 | 0 | 0 | 1 | 0 |
| actual/native | 36 | 0 | 0 | 0 | 0 | 0 |
| actual/clean_scan | 0 | 4 | 8 | 0 | 0 | 0 |
| actual/degraded_scan | 0 | 2 | 10 | 0 | 0 | 0 |

Definite expected findings: 16/16.
Native control false failures: 0/36.
Observed rectangles reported: 5947/6210 citations.
Original outputs and controls with correct page and box IoU ≥ 0.5: 4336/4679 citations.
Median checker wall time with four concurrent workers: 1.25 seconds.
Review is abstention. Localization counts observed rectangles, including mismatched values.
