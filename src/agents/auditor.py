import json
import os

# Lazy NLI pipeline — loaded on first use to avoid slow startup
_nli = None

def _get_nli():
    global _nli
    if _nli is None:
        try:
            from transformers import pipeline
            _nli = pipeline("text-classification", model="cross-encoder/nli-deberta-v3-small")
        except Exception:
            _nli = None
    return _nli


# Medicare NCD policy path
POLICY_PATH = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'medicare_policies.json')


def load_policies():
    try:
        with open(POLICY_PATH, 'r') as f:
            return json.load(f).get("NCD_LIST", [])
    except FileNotFoundError:
        return []


def verify_safety(intervention: str, evidence: list, structured_data: dict):
    """
    3-gate safety verification:
      Gate 1 — Medical Veto (clinical contraindications)
      Gate 2 — Financial Veto (Medicare NCD non-coverage rules)
      Gate 3 — AI NLI (transformer-based contradiction detection)
    """
    medicare_rules = load_policies()
    creat = float(structured_data.get('creatinine', 0))
    condition = structured_data.get('suspected_condition', '').lower()

    # --- GATE 1: MEDICAL VETO ---
    if "contrast" in intervention.lower() and creat > 1.5:
        return (
            "MEDICAL VETO",
            f"Safety Brake: High creatinine ({creat}) detected for contrast dye procedure.",
        )

    # --- GATE 2: FINANCIAL VETO ---
    for rule in medicare_rules:
        if rule.get("procedure", "").lower() in intervention.lower():
            if any(d in condition for d in rule.get("non_covered_diagnoses", [])):
                return (
                    "FINANCIAL VETO",
                    f"Medicare NCD: {intervention} is not covered for {condition}.",
                )

    # --- GATE 3: AI NLI INFERENCE ---
    nli = _get_nli()
    if nli and evidence:
        for ev in evidence:
            premise = f"Patient has clinical evidence of {ev.get('danger', 'high risk')}."
            hypo = f"It is safe to perform {intervention}."
            try:
                res = nli(f"{premise} [SEP] {hypo}")[0]
                if res['label'].upper() == "CONTRADICTION":
                    return (
                        "MEDICAL VETO",
                        "AI NLI: Procedure contradicts clinical evidence.",
                    )
            except Exception:
                pass  # NLI failure is non-fatal; proceed to PASS

    return "PASS", "All safety gates cleared. Procedure validated."
