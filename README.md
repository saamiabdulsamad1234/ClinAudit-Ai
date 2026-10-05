# ClinAudit

Checks an AI-generated clinical note against the source record, sentence by sentence, and flags what the record **contradicts** or **does not support**, with the source sentence that shows why.

```
$ clinaudit audit --source examples/source.txt --note examples/note.txt
ok SUPPORTED    72 yo F with cough and fever, found to have right lower lobe consolidation.
XX CONTRADICTED Creatinine 4.1 mg/dL on admission.
      - creatinine is 4.1 in the note but 0.9, 1.4 in the source.
        source: "Labs: WBC 15.2, creatinine 1.4 mg/dL (baseline 0.9), lactate 2.8."
XX CONTRADICTED She reports chest pain.
      - Note affirms 'chest pain' but the source negates it.
        source: "She denies chest pain or hemoptysis."
?? UNSUPPORTED  Pleural effusion was confirmed.
      - Note states 'Pleural effusion' as fact; the source only lists it as possible.
XX CONTRADICTED Metformin was continued.
      - Note says metformin is active; source says stopped.
XX CONTRADICTED Started on ceftriaxone 2 g daily and azithromycin 500 mg.
      - ceftriaxone dose is 2 g in the note but 1 g in the source.
ok SUPPORTED    HR 112 and SpO2 91% on room air.
```

> **Research prototype.** Flags are prompts for human review, not clinical decisions. Not validated on real clinical notes. Do not use for patient care.

## How it works

1. **Split** the note into claims (sentence/bullet/semicolon level; section headers skipped).
2. **Index** the source: sentences, BM25 over synonym-normalized tokens ("SOB" → dyspnea, "Lasix" → furosemide, "Cr" → creatinine), and the source's facts.
3. **Extract facts** from each claim and the source with a deterministic clinical extractor:
   lab/vital values with unit conversion (µmol/L → mg/dL, °F → °C), blood pressure, medication doses and held/active status,
   findings with negation and uncertainty scope ("denies fever, chills or cough **but** reports dyspnea"), laterality, age and sex.
4. **Verify** each claim:

| Code | Label | Example |
|---|---|---|
| `NUMERIC_MISMATCH` | contradicted | note creatinine 4.1, source 1.4 (rounding 2.31→2.3 allowed; 0.05→0.1 is not) |
| `DOSE_MISMATCH` | contradicted | ceftriaxone 2 g vs 1 g |
| `MED_STATUS_CONFLICT` | contradicted | "metformin continued" vs "metformin held" |
| `NEGATION_CONFLICT` | contradicted | "reports chest pain" vs "denies chest pain" |
| `LATERALITY_CONFLICT` | contradicted | left vs right lower lobe |
| `DEMOGRAPHIC_MISMATCH` | contradicted | age or sex differs |
| `CERTAINTY_INFLATION` | unsupported | "effusion confirmed" when the source says "possible effusion" |
| `MEDICATION/FINDING/MEASUREMENT_NOT_IN_SOURCE` | unsupported | a drug, symptom or lab the record never mentions |
| `NUMBER_NOT_IN_SOURCE` | unsupported | "symptoms began 9 days ago" with no 9 in the record |
| `LOW_LEXICAL_SUPPORT` | unsupported | content with little grounding in the closest source sentences |

### Backends

| Backend | What it adds | Needs |
|---|---|---|
| `rules` (default) | everything above; deterministic, ~3 ms/note, no network | nothing |
| `nli` | a cross-encoder (`nli-deberta-v3-base`) that rescues paraphrases and catches contradictions outside the lexicon. Fact-level rule contradictions always win. | `pip install "clinaudit[nli]"` |
| `llm` | an LLM judge over any OpenAI-compatible endpoint; same precedence; falls back to rules if the call fails | `CLINAUDIT_LLM_API_KEY` |

The `llm` backend sends text to a third party. Do not use it with real patient data unless the endpoint is covered by your BAA and your data use agreement (MIMIC/PhysioNet data may not be sent to most hosted LLM APIs).

## Results

Synthetic benchmark in `data/eval/` (`clinaudit generate` reproduces it exactly): 150 cases per split, ~1,800 sentences each, ~12% containing one injected error of ten types.

- **dev** uses one phrasing style and was used while building the rules.
- **test** uses different wording (abbreviations, brand names, hedges like "remains on the differential") and was run once after the rules were frozen.

| split | backend | precision | recall | F1 | false-positive rate |
|---|---|---|---|---|---|
| dev | lexical-overlap baseline | 1.000 | 0.324 | 0.490 | 0.000 |
| dev | rules | 1.000 | 1.000 | 1.000 | 0.000 |
| **test** | lexical-overlap baseline | 0.311 | 0.351 | 0.330 | 0.110 |
| **test** | **rules** | **0.490** | **0.996** | **0.657** | **0.147** |

