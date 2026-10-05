"""Clinical vocabulary used by the fact extractor.

Everything here is deliberately explicit and small. Each entry maps surface
forms (aliases) to one canonical name so that "Cr", "creatinine" and
"serum creatinine" are compared as the same thing.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Labs and vitals: canonical -> aliases. Matched case-insensitively on word
# boundaries, longest alias first.
# ---------------------------------------------------------------------------
MEASUREMENTS: dict[str, list[str]] = {
    "creatinine": ["serum creatinine", "creatinine", "creat", "scr", "cr"],
    "bun": ["blood urea nitrogen", "bun"],
    "egfr": ["egfr", "gfr"],
    "potassium": ["potassium", "k+", "k"],
    "sodium": ["sodium", "na+", "na"],
    "chloride": ["chloride"],
    "bicarbonate": ["bicarbonate", "bicarb", "hco3"],
    "glucose": ["blood glucose", "blood sugar", "glucose", "bg"],
    "hemoglobin": ["hemoglobin", "haemoglobin", "hgb", "hb"],
    "wbc": ["white blood cell count", "white blood cells", "white count", "leukocyte count", "wbc"],
    "platelets": ["platelet count", "platelets", "plt"],
    "lactate": ["lactic acid", "lactate"],
    "troponin": ["troponin", "trop"],
    "bnp": ["nt-probnp", "bnp"],
    "inr": ["inr"],
    "a1c": ["hemoglobin a1c", "hba1c", "a1c"],
    "ejection_fraction": ["ejection fraction", "lvef", "ef"],
    "heart_rate": ["heart rate", "pulse", "hr"],
    "resp_rate": ["respiratory rate", "resp rate", "rr"],
    "temperature": ["temperature", "temp", "tmax"],
    "spo2": ["oxygen saturation", "o2 saturation", "o2 sat", "spo2", "sats", "sat"],
    "blood_pressure": ["blood pressure", "bp"],
    "urine_output": ["urine output", "uop"],
}

# Unit conversions to a single canonical unit per measurement.
# (measurement, unit) -> multiplier into canonical unit.
UNIT_CONVERSIONS: dict[tuple[str, str], float] = {
    ("creatinine", "umol/l"): 1 / 88.4,
    ("creatinine", "µmol/l"): 1 / 88.4,
    ("creatinine", "μmol/l"): 1 / 88.4,
    ("glucose", "mmol/l"): 18.0,
    ("hemoglobin", "g/l"): 0.1,
}

# Values above this for temperature are assumed Fahrenheit and converted to C.
FAHRENHEIT_THRESHOLD = 50.0

# ---------------------------------------------------------------------------
# Medications: canonical generic -> aliases (incl. common brand names).
# ---------------------------------------------------------------------------
MEDICATIONS: dict[str, list[str]] = {
    "acetaminophen": ["acetaminophen", "tylenol", "paracetamol", "apap"],
    "amiodarone": ["amiodarone"],
    "amlodipine": ["amlodipine", "norvasc"],
    "amoxicillin": ["amoxicillin"],
    "apixaban": ["apixaban", "eliquis"],
    "aspirin": ["aspirin", "asa"],
    "atorvastatin": ["atorvastatin", "lipitor"],
    "azithromycin": ["azithromycin", "zithromax"],
    "carvedilol": ["carvedilol", "coreg"],
    "cefazolin": ["cefazolin", "ancef"],
    "ceftriaxone": ["ceftriaxone", "rocephin"],
    "cephalexin": ["cephalexin", "keflex"],
    "clopidogrel": ["clopidogrel", "plavix"],
    "diltiazem": ["diltiazem", "cardizem"],
    "enoxaparin": ["enoxaparin", "lovenox"],
    "furosemide": ["furosemide", "lasix"],
    "gabapentin": ["gabapentin", "neurontin"],
    "heparin": ["heparin"],
    "hydrochlorothiazide": ["hydrochlorothiazide", "hctz"],
    "ibuprofen": ["ibuprofen", "motrin", "advil"],
    "insulin glargine": ["insulin glargine", "glargine", "lantus"],
    "insulin lispro": ["insulin lispro", "lispro", "humalog"],
    "lisinopril": ["lisinopril", "zestril"],
    "losartan": ["losartan", "cozaar"],
    "metformin": ["metformin", "glucophage"],
    "metoprolol": ["metoprolol tartrate", "metoprolol succinate", "metoprolol", "lopressor", "toprol"],
    "morphine": ["morphine"],
    "ondansetron": ["ondansetron", "zofran"],
    "oxycodone": ["oxycodone"],
    "pantoprazole": ["pantoprazole", "protonix"],
    "piperacillin-tazobactam": ["piperacillin-tazobactam", "piperacillin/tazobactam", "pip-tazo", "zosyn"],
    "prednisone": ["prednisone"],
    "rivaroxaban": ["rivaroxaban", "xarelto"],
    "spironolactone": ["spironolactone", "aldactone"],
    "vancomycin": ["vancomycin", "vanc", "vanco"],
    "warfarin": ["warfarin", "coumadin"],
}

DOSE_UNITS = ["mcg", "mg", "g", "units", "unit", "u", "ml", "meq"]

# Cue words near a medication that state whether it is being given or not.
MED_STOP_CUES = ["held", "holding", "hold", "stopped", "discontinued", "d/c'd", "dc'd", "discontinue", "stop"]
MED_ACTIVE_CUES = [
    "continue", "continued", "continuing", "started", "start", "initiated", "given",
    "received", "administered", "resumed", "on",
]

# ---------------------------------------------------------------------------
# Findings, symptoms and diagnoses: canonical -> aliases.
# ---------------------------------------------------------------------------
FINDINGS: dict[str, list[str]] = {
    "chest pain": ["chest pain", "cp"],
    "dyspnea": ["shortness of breath", "dyspnea", "sob", "dyspneic", "difficulty breathing"],
    "fever": ["fevers", "fever", "febrile", "pyrexia"],
    "chills": ["chills", "rigors"],
    "cough": ["productive cough", "cough"],
    "hemoptysis": ["hemoptysis"],
    "nausea": ["nausea", "nauseous"],
    "vomiting": ["vomiting", "emesis"],
    "diarrhea": ["diarrhea"],
    "abdominal pain": ["abdominal pain"],
    "headache": ["headache"],
    "dizziness": ["dizziness", "lightheadedness", "lightheaded", "dizzy"],
    "syncope": ["syncope", "syncopal episode"],
    "palpitations": ["palpitations"],
    "confusion": ["altered mental status", "confusion", "confused", "ams"],
    "edema": ["peripheral edema", "lower extremity edema", "edema", "swelling"],
    "orthopnea": ["orthopnea"],
    "rash": ["rash"],
    "erythema": ["erythema", "redness"],
    "dysuria": ["dysuria"],
    "melena": ["melena"],
    "hematochezia": ["hematochezia"],
    "weight loss": ["weight loss"],
    "calf pain": ["calf pain"],
    "hypotension": ["hypotension", "hypotensive"],
    "tachycardia": ["tachycardia", "tachycardic"],
    "hypoxia": ["hypoxia", "hypoxemia", "hypoxic"],
    "pneumonia": ["community-acquired pneumonia", "pneumonia", "cap"],
    "sepsis": ["septic shock", "sepsis", "septic"],
    "acute kidney injury": ["acute kidney injury", "aki", "acute renal failure"],
    "chronic kidney disease": ["chronic kidney disease", "ckd"],
    "heart failure": ["congestive heart failure", "heart failure", "chf", "hfref", "hfpef"],
    "atrial fibrillation": ["atrial fibrillation", "afib", "a-fib", "af"],
    "myocardial infarction": ["myocardial infarction", "nstemi", "stemi", "mi"],
    "stroke": ["stroke", "cva"],
    "deep vein thrombosis": ["deep vein thrombosis", "deep venous thrombosis", "dvt"],
    "pulmonary embolism": ["pulmonary embolism"],
    "cellulitis": ["cellulitis"],
    "abscess": ["abscess"],
    "urinary tract infection": ["urinary tract infection", "uti", "pyelonephritis"],
    "diabetes": ["type 2 diabetes", "type 1 diabetes", "diabetes mellitus", "diabetes", "dm2", "t2dm"],
    "diabetic ketoacidosis": ["diabetic ketoacidosis", "dka"],
    "hypertension": ["hypertension", "htn"],
    "copd": ["copd", "chronic obstructive pulmonary disease"],
    "asthma": ["asthma"],
    "anemia": ["anemia"],
    "hyperkalemia": ["hyperkalemia"],
    "hyponatremia": ["hyponatremia"],
    "gi bleed": ["gastrointestinal bleed", "gi bleed", "gib"],
    "cirrhosis": ["cirrhosis"],
    "seizure": ["seizures", "seizure"],
    "fracture": ["fracture"],
    "pneumothorax": ["pneumothorax"],
    "pleural effusion": ["pleural effusion", "effusion"],
    "consolidation": ["consolidation", "infiltrate", "opacity"],
    "intubation": ["intubated", "intubation", "mechanical ventilation"],
    "icu admission": ["icu", "intensive care unit"],
    "dialysis": ["hemodialysis", "dialysis"],
}

# Words that open a negation scope ("denies fever, chills or cough").
NEGATION_PRE = [
    "no evidence of", "negative for", "free of", "ruled out", "rules out", "no signs of",
    "no sign of", "absence of", "denies", "denied", "denying", "without", "not", "no", "never",
]
# Words after a finding that negate it ("pneumonia was ruled out").
NEGATION_POST = ["was ruled out", "has been ruled out", "ruled out", "is absent", "was absent", "resolved", "unlikely"]
# Words that make a mention uncertain.
UNCERTAIN_PRE = [
    "concern for", "concerning for", "possible", "possibly", "probable", "suspected", "suspect",
    "suspicion for", "suspicion of", "may have", "might have", "rule out", "r/o", "questionable",
    "cannot exclude", "differential includes", "likely", "presumed",
]
# Words that end a negation / uncertainty scope.
SCOPE_TERMINATORS = [
    "but", "however", "although", "though", "except", "aside from", "reports", "reported", "endorses",
    "complains", "admits", "presents", "presented", "positive for", "notable for", "significant for",
    "remarkable for", "and has", "who has", "which", "that",
]

# ---------------------------------------------------------------------------
# Laterality
# ---------------------------------------------------------------------------
SIDES: dict[str, str] = {
    "left": "left", "l": "left", "lt": "left",
    "right": "right", "r": "right", "rt": "right",
    "bilateral": "bilateral", "both": "bilateral", "bilaterally": "bilateral",
}
BODY_PARTS: dict[str, list[str]] = {
    "lung": ["lower lobe", "upper lobe", "middle lobe", "lung", "lung base", "base", "hemithorax"],
    "leg": ["lower extremity", "lower leg", "leg", "calf", "thigh"],
    "arm": ["upper extremity", "forearm", "arm"],
    "foot": ["foot", "ankle"],
    "hand": ["hand", "wrist"],
    "knee": ["knee"],
    "hip": ["hip"],
    "shoulder": ["shoulder"],
    "kidney": ["kidney", "flank"],
    "eye": ["eye"],
    "ear": ["ear"],
    "breast": ["breast"],
}

# ---------------------------------------------------------------------------
# Demographics
# ---------------------------------------------------------------------------
SEX_TERMS: dict[str, str] = {
    "male": "male", "man": "male", "gentleman": "male", "boy": "male",
    "female": "female", "woman": "female", "lady": "female", "girl": "female",
}

# ---------------------------------------------------------------------------
# Stopwords for lexical-support scoring. Generic clinical filler is included
# so that "patient was noted to have" does not count as content.
# ---------------------------------------------------------------------------
STOPWORDS = frozenset(
    """
    a an the and or of to in on at for with without by from as is was were be been being are am
    this that these those it its he she his her him they them their we our you your i me my
    has have had having do does did done will would should could may might can shall must
    not no nor so than then there here when where which who whom whose what why how
    into onto over under after before during while about above below up down out off again
    further once also very just only both each few more most other some such own same too
    s t now currently today yesterday overnight initially subsequently noted notes note found
    patient patients pt pts presented presents presenting admitted admission hospital
    history hx year years old yo y/o day days week weeks month months hour hours
    reports reported reporting states stated stating per given due well remains remained
    level levels value values result results showed shows show revealed reveals demonstrated
    plan plans assessment continue continued will which recent recently
    """.split()
)

# ---------------------------------------------------------------------------
# Paraphrase synonyms used only for lexical matching (not fact extraction):
# notes abbreviate what conversations spell out.
# ---------------------------------------------------------------------------
SYNONYMS: dict[str, list[str]] = {
    "as needed": ["as needed", "prn", "p.r.n."],
    "twice daily": ["twice a day", "twice daily", "two times a day", "bid", "b.i.d."],
    "three times daily": ["three times a day", "three times daily", "tid", "t.i.d."],
    "once daily": ["once a day", "once daily", "every day", "qd", "daily"],
    "by mouth": ["by mouth", "orally", "po", "p.o."],
    "x-ray": ["x-rays", "x-ray", "xrays", "xray", "x ray", "radiographs", "radiograph"],
    "echocardiogram": ["echocardiogram", "echo", "cardiac ultrasound"],
    "ejection fraction": ["pumping function", "pump function"],
    "ekg": ["electrocardiogram", "ekg", "ecg"],
    "ct": ["cat scan", "ct scan", "ct"],
    "tender": ["tenderness to palpation", "tenderness", "tender", "ttp"],
    "nontender": ["non-tender", "non tender", "nontender", "not tender"],
    "follow up": ["follow-up", "follow up", "followup", "f/u", "come back", "see you back"],
    "rales": ["rales", "crackles"],
    "wheezing": ["wheezes", "wheezing", "wheeze"],
    "jvd": ["jugular venous distention", "jugular venous distension", "jvd"],
    "nsaid": ["anti-inflammatories", "anti-inflammatory", "nsaids", "nsaid"],
    "range of motion": ["range of motion", "rom"],
    "status post": ["status post", "s/p"],
    "bloodwork": ["blood work", "bloodwork", "lab work", "labs", "blood tests", "blood drawn", "blood test"],
    "urination": ["urination", "urinating", "peeing", "pee"],
    "fracture": ["fractures", "fracture", "broken", "break"],
    "physical therapy": ["physical therapy", "physiotherapy"],
}

# Words clinicians use to frame a note ("Medical Reasoning:", "We discussed...",
# "The patient understands and agrees...") rather than to state a fact.
NOTE_FRAMING_WORDS = frozenset(
    """
    medical treatment treatments reasoning discussed discussion discuss recommended recommend recommends
    counseling counseled education educated agree agrees agreed agreement understand understands understood
    patient's examination exam examined endorses endorse endorsed denies deny denied current currently option options
    clinic pleasant evaluation evaluated advised advise lengthy finding findings however symptom symptoms
    additional additionally importance nature encouraged encourage regarding explained explain detail details
    constitutional respiratory cardiovascular gastrointestinal genitourinary neurological psychiatric musculoskeletal
    heent integumentary review reviewed systems
    """.split()
)
