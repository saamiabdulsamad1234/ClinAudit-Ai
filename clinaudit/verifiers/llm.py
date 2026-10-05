"""Rules + an LLM judge over any OpenAI-compatible chat completions endpoint.

PRIVACY: this backend sends the claim and source excerpts to the configured
endpoint. Do not send real patient data to a service that is not covered by
your organization's agreements (e.g. a BAA) and your data use agreements.
"""

from __future__ import annotations

import json
import logging

import httpx

from ..retrieval import SourceIndex
from ..schemas import Reason, ReasonCode, Severity, SourceSpan
from .rules import ClaimContext, RulesVerifier, Verdict

log = logging.getLogger(__name__)

_SYSTEM = (
    "You verify one sentence from an AI-generated clinical note against excerpts from the patient's record. "
    "Answer with JSON only: {\"label\": \"SUPPORTED\"|\"CONTRADICTED\"|\"UNSUPPORTED\", \"explanation\": \"<one sentence>\"}. "
    "SUPPORTED: every fact in the sentence is stated or directly implied by the excerpts. "
    "CONTRADICTED: some fact conflicts with the excerpts (wrong value, side, negation, dose, drug, patient detail). "
    "UNSUPPORTED: some fact is not stated in the excerpts. Judge only from the excerpts."
)


class LLMVerifier:
    name = "llm"

    def __init__(self, rules: RulesVerifier, api_key: str, model: str, base_url: str,
                 timeout: float = 30.0, transport: httpx.BaseTransport | None = None):
        if not api_key:
            raise RuntimeError("LLM backend needs CLINAUDIT_LLM_API_KEY to be set.")
        self.rules = rules
        self.model = model
        self.client = httpx.Client(base_url=base_url.rstrip("/"), timeout=timeout, transport=transport,
                                   headers={"Authorization": f"Bearer {api_key}"})

    def _judge(self, claim: str, excerpts: str) -> dict:
        body = {
            "model": self.model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": _SYSTEM},
                {"role": "user", "content": f"Record excerpts:\n{excerpts}\n\nSentence:\n{claim}"},
            ],
        }
        last_err: Exception | None = None
        for _ in range(3):
            try:
                r = self.client.post("/chat/completions", json=body)
                r.raise_for_status()
                content = r.json()["choices"][0]["message"]["content"]
                data = json.loads(content)
                if data.get("label") in {"SUPPORTED", "CONTRADICTED", "UNSUPPORTED"}:
                    return data
                last_err = ValueError(f"bad label: {content[:100]}")
            except (httpx.HTTPError, KeyError, json.JSONDecodeError) as e:
                last_err = e
        raise RuntimeError(f"LLM judge failed: {last_err}")

    def verify(self, ctx: ClaimContext, index: SourceIndex) -> Verdict:
        verdict = self.rules.verify(ctx, index)
        if any(r.severity == Severity.CONTRADICTION for r in verdict.reasons):
            return verdict
        excerpts = "\n".join(f"- {e.text}" for e in ctx.evidence) or "\n".join(
            f"- {sp.text}" for sp in index.sentences[:10])
        try:
            data = self._judge(ctx.text, excerpts)
        except RuntimeError as e:
            log.warning("llm_judge_failed", extra={"error": str(e)})
            return verdict  # fail closed to the rules verdict
        expl = str(data.get("explanation", ""))[:300]
        if data["label"] == "CONTRADICTED":
            verdict.reasons.append(Reason(code=ReasonCode.LLM_CONTRADICTION, severity=Severity.CONTRADICTION,
                                          message=f"LLM judge: {expl}", source=[SourceSpan(text=e.text, start=e.start, end=e.end)
                                                  for e in ctx.evidence[:2]]))
        elif data["label"] == "UNSUPPORTED":
            if not verdict.reasons:
                verdict.reasons.append(Reason(code=ReasonCode.LLM_UNSUPPORTED, severity=Severity.UNSUPPORTED,
                                              message=f"LLM judge: {expl}"))
        else:
            verdict.reasons = [r for r in verdict.reasons if r.code != ReasonCode.LOW_LEXICAL_SUPPORT]
        return verdict
