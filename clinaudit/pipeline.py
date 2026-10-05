"""The audit pipeline: split the note into claims, verify each against the source."""

from __future__ import annotations

import time
from typing import Protocol

from . import __version__
from .config import Settings
from .retrieval import SourceIndex
from .schemas import AuditResponse, AuditSummary, ClaimResult, Label, Severity
from .text import is_claim, split_sentences
from .verifiers.rules import ClaimContext, RulesVerifier, Verdict, build_context


class Verifier(Protocol):
    name: str

    def verify(self, ctx: ClaimContext, index: SourceIndex) -> Verdict: ...


class InputTooLarge(ValueError):
    pass


def make_verifier(backend: str, settings: Settings) -> Verifier:
    rules = RulesVerifier(low_support_threshold=settings.low_support_threshold, local_numbers=settings.local_numbers)
    if backend == "rules":
        return rules
    if backend == "nli":
        from .verifiers.nli import HFNLIScorer, NLIVerifier

        return NLIVerifier(rules, HFNLIScorer(settings.nli_model, settings.nli_device),
                           settings.nli_contradiction_threshold, settings.nli_entailment_threshold)
    if backend == "llm":
        from .verifiers.llm import LLMVerifier

        return LLMVerifier(rules, settings.llm_api_key.get_secret_value(), settings.llm_model,
                           settings.llm_base_url, settings.llm_timeout_s)
    raise ValueError(f"Unknown backend '{backend}'. Choose rules, nli or llm.")


def _label(verdict: Verdict) -> Label:
    if any(r.severity == Severity.CONTRADICTION for r in verdict.reasons):
        return Label.CONTRADICTED
    if verdict.reasons:
        return Label.UNSUPPORTED
    return Label.SUPPORTED


class Auditor:
    def __init__(self, settings: Settings | None = None, verifier: Verifier | None = None):
        self.settings = settings or Settings()
        self.verifier = verifier or make_verifier(self.settings.backend, self.settings)

    def audit(self, source: str, note: str | None = None, claims: list[str] | None = None) -> AuditResponse:
        t0 = time.perf_counter()
        s = self.settings
        if len(source) > s.max_source_chars:
            raise InputTooLarge(f"source exceeds {s.max_source_chars} characters")
        if note is not None and len(note) > s.max_note_chars:
            raise InputTooLarge(f"note exceeds {s.max_note_chars} characters")

        if claims is not None:
            items = [(c.strip(), None, None) for c in claims if c and c.strip()]
        else:
            items = [(sp.text, sp.start, sp.end) for sp in split_sentences(note or "") if is_claim(sp.text)]
        if len(items) > s.max_claims:
            raise InputTooLarge(f"note has more than {s.max_claims} claims")

        index = SourceIndex.build(source)
        results: list[ClaimResult] = []
        for i, (text, start, end) in enumerate(items):
            ctx = build_context(text, start or 0, index, k=s.evidence_k)
            verdict = self.verifier.verify(ctx, index)
            results.append(ClaimResult(
                index=i, text=text, start=start, end=end, label=_label(verdict),
                support_score=verdict.support_score, reasons=verdict.reasons, evidence=ctx.evidence,
            ))

        counts = {lbl: sum(r.label == lbl for r in results) for lbl in Label}
        n = len(results)
        summary = AuditSummary(
            claims=n,
            supported=counts[Label.SUPPORTED],
            contradicted=counts[Label.CONTRADICTED],
            unsupported=counts[Label.UNSUPPORTED],
            flagged_rate=round((n - counts[Label.SUPPORTED]) / n, 3) if n else 0.0,
        )
        return AuditResponse(summary=summary, claims=results, backend=self.verifier.name, version=__version__,
                             latency_ms=round((time.perf_counter() - t0) * 1000, 2))
