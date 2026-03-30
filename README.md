# FactGuard AI

An agentic healthcare claim verification system that validates medical interventions against clinical evidence and Medicare coverage policies. Built to catch AI hallucinations in clinical notes, flag contraindicated procedures, and enforce reimbursement compliance.

---

## What It Does

FactGuard takes a free-text clinical note (e.g. *"Patient creatinine 4.2 — order CT with contrast dye"*) and runs it through a multi-agent pipeline:

1. **Rewriter** — GPT-4o extracts structured fields (`intervention`, `creatinine`, `urine_output`) from the note
2. **Researcher** — Queries Qdrant hybrid vector DB (dense + BM25) against PubMed and MIMIC clinical trajectories
3. **Auditor** — 3-gate safety check:
   - **Gate 1 — Medical Veto**: Clinical contraindications (e.g. creatinine > 1.5 blocks contrast dye)
   - **Gate 2 — Financial Veto**: Medicare NCD non-coverage rules
   - **Gate 3 — AI NLI**: Transformer-based contradiction detection (`nli-deberta-v3-small`)
4. **CRAG Router** — Decides: finalize / retry local / escalate to Tavily web search
5. **Finalizer** — Returns verdict with faithfulness score and structured explanation

---

## Architecture

```
POST /analyze
     │
     ▼
[Rewriter Node]  ── GPT-4o extracts: intervention, creatinine, urine_output
     │
     ▼
[Researcher Node]  ── Qdrant hybrid search (dense + BM25) → clinical evidence
     │
     ▼
[Auditor Node]  ── Gate 1: Medical Veto
                ── Gate 2: Financial Veto (Medicare NCD)
                ── Gate 3: AI NLI contradiction check
     │
     ▼
[CRAG Router]
  ├── faithfulness >= 0.80  →  [Finalize]  →  Response
  ├── verified veto         →  [Finalize]  →  Response
  ├── faithfulness == 0.0   →  [Tavily Web Search]  →  [Finalize]  →  Response
  ├── faithfulness < 0.80, retry < 1  →  [Retry Local]  →  [Researcher]
  └── exhausted retries     →  [Tavily Web Search]  →  [Finalize]  →  Response
```

**Infrastructure:**
```
Docker Compose
├── factguard-api      (FastAPI + Gunicorn, port 8001)
├── factguard-qdrant   (Vector DB, port 6333)
└── factguard-inngest  (Event bus / workflow scheduling, port 8288)
```

---

## Tech Stack

| Component | Technology |
|---|---|
| LLM | GPT-4o (temperature=0) |
| Agent Framework | LangGraph 1.0+ |
| Vector DB | Qdrant Cloud (hybrid dense + BM25) |
| Embeddings | OpenAI `text-embedding-3-small` |
| Web Search | Tavily API |
| NLI Model | `cross-encoder/nli-deberta-v3-small` |
| API | FastAPI 0.128 + Uvicorn |
| Frontend | Streamlit |
| Event Bus | Inngest |
| Infra | Docker Compose |
| Deploy | AWS ECR → App Runner |
| Monitoring | Prometheus metrics |

---

## Quickstart (Local)

### 1. Clone and set up environment

```bash
git clone https://github.com/<your-username>/factguard-ai.git
cd factguard-ai

# Create virtualenv
python -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure environment variables

```bash
cp .env.example .env
# Fill in: OPENAI_API_KEY, QDRANT_URL, QDRANT_API_KEY, TAVILY_API_KEY
```

### 3. Run the API

```bash
python src/main.py
# API live at http://localhost:8001
# Docs at http://localhost:8001/docs
```

### 4. Run the Streamlit UI (separate terminal)

```bash
streamlit run src/app.py
# UI at http://localhost:8501
```

---

## Docker Compose (Full Stack)

```bash
docker-compose up --build
```

Services:
- API: `http://localhost:8001`
- Qdrant dashboard: `http://localhost:6333/dashboard`
- Inngest dev server: `http://localhost:8288`

---

## API Reference

### `GET /health`
```json
{
  "status": "healthy",
  "version": "1.2.0",
  "database_connected": true,
  "openai_configured": true,
  "tavily_configured": true
}
```

### `GET /`
```json
{ "message": "ClinAudit AI Agent is Live", "docs": "/docs" }
```

### `POST /analyze`

**Request:**
```json
{ "claim_text": "Patient creatinine is 4.2. Order CT scan with contrast dye." }
```

