from clinaudit.text import content_tokens, is_header, split_sentences


def test_split_keeps_decimals_and_abbreviations():
    text = "Creatinine was 1.4 mg/dL. Seen by Dr. Patel today. Metformin 500 mg b.i.d. was held."
    spans = [s.text for s in split_sentences(text)]
    assert spans == ["Creatinine was 1.4 mg/dL.", "Seen by Dr. Patel today.", "Metformin 500 mg b.i.d. was held."]


def test_split_newlines_bullets_semicolons_and_offsets():
    text = "Plan:\n- Continue ceftriaxone\n- Hold metformin; recheck BMP"
    spans = split_sentences(text)
    assert [s.text for s in spans] == ["Plan:", "Continue ceftriaxone", "Hold metformin", "recheck BMP"]
    for s in spans:
        assert text[s.start : s.end] == s.text


def test_headers_detected():
    assert is_header("Assessment and Plan:")
    assert is_header("HISTORY OF PRESENT ILLNESS")
    assert not is_header("Labs: WBC 15.2")
    assert not is_header("BP 120/80")
    assert not is_header("COPD.")


def test_content_tokens_drop_stopwords_and_numbers():
    assert content_tokens("The patient was noted to have a creatinine of 1.4") == ["creatinine"]
