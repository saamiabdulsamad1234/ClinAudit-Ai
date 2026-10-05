"""Source indexing: sentence split, canonicalized tokens, BM25, and source facts."""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from functools import cache

from . import lexicon as lx
from .facts import Facts, extract, normalize_number, replace_word_numbers
from .normalize import normalize
from .text import Span, content_tokens, split_sentences


@cache
def _canon_regex() -> tuple[re.Pattern[str], dict[str, str]]:
    table: dict[str, str] = {}
    for group in (lx.MEASUREMENTS, lx.MEDICATIONS, lx.FINDINGS, lx.SYNONYMS):
        for canon, aliases in group.items():
            token = canon.replace(" ", "_").replace("-", "_")
            for a in aliases:
                if len(a) > 1:
                    table.setdefault(a.lower(), token)
    ordered = sorted(table, key=len, reverse=True)
    pattern = re.compile(r"(?<![\w+/-])(" + "|".join(re.escape(a) for a in ordered) + r")(?![\w])", re.IGNORECASE)
    return pattern, table


def canonical_tokens(text: str) -> list[str]:
    """Content tokens with clinical synonyms mapped to one token ("SOB" -> "dyspnea")."""
    pattern, table = _canon_regex()
    return content_tokens(pattern.sub(lambda m: f" {table[m.group(1).lower()]} ", text))


class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.docs = docs
        self.k1, self.b = k1, b
        self.lengths = [len(d) for d in docs]
        self.avgdl = (sum(self.lengths) / len(docs)) if docs else 0.0
        self.tf = [Counter(d) for d in docs]
        df: Counter[str] = Counter()
        for d in docs:
            df.update(set(d))
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def scores(self, query: list[str]) -> list[float]:
        out = []
        for tf, dl in zip(self.tf, self.lengths, strict=True):
            s = 0.0
            for t in query:
                f = tf.get(t)
                if f:
                    s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / (self.avgdl or 1)))
            out.append(s)
        return out


_CLINICIAN = re.compile(r"^\s*(doctor|dr|clinician|provider|physician|nurse|np|pa)\s*:", re.IGNORECASE)
_PATIENT = re.compile(r"^\s*(patient|pt|caregiver|parent|mother|father)\s*:\s*", re.IGNORECASE)
_QUESTION = re.compile(
    r"\?\s*$|\b(any|anything|have you|do you|did you|are you|were you|is there|was there|has there|"
    r"how about|what about|ever had|been having|been experiencing|noticed)\b", re.IGNORECASE)
_NO = re.compile(r"^(?:(?:uh|um|oh|well|so|and|but|honestly|actually)[,.]?\s+)*(no\b|nope|nah|not\b|never|none|nothing|"
                 r"i (?:have|do|did|ca|could|was|am|'m) ?n'?t|i (?:have|do|did|was|am) not|i haven't|i don't|i didn't|i'm not|"
                 r"neither)",
                 re.IGNORECASE)
_YES = re.compile(r"^(?:(?:uh|um|oh|well|so|and|but|honestly|actually)[,.]?\s+)*(yes|yeah|yep|yup|uh-huh|mm-hmm|"
                  r"i do\b|i have\b|i did\b|a little|sometimes|definitely|correct|right\b|i've had|i've been)", re.IGNORECASE)

WINDOW, STRIDE, LONG = 30, 15, 40


def _answer_polarity(answer: str) -> str:
    body = _PATIENT.sub("", answer, count=1).strip()
    if _NO.match(body):
        return "negated"
    if _YES.match(body):
        return "affirmed"
    return "asked"


def _question_start(turn: str, max_words: int = 25) -> int | None:
    """Offset where the closing question of a clinician turn begins, or None if it does not end in one.

    Only the turn's last clause (and at most its last `max_words` words) counts, so an exam narrated
    earlier in the same turn is not mistaken for part of the question.
    """
    clauses = list(re.finditer(r"[^.?!]+[.?!]*", turn))
    if not clauses:
        return None
    last = clauses[-1]
    if not last.group().strip() and len(clauses) > 1:
        last = clauses[-2]
    text, start = last.group(), last.start()
    words = list(re.finditer(r"\S+", text))
    if len(words) > max_words:
        start += words[-max_words].start()
        text = turn[start:last.end()]
    return start if _QUESTION.search(text) else None


def _windows(s: Span) -> list[Span]:
    """Split a long turn into overlapping word windows so BM25 can rank its parts."""
    words = list(re.finditer(r"\S+", s.text))
    if len(words) <= LONG:
        return [s]
    out = []
    for i in range(0, len(words), STRIDE):
        chunk = words[i : i + WINDOW]
        a, b = chunk[0].start(), chunk[-1].end()
        out.append(Span(s.text[a:b], s.start + a, s.start + b))
        if i + WINDOW >= len(words):
            break
    return out


@dataclass
class SourceIndex:
    text: str
    sentences: list[Span]
    units: list[Span]
    tokens: list[list[str]]
    bm25: BM25
    facts: Facts
    numbers: set[str]
    by_name: dict[str, dict[str, list]] = field(default_factory=dict)

    @classmethod
    def build(cls, text: str) -> SourceIndex:
        sentences = split_sentences(text)
        normalized = [normalize(s.text) for s in sentences]
        units = [w for s in sentences for w in _windows(s)]
        tokens = [canonical_tokens(normalize(u.text)) for u in units]
        facts = Facts()
        for i, (s, norm) in enumerate(zip(sentences, normalized, strict=True)):
            f = extract(norm, offset=s.start)
            q_start = _question_start(norm) if _CLINICIAN.match(s.text) else None
            if q_start is not None:
                nxt = sentences[i + 1].text if i + 1 < len(sentences) else ""
                pol = _answer_polarity(nxt) if _PATIENT.match(nxt) else "asked"
                f.findings = [replace(x, polarity=pol) if x.polarity == "affirmed" and x.start - s.start >= q_start
                              else x for x in f.findings]
            facts.measurements += f.measurements
            facts.meds += f.meds
            facts.findings += f.findings
            facts.laterality += f.laterality
            facts.demographics += f.demographics
        numbers = {normalize_number(n) for n in
                   re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?!\d|\.\d)", replace_word_numbers(" ".join(normalized)))}

        by_name: dict[str, dict[str, list]] = {
            "meas": defaultdict(list), "med": defaultdict(list), "find": defaultdict(list),
            "lat": defaultdict(list), "demo": defaultdict(list),
        }
        for m in facts.measurements:
            by_name["meas"][m.name].append(m)
        for m in facts.meds:
            by_name["med"][m.name].append(m)
        for f in facts.findings:
            by_name["find"][f.name].append(f)
        for la in facts.laterality:
            by_name["lat"][la.part].append(la)
        for d in facts.demographics:
            by_name["demo"][d.kind].append(d)
        return cls(text, sentences, units, tokens, BM25(tokens), facts, numbers, by_name)

    def sentence_at(self, pos: int) -> Span | None:
        for s in self.sentences:
            if s.start <= pos < s.end:
                return s
        return None

    def top_k(self, claim_tokens: list[str], k: int = 3) -> list[tuple[Span, float, list[str]]]:
        if not self.units:
            return []
        scores = self.bm25.scores(claim_tokens)
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:k]
        return [(self.units[i], scores[i], self.tokens[i]) for i in ranked if scores[i] > 0]
