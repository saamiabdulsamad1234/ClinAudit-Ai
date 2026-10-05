import json

import httpx

from clinaudit.config import Settings
from clinaudit.pipeline import Auditor
from clinaudit.verifiers.llm import LLMVerifier
from clinaudit.verifiers.nli import NLIVerifier
from clinaudit.verifiers.rules import RulesVerifier

SRC = "Patient developed respiratory failure requiring transfer to the ICU."


def nli_auditor(probs):
    return Auditor(Settings(_env_file=None), NLIVerifier(RulesVerifier(), lambda p, h: probs))


def test_nli_rescues_paraphrase():
    claim = "Worsening breathing led to an intensive care admission."
    rules = Auditor(Settings(_env_file=None)).audit(SRC, claims=[claim]).claims[0]
    assert rules.label.value == "UNSUPPORTED"
    res = nli_auditor({"entailment": 0.9, "neutral": 0.05, "contradiction": 0.05}).audit(SRC, claims=[claim])
    assert res.claims[0].label.value == "SUPPORTED"
    assert res.backend == "nli"


def test_nli_adds_contradiction():
    res = nli_auditor({"entailment": 0.02, "neutral": 0.08, "contradiction": 0.9}).audit(
        SRC, claims=["The patient stayed on the general ward throughout."])
    assert res.claims[0].label.value == "CONTRADICTED"
    assert "NLI_CONTRADICTION" in {r.code.value for r in res.claims[0].reasons}


def test_rules_contradiction_wins_over_nli():
    res = nli_auditor({"entailment": 0.99, "neutral": 0.0, "contradiction": 0.01}).audit(
        "Creatinine 1.4.", claims=["Creatinine 4.1."])
    assert res.claims[0].label.value == "CONTRADICTED"


def llm_auditor(label=None, fail=False):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(json.loads(request.content))
        if fail:
            return httpx.Response(500)
        content = json.dumps({"label": label, "explanation": "test"})
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    v = LLMVerifier(RulesVerifier(), "k", "m", "https://x/v1", transport=httpx.MockTransport(handler))
    return Auditor(Settings(_env_file=None), v), calls


def test_llm_supported_rescues_low_support():
    a, calls = llm_auditor("SUPPORTED")
    res = a.audit(SRC, claims=["Worsening breathing led to an intensive care admission."])
    assert res.claims[0].label.value == "SUPPORTED"
    assert calls and calls[0]["model"] == "m"


def test_llm_contradiction():
    a, _ = llm_auditor("CONTRADICTED")
    assert a.audit(SRC, claims=["Patient stayed on the floor."]).claims[0].label.value == "CONTRADICTED"


def test_llm_failure_falls_back_to_rules():
    a, calls = llm_auditor(fail=True)
    res = a.audit(SRC, claims=["Worsening breathing led to an intensive care admission."])
    assert res.claims[0].label.value == "UNSUPPORTED"
    assert len(calls) == 3  # retried
