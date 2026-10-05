"""Normalize spoken-language numbers and units so they can be compared with written notes.

Transcripts say "one sixty nine over seventy four", "seven. one", "twenty eighteen"
and "eighty milligrams"; notes write "169/74", "7.1", "2018" and "80 mg".
Normalization only ever shortens text, so character offsets into a normalized
sentence still fall inside the original sentence.
"""

from __future__ import annotations

import re

UNITS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9}
TEENS = {"ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
         "seventeen": 17, "eighteen": 18, "nineteen": 19}
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
SCALES = {"hundred": 100, "thousand": 1000}
NUMBER_WORDS = set(UNITS) | set(TEENS) | set(TENS) | set(SCALES)

_TOKEN = re.compile(r"[A-Za-z]+|\d+(?:\.\d+)?|\s+|.", re.DOTALL)
_UNIT_WORDS = [
    (re.compile(r"\b(\d{1,3}),(\d{3})\b"), r"\1\2"),  # "1,000" -> "1000"
    (re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:milligrams?|mgs)\b", re.I), r"\1 mg"),
    (re.compile(r"\b(\d+(?:\.\d+)?)\s*micrograms?\b", re.I), r"\1 mcg"),
    (re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:milliliters?|mls)\b", re.I), r"\1 ml"),
    (re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:percent|per cent)\b", re.I), r"\1%"),
    (re.compile(r"\b(\d{2,3})\s+over\s+(\d{2,3})\b", re.I), r"\1/\2"),
]


def _small(words: list[str], i: int) -> tuple[int, int] | None:
    """Parse 0-99 starting at i: 'sixty eight', 'fifteen', 'seven'."""
    if i >= len(words):
        return None
    w = words[i]
    if w in TENS:
        v, j = TENS[w], i + 1
        if j < len(words) and words[j] in UNITS and words[j] != "zero":
            v, j = v + UNITS[words[j]], j + 1
        return v, j
    if w in TEENS:
        return TEENS[w], i + 1
    if w in UNITS:
        return UNITS[w], i + 1
    return None


def _number(words: list[str], i: int) -> tuple[int, int] | None:
    first = _small(words, i)
    if first is None:
        return None
    v, j = first
    used_scale = False
    if j < len(words) and words[j] in SCALES:
        v, j, used_scale = v * SCALES[words[j]], j + 1, True
        if j < len(words) and words[j] == "and":
            j += 1
        if words[j - 1] == "thousand" and j < len(words) and _small(words, j):
            sub = _number(words, j)
            if sub:
                v, j = v + sub[0], sub[1]
        elif j < len(words) and (rest := _small(words, j)):
            v, j = v + rest[0], rest[1]
        return v, j
    if not used_scale and j < len(words):
        nxt = _small(words, j)
        if nxt and nxt[0] >= 10:
            if 1 <= v <= 9:  # "one twenty eight" -> 128, "one eighteen" -> 118
                return v * 100 + nxt[0], nxt[1]
            if 10 <= v <= 99 and words[i] not in UNITS and (j - i) == 1:  # "twenty eighteen" -> 2018
                return v * 100 + nxt[0], nxt[1]
    return v, j


def spoken_to_digits(text: str) -> str:
    """Rewrite spoken numbers as digits; leaves everything else untouched."""
    pieces = _TOKEN.findall(text)
    out: list[str] = []
    k = 0
    while k < len(pieces):
        word_idx: list[int] = []  # indices of the next run of number words (and separators)
        m = k
        while m < len(pieces):
            p = pieces[m].lower()
            if p in NUMBER_WORDS or (p == "and" and word_idx) or (p.isspace() and word_idx) or (p == "-" and word_idx):
                if not p.isspace() and p != "-":
                    word_idx.append(m)
                m += 1
            else:
                break
        if not word_idx:
            out.append(pieces[k])
            k += 1
            continue
        while pieces[word_idx[-1]].lower() == "and":
            word_idx.pop()
        words = [pieces[x].lower() for x in word_idx]
        end_piece = word_idx[-1] + 1
        nums, i = [], 0
        while i < len(words):
            parsed = _number(words, i)
            if parsed is None:
                nums.append(words[i])
                i += 1
            else:
                nums.append(str(parsed[0]))
                i = parsed[1]
        # decimal: "<number>. <digit words>" or "<number> point <digit words>"
        rest = "".join(pieces[end_piece:end_piece + 16]).lower()
        dm = re.match(r"(\.\s*|\s+point\s+)((?:(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)\s?)+)", rest)
        text_out = " ".join(nums)
        if dm and nums and nums[-1].isdigit():
            consumed = 0
            target = len(dm.group(0).rstrip())
            acc = ""
            while consumed < target and end_piece < len(pieces):
                acc += pieces[end_piece]
                end_piece += 1
                consumed = len(acc)
            digits = "".join(str(UNITS.get(w, 0)) for w in dm.group(2).split())
            text_out = " ".join(nums[:-1] + [f"{nums[-1]}.{digits}"])
        out.append(text_out)
        k = end_piece
    return "".join(out)


def normalize(text: str) -> str:
    text = spoken_to_digits(text)
    for pat, repl in _UNIT_WORDS:
        text = pat.sub(repl, text)
    return text
