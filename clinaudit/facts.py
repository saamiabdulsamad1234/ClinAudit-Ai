"""Deterministic extraction of checkable clinical facts from a sentence.

The extractor pulls out the facts that matter most when an AI-written note
drifts from the record: lab/vital values, medication doses and status,
negated vs affirmed findings, laterality and demographics.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import cache

from . import lexicon as lx


# ---------------------------------------------------------------------------
# Fact types
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Measurement:
    name: str
    value: tuple[float, ...]  # (x,) or (systolic, diastolic)
    decimals: int
    converted: bool
    text: str
    start: int
    end: int


@dataclass(frozen=True)
class MedMention:
    name: str
    doses: tuple[tuple[float, str], ...]
    status: str | None  # "active" | "stopped" | None
    text: str
    start: int
    end: int


@dataclass(frozen=True)
class Finding:
    name: str
    polarity: str  # "affirmed" | "negated" | "uncertain"
    text: str
    start: int
    end: int


@dataclass(frozen=True)
class Laterality:
    part: str
    side: str
    text: str
    start: int
    end: int


@dataclass(frozen=True)
class Demographic:
    kind: str  # "age" | "sex"
    value: str
    text: str
    start: int
    end: int


@dataclass
class Facts:
    measurements: list[Measurement] = field(default_factory=list)
    meds: list[MedMention] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    laterality: list[Laterality] = field(default_factory=list)
    demographics: list[Demographic] = field(default_factory=list)
    numbers: list[tuple[str, int, int]] = field(default_factory=list)  # numbers not explained above


# ---------------------------------------------------------------------------
# Regex construction
# ---------------------------------------------------------------------------
def _alias_regex(table: dict[str, list[str]]) -> tuple[re.Pattern[str], dict[str, str]]:
    alias_to_canon = {}
    for canon, aliases in table.items():
        for a in aliases:
            alias_to_canon[a.lower()] = canon
    ordered = sorted(alias_to_canon, key=len, reverse=True)
    pattern = r"(?<![\w+/-])(" + "|".join(re.escape(a) for a in ordered) + r")(?![\w])"
    return re.compile(pattern, re.IGNORECASE), alias_to_canon


@cache
def _patterns():
    return {
        "meas": _alias_regex(lx.MEASUREMENTS),
        "med": _alias_regex(lx.MEDICATIONS),
        "find": _alias_regex(lx.FINDINGS),
        "part": _alias_regex(lx.BODY_PARTS),
    }


_NUM = r"(\d+(?:\.\d+)?)"
_NUMBER_RE = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)(?!\d|\.\d)")
_BP_RE = re.compile(r"(\d{2,3})\s*/\s*(\d{2,3})")
_UNIT_RE = re.compile(
    r"\s*(mg/dl|umol/l|µmol/l|μmol/l|mmol/l|g/dl|g/l|meq/l|ng/ml|ng/l|pg/ml|k/ul|x10\^?9/l|%|bpm|°\s?[cf]|deg\s?[cf]|[cf]\b|ml/hr|ml/h|ml/kg/hr|ml)?",
    re.IGNORECASE,
)
# Words allowed between a lab name and its value ("creatinine is elevated at 2.3").
_FILLER_RE = re.compile(
    r"^[\s:=,(]*(?:(?:is|was|were|of|at|to|level|levels|count|now|initially|currently|measured|"
    r"peaked|peaking|elevated|increased|decreased|rose|fell|remains|remained|returned|came|back|"
    r"recorded|reading|value|on|admission|arrival|baseline|serum|the|a|an|around|approximately|"
    r"about|~|went|up|down|from|has|had|been|bumped|trended|trending)\s*[:=,]?\s*){0,5}$",
    re.IGNORECASE,
)
# Connectors allowed between multiple values of one lab ("1.1 to 2.3").
_CONNECT_RE = re.compile(
    r"^\s*(?:,|to|->|→|then|and|from|up from|down from|\(?baseline|\(|peaking at|peaked at|"
    r"increased to|decreased to|rising to|falling to)?\s*(?:of\s*)?$",
    re.IGNORECASE,
)
_DOSE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(" + "|".join(lx.DOSE_UNITS) + r")\b", re.IGNORECASE)
_AGE_RE = re.compile(
    r"(?:\b(\d{1,3})\s*[- ]?\s*(?:year|yr)s?[- ]?old\b|\b(\d{1,3})\s*(?:yo|y/o|y\.o\.)(?!\w)|\bage[ds]?\s*(\d{1,3})\b)",
    re.IGNORECASE,
)
_AGE_SEX_SHORT_RE = re.compile(r"(?<![\d.])(\d{1,3})(?:\s*(?:yo|y/o|y\.o\.)\s*|)([MF])\b")
_SIDE_RE = re.compile(r"(?<![\w/])(" + "|".join(sorted(lx.SIDES, key=len, reverse=True)) + r")\b\s+", re.IGNORECASE)
_SEX_RE = re.compile(r"\b(" + "|".join(lx.SEX_TERMS) + r")\b", re.IGNORECASE)
_WORD_NUMBERS = {
    "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
    "eight": "8", "nine": "9", "ten": "10", "twelve": "12", "fourteen": "14", "twenty": "20",
}
_WORD_NUM_RE = re.compile(r"\b(" + "|".join(_WORD_NUMBERS) + r")\b", re.IGNORECASE)


def _phrase_re(phrases: list[str]) -> re.Pattern[str]:
    ordered = sorted(phrases, key=len, reverse=True)
    return re.compile(r"(?<![\w/])(" + "|".join(re.escape(p) for p in ordered) + r")(?![\w])", re.IGNORECASE)


_NEG_PRE = _phrase_re(lx.NEGATION_PRE)
_NEG_POST = _phrase_re(lx.NEGATION_POST)
_UNC_PRE = _phrase_re(lx.UNCERTAIN_PRE)
_TERMINATOR = _phrase_re(lx.SCOPE_TERMINATORS)
_STOP_CUE = _phrase_re(lx.MED_STOP_CUES)
_ACTIVE_CUE = _phrase_re(lx.MED_ACTIVE_CUES)
_MED_NEG = re.compile(r"\b(no|not|without|never)\b(?:\s+\w+){0,2}\s*$", re.IGNORECASE)


def _decimals(raw: str) -> int:
    return len(raw.split(".")[1]) if "." in raw else 0


def normalize_number(raw: str) -> str:
    v = float(raw)
    return str(int(v)) if v == int(v) else f"{v:g}"


def replace_word_numbers(text: str) -> str:
    return _WORD_NUM_RE.sub(lambda m: _WORD_NUMBERS[m.group(1).lower()], text)


# ---------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------
def extract(sentence: str, offset: int = 0) -> Facts:
    """Extract facts from one sentence. Offsets are shifted by `offset`."""
    facts = Facts()
    claimed: list[tuple[int, int]] = []  # character ranges already explained (for generic numbers)

    _extract_measurements(sentence, offset, facts, claimed)
    _extract_meds(sentence, offset, facts, claimed)
    _extract_findings(sentence, offset, facts)
    _extract_laterality(sentence, offset, facts)
    _extract_demographics(sentence, offset, facts, claimed)

    for m in _NUMBER_RE.finditer(sentence):
        s, e = m.span(1)
        if any(a <= s < b for a, b in claimed):
            continue
        facts.numbers.append((normalize_number(m.group(1)), s + offset, e + offset))
    return facts


def _extract_measurements(sentence: str, offset: int, facts: Facts, claimed: list) -> None:
    pattern, canon = _patterns()["meas"]
    matches = list(pattern.finditer(sentence))
    for i, m in enumerate(matches):
        name = canon[m.group(1).lower()]
        end_limit = matches[i + 1].start() if i + 1 < len(matches) else len(sentence)
        window_start = m.end()
        window = sentence[window_start : min(end_limit, window_start + 60)]

        if name == "blood_pressure":
            bp = _BP_RE.search(window)
            if bp and _FILLER_RE.match(window[: bp.start()]):
                s, e = bp.start() + window_start, bp.end() + window_start
                facts.measurements.append(
                    Measurement(name, (float(bp.group(1)), float(bp.group(2))), 0, False,
                                sentence[m.start():e], m.start() + offset, e + offset)
                )
                claimed.append((s, e))
            continue

        prev_end = None
        for num in re.finditer(_NUM, window):
            gap = window[prev_end if prev_end is not None else 0 : num.start()]
            if prev_end is None:
                if not _FILLER_RE.match(gap):
                    break
            elif not _CONNECT_RE.match(gap):
                break
            raw = num.group(1)
            unit_m = _UNIT_RE.match(window, num.end())
            unit = (unit_m.group(1) or "").lower().replace(" ", "") if unit_m else ""
            value = float(raw)
            converted = False
            factor = lx.UNIT_CONVERSIONS.get((name, unit))
            if factor:
                value, converted = value * factor, True
            if name == "temperature" and (value > lx.FAHRENHEIT_THRESHOLD or unit.endswith("f")):
                value, converted = (value - 32) * 5 / 9, True
            s = num.start() + window_start
            e = (unit_m.end() if unit_m else num.end()) + window_start
            facts.measurements.append(
                Measurement(name, (value,), _decimals(raw), converted, sentence[m.start():e],
                            m.start() + offset, e + offset)
            )
            claimed.append((s, e))
            prev_end = unit_m.end() if unit_m else num.end()


def _extract_meds(sentence: str, offset: int, facts: Facts, claimed: list) -> None:
    pattern, canon = _patterns()["med"]
    matches = list(pattern.finditer(sentence))
    for i, m in enumerate(matches):
        name = canon[m.group(1).lower()]
        prev_end = matches[i - 1].end() if i > 0 else 0
        next_start = matches[i + 1].start() if i + 1 < len(matches) else len(sentence)
        before = sentence[max(prev_end, m.start() - 40) : m.start()]
        after = sentence[m.end() : min(next_start, m.end() + 50)]
        # Cut the "after" window at a clause break that introduces a new subject.
        after = re.split(r";|\.(?=\s|$)|,\s*(?=[a-z]+\s+(?:was|is|were)\b)", after, maxsplit=1)[0]

        doses = []
        for d in _DOSE_RE.finditer(after[:25]):
            unit = d.group(2).lower()
            unit = {"unit": "units", "u": "units"}.get(unit, unit)
            doses.append((float(d.group(1)), unit))
            claimed.append((m.end() + d.start(), m.end() + d.end()))

        status = None
        before_tail = before[-30:]
        if _STOP_CUE.search(after) or _STOP_CUE.search(before_tail) or _MED_NEG.search(before_tail):
            status = "stopped"
        elif _ACTIVE_CUE.search(before_tail) or _ACTIVE_CUE.search(after) or doses:
            status = "active"

        end = m.end() + (len(after) if doses else 0)
        facts.meds.append(
            MedMention(name, tuple(doses), status, sentence[m.start():end], m.start() + offset, end + offset)
        )


def _scope_before(sentence: str, pos: int, max_tokens: int = 10) -> str:
    """Text before `pos` that is still in the same negation scope."""
    head = sentence[:pos]
    cut = max(head.rfind("."), head.rfind(";"), head.rfind(":"))
    head = head[cut + 1 :]
    terms = list(_TERMINATOR.finditer(head))
    if terms:
        head = head[terms[-1].end() :]
    tokens = head.split()
    return " ".join(tokens[-max_tokens:])


def _extract_findings(sentence: str, offset: int, facts: Facts) -> None:
    pattern, canon = _patterns()["find"]
    for m in pattern.finditer(sentence):
        name = canon[m.group(1).lower()]
        scope = _scope_before(sentence, m.start())
        tail = " ".join(re.split(r"[.;,]", sentence[m.end() :], maxsplit=1)[0].split()[:5])
        neg = list(_NEG_PRE.finditer(scope))
        unc = list(_UNC_PRE.finditer(scope))
        if _NEG_POST.search(tail) or (neg and (not unc or neg[-1].start() > unc[-1].start())):
            polarity = "negated"
        elif unc:
            polarity = "uncertain"
        else:
            polarity = "affirmed"
        facts.findings.append(Finding(name, polarity, m.group(0), m.start() + offset, m.end() + offset))


def _extract_laterality(sentence: str, offset: int, facts: Facts) -> None:
    part_pattern, part_canon = _patterns()["part"]
    for side_m in _SIDE_RE.finditer(sentence):
        rest = sentence[side_m.end() : side_m.end() + 40]
        part_m = part_pattern.search(rest)
        if not part_m:
            continue
        between = rest[: part_m.start()].split()
        if len(between) > 2:
            continue
        side = lx.SIDES[side_m.group(1).lower()]
        part = part_canon[part_m.group(1).lower()]
        end = side_m.end() + part_m.end()
        facts.laterality.append(Laterality(part, side, sentence[side_m.start():end], side_m.start() + offset, end + offset))


def _extract_demographics(sentence: str, offset: int, facts: Facts, claimed: list) -> None:
    for m in _AGE_RE.finditer(sentence):
        grp = next(i for i in (1, 2, 3) if m.group(i))
        facts.demographics.append(Demographic("age", m.group(grp), m.group(0), m.start() + offset, m.end() + offset))
        claimed.append(m.span(grp))
    for m in _AGE_SEX_SHORT_RE.finditer(sentence):
        if not any(d.kind == "age" and d.start - offset == m.start() for d in facts.demographics):
            facts.demographics.append(Demographic("age", m.group(1), m.group(0), m.start() + offset, m.end() + offset))
            claimed.append(m.span(1))
        facts.demographics.append(
            Demographic("sex", "male" if m.group(2) == "M" else "female", m.group(0), m.start() + offset, m.end() + offset)
        )
    for m in _SEX_RE.finditer(sentence):
        facts.demographics.append(
            Demographic("sex", lx.SEX_TERMS[m.group(1).lower()], m.group(0), m.start() + offset, m.end() + offset)
        )
