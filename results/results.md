| split | backend | precision | recall | F1 | FP rate | category acc. | ms/note |
|---|---|---|---|---|---|---|---|
| dev | lexical-baseline | 1.000 | 0.324 | 0.490 | 0.000 | 1.000 | 2.45 |
| dev | rules | 1.000 | 1.000 | 1.000 | 0.000 | 1.000 | 3.23 |
| test | lexical-baseline | 0.311 | 0.351 | 0.330 | 0.110 | 0.873 | 2.33 |
| test | rules | 0.490 | 0.996 | 0.657 | 0.147 | 0.991 | 2.29 |

Recall by error type:

| split | backend | certainty | demographic | dose | fabricated_event | fabricated_finding | fabricated_med | laterality | med_status | negation | numeric |
|---|---|---|---|---|---|---|---|---|---|---|---|
| dev | lexical-baseline | 0.00 | 0.00 | 0.00 | 1.00 | 0.89 | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| dev | rules | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| test | lexical-baseline | 0.00 | 0.00 | 0.00 | 0.97 | 1.00 | 0.33 | 0.50 | 0.00 | 0.00 | 0.14 |
| test | rules | 1.00 | 1.00 | 1.00 | 0.97 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
