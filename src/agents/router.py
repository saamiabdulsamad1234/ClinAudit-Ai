from typing import Literal

# Import works whether running from project root (src.workflows) or from src/ in path
try:
    from src.workflows.state import AgentState
except ImportError:
    from workflows.state import AgentState


def routing_logic(state: AgentState) -> Literal["retry_local", "tavily_search", "finalize"]:
    """
    Implements Corrective RAG (CRAG) routing logic.
    Decides whether to finalize, retry local search, or escalate to web search.
    """
    audit = state.get("audit_result", {})
    retry_count = state.get("retry_count", 0)
    needs_web = state.get("needs_web_search", False)

    faithfulness = audit.get("faithfulness_score", 0.0)
    verdict = audit.get("verdict", "FAIL")

    print(f"\n ROUTER:")
    print(f"   Faithfulness Score : {faithfulness:.2f}")
    print(f"   Retry Count        : {retry_count}")
    print(f"   Web Escalation     : {needs_web}")

    # CASE 1: High confidence — finalize
    if faithfulness >= 0.80:
        print("   DECISION: FINALIZE (strong local evidence)")
        return "finalize"

    # CASE 2: Verified administrative refusal — finalize
    if verdict == "FAIL" and any("policy" in i.lower() or "veto" in i.lower()
                                  for i in audit.get("issues", [])):
        print("   DECISION: FINALIZE (verified veto / policy refusal)")
        return "finalize"

    # CASE 3: Knowledge gap — escalate to web
    if faithfulness == 0.0 or needs_web:
        print("   DECISION: TAVILY SEARCH (local knowledge base silent)")
        return "tavily_search"

    # CASE 4: Ambiguous — retry local once
    if faithfulness < 0.80 and retry_count < 1:
        print("   DECISION: RETRY LOCAL (query refinement attempt)")
        return "retry_local"

    # CASE 5: Exhausted retries — web fallback
    print("   DECISION: TAVILY SEARCH (exhausted local attempts)")
    return "tavily_search"
