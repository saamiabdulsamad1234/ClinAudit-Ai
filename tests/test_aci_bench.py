from clinaudit.eval.aci_bench import _clean_dialogue, _note_claims


def test_dialogue_cleaning():
    raw = "[doctor] any chest pain ?\n[patient] no . ejection fraction 45 %"
    assert _clean_dialogue(raw) == "Doctor: any chest pain?\nPatient: no. ejection fraction 45%"


def test_note_claims_track_sections_and_skip_headers():
    note = "CHIEF COMPLAINT\n\nAnnual exam.\n\nREVIEW OF SYSTEMS\n\n• Cardiovascular: Denies chest pain."
    assert _note_claims(note) == [
        {"text": "Annual exam.", "section": "CHIEF COMPLAINT"},
        {"text": "Cardiovascular: Denies chest pain.", "section": "REVIEW OF SYSTEMS"},
    ]
