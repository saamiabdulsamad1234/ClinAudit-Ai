"""Score a backend on the labeled benchmark.

Metrics are computed at the claim (sentence) level:
  * flagging precision / recall / F1, where "flagged" = CONTRADICTED or UNSUPPORTED;
  * recall per injected error type;
  * false-positive rate on faithful sentences;
  * category accuracy: of the hallucinations caught, how many got the right label.
"""

from __future__ import annotations

import argparse
import json
import time
from collections import Counter, defaultdict
from pathlib import Path

from ..config import Settings
from ..pipeline import Auditor, make_verifier
from ..retrieval import SourceIndex
from ..schemas import ReasonCode
from ..verifiers.rules import ClaimContext, RulesVerifier, Verdict


class LexicalOnlyVerifier:
    """Baseline: flag a claim only when its wording is poorly grounded in the source."""

    name = "lexical-baseline"

    def __init__(self, threshold: float):
        self.rules = RulesVerifier(low_support_threshold=threshold)

    def verify(self, ctx: ClaimContext, index: SourceIndex) -> Verdict:
        v = self.rules.verify(ctx, index)
        v.reasons = [r for r in v.reasons if r.code == ReasonCode.LOW_LEXICAL_SUPPORT]
        return v


def load(path: str | Path) -> list[dict]:
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def evaluate(cases: list[dict], auditor: Auditor, collect_errors: int = 0) -> dict:
    tp = fp = fn = tn = 0
    by_type: dict[str, Counter] = defaultdict(Counter)
    cat_ok = 0
    errors: list[dict] = []
    note_tp = note_fn = note_fp = note_tn = 0
    t0 = time.perf_counter()
    for case in cases:
        res = auditor.audit(case["source"], claims=[c["text"] for c in case["claims"]])
        note_has_err = any(c["gold"] != "SUPPORTED" for c in case["claims"])
        note_flag = False
        for gold, pred in zip(case["claims"], res.claims, strict=True):
            g = gold["gold"] != "SUPPORTED"
            p = pred.label.value != "SUPPORTED"
            note_flag |= p
            if g:
                by_type[gold["type"]]["n"] += 1
                if p:
                    tp += 1
                    by_type[gold["type"]]["caught"] += 1
                    cat_ok += pred.label.value == gold["gold"]
                else:
                    fn += 1
            else:
                if p:
                    fp += 1
                else:
                    tn += 1
            if (g != p) and len(errors) < collect_errors:
                errors.append({"id": case["id"], "gold": gold["gold"], "type": gold["type"], "pred": pred.label.value,
                               "text": pred.text, "reasons": [r.message for r in pred.reasons]})
        if note_has_err:
            note_tp += note_flag
            note_fn += not note_flag
        else:
            note_fp += note_flag
            note_tn += not note_flag
    elapsed = time.perf_counter() - t0
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return {
        "backend": auditor.verifier.name,
        "cases": len(cases),
        "claims": tp + fp + fn + tn,
        "hallucinated": tp + fn,
        "confusion_matrix": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
        "precision": round(prec, 3),
        "recall": round(rec, 3),
        "f1": round(f1, 3),
        "false_positive_rate": round(fp / (fp + tn), 3) if fp + tn else 0.0,
        "category_accuracy": round(cat_ok / tp, 3) if tp else 0.0,
        "note_recall": round(note_tp / (note_tp + note_fn), 3) if note_tp + note_fn else 0.0,
        "clean_note_false_alarm_rate": round(note_fp / (note_fp + note_tn), 3) if note_fp + note_tn else 0.0,
        "recall_by_type": {t: round(c["caught"] / c["n"], 3) for t, c in sorted(by_type.items())},
        "n_by_type": {t: c["n"] for t, c in sorted(by_type.items())},
        "ms_per_note": round(1000 * elapsed / max(len(cases), 1), 2),
        "errors": errors,
    }


def to_markdown(results: list[tuple[str, dict]]) -> str:
    lines = ["| split | backend | precision | recall | F1 | FP rate | category acc. | ms/note |",
             "|---|---|---|---|---|---|---|---|"]
    for split, r in results:
        lines.append(f"| {split} | {r['backend']} | {r['precision']:.3f} | {r['recall']:.3f} | {r['f1']:.3f} | "
                     f"{r['false_positive_rate']:.3f} | {r['category_accuracy']:.3f} | {r['ms_per_note']} |")
    lines += ["", "Confusion matrix (sentences; positive = has an injected error):", "",
              "| split | backend | errors flagged (TP) | errors missed (FN) | faithful flagged (FP) | faithful passed (TN) |",
              "|---|---|---|---|---|---|"]
    for split, r in results:
        m = r["confusion_matrix"]
        lines.append(f"| {split} | {r['backend']} | {m['tp']} | {m['fn']} | {m['fp']} | {m['tn']} |")
    types = sorted({t for _, r in results for t in r["recall_by_type"]})
    lines += ["", "Recall by error type:", "", "| split | backend | " + " | ".join(types) + " |",
              "|---|---|" + "---|" * len(types)]
    for split, r in results:
        lines.append(f"| {split} | {r['backend']} | " + " | ".join(
            f"{r['recall_by_type'].get(t, float('nan')):.2f}" for t in types) + " |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="data/eval")
    ap.add_argument("--splits", nargs="+", default=["dev", "test"])
    ap.add_argument("--backends", nargs="+", default=["lexical-baseline", "rules"])
    ap.add_argument("--out", default="results")
    ap.add_argument("--show-errors", type=int, default=0, help="print N misclassified claims per run")
    args = ap.parse_args(argv)

    settings = Settings()
    results: list[tuple[str, dict]] = []
    for split in args.splits:
        cases = load(Path(args.data) / f"{split}.jsonl")
        for backend in args.backends:
            verifier = (LexicalOnlyVerifier(settings.low_support_threshold) if backend == "lexical-baseline"
                        else make_verifier(backend, settings))
            r = evaluate(cases, Auditor(settings, verifier), collect_errors=args.show_errors)
            results.append((split, r))
            if args.show_errors:
                print(f"\n--- {split}/{backend} errors ---")
                for e in r["errors"]:
                    print(json.dumps(e))
    md = to_markdown(results)
    print(md)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.md").write_text(md + "\n")
    (out / "results.json").write_text(json.dumps(
        [{"split": s, **{k: v for k, v in r.items() if k != "errors"}} for s, r in results], indent=2) + "\n")


if __name__ == "__main__":
    main()
