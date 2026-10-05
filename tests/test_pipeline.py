import pytest

from clinaudit.config import Settings
from clinaudit.pipeline import Auditor, InputTooLarge, make_verifier


def test_note_is_split_and_headers_skipped(auditor, source):
    res = auditor.audit(source, note="Hospital Course:\nCreatinine 4.1.\nShe denies chest pain.")
    assert [c.text for c in res.claims] == ["Creatinine 4.1.", "She denies chest pain."]
    assert res.claims[0].start is not None
    assert res.summary.claims == 2 and res.summary.contradicted == 1 and res.summary.supported == 1
    assert res.summary.flagged_rate == 0.5


def test_limits():
    a = Auditor(Settings(_env_file=None, max_source_chars=10, max_claims=1))
    with pytest.raises(InputTooLarge):
        a.audit("x" * 11, note="ok")
    with pytest.raises(InputTooLarge):
        a.audit("short", claims=["a b", "c d"])


def test_empty_note(auditor, source):
    assert auditor.audit(source, note="   ").summary.claims == 0


def test_unknown_backend():
    with pytest.raises(ValueError):
        make_verifier("magic", Settings(_env_file=None))


def test_llm_backend_requires_key():
    with pytest.raises(RuntimeError):
        make_verifier("llm", Settings(_env_file=None, llm_api_key=""))
