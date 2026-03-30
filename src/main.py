import os
import sys
import time

# Standardize path for both local dev and AWS App Runner
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from langchain_core.messages import HumanMessage
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

# Import after path setup
from agents.graph import app as agent_graph
from workflows.state import AgentState

# Prometheus metrics (optional — won't crash if prometheus_client not installed)
try:
    from utils.metrics import AGENT_LOOP_LATENCY, AUDIT_FAITHFULNESS_SCORE, HALLUCINATION_COUNT
    METRICS_ENABLED = True
except Exception:
    METRICS_ENABLED = False

app = FastAPI(
    title="FactGuard AI — ClinAudit API",
    description="Agentic healthcare claim verification: Medical Veto + Financial Veto + AI NLI",
    version="1.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health_check():
    """AWS App Runner / Docker health check."""
    return {
        "status": "healthy",
        "version": "1.2.0",
        "database_connected": os.getenv("QDRANT_URL") is not None,
        "openai_configured": os.getenv("OPENAI_API_KEY") is not None,
        "tavily_configured": os.getenv("TAVILY_API_KEY") is not None,
    }


@app.get("/")
async def root():
    return {"message": "ClinAudit AI Agent is Live", "docs": "/docs"}


@app.post("/analyze")
async def analyze_claim(request: Request):
    """
    Run the FactGuard multi-agent pipeline on a medical claim.

    Body:
        { "claim_text": "Patient creatinine is 4.2. Order CT with contrast dye." }

    Returns:
        {
          "status": "MEDICAL VETO" | "FINANCIAL VETO" | "PASS",
          "reason": "<explanation>",
          "faithfulness_score": 0.0–1.0,
          "verdict": "PASS" | "FAIL",
          "structured_data": { "intervention": "...", "creatinine": 0.0, ... }
        }
    """
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid JSON body"}, status_code=400)

    claim_text = body.get("claim_text", "").strip()
    if not claim_text:
        return JSONResponse({"error": "claim_text is required"}, status_code=422)

    start = time.time()
    try:
        result = await agent_graph.ainvoke({
            "messages": [HumanMessage(content=claim_text)],
            "retry_count": 0,
        })
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)

    elapsed = time.time() - start
    audit = result.get("audit_result", {})
    faithfulness = audit.get("faithfulness_score", 0.0)

    # Record Prometheus metrics if available
    if METRICS_ENABLED:
        try:
            AGENT_LOOP_LATENCY.observe(elapsed)
            AUDIT_FAITHFULNESS_SCORE.labels(claim_type="general").set(faithfulness)
            if faithfulness < 0.7:
                HALLUCINATION_COUNT.inc()
        except Exception:
            pass

    return {
        "status": audit.get("status", result.get("audit_status", "UNKNOWN")),
        "reason": audit.get("reason", ""),
        "verdict": audit.get("verdict", "UNKNOWN"),
        "faithfulness_score": faithfulness,
        "structured_data": audit.get("structured_data", {}),
        "latency_seconds": round(elapsed, 3),
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001, reload=True)
