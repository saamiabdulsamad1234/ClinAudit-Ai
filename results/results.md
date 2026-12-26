| split | backend | precision | recall | F1 | FP rate | category acc. | ms/note |
|---|---|---|---|---|---|---|---|
| dev | lexical-baseline | 1.000 | 0.233 | 0.378 | 0.000 | 1.000 | 2.66 |
| dev | rules | 1.000 | 1.000 | 1.000 | 0.000 | 1.000 | 2.65 |
| test | lexical-baseline | 0.851 | 0.329 | 0.474 | 0.008 | 0.932 | 2.63 |
| test | rules | 0.759 | 0.996 | 0.862 | 0.045 | 0.991 | 2.6 |

Confusion matrix (sentences; positive = has an injected error):

| split | backend | errors flagged (TP) | errors missed (FN) | faithful flagged (FP) | faithful passed (TN) |
|---|---|---|---|---|---|
| dev | lexical-baseline | 51 | 168 | 0 | 1578 |
| dev | rules | 219 | 0 | 0 | 1578 |
| test | lexical-baseline | 74 | 151 | 13 | 1572 |
| test | rules | 224 | 1 | 71 | 1514 |

Recall by error type:

| split | backend | certainty | demographic | dose | fabricated_event | fabricated_finding | fabricated_med | laterality | med_status | negation | numeric |
|---|---|---|---|---|---|---|---|---|---|---|---|
| dev | lexical-baseline | 0.00 | 0.00 | 0.00 | 1.00 | 0.89 | 0.33 | 0.00 | 0.00 | 0.00 | 0.00 |
| dev | rules | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| test | lexical-baseline | 0.00 | 0.00 | 0.00 | 0.97 | 1.00 | 0.33 | 0.50 | 0.00 | 0.00 | 0.02 |
| test | rules | 1.00 | 1.00 | 1.00 | 0.97 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
