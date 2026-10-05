from clinaudit.facts import extract


def meas(text):
    return {(m.name, tuple(round(v, 2) for v in m.value)) for m in extract(text).measurements}


def test_vitals_and_labs():
    got = meas("Vitals: HR 112, BP 98/62, RR 24, Temp 38.9 C, SpO2 91% on room air.")
    assert got == {("heart_rate", (112,)), ("blood_pressure", (98, 62)), ("resp_rate", (24,)),
                   ("temperature", (38.9,)), ("spo2", (91,))}


def test_units_are_converted():
    assert meas("Temp 101.2 F") == {("temperature", (38.44,))}
    assert meas("Serum Cr is 124 umol/L") == {("creatinine", (1.4,))}


def test_trend_values_and_aliases():
    assert meas("Cr rose from 1.1 to 2.3 overnight.") == {("creatinine", (1.1,)), ("creatinine", (2.3,))}
    assert meas("Admission K came back at 5.9.") == {("potassium", (5.9,))}


def test_unrelated_number_is_not_attached_to_lab():
    f = extract("Creatinine of 1.4 on hospital day 3.")
    assert [(m.name, m.value) for m in f.measurements] == [("creatinine", (1.4,))]
    assert [n for n, _, _ in f.numbers] == ["3"]


def test_negation_scope_lists_and_terminators():
    f = extract("Denies fever, chills, or vomiting but reports dyspnea.")
    pol = {x.name: x.polarity for x in f.findings}
    assert pol == {"fever": "negated", "chills": "negated", "vomiting": "negated", "dyspnea": "affirmed"}


def test_uncertainty_and_post_negation():
    pol = {x.name: x.polarity for x in extract("Possible pneumonia; PE was ruled out.").findings}
    assert pol["pneumonia"] == "uncertain"
    pol = {x.name: x.polarity for x in extract("Pulmonary embolism was ruled out.").findings}
    assert pol["pulmonary embolism"] == "negated"


def test_medications_dose_status_and_brands():
    meds = {m.name: (m.doses, m.status) for m in
            extract("Medications: furosemide 80 mg IV twice daily, carvedilol 6.25 mg PO, metformin held.").meds}
    assert meds["furosemide"] == (((80.0, "mg"),), "active")
    assert meds["carvedilol"] == (((6.25, "mg"),), "active")
    assert meds["metformin"] == ((), "stopped")
    assert extract("Lasix 40 mg given.").meds[0].name == "furosemide"
    assert extract("Lisinopril on hold.").meds[0].status == "stopped"


def test_laterality():
    lat = {(x.part, x.side) for x in extract("CXR with right lower lobe infiltrate and left leg swelling.").laterality}
    assert lat == {("lung", "right"), ("leg", "left")}


def test_demographics_and_no_false_sex_from_temperature():
    demo = {(d.kind, d.value) for d in extract("72F with cough.").demographics}
    assert demo == {("age", "72"), ("sex", "female")}
    assert extract("Temp 101.2 F.").demographics == []
    assert {(d.kind, d.value) for d in extract("A 45-year-old man.").demographics} == {("age", "45"), ("sex", "male")}
