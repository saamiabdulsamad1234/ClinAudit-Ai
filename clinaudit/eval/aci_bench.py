"""Real-language check on ACI-Bench (Yim et al., Scientific Data 2023, CC BY 4.0).

ACI-Bench pairs doctor-patient conversations with clinician-written visit
notes. Here the conversation is the source and the clinician note is audited
against it. Clinician notes are mostly faithful, so the share of sentences
flagged is an upper bound on the false-alarm rate on real clinical language.
(Not every flag is false: notes sometimes contain details that are not in the
transcript, such as a patient's surname or a dictated exam.)

The data is not vendored; `clinaudit aci --download` fetches it from the
authors' GitHub. Please cite the ACI-Bench paper if you use it.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
import time
from collections import Counter, defaultdict
from pathlib import Path

import httpx

from ..config import Settings
from ..pipeline import Auditor, make_verifier
from ..text import is_claim, is_header, split_sentences

SPLITS = ["train", "valid", "clinicalnlp_taskB_test1", "clinicalnlp_taskC_test2", "clef_taskC_test3"]
DEV_SPLITS = ["train"]
RAW = "https://raw.githubusercontent.com/wyim/aci-bench/main/data/challenge_data/{split}.csv"
CITATION = (
    "Yim, W., Fu, Y., Ben Abacha, A., Snider, N., Lin, T., Yetisgen, M. ACI-BENCH: a Novel Ambient Clinical "
    "Intelligence Dataset for Benchmarking Automatic Visit Note Generation. Scientific Data 10, 586 (2023)."
)


def download(data_dir: str | Path) -> None:
    out = Path(data_dir)
    out.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=60, follow_redirects=True) as client:
        for split in SPLITS:
            r = client.get(RAW.format(split=split))
            r.raise_for_status()
            (out / f"{split}.csv").write_bytes(r.content)
            print(f"downloaded {split}.csv ({len(r.content) // 1024} KB)")


def _clean_dialogue(text: str) -> str:
    text = re.sub(r"\[doctor\]", "Doctor:", text)
    text = re.sub(r"\[patient\]", "Patient:", text)
    text = re.sub(r"\[patient_guest\]|\[doctor_guest\]", "Other:", text)
    return re.sub(r" ([,.?!%])", r"\1", text)  # "45 %" -> "45%", "okay ." -> "okay."


def _note_claims(note: str) -> list[dict]:
    claims, section = [], "NONE"
    for sp in split_sentences(note):
        if is_header(sp.text):
            section = sp.text.strip().rstrip(":").upper()
            continue
        if not is_claim(sp.text):
            continue
        claims.append({"text": sp.text, "section": section})
    return claims


def load(split: str, data_dir: str | Path) -> list[dict]:
    csv.field_size_limit(10**9)
    with open(Path(data_dir) / f"{split}.csv", newline="") as f:
        rows = list(csv.DictReader(f))
    return [{"id": f"{split}/{r['encounter_id']}", "split": split, "source": _clean_dialogue(r["dialogue"]),
             "claims": _note_claims(r["note"])} for r in rows]


_NEG_FLIP = [(re.compile(r"\b[Dd]enies\b"), "Reports"), (re.compile(r"\bdenies\b"), "reports"),
             (re.compile(r"\b[Nn]egative for\b"), "Positive for"), (re.compile(r"\b[Nn]o\b"), "Has")]


def inject_errors(cases: list[dict], seed: int = 0) -> list[dict]:
    """Copy each case and plant up to three errors in the clinician note, each labeled.

    * foreign:  a sentence from a different encounter's note is inserted (should be unsupported)
    * number:   a number that the transcript does contain is changed (should be flagged)
    * negation: a sentence that denies a finding the transcript negates is flipped to affirm it
    """
    from ..facts import extract
    from ..normalize import normalize
    from ..retrieval import SourceIndex

    rng = random.Random(seed)
    pool = [(c["id"], cl["text"]) for c in cases for cl in c["claims"]
            if len(cl["text"].split()) >= 8 and cl["section"] not in ("CHIEF COMPLAINT",)]
    out = []
    for case in cases:
        claims = [dict(c, gold="SUPPORTED", type=None) for c in case["claims"]]
        idx = SourceIndex.build(case["source"])
        # number
        cands = []
        for i, c in enumerate(claims):
            for m in re.finditer(r"(?<![\w./])(\d+(?:\.\d+)?)(?![\w/])", normalize(c["text"])):
                if m.group(1) in idx.numbers and m.group(1) in c["text"] and float(m.group(1)) >= 2:
                    cands.append((i, m.group(1)))
        if cands:
            i, num = rng.choice(cands)
            v = float(num)
            new = f"{v * 1.6:.1f}" if "." in num else str(int(v * 2) if v < 50 else int(v + rng.choice([-25, 25])))
            claims[i] = dict(claims[i], text=claims[i]["text"].replace(num, new, 1), gold="FLAG", type="number")
        # negation
        cands = [i for i, c in enumerate(claims) if c["gold"] == "SUPPORTED"
                 and any(f.polarity == "negated" and {x.polarity for x in idx.by_name["find"].get(f.name, [])} == {"negated"}
                         for f in extract(c["text"]).findings)]
        if cands:
            i = rng.choice(cands)
            text = claims[i]["text"]
            for pat, repl in _NEG_FLIP:
                if pat.search(text):
                    claims[i] = dict(claims[i], text=pat.sub(repl, text, count=1), gold="FLAG", type="negation")
                    break
        # foreign sentence
        other = [t for cid, t in pool if cid != case["id"]]
        if other:
            pos = rng.randrange(len(claims) + 1)
            claims.insert(pos, {"text": rng.choice(other), "section": "INSERTED", "gold": "FLAG", "type": "foreign"})
        out.append(dict(case, claims=claims))
    return out


def injected_report(cases: list[dict], auditor: Auditor) -> dict:
    caught: Counter[str] = Counter()
    total: Counter[str] = Counter()
    clean_n = clean_flag = 0
    for case in inject_errors(cases):
        res = auditor.audit(case["source"], claims=[c["text"] for c in case["claims"]])
        for gold, cl in zip(case["claims"], res.claims, strict=True):
            flagged = cl.label.value != "SUPPORTED"
            if gold["gold"] == "FLAG":
                total[gold["type"]] += 1
                caught[gold["type"]] += flagged
            else:
                clean_n += 1
                clean_flag += flagged
    return {
        "recall_by_type": {t: round(caught[t] / total[t], 3) for t in sorted(total)},
        "n_by_type": dict(sorted(total.items())),
        "recall": round(sum(caught.values()) / max(sum(total.values()), 1), 3),
        "clean_flag_rate": round(clean_flag / max(clean_n, 1), 3),
    }


def flag_report(cases: list[dict], auditor: Auditor, sample: int = 0, seed: int = 0) -> dict:
    n = flagged = 0
    by_code: Counter[str] = Counter()
    by_section: dict[str, Counter] = defaultdict(Counter)
    flags = []
    t0 = time.perf_counter()
    for case in cases:
        res = auditor.audit(case["source"], claims=[c["text"] for c in case["claims"]])
        for meta, cl in zip(case["claims"], res.claims, strict=True):
            n += 1
            by_section[meta["section"]]["n"] += 1
            if cl.label.value != "SUPPORTED":
                flagged += 1
                by_section[meta["section"]]["flagged"] += 1
                codes = sorted({r.code.value for r in cl.reasons})
                by_code.update(codes)
                flags.append({"id": case["id"], "section": meta["section"], "label": cl.label.value,
                              "text": cl.text, "codes": codes, "reasons": [r.message for r in cl.reasons],
                              "source": [s.text for r in cl.reasons for s in r.source][:2]})
    rng = random.Random(seed)
    return {
        "backend": auditor.verifier.name,
        "notes": len(cases),
        "sentences": n,
        "flagged": flagged,
        "flag_rate": round(flagged / n, 3) if n else 0.0,
        "contradicted_rate": round(sum(f["label"] == "CONTRADICTED" for f in flags) / n, 3) if n else 0.0,
        "by_code": dict(by_code.most_common()),
        "by_section": {s: {"sentences": c["n"], "flag_rate": round(c["flagged"] / c["n"], 3)}
                       for s, c in sorted(by_section.items(), key=lambda kv: -kv[1]["n"]) if c["n"] >= 20},
        "ms_per_note": round(1000 * (time.perf_counter() - t0) / max(len(cases), 1), 1),
        "sample": rng.sample(flags, min(sample, len(flags))),
    }


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="data/aci_bench")
    ap.add_argument("--download", action="store_true")
    ap.add_argument("--backend", default="rules")
    ap.add_argument("--sample", type=int, default=0, help="write N random flags per split for review")
    ap.add_argument("--out", default="results")
    ap.add_argument("--dev-only", action="store_true", help="score only the train split (use while tuning)")
    args = ap.parse_args(argv)
    if args.download or not (Path(args.data) / "train.csv").exists():
        download(args.data)

    settings = Settings()
    auditor = Auditor(settings, make_verifier(args.backend, settings))
    groups = {"dev (train)": DEV_SPLITS, "held-out (valid + 3 test sets)": [s for s in SPLITS if s not in DEV_SPLITS]}
    if args.dev_only:
        groups.pop("held-out (valid + 3 test sets)")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    report = {}
    for name, splits in groups.items():
        cases = [c for s in splits for c in load(s, args.data)]
        report[name] = flag_report(cases, auditor, sample=args.sample)
        r = report[name]
        r["injected"] = injected_report(cases, auditor)
        print(f"{name}: {r['notes']} notes, {r['sentences']} sentences, flag rate {r['flag_rate']:.1%} "
              f"(contradicted {r['contradicted_rate']:.1%}), {r['ms_per_note']} ms/note")
        print("  by reason:", r["by_code"])
        print("  injected errors:", r["injected"])
    if args.dev_only:
        return
    (out / f"aci_bench_{args.backend}.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