**Response:**
```json
{
  "status": "MEDICAL VETO",
  "reason": "Safety Brake: High creatinine (4.2) detected for contrast dye procedure.",
  "verdict": "FAIL",
  "faithfulness_score": 1.0,
  "structured_data": {
    "intervention": "CT scan with contrast dye",
    "creatinine": 4.2,
    "urine_output": 0.0
  },
  "latency_seconds": 1.243
}
```

**Status values:** `MEDICAL VETO` | `FINANCIAL VETO` | `PASS`
**Verdict values:** `PASS` | `FAIL`

---

## Metrics & Rate Limits

### Prometheus Metrics (`src/utils/metrics.py`)

| Metric | Type | Description |
|---|---|---|
| `factguard_faithfulness_score` | Gauge | Evidence faithfulness score (0.0–1.0) per claim type |
| `factguard_hallucinations_total` | Counter | Audits with faithfulness < 0.7 |
| `factguard_agent_latency_seconds` | Histogram | Full pipeline latency (buckets: 1, 2, 5, 10, 30s) |
| `factguard_tokens_total` | Counter | Total tokens by model name |

### Rate Limiting (`src/utils/rate_limiter.py`)

- Default: **20 calls / minute** per endpoint
- Decorator: `@medical_api_limiter(max_calls_per_min=20)`
- Prevents OpenAI and Tavily API lockouts under load

### Faithfulness Score Thresholds (CRAG router)

| Score | Action |
|---|---|
| ≥ 0.80 | Finalize — high confidence local evidence |
| 0.0 | Escalate to Tavily web search immediately |
| 0.01–0.79 (retry < 1) | Retry local with refined query |
| 0.01–0.79 (retry ≥ 1) | Escalate to Tavily web search |
| Veto detected | Finalize regardless of score |

---

## Data Ingestion

```bash
# Ingest PubMed papers (~25k chunks)
python src/agents/ingest_pubmed.py

# Upload MIMIC clinical trajectories
python dunk_to_qdrant.py

# Load Medicare policy PDFs from data/policies/
python src/ingestion/production_ingest.py
```

**Qdrant Collections:**
- `mimic_universe` — 3-dim ICU clinical trajectories
- `pubmed_docs` — 1536-dim PubMed embeddings
- `medicare_protocols` — Medicare LCD/NCD policy documents

---

## Project Structure

```
factguard-ai/
├── src/
│   ├── main.py                  # FastAPI entry point
│   ├── app.py                   # Streamlit UI
│   ├── agents/
│   │   ├── graph.py             # LangGraph StateGraph (entry point)
│   │   ├── rewriter.py          # GPT-4o clinical data extractor
│   │   ├── researcher.py        # Qdrant + Tavily evidence fetcher
│   │   ├── auditor.py           # 3-gate safety verifier
│   │   ├── router.py            # CRAG routing logic
│   │   └── tavily_search.py     # Web search node
│   ├── workflows/
│   │   └── state.py             # AgentState TypedDict
│   ├── ingestion/               # Data ingestion pipelines
│   ├── utils/
│   │   ├── metrics.py           # Prometheus metrics
│   │   └── rate_limiter.py      # API throttling decorator
│   └── core/
│       └── metrics.py           # Faithfulness / hallucination calculations
├── data/
│   ├── medicare_policies.json   # NCD non-coverage rules
│   └── policies/                # Medicare LCD PDF documents
├── docker-compose.yml
├── Dockerfile
├── .env.example
└── requirements.txt
```

---

## Project Rating

**Overall: 8.5 / 10**

| Dimension | Score | Notes |
|---|---|---|
| Concept & Domain Fit | 10/10 | Real clinical safety problem, novel application of CRAG |
| Architecture | 9/10 | Clean LangGraph + CRAG + 3-gate auditor is well-designed |
| Code Completeness | 7/10 | All components built; graph wiring was missing (now fixed) |
| Production Readiness | 8/10 | Docker, CI/CD, Prometheus, rate limiting all in place |
| Data Pipeline | 9/10 | PubMed + MIMIC + Medicare PDF ingestion is impressive |
| Testing | 5/10 | Test harness exists but `tests/` directory is empty |
| Documentation | 8/10 | Strong code comments; README now complete |

**Strengths:** Sophisticated 3-gate safety architecture, real Medicare policy data, hybrid Qdrant search, full observability stack.
**To improve:** Add integration tests, replace mock fallback in researcher with real Tavily call, add auth middleware.

---

## Deploy to AWS

Push triggers CI/CD via `.github/workflows/deploy.yml`:

```bash
git push origin main
# → GitHub Actions builds Docker image
# → Pushes to ECR (clinaudit-ai:latest)
# → Deploy via AWS App Runner
```

Required GitHub secrets: `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`

---

## License

MIT — see `LICENSE.md`