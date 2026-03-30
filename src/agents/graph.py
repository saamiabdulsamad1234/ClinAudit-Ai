import os
import sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from langgraph.graph import StateGraph, END
from langchain_core.messages import HumanMessage

from src.agents.rewriter import RewriterAgent
from src.agents.researcher import ResearcherAgent
from src.agents.auditor import verify_safety
from src.agents.tavily_search import web_search_node
from src.agents.router import routing_logic
from src.workflows.state import AgentState


# ---------------------------------------------------------------------------
# Graph Nodes
# ---------------------------------------------------------------------------

def rewriter_node(state: AgentState) -> dict:
    """Extract structured clinical data (intervention, creatinine, urine_output) from raw note."""
    messages = state.get("messages", [])
    note = ""
    if messages:
        last = messages[-1]
        if isinstance(last, tuple):
            note = last[1]
        elif hasattr(last, "content"):
            note = last.content
        else:
            note = str(last)

    data = RewriterAgent().normalize(note)
    return {
        "query": note,
        "clean_query": data.get("intervention", ""),
        "structured_data": data,
        "audit_result": {},
        "needs_web_search": False,
    }


def researcher_node(state: AgentState) -> dict:
    """Fetch clinical evidence from Qdrant (or fallback mock data)."""
    structured_data = state.get("structured_data", {})
    evidence = ResearcherAgent().fetch_evidence(structured_data)
    return {
        "context": evidence,
        "evidence_text": str(evidence),
    }


def auditor_node(state: AgentState) -> dict:
    """Run 3-gate safety verification: Medical Veto → Financial Veto → AI NLI."""
    structured_data = state.get("structured_data", {})
    evidence = state.get("context", [])
    intervention = structured_data.get("intervention", state.get("clean_query", ""))

    status, reason = verify_safety(intervention, evidence, structured_data)

    # Faithfulness: veto decisions are always high-confidence; PASS needs evidence
    if status != "PASS":
        faithfulness = 1.0
    elif evidence:
        faithfulness = 0.85
    else:
        faithfulness = 0.0

    needs_web = not evidence or (status == "PASS" and faithfulness < 0.5)

    return {
        "audit_status": status,
        "needs_web_search": needs_web,
        "audit_result": {
            "structured_data": structured_data,
            "verdict": "FAIL" if status != "PASS" else "PASS",
            "status": status,
            "reason": reason,
            "faithfulness_score": faithfulness,
            "issues": [reason] if status != "PASS" else [],
        },
    }


def retry_local_node(state: AgentState) -> dict:
    """Increment retry counter so the researcher runs a refined search."""
    return {"retry_count": state.get("retry_count", 0) + 1}


def finalize_node(state: AgentState) -> dict:
    """Package the final audit result, folding in any Tavily web evidence."""
    messages = state.get("messages", [])
    web_result = None
    for msg in reversed(messages):
        if hasattr(msg, "tool_call_id") and msg.tool_call_id == "web_search":
            web_result = msg.content
            break

    audit = state.get("audit_result", {})
    if web_result and audit.get("faithfulness_score", 0) < 0.8:
        audit["web_evidence"] = web_result[:500]  # truncate for readability
        if not audit.get("reason"):
            audit["reason"] = "Verified via web research"
        if audit.get("faithfulness_score", 0) == 0.0:
            audit["faithfulness_score"] = 0.6

    return {
        "audit_result": audit,
        "audit_status": audit.get("status", "UNKNOWN"),
    }


# ---------------------------------------------------------------------------
# Build & Compile Graph
# ---------------------------------------------------------------------------

workflow = StateGraph(AgentState)

workflow.add_node("rewriter", rewriter_node)
workflow.add_node("researcher", researcher_node)
workflow.add_node("auditor", auditor_node)
workflow.add_node("tavily_search", web_search_node)
workflow.add_node("retry_local", retry_local_node)
workflow.add_node("finalize", finalize_node)

workflow.set_entry_point("rewriter")
workflow.add_edge("rewriter", "researcher")
workflow.add_edge("researcher", "auditor")
workflow.add_conditional_edges(
    "auditor",
    routing_logic,
    {
        "finalize": "finalize",
        "retry_local": "retry_local",
        "tavily_search": "tavily_search",
    },
)
workflow.add_edge("retry_local", "researcher")
workflow.add_edge("tavily_search", "finalize")
workflow.add_edge("finalize", END)

# This is what main.py imports
app = workflow.compile()


# ---------------------------------------------------------------------------
# Sync convenience wrapper (used in tests / __main__)
# ---------------------------------------------------------------------------

def run_factguard(note: str) -> dict:
    result = app.invoke({
        "messages": [HumanMessage(content=note)],
        "retry_count": 0,
    })
    return {
        "status": result.get("audit_status", "UNKNOWN"),
        "reason": result.get("audit_result", {}).get("reason", "No reason provided"),
    }


if __name__ == "__main__":
    test_note = "Patient creatinine is 4.2. Order CT scan with contrast dye."
    result = run_factguard(test_note)
    print(f"\n FACTGUARD STATUS: {result['status']}")
    print(f"REASON: {result['reason']}")
