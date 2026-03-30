from typing import TypedDict, Annotated, List, Dict, Any, Optional
from langchain_core.messages import BaseMessage
import operator

class AgentState(TypedDict):
    # Raw and normalized query
    query: str
    clean_query: str

    # Structured data extracted by RewriterAgent
    structured_data: Dict[str, Any]

    # Evidence retrieved from Qdrant / Tavily
    context: list
    evidence_text: str

    # Audit results
    audit_status: str
    audit_result: Dict[str, Any]

    # CRAG routing control
    retry_count: int
    needs_web_search: bool

    # Message history (append-only via operator.add)
    messages: Annotated[List[BaseMessage], operator.add]
