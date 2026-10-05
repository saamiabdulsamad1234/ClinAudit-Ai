# Real-language check: ACI-Bench

**Data.** ACI-Bench (Yim et al., *Scientific Data* 2023, CC BY 4.0): 207 doctor–patient conversations, each with a clinician-written visit note. The conversation is the source; the clinician note is audited against it. Reproduce with `clinaudit aci --download --sample 40`.

**Why this measures false alarms.** Clinician notes are written from the conversation, so most of their sentences should pass. Every flag is either a false alarm or a note detail that really is not in the transcript.

## Flag rate on clinician notes (rules backend, v2.0.0, unchanged)

| split | notes | sentences | flagged | flagged as contradicted |
|---|---|---|---|---|
| dev (train) | 67 | 2,695 | 29.8% | 2.6% |
| held-out (valid + 3 test sets) | 140 | 5,711 | 30.6% | 2.8% |

On the synthetic test set the false-positive rate was 14.7%. Real conversational language roughly doubles it.

## What the flags actually are

A random sample of 40 flags from the dev split was checked by hand against the full transcript (one reviewer, not a clinician; labels in `aci_bench_adjudication.jsonl`):

| verdict | count |
|---|---|
| false alarm (the note is supported by the transcript) | 30 (75%) |
| correct flag (the detail is not in the transcript) | 8 (20%) |
| uncertain | 2 |

Of the 8 correct flags, 4 were clinical content never discussed (e.g. "Denies weight loss", "Endorses palpitations"), 2 were age/name pulled from the chart, and 2 were boilerplate ("The patient understands and agrees with the plan").

Estimated true false-alarm rate on real notes: roughly 0.75 × 30% ≈ **22% of sentences**. Small sample: treat as ±7 points.

## Root causes of the 30 false alarms

| cause | count | example |
|---|---|---|
| paraphrase or retrieval miss | 15 | note "No JVD" vs "your neck exam has no jvd"; long turns ranked low by BM25 |
| spoken numbers and dates | 12 | "one sixty nine over seventy four", "seven. one", "twenty eighteen", "10-10 20-20" |
| question-and-answer negation | 2 | Doctor: "any redness or swelling?" Patient: "no" → note "Denies redness" flagged as a contradiction |
| unit spelled out | 1 | "80 milligrams" |

The question-and-answer problem is the most serious one because it produces **contradictions**, the high-severity label: across the whole dev split, 72 of 105 negation-conflict findings (a sentence can have several) trace back to the doctor's question rather than the answer. All 8 laterality and dose contradictions in the dev split also looked like false alarms on inspection (e.g. "bilateral breast incisions" vs a mention of one breast, or a left-ankle history vs a right-foot injury).

## What this means

- The fact checks that worked on synthetic data (numbers, negation) are exactly what break on transcripts, because conversations say numbers in words and negate by answering questions.
- At ~22% false alarms per sentence, a 40-sentence note gets about 9 false flags. Nobody would use that.
- Fixes, in order of impact: spoken-number normalization, question/answer-aware negation, sentence-level retrieval on long turns, then the NLI backend for paraphrase. Develop on train, report on the held-out splits only.
