"""Rules + a transformer NLI cross-encoder.

The NLI model is used for two things the rules cannot do:
  * catch contradictions phrased in ways the lexicon does not cover;
  * rescue faithful paraphrases that the lexical-support check would flag.
Fact-level contradictions found by the rules always win.

Requires the optional extra: `pip install "clinaudit[nli]"`.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from ..retrieval import SourceIndex
from ..schemas import Reason, ReasonCode, Severity, SourceSpan
from .rules import ClaimContext, RulesVerifier, Verdict

log = logging.getLogger(__name__)

Scorer = Callable[[str, str], dict[str, float]]


class HFNLIScorer:
    """Lazy-loaded Hugging Face cross-encoder returning {entailment, neutral, contradiction}."""

    def __init__(self, model_name: str, device: str = "cpu", max_length: int = 512):
        self.model_name, self.device, self.max_length = model_name, device, max_length
        self._model = None
        self._tok = None

    def _load(self) -> None:
        try:
            import torch  # noqa: F401
            from transformers import AutoModelForSequenceClassification, AutoTokenizer
        except ImportError as e:  # pragma: no cover - depends on optional extra
            raise RuntimeError('NLI backend needs: pip install "clinaudit[nli]"') from e
        self._tok = AutoTokenizer.from_pretrained(self.model_name)
        self._model = AutoModelForSequenceClassification.from_pretrained(self.model_name).to(self.device).eval()
        self._labels = {i: lbl.lower() for i, lbl in self._model.config.id2label.items()}

    def __call__(self, premise: str, hypothesis: str) -> dict[str, float]:
        import torch

        if self._model is None:
            self._load()
        enc = self._tok(premise, hypothesis, truncation="only_first", max_length=self.max_length,
                        return_tensors="pt").to(self.device)
        with torch.no_grad():
            probs = self._model(**enc).logits.softmax(-1)[0].tolist()
        out = {"entailment": 0.0, "neutral": 0.0, "contradiction": 0.0}
        for i, p in enumerate(probs):
            for key in out:
                if key in self._labels[i]:
                    out[key] = p
        return out


class NLIVerifier:
    name = "nli"

    def __init__(self, rules: RulesVerifier, scorer: Scorer, contradiction_threshold: float = 0.7,
                 entailment_threshold: float = 0.7):
        self.rules = rules
        self.scorer = scorer
        self.contradiction_threshold = contradiction_threshold
        self.entailment_threshold = entailment_threshold

    def verify(self, ctx: ClaimContext, index: SourceIndex) -> Verdict:
        verdict = self.rules.verify(ctx, index)
        if any(r.severity == Severity.CONTRADICTION for r in verdict.reasons):
            return verdict

        # Paraphrases often share no words with the source, so fall back to the start of the record.
        premise = " ".join(e.text for e in ctx.evidence) or index.text[:1500]
        probs = self.scorer(premise, ctx.text)
        if probs["contradiction"] >= self.contradiction_threshold:
            verdict.reasons.append(Reason(
                code=ReasonCode.NLI_CONTRADICTION, severity=Severity.CONTRADICTION,
                message=f"NLI model judges the claim contradicts the source (p={probs['contradiction']:.2f}).",
                source=[SourceSpan(text=e.text, start=e.start, end=e.end) for e in ctx.evidence[:2]],
            ))
        elif probs["entailment"] >= self.entailment_threshold:
            verdict.reasons = [r for r in verdict.reasons if r.code != ReasonCode.LOW_LEXICAL_SUPPORT]
        return verdict
