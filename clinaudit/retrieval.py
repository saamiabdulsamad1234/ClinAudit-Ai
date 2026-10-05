"""Source indexing: sentence split, canonicalized tokens, BM25, and source facts."""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import cache

from . import lexicon as lx
from .facts import Facts, extract, normalize_number, replace_word_numbers
from .text import Span, content_tokens, split_sentences


@cache
def _canon_regex() -> tuple[re.Pattern[str], dict[str, str]]:
    table: dict[str, str] = {}
    for group in (lx.MEASUREMENTS, lx.MEDICATIONS, lx.FINDINGS):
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


@dataclass
class SourceIndex:
    text: str
    sentences: list[Span]
    tokens: list[list[str]]
    bm25: BM25
    facts: Facts
    numbers: set[str]
    by_name: dict[str, dict[str, list]] = field(default_factory=dict)

    @classmethod
    def build(cls, text: str) -> SourceIndex:
        sentences = split_sentences(text)
        tokens = [canonical_tokens(s.text) for s in sentences]
        facts = Facts()
        for s in sentences:
            f = extract(s.text, offset=s.start)
            facts.measurements += f.measurements
            facts.meds += f.meds
            facts.findings += f.findings
            facts.laterality += f.laterality
            facts.demographics += f.demographics
        numbers = {normalize_number(n) for n in re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?!\d|\.\d)", replace_word_numbers(text))}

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
        return cls(text, sentences, tokens, BM25(tokens), facts, numbers, by_name)

    def sentence_at(self, pos: int) -> Span | None:
        for s in self.sentences:
            if s.start <= pos < s.end:
                return s
        return None

    def top_k(self, claim_tokens: list[str], k: int = 3) -> list[tuple[Span, float, list[str]]]:
        if not self.sentences:
            return []
        scores = self.bm25.scores(claim_tokens)
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:k]
        return [(self.sentences[i], scores[i], self.tokens[i]) for i in ranked if scores[i] > 0]