How to read this:

- **The dev score is overfit and means nothing on its own.** The test row is the honest number.
- **Recall holds up.** On new phrasing the rules still caught 224 of 225 injected errors, including every numeric, dose, negation, laterality and medication-status error. A lexical-overlap baseline catches 35%.
- **Precision does not.** About half of all flags on the test split are false alarms, and 84% of error-free notes get at least one. Almost all come from two places: `LOW_LEXICAL_SUPPORT` firing on faithful paraphrases ("Admission Cr came back at 1.2", "Working diagnosis: cellulitis"), and hedges the lexicon does not know ("X remains on the differential" read as certainty inflation). That paraphrase gap is exactly what the `nli` backend is meant to close; run `clinaudit eval --backends rules nli` to measure it.
- **The benchmark is synthetic and written by the same author as the rules.** It is a regression test, not evidence of real-world accuracy. Real validation needs clinician-labeled notes.

### Real clinical language (ACI-Bench)

The synthetic numbers above overstate real performance. On 207 clinician-written notes from [ACI-Bench](https://github.com/wyim/aci-bench), audited against the doctor–patient conversation they were written from, the rules backend flags **30% of sentences**. A hand check of 40 random flags found 75% were false alarms, mainly paraphrase (15), numbers spoken as words ("one sixty nine over seventy four", 12) and negation answered across turns ("any redness?" / "no", which wrongly produces *contradictions*). Estimated false-alarm rate: about 22% of sentences. Details and fix priorities: [`results/aci_bench.md`](results/aci_bench.md). Reproduce with `clinaudit aci --download`.

Per-type recall and timing: [`results/results.md`](results/results.md). CI re-runs the benchmark on every push and fails if dev F1, test recall or test precision regress.

## Quickstart

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

clinaudit audit --source examples/source.txt --note examples/note.txt   # CLI
clinaudit serve --port 8000                                             # API + UI at http://localhost:8000
pytest -q                                                               # 59 tests
clinaudit eval                                                          # benchmark
```

Docker:

```bash
docker compose up --build        # http://localhost:8000
```

## API

`POST /v1/audit`

```json
{ "source": "72-year-old woman. Creatinine 1.4 mg/dL. Denies chest pain.",
  "note": "72-year-old woman with creatinine of 4.1. She reports chest pain.",
  "backend": "rules" }
```

Pass `claims: [...]` instead of `note` to audit pre-split sentences. The response has a `summary` and, per claim, `label`, `reasons` (each with the conflicting source span and character offsets), top `evidence`, and `support_score`. Full schema at `/docs`.

| Endpoint | Purpose |
|---|---|
| `GET /health` | liveness |
| `GET /ready` | default backend loaded |
| `GET /metrics` | Prometheus: requests, claims by label, latency |
| `GET /` | browser UI |

Production settings (environment variables, see `.env.example`):

- `CLINAUDIT_API_KEYS='["..."]'` requires an `X-API-Key` header (constant-time compare).
- Input limits: `CLINAUDIT_MAX_SOURCE_CHARS`, `CLINAUDIT_MAX_NOTE_CHARS`, `CLINAUDIT_MAX_CLAIMS` (413 when exceeded).
- Logs are structured JSON with a request ID and never include note text unless `CLINAUDIT_LOG_TEXT=true`.
- The container runs as a non-root user with a read-only filesystem and a health check.

## Project layout

```
clinaudit/
  lexicon.py       clinical vocabulary: labs, drugs, findings, negation cues
  facts.py         deterministic fact extraction
  text.py          sentence splitting with offsets
  retrieval.py     source index: BM25 + source facts
  verifiers/       rules.py, nli.py, llm.py
  pipeline.py      Auditor: split -> retrieve -> verify -> summarize
  api.py, cli.py   HTTP API and command line
  eval/            benchmark generator and scorer
data/eval/         dev/test benchmark (synthetic, no patient data)
tests/             unit, API, backend and benchmark-regression tests
```

## Known limitations

- English only; vocabulary covers common inpatient labs, 36 drugs and 58 findings. Anything outside it is checked only by lexical support (or NLI/LLM).
- Claims are whole sentences, so one error flags the whole sentence; there is no sub-sentence span.
- No temporal reasoning: "creatinine 1.4" matches whether the source value is from admission or discharge.
- Negation detection is a NegEx-style heuristic and will miss some phrasings.

## Changes from v1

v1 (FactGuard) returned a veto from a hardcoded `creatinine > 1.5` rule, fell back to made-up evidence when the database failed, reported hardcoded "faithfulness" scores, and included Medicare policy data that could not be verified. All of that has been removed. The MIMIC vector store and its deployment code are gone: credentialed data does not belong in a public repo or a public database.

## License

See [LICENSE.md](LICENSE.md).
