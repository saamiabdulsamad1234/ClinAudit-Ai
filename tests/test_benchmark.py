"""Regression gate on the committed synthetic benchmark. See README for what these numbers do and do not mean."""

import json
from pathlib import Path

from clinaudit.config import Settings
from clinaudit.eval.evaluate import evaluate, load
from clinaudit.eval.generate import generate
from clinaudit.pipeline import Auditor

DATA = Path(__file__).resolve().parents[1] / "data" / "eval"


def test_committed_benchmark_is_reproducible():
    rows = [json.loads(line) for line in (DATA / "dev.jsonl").read_text().splitlines()]
    assert generate(len(rows), seed=1, bank="A", split="dev") == rows


def test_rules_do_not_regress():
    auditor = Auditor(Settings(_env_file=None))
    dev = evaluate(load(DATA / "dev.jsonl"), auditor)
    test = evaluate(load(DATA / "test.jsonl"), auditor)
    assert dev["f1"] >= 0.98
    assert test["recall"] >= 0.95
    assert test["precision"] >= 0.45
