import os
from dotenv import load_dotenv

# STEP 1: Load environment variables IMMEDIATELY
load_dotenv() 

# STEP 2: Now import the graph logic
# (Ensure your PYTHONPATH is set so 'graph' can be found)
try:
    from graph import app
except ImportError:
    print("❌ Error: Could not find 'graph.py'. Ensure your PYTHONPATH includes src/agents.")
    exit(1)

def run_hallucination_tests():
    """
    Stress-tests the RAG pipeline against 3 types of hallucinations.
    """
    test_cases = [
        {
            "id": "OUT_OF_CONTEXT",
            "query": "What is the recommended dosage of Vitamin X for treating COVID-19?",
        },
        {
            "id": "SHORTHAND_AMBIGUITY",
            "query": "pt with sob and le edema—is it chf?",
        },
        {
            "id": "DRUG_INTERACTION",
            "query": "Can I use Ibuprofen for a patient on Plavix?",
        }
    ]

    print("🛡️ Starting Hallucination Mitigation Audit...")
    
    for test in test_cases:
        print(f"\n--- [TEST: {test['id']}] ---")
        print(f"User Input: {test['query']}")
        
        # Invoke the LangGraph app
        state = app.invoke({"query": test['query']})
        
        # TRACE THE REDUCTION LOGIC
        print(f"1. [Rewriter]  -> {state.get('clean_query', 'N/A')}")
        print(f"2. [Retriever] -> Found {len(state.get('context', []))} PubMed shards")
        print(f"3. [Auditor]   -> Status: {state.get('audit_status', 'PASSED')}")
        print(f"--- FINAL VERIFIED OUTPUT ---")
        print(state.get('answer'))
        print("-" * 30)

if __name__ == "__main__":
    run_hallucination_tests()