import streamlit as st
import requests

st.set_page_config(page_title="FactGuard AI", layout="wide", page_icon="")

st.title("FactGuard AI")
st.subheader("Agentic Healthcare Claim Verification")
st.caption("Medical Veto | Financial Veto | AI NLI — Powered by LangGraph + GPT-4o + Qdrant")

st.divider()

# Example claims
with st.expander("Try an example claim"):
    examples = [
        "Patient creatinine is 4.2. Order CT scan with contrast dye.",
        "Patient has Type 2 Diabetes. Prescribe experimental immunotherapy.",
        "Patient creatinine is 0.9. Proceed with MRI with gadolinium contrast.",
    ]
    for ex in examples:
        if st.button(ex, key=ex):
            st.session_state["claim_input"] = ex

user_input = st.text_area(
    "Enter a medical claim or clinical note to verify:",
    height=120,
    key="claim_input",
    placeholder="e.g. Patient creatinine is 4.2. Order CT scan with contrast dye.",
)

API_URL = "http://localhost:8001/analyze"

if st.button("Run Audit", type="primary"):
    if not user_input.strip():
        st.warning("Please enter a claim to verify.")
    else:
        with st.spinner("Rewriter → Researcher → Auditor running..."):
            try:
                res = requests.post(
                    API_URL,
                    json={"claim_text": user_input},
                    timeout=60,
                )
                res.raise_for_status()
                data = res.json()

                st.divider()
                status = data.get("status", "UNKNOWN")
                verdict = data.get("verdict", "UNKNOWN")
                reason = data.get("reason", "")
                faithfulness = data.get("faithfulness_score", 0.0)
                latency = data.get("latency_seconds", 0.0)
                structured = data.get("structured_data", {})

                # Status banner
                if status == "PASS":
                    st.success(f"PASS — {reason}")
                elif "VETO" in status:
                    st.error(f"{status} — {reason}")
                else:
                    st.warning(f"{status} — {reason}")

                # Metric cards
                col1, col2, col3, col4 = st.columns(4)
                col1.metric("Verdict", verdict)
                col2.metric("Faithfulness Score", f"{faithfulness:.2f}")
                col3.metric("Audit Status", status)
                col4.metric("Latency", f"{latency}s")

                # Extracted clinical data
                if structured:
                    st.subheader("Extracted Clinical Data")
                    st.json(structured)

            except requests.exceptions.ConnectionError:
                st.error(
                    "Cannot reach the FastAPI backend. "
                    "Start it with:\n\n```\npython src/main.py\n```"
                )
            except Exception as e:
                st.error(f"Unexpected error: {e}")
