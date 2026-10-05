"""Deterministic fact-level verification against the source.

A claim is CONTRADICTED when one of its facts conflicts with the same fact in
the source (a different creatinine, the opposite laterality, an affirmed
symptom the source negates...). It is UNSUPPORTED when it introduces facts the
source never states, or when too little of its wording is grounded in the
best-matching source sentences.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..facts import Facts, Measurement, extract, normalize_number
from ..normalize import normalize
from ..retrieval import SourceIndex, canonical_tokens
from ..schemas import Evidence, Reason, ReasonCode, Severity, SourceSpan


@dataclass
class ClaimContext:
    text: str
    offset: int
    facts: Facts
    tokens: list[str]
    evidence: list[Evidence]
    evidence_tokens: set[str]


@dataclass
class Verdict:
    reasons: list[Reason] = field(default_factory=list)
    support_score: float = 1.0


def build_context(claim: str, offset: int, index: SourceIndex, k: int = 3) -> ClaimContext:
    norm = normalize(claim)
    tokens = canonical_tokens(norm)
    hits = index.top_k(tokens, k=k)
    evidence = [Evidence(text=s.text, start=s.start, end=s.end, score=round(score, 3)) for s, score, _ in hits]
    ev_tokens: set[str] = set()
    for _, _, toks in hits:
        ev_tokens.update(toks)
    return ClaimContext(claim, offset, extract(norm), tokens, evidence, ev_tokens)


def _spans(items, index: SourceIndex) -> list[SourceSpan]:
    """The full source sentence around each conflicting fact, de-duplicated."""
    seen, out = set(), []
    for it in items:
        sent = index.sentence_at(it.start)
        start, end, text = (sent.start, sent.end, sent.text) if sent else (it.start, it.end, it.text)
        if (start, end) not in seen:
            seen.add((start, end))
            out.append(SourceSpan(text=text, start=start, end=end))
    return out[:5]


def _values_match(a: Measurement, b: Measurement) -> bool:
    if len(a.value) != len(b.value):
        return False
    for x, y in zip(a.value, b.value, strict=True):
        if a.converted or b.converted:
            if abs(x - y) > max(0.03 * abs(y), 0.05):
                return False
        else:
            # Allow rounding ("2.31" reported as "2.3") but not large relative changes
            # ("0.05" reported as "0.1").
            d = min(a.decimals, b.decimals)
            if abs(round(x, d) - round(y, d)) > 10 ** (-d) / 2 or abs(x - y) > 0.1 * abs(y) + 1e-9:
                return False
    return True


def _numbers_in(text: str) -> set[str]:
    return {normalize_number(n) for n in re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?!\d|\.\d)", normalize(text))}


def _fmt(m: Measurement) -> str:
    return "/".join(f"{v:g}" for v in m.value)


class RulesVerifier:
    name = "rules"

    def __init__(self, low_support_threshold: float = 0.5, min_tokens_for_support: int = 2,
                 local_numbers: bool = False):
        self.low_support_threshold = low_support_threshold
        self.local_numbers = local_numbers
        self.min_tokens_for_support = min_tokens_for_support

    def verify(self, ctx: ClaimContext, index: SourceIndex) -> Verdict:
        reasons: list[Reason] = []
        src = index.by_name

        def add(code: ReasonCode, sev: Severity, msg: str, claim_text: str | None = None, source=()) -> None:
            reasons.append(Reason(code=code, severity=sev, message=msg, claim_text=claim_text,
                                  source=_spans(source, index)))

        # --- measurements -----------------------------------------------------
        for m in ctx.facts.measurements:
            candidates = src["meas"].get(m.name, [])
            label = m.name.replace("_", " ")
            if not candidates:
                add(ReasonCode.MEASUREMENT_NOT_IN_SOURCE, Severity.UNSUPPORTED,
                    f"{label} {_fmt(m)} is not reported in the source.", m.text)
            elif not any(_values_match(m, c) for c in candidates):
                vals = ", ".join(sorted({_fmt(c) for c in candidates}))
                add(ReasonCode.NUMERIC_MISMATCH, Severity.CONTRADICTION,
                    f"{label} is {_fmt(m)} in the note but {vals} in the source.", m.text, candidates)

        # --- medications ------------------------------------------------------
        for med in ctx.facts.meds:
            candidates = src["med"].get(med.name, [])
            if not candidates:
                if med.status != "stopped":
                    add(ReasonCode.MEDICATION_NOT_IN_SOURCE, Severity.UNSUPPORTED,
                        f"{med.name} does not appear in the source.", med.text)
                continue
            src_doses = {d for c in candidates for d in c.doses}
            if med.doses and src_doses and not set(med.doses) & src_doses:
                note_d = ", ".join(f"{v:g} {u}" for v, u in med.doses)
                src_d = ", ".join(sorted(f"{v:g} {u}" for v, u in src_doses))
                add(ReasonCode.DOSE_MISMATCH, Severity.CONTRADICTION,
                    f"{med.name} dose is {note_d} in the note but {src_d} in the source.",
                    med.text, [c for c in candidates if c.doses])
            src_status = {c.status for c in candidates if c.status}
            if med.status and src_status and med.status not in src_status:
                add(ReasonCode.MED_STATUS_CONFLICT, Severity.CONTRADICTION,
                    f"Note says {med.name} is {med.status}; source says {'/'.join(sorted(src_status))}.",
                    med.text, [c for c in candidates if c.status])

        # --- findings / negation ---------------------------------------------
        for f in ctx.facts.findings:
            candidates = src["find"].get(f.name, [])
            # "asked" = raised in a question whose answer we could not read: discussed, polarity unknown.
            pols = {c.polarity for c in candidates} - {"asked"}
            if not candidates:
                what = "denied" if f.polarity == "negated" else "mentioned"
                add(ReasonCode.FINDING_NOT_IN_SOURCE, Severity.UNSUPPORTED,
                    f"'{f.text}' is {what} in the note but never discussed in the source.", f.text)
            elif not pols:
                continue
            elif f.polarity == "affirmed" and pols == {"negated"}:
                add(ReasonCode.NEGATION_CONFLICT, Severity.CONTRADICTION,
                    f"Note affirms '{f.text}' but the source negates it.", f.text, candidates)
            elif f.polarity == "negated" and "affirmed" in pols and "negated" not in pols:
                add(ReasonCode.NEGATION_CONFLICT, Severity.CONTRADICTION,
                    f"Note negates '{f.text}' but the source affirms it.", f.text,
                    [c for c in candidates if c.polarity == "affirmed"])
            elif f.polarity == "affirmed" and pols == {"uncertain"}:
                add(ReasonCode.CERTAINTY_INFLATION, Severity.UNSUPPORTED,
                    f"Note states '{f.text}' as fact; the source only lists it as possible.", f.text, candidates)

        # --- laterality ---------------------------------------------------------
        for la in ctx.facts.laterality:
            candidates = src["lat"].get(la.part, [])
            sides = {c.side for c in candidates}
            if sides and la.side not in sides and "bilateral" not in sides:
                add(ReasonCode.LATERALITY_CONFLICT, Severity.CONTRADICTION,
                    f"Note says {la.side} {la.part}; source says {'/'.join(sorted(sides))}.", la.text, candidates)

        # --- demographics -------------------------------------------------------
        for d in ctx.facts.demographics:
            candidates = src["demo"].get(d.kind, [])
            values = {c.value for c in candidates}
            if values and d.value not in values:
                add(ReasonCode.DEMOGRAPHIC_MISMATCH, Severity.CONTRADICTION,
                    f"Note gives {d.kind} {d.value}; source gives {', '.join(sorted(values))}.", d.text, candidates)

        # --- other numbers ------------------------------------------------------
        local = None
        for num, _, _ in ctx.facts.numbers:
            if num not in index.numbers:
                add(ReasonCode.NUMBER_NOT_IN_SOURCE, Severity.UNSUPPORTED,
                    f"The number {num} does not appear anywhere in the source.", num)
            elif self.local_numbers:
                if local is None:
                    local = _numbers_in(" ".join(e.text for e in ctx.evidence))
                if num not in local:
                    add(ReasonCode.NUMBER_NOT_IN_SOURCE, Severity.UNSUPPORTED,
                        f"The number {num} is not in the source passages that match this claim.", num)

        # --- lexical grounding --------------------------------------------------
        claim_set = set(ctx.tokens)
        support = (len(claim_set & ctx.evidence_tokens) / len(claim_set)) if claim_set else 1.0
        if len(claim_set) >= self.min_tokens_for_support and support < self.low_support_threshold:
            missing = sorted(claim_set - ctx.evidence_tokens)[:6]
            add(ReasonCode.LOW_LEXICAL_SUPPORT, Severity.UNSUPPORTED,
                f"Only {support:.0%} of the claim's content is found in the closest source text "
                f"(missing: {', '.join(missing)}).")

        return Verdict(reasons=reasons, support_score=round(support, 3))
