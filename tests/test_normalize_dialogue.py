import pytest

from clinaudit.normalize import normalize
from clinaudit.retrieval import SourceIndex
from clinaudit.text import is_claim


@pytest.mark.parametrize(
    "spoken, written",
    [
        ("blood pressure one sixty nine over seventy four", "blood pressure 169/74"),
        ("your a1c was seven. one", "your a1c was 7.1"),
        ("a heart attack in twenty eighteen", "a heart attack in 2018"),
        ("temperature ninety eight. seven", "temperature 98.7"),
        ("lasix 80 milligrams once a day", "lasix 80 mg once a day"),
        ("increase metformin to 1,000 mg", "increase metformin to 1000 mg"),
        ("two thousand eighteen", "2018"),
        ("ejection fraction of forty five percent", "ejection fraction of 45%"),
        ("Doctor: okay. And then", "Doctor: okay. And then"),
    ],
)
def test_spoken_numbers(spoken, written):
    assert normalize(spoken) == written


def _polarity(source: str, name: str) -> set[str]:
    return {f.polarity for f in SourceIndex.build(source).by_name["find"][name]}


def test_question_takes_polarity_from_answer():
    assert _polarity("Doctor: any chest pain?\nPatient: no, none.", "chest pain") == {"negated"}
    assert _polarity("Doctor: have you had any fever\nPatient: uh, i have not.", "fever") == {"negated"}
    assert _polarity("Doctor: any chest pain?\nPatient: yeah, a little.", "chest pain") == {"affirmed"}
    assert _polarity("Doctor: any chest pain?\nPatient: it comes and goes.", "chest pain") == {"asked"}


def test_exam_findings_before_a_closing_question_keep_their_polarity():
    src = "Doctor: on exam there is some swelling of the ankle and it is tender. does that hurt?\nPatient: no."
    assert _polarity(src, "edema") == {"affirmed"}


def test_note_denial_matches_answered_question(auditor):
    src = "Doctor: any redness or swelling in your knees\nPatient: no"
    assert auditor.audit(src, claims=["Denies redness."]).claims[0].label.value == "SUPPORTED"


def test_spoken_vitals_support_written_vitals(auditor):
    src = "Doctor: your blood pressure is one twenty eight over eighty eight and heart rate was sixty eight"
    res = auditor.audit(src, claims=["BP 128/88, heart rate 68."])
    assert res.claims[0].label.value == "SUPPORTED"


def test_bare_list_markers_are_not_claims():
    assert not is_claim("2.")
    assert is_claim("2. Cough.")
