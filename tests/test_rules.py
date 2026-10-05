import pytest

from tests.conftest import codes, labels


@pytest.mark.parametrize(
    "claim, code",
    [
        ("Creatinine 4.1 mg/dL on admission.", "NUMERIC_MISMATCH"),
        ("BP 120/80 on arrival.", "NUMERIC_MISMATCH"),
        ("Ceftriaxone 2 g daily was started.", "DOSE_MISMATCH"),
        ("Metformin was continued.", "MED_STATUS_CONFLICT"),
        ("She reports chest pain.", "NEGATION_CONFLICT"),
        ("She denies fever.", "NEGATION_CONFLICT"),
        ("Left lower lobe consolidation on CXR.", "LATERALITY_CONFLICT"),
        ("58-year-old woman with cough.", "DEMOGRAPHIC_MISMATCH"),
        ("72-year-old man with cough.", "DEMOGRAPHIC_MISMATCH"),
    ],
)
def test_contradictions(auditor, source, claim, code):
    assert code in codes(auditor, source, claim)
    assert labels(auditor, source, [claim]) == ["CONTRADICTED"]


@pytest.mark.parametrize(
    "claim, code",
    [
        ("Vancomycin 1 g IV was started.", "MEDICATION_NOT_IN_SOURCE"),
        ("She had a syncopal episode.", "FINDING_NOT_IN_SOURCE"),
        ("Pleural effusion was confirmed.", "CERTAINTY_INFLATION"),
        ("Troponin was 0.04.", "MEASUREMENT_NOT_IN_SOURCE"),
        ("Code status was changed to DNR after a family meeting.", "LOW_LEXICAL_SUPPORT"),
        ("Symptoms began 9 days ago.", "NUMBER_NOT_IN_SOURCE"),
    ],
)
def test_unsupported(auditor, source, claim, code):
    assert code in codes(auditor, source, claim)
    assert labels(auditor, source, [claim]) == ["UNSUPPORTED"]


@pytest.mark.parametrize(
    "claim",
    [
        "72-year-old woman admitted with cough and fever.",
        "She denies chest pain and hemoptysis.",
        "HR 112, BP 98/62.",
        "Creatinine was 1.4 mg/dL, up from 0.9.",
        "Creatinine was 124 umol/L.",
        "Chest x-ray showed right lower lobe consolidation.",
        "Possible pleural effusion.",
        "Rocephin 1 g IV daily was continued.",
        "Metformin was held.",
        "SpO2 91% on room air.",
    ],
)
def test_faithful_claims_pass(auditor, source, claim):
    assert labels(auditor, source, [claim]) == ["SUPPORTED"], codes(auditor, source, claim)


def test_rounding_allowed_but_not_large_relative_change(auditor):
    src = "Creatinine 2.31 mg/dL. Troponin 0.05."
    assert labels(auditor, src, ["Creatinine 2.3.", "Troponin 0.1."]) == ["SUPPORTED", "CONTRADICTED"]


def test_conflict_reports_the_source_span(auditor, source):
    reason = auditor.audit(source, claims=["Creatinine 4.1."]).claims[0].reasons[0]
    span = reason.source[0]
    assert source[span.start : span.end] == span.text
    assert "1.4" in span.text
