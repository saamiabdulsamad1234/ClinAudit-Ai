"""Sentence segmentation and tokenization that keep character offsets."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .lexicon import NOTE_FRAMING_WORDS, STOPWORDS

_ABBREVIATIONS = {
    "dr", "mr", "mrs", "ms", "vs", "e.g", "i.e", "approx", "pt", "hx", "st", "no", "q.d", "b.i.d",
    "t.i.d", "q.i.d", "p.r.n", "p.o", "i.v", "a.m", "p.m", "etc", "fig", "sr", "jr",
}
_BOUNDARY = re.compile(r"(?<=[.!?])\s+(?=[\"'(\[]?[A-Z0-9])|\n+|;\s+|(?<=\S)\s+[-*•]\s+")
_HEADER = re.compile(r"^\s*[A-Za-z][A-Za-z /&()-]{0,40}:\s*$")
_TOKEN = re.compile(r"[a-z0-9]+(?:[-/+'][a-z0-9]+)*\+?")


@dataclass(frozen=True)
class Span:
    text: str
    start: int
    end: int


def split_sentences(text: str) -> list[Span]:
    """Split clinical text into sentence-like spans with offsets.

    Handles newlines and bullet lines (common in notes), semicolons, decimals
    ("1.4") and common abbreviations ("Dr.", "b.i.d.").
    """
    spans: list[Span] = []
    start = 0
    pending_start: int | None = None
    for m in _BOUNDARY.finditer(text):
        piece_end = m.start()
        piece = text[start:piece_end]
        last_word = re.findall(r"([A-Za-z.]+)\.$", piece.rstrip())
        if last_word and last_word[-1].lower().rstrip(".") in _ABBREVIATIONS and "\n" not in m.group():
            if pending_start is None:
                pending_start = start
            start = m.end()
            continue
        s0 = pending_start if pending_start is not None else start
        pending_start = None
        _append(spans, text, s0, piece_end)
        start = m.end()
    s0 = pending_start if pending_start is not None else start
    _append(spans, text, s0, len(text))
    return spans


def _append(spans: list[Span], text: str, start: int, end: int) -> None:
    raw = text[start:end]
    lstrip = len(raw) - len(raw.lstrip(" \t-*•"))
    rstrip = len(raw) - len(raw.rstrip())
    s, e = start + lstrip, end - rstrip
    if e > s:
        spans.append(Span(text[s:e], s, e))


_CAPS_HEADER = re.compile(r"^\s*[A-Z][A-Z /&,()-]{2,60}$")


def is_header(sentence: str) -> bool:
    """True for section headers like 'Assessment and Plan:' or 'HISTORY OF PRESENT ILLNESS'."""
    s = sentence.strip()
    return bool(_HEADER.match(s)) or (bool(_CAPS_HEADER.match(s)) and len(s.split()) <= 6)


def is_claim(sentence: str) -> bool:
    """A checkable statement: not a section header and not a bare list marker like '2.'"""
    return bool(re.search(r"[A-Za-z]{2}", sentence)) and not is_header(sentence)


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


def _stem(tok: str) -> str:
    for suf in ("ies", "es", "s"):
        if len(tok) > 4 and tok.endswith(suf) and not tok.endswith("ss"):
            return tok[: -len(suf)] + ("y" if suf == "ies" else "")
    return tok


def content_tokens(text: str) -> list[str]:
    """Lower-cased, lightly stemmed, stopword-free tokens. Pure numbers are dropped
    (numbers are checked by the fact extractor, not by lexical overlap)."""
    out = []
    for tok in tokenize(text):
        if tok in STOPWORDS or tok in NOTE_FRAMING_WORDS or len(tok) < 2 or re.fullmatch(r"[\d.]+", tok):
            continue
        out.append(_stem(tok))
    return out
