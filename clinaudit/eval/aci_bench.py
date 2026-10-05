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
from ..text import is_header, split_sentences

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
        claims.append({"text": sp.text, "section": section})
    return claims


def load(split: str, data_dir: str | Path) -> list[dict]:
    csv.field_size_limit(10**9)
    with open(Path(data_dir) / f"{split}.csv", newline="") as f:
        rows = list(csv.DictReader(f))
    return [{"id": f"{split}/{r['encounter_id']}", "split": split, "source": _clean_dialogue(r["dialogue"]),
             "claims": _note_claims(r["note"])} for r in rows]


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
    args = ap.parse_args(argv)
    if args.download or not (Path(args.data) / "train.csv").exists():
        download(args.data)

    settings = Settings()
    auditor = Auditor(settings, make_verifier(args.backend, settings))
    groups = {"dev (train)": DEV_SPLITS, "held-out (valid + 3 test sets)": [s for s in SPLITS if s not in DEV_SPLITS]}
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    report = {}
    for name, splits in groups.items():
        cases = [c for s in splits for c in load(s, args.data)]
        report[name] = flag_report(cases, auditor, sample=args.sample)
        r = report[name]
        print(f"{name}: {r['notes']} notes, {r['sentences']} sentences, flag rate {r['flag_rate']:.1%} "
              f"(contradicted {r['contradicted_rate']:.1%}), {r['ms_per_note']} ms/note")
        print("  by reason:", r["by_code"])
    (out / f"aci_bench_{args.backend}.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
