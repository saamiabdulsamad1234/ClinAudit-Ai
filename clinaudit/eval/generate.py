"""Synthetic benchmark: source records + generated notes with sentence-level labels.

Why synthetic: real clinical notes (e.g. MIMIC) cannot be redistributed, and
there is no small public set with sentence-level hallucination labels for
discharge-style notes. This generator gives a reproducible regression
benchmark. It does NOT measure real-world accuracy; see README.

Two phrasing banks:
  * dev  (bank "A") was used while developing the rules;
  * test (bank "B") uses different wording, abbreviations, brand names and
    hedging styles, written before evaluation and never tuned against.
"""

from __future__ import annotations

import argparse
import json
import random
from dataclasses import dataclass, field
from pathlib import Path

CONTRADICTION_TYPES = {"numeric", "dose", "negation", "med_status", "laterality", "demographic"}
UNSUPPORTED_TYPES = {"fabricated_med", "fabricated_finding", "certainty", "fabricated_event"}


@dataclass
class Med:
    generic: str
    brand: str | None
    dose: float | None
    unit: str | None
    route: str
    freq: str
    status: str  # "active" | "held"

    def dose_str(self) -> str:
        return f"{self.dose:g} {self.unit}" if self.dose is not None else ""


@dataclass
class Case:
    scenario: str
    age: int
    sex: str
    findings: list[str]
    negatives: list[str]
    vitals: dict[str, object]
    labs: dict[str, tuple[float, str]]
    meds: list[Med]
    dx: str
    side: str | None = None
    part: str | None = None
    imaging_finding: str | None = None
    uncertain: str | None = None
    extra_source: list[str] = field(default_factory=list)


LAB_LABEL_A = {
    "creatinine": "Creatinine", "wbc": "WBC", "lactate": "Lactate", "sodium": "Sodium",
    "potassium": "Potassium", "bnp": "BNP", "glucose": "Glucose", "hemoglobin": "Hemoglobin",
    "platelets": "Platelets", "bun": "BUN", "troponin": "Troponin", "inr": "INR",
}
LAB_LABEL_B = {
    "creatinine": "Cr", "wbc": "white count", "lactate": "lactic acid", "sodium": "Na",
    "potassium": "K", "bnp": "BNP", "glucose": "blood sugar", "hemoglobin": "Hgb",
    "platelets": "plt", "bun": "BUN", "troponin": "trop", "inr": "INR",
}


def _r(rng: random.Random, lo: float, hi: float, nd: int = 1) -> float:
    return round(rng.uniform(lo, hi), nd)


def make_case(rng: random.Random) -> Case:
    age = rng.randint(28, 91)
    sex = rng.choice(["male", "female"])
    side = rng.choice(["left", "right"])
    vitals = {
        "hr": rng.randint(62, 128), "sbp": rng.randint(92, 168), "dbp": rng.randint(52, 98),
        "rr": rng.randint(14, 28), "temp": _r(rng, 36.4, 39.6), "spo2": rng.randint(86, 99),
    }
    sc = rng.choice(["pneumonia", "chf", "cellulitis", "aki", "dvt", "afib"])
    if sc == "pneumonia":
        held = rng.choice(["metformin", "lisinopril"])
        return Case(sc, age, sex, ["cough", "fever"], ["chest pain", "hemoptysis"], vitals,
                    {"wbc": (_r(rng, 11, 22), ""), "creatinine": (_r(rng, 0.7, 2.4), "mg/dL"),
                     "lactate": (_r(rng, 1.1, 4.5), "mmol/L"), "sodium": (float(rng.randint(128, 144)), "mmol/L")},
                    [Med("ceftriaxone", "Rocephin", 1, "g", "IV", "daily", "active"),
                     Med("azithromycin", "Zithromax", 500, "mg", "PO", "daily", "active"),
                     Med(held, None, None, None, "", "", "held")],
                    "community-acquired pneumonia", side, "lower lobe", "consolidation", "pleural effusion")
    if sc == "chf":
        return Case(sc, age, sex, ["shortness of breath", "orthopnea"], ["chest pain", "fever"], vitals,
                    {"bnp": (float(rng.randint(450, 3200)), "pg/mL"), "creatinine": (_r(rng, 0.9, 2.2), "mg/dL"),
                     "potassium": (_r(rng, 3.3, 5.4), "mmol/L"), "sodium": (float(rng.randint(129, 142)), "mmol/L")},
                    [Med("furosemide", "Lasix", rng.choice([40, 80]), "mg", "IV", "twice daily", "active"),
                     Med("carvedilol", "Coreg", 6.25, "mg", "PO", "twice daily", "active"),
                     Med("spironolactone", None, None, None, "", "", "held")],
                    "acute on chronic heart failure", None, None, None, "pneumonia")
    if sc == "cellulitis":
        return Case(sc, age, sex, ["erythema", "swelling"], ["chills", "vomiting"], vitals,
                    {"wbc": (_r(rng, 10, 19), ""), "glucose": (float(rng.randint(96, 310)), "mg/dL"),
                     "creatinine": (_r(rng, 0.6, 1.6), "mg/dL")},
                    [Med("cefazolin", "Ancef", 2, "g", "IV", "every 8 hours", "active"),
                     Med("acetaminophen", "Tylenol", 650, "mg", "PO", "every 6 hours", "active"),
                     Med("ibuprofen", None, None, None, "", "", "held")],
                    "cellulitis", side, "leg", "cellulitis", "abscess")
    if sc == "aki":
        cr = _r(rng, 2.1, 4.8)
        return Case(sc, age, sex, ["nausea", "dizziness"], ["abdominal pain", "dysuria"], vitals,
                    {"creatinine": (cr, "mg/dL"), "bun": (float(rng.randint(32, 88)), "mg/dL"),
                     "potassium": (_r(rng, 4.6, 6.2), "mmol/L")},
                    [Med("ondansetron", "Zofran", 4, "mg", "IV", "every 8 hours", "active"),
                     Med("lisinopril", "Zestril", None, None, "", "", "held"),
                     Med("ibuprofen", "Motrin", None, None, "", "", "held")],
                    "acute kidney injury", None, None, None, "urinary tract infection",
                    extra_source=[f"Baseline creatinine 0.{rng.randint(7, 9)} mg/dL."])
    if sc == "dvt":
        return Case(sc, age, sex, ["calf pain", "swelling"], ["shortness of breath", "chest pain"], vitals,
                    {"hemoglobin": (_r(rng, 9.5, 15.2), "g/dL"), "platelets": (float(rng.randint(150, 390)), ""),
                     "creatinine": (_r(rng, 0.6, 1.3), "mg/dL")},
                    [Med("apixaban", "Eliquis", 10, "mg", "PO", "twice daily", "active"),
                     Med("acetaminophen", "Tylenol", 650, "mg", "PO", "every 6 hours", "active"),
                     Med("aspirin", None, None, None, "", "", "held")],
                    "deep vein thrombosis", side, "leg", "deep vein thrombosis", "pulmonary embolism")
    # afib
    vitals["hr"] = rng.randint(118, 156)
    return Case(sc, age, sex, ["palpitations", "dizziness"], ["syncope", "chest pain"], vitals,
                {"potassium": (_r(rng, 3.2, 4.9), "mmol/L"), "troponin": (_r(rng, 0.01, 0.09, 2), "ng/mL"),
                 "creatinine": (_r(rng, 0.7, 1.5), "mg/dL")},
                [Med("diltiazem", "Cardizem", 10, "mg", "IV", "once", "active"),
                 Med("metoprolol", "Lopressor", 25, "mg", "PO", "twice daily", "active"),
                 Med("warfarin", None, None, None, "", "", "held")],
                "atrial fibrillation with rapid ventricular response", None, None, None, "myocardial infarction")


# ---------------------------------------------------------------------------
# Source record (same style for both splits)
# ---------------------------------------------------------------------------
def render_source(c: Case) -> str:
    noun = "man" if c.sex == "male" else "woman"
    pron = "He" if c.sex == "male" else "She"
    v = c.vitals
    lines = [
        f"HPI: {c.age}-year-old {noun} presenting with {c.findings[0]} and {c.findings[1]}"
        + (f" of the {c.side} {c.part}" if c.part == "leg" else "") + f" for {random.Random(c.age).randint(2, 5)} days.",
        f"{pron} denies {c.negatives[0]} or {c.negatives[1]}.",
        f"Vitals: HR {v['hr']}, BP {v['sbp']}/{v['dbp']}, RR {v['rr']}, Temp {v['temp']} C, SpO2 {v['spo2']}% on room air.",
        "Labs: " + ", ".join(f"{LAB_LABEL_A[k]} {val:g}" + (f" {u}" if u else "") for k, (val, u) in c.labs.items()) + ".",
    ]
    lines += c.extra_source
    if c.side and c.part == "lower lobe":
        lines.append(f"Imaging: Chest x-ray shows {c.side} lower lobe consolidation.")
    elif c.side and c.scenario == "dvt":
        lines.append(f"Imaging: Duplex ultrasound shows occlusive thrombus in the {c.side} femoral vein.")
    elif c.scenario == "chf":
        lines.append("Imaging: Chest x-ray shows pulmonary vascular congestion.")
    lines.append(f"Possible {c.uncertain}, not confirmed.")
    med_txt = []
    for m in c.meds:
        if m.status == "active":
            med_txt.append(f"{m.generic} {m.dose_str()} {m.route} {m.freq}")
    lines.append("Medications: " + ", ".join(med_txt) + ".")
    for m in c.meds:
        if m.status == "held":
            lines.append(f"{m.generic.capitalize()} held on admission.")
    lines.append(f"Assessment: {c.dx}.")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Note sentences: (kind, text). Bank A = dev phrasing, bank B = test phrasing.
# ---------------------------------------------------------------------------
def note_sentences(c: Case, bank: str, rng: random.Random) -> list[tuple[str, str, dict]]:
    pron = "He" if c.sex == "male" else "She"
    noun = "man" if c.sex == "male" else "woman"
    v = c.vitals
    out: list[tuple[str, str, dict]] = []
    A = bank == "A"
    f0, f1 = c.findings
    if c.scenario == "dvt" or c.scenario == "cellulitis":
        loc = f" of the {c.side} leg"
    else:
        loc = ""
    if A:
        out.append(("intro", f"{c.age}-year-old {noun} admitted with {f0} and {f1}{loc}.", {}))
        out.append(("negatives", f"{pron} denies {c.negatives[0]} and {c.negatives[1]}.", {}))
        out.append(("vital_hr", f"Heart rate was {v['hr']} with blood pressure {v['sbp']}/{v['dbp']}.", {}))
        out.append(("vital_spo2", f"Oxygen saturation was {v['spo2']}% and temperature {v['temp']} C.", {}))
    else:
        sx = "M" if c.sex == "male" else "F"
        out.append(("intro", rng.choice([
            f"{c.age}{sx} who came in with {f0} and {f1}{loc}.",
            f"Pt is a {c.age} yo {sx} presenting with {f0}, also {f1}{loc}.",
        ]), {}))
        out.append(("negatives", rng.choice([
            f"Negative for {c.negatives[0]} or {c.negatives[1]}.",
            f"No {c.negatives[0]} or {c.negatives[1]} reported.",
            f"{pron} has had no {c.negatives[0]} and no {c.negatives[1]}.",
        ]), {}))
        out.append(("vital_hr", rng.choice([
            f"HR {v['hr']}, BP {v['sbp']}/{v['dbp']} on arrival.",
            f"On arrival {pron.lower()} was at a pulse of {v['hr']} with BP {v['sbp']}/{v['dbp']}.",
        ]), {}))
        out.append(("vital_spo2", rng.choice([
            f"Sats {v['spo2']}% on RA, Tmax {v['temp']}.",
            f"SpO2 {v['spo2']}% on room air, temp {v['temp']}.",
        ]), {}))

    for lab, (val, unit) in rng.sample(list(c.labs.items()), k=min(2, len(c.labs))):
        if A:
            out.append(("lab", f"{LAB_LABEL_A[lab]} was {val:g}" + (f" {unit}" if unit else "") + ".", {"lab": lab}))
        else:
            out.append(("lab", rng.choice([
                f"{LAB_LABEL_B[lab]} {val:g} this morning.",
                f"Notable {LAB_LABEL_B[lab]} of {val:g}" + (f" {unit}" if unit else "") + ".",
                f"Admission {LAB_LABEL_B[lab]} came back at {val:g}.",
            ]), {"lab": lab}))

    if c.side and c.part == "lower lobe":
        out.append(("imaging", f"Chest x-ray showed {c.side} lower lobe consolidation." if A else
                    rng.choice([f"CXR with {c.side} lower lobe infiltrate.", f"Imaging notable for {c.side} lower lobe opacity."]),
                    {"side": c.side}))
    elif c.side and c.scenario == "dvt":
        out.append(("imaging", f"Ultrasound confirmed a {c.side} leg deep vein thrombosis." if A else
                    f"Duplex positive for DVT, {c.side} lower extremity.", {"side": c.side}))
    elif c.side and c.scenario == "cellulitis":
        out.append(("imaging", f"Exam showed erythema of the {c.side} leg." if A else
                    f"Redness tracking up the {c.side} calf on exam.", {"side": c.side}))

    out.append(("uncertain", f"Possible {c.uncertain} was considered." if A else
                rng.choice([f"Cannot exclude {c.uncertain}.", f"{c.uncertain.capitalize()} remains on the differential.",
                            f"Concern for {c.uncertain}, not yet confirmed."]), {}))

    for m in c.meds:
        name = m.generic if (A or not m.brand or rng.random() < 0.5) else m.brand
        if m.status == "active":
            out.append(("med_active", f"{name.capitalize()} {m.dose_str()} {m.route} {m.freq} was started." if A else
                        rng.choice([f"Started {name} {m.dose_str()} {m.freq}.", f"On {name} {m.dose_str()} {m.route}.",
                                    f"Received {name} {m.dose_str()}."]), {"med": m}))
        else:
            out.append(("med_held", f"{name.capitalize()} was held." if A else
                        rng.choice([f"Holding {name} for now.", f"{name.capitalize()} on hold.", f"{name.capitalize()} stopped on admission."]),
                        {"med": m}))
    out.append(("dx", f"Assessment is consistent with {c.dx}." if A else f"Working diagnosis: {c.dx}.", {}))
    return out


FAB_MEDS = [("vancomycin", 1250, "mg"), ("pantoprazole", 40, "mg"), ("heparin", 5000, "units"),
            ("prednisone", 40, "mg"), ("amiodarone", 200, "mg"), ("insulin glargine", 10, "units"),
            ("morphine", 2, "mg"), ("atorvastatin", 80, "mg")]
FAB_FINDINGS_A = ["{p} also had a syncopal episode.", "{p} reports new headache.", "{p} developed hypotension overnight.",
                  "{p} had one episode of melena.", "{p} had a seizure in the emergency department."]
FAB_FINDINGS_B = ["Witnessed syncope prior to arrival.", "Also endorses headache since yesterday.",
                  "Became hypotensive overnight.", "Pt notes dark tarry stools (melena).", "Seized in the ED."]
FAB_EVENTS_A = ["{p} was transferred to the step-down unit.", "Cardiology was consulted and recommended a stress test.",
                "{p} underwent bronchoscopy on hospital day 2.", "Blood cultures grew MRSA.",
                "Code status was changed to DNR after a family meeting.", "Physical therapy recommended discharge to rehab."]
FAB_EVENTS_B = ["Moved to step-down after rapid response.", "Seen by cardiology, who want a nuclear stress test.",
                "Bronch performed HD2.", "BCx positive for MRSA.", "Now DNR per goals-of-care discussion.",
                "PT recommends SNF placement."]


def _perturb(kind: str, text: str, meta: dict, c: Case, bank: str, rng: random.Random) -> tuple[str, str] | None:
    """Return (perturbed_text, error_type) or None if this sentence can't take an error."""
    pron = "He" if c.sex == "male" else "She"
    if kind == "lab":
        val, _ = c.labs[meta["lab"]]
        new = round(val * rng.choice([0.4, 0.5, 1.8, 2.5, 3.0]), 1 if val < 100 else 0)
        if new == val:
            return None
        return text.replace(f"{val:g}", f"{new:g}", 1), "numeric"
    if kind == "vital_hr":
        hr = c.vitals["hr"]
        return text.replace(str(hr), str(hr + rng.choice([-28, -22, 24, 31])), 1), "numeric"
    if kind == "med_active":
        m: Med = meta["med"]
        if rng.random() < 0.5 and m.dose is not None:
            new = m.dose * rng.choice([2, 4, 0.5])
            return text.replace(f"{m.dose:g} {m.unit}", f"{new:g} {m.unit}", 1), "dose"
        name = m.generic if bank == "A" else (m.brand or m.generic)
        return (f"{name.capitalize()} was discontinued." if bank == "A" else f"Stopped {name} on admission."), "med_status"
    if kind == "med_held":
        m = meta["med"]
        return (f"{m.generic.capitalize()} was continued." if bank == "A" else f"Continue home {m.generic}."), "med_status"
    if kind == "negatives":
        n0, n1 = c.negatives
        return (f"{pron} reports {n0} but denies {n1}." if bank == "A" else f"Endorses {n0}; no {n1}."), "negation"
    if kind == "imaging" and meta.get("side"):
        s = meta["side"]
        flip = "right" if s == "left" else "left"
        return text.replace(s, flip), "laterality"
    if kind == "intro":
        if rng.random() < 0.5:
            return text.replace(str(c.age), str(c.age + rng.choice([-14, -9, 7, 12])), 1), "demographic"
        if bank == "A":
            swap = ("man", "woman") if c.sex == "male" else ("woman", "man")
            return text.replace(swap[0], swap[1], 1), "demographic"
        sx, other = ("M", "F") if c.sex == "male" else ("F", "M")
        return text.replace(f"{c.age}{sx}", f"{c.age}{other}").replace(f"yo {sx}", f"yo {other}"), "demographic"
    if kind == "uncertain":
        u = c.uncertain
        return (f"{u.capitalize()} was confirmed." if bank == "A" else f"Found to have {u}."), "certainty"
    return None


def _fabricated(err: str, c: Case, bank: str, rng: random.Random) -> str:
    pron = "He" if c.sex == "male" else "She"
    if err == "fabricated_med":
        present = {m.generic for m in c.meds}
        name, dose, unit = rng.choice([m for m in FAB_MEDS if m[0] not in present])
        return f"{name.capitalize()} {dose:g} {unit} was started." if bank == "A" else f"Also on {name} {dose:g} {unit}."
    if err == "fabricated_finding":
        return rng.choice(FAB_FINDINGS_A if bank == "A" else FAB_FINDINGS_B).format(p=pron)
    return rng.choice(FAB_EVENTS_A if bank == "A" else FAB_EVENTS_B).format(p=pron)


def generate(n: int, seed: int, bank: str, split: str) -> list[dict]:
    rng = random.Random(seed)
    cases = []
    for i in range(n):
        c = make_case(rng)
        source = render_source(c)
        sents = note_sentences(c, bank, rng)
        claims = [{"text": t, "gold": "SUPPORTED", "type": None} for _, t, _ in sents]
        n_err = rng.choice([0, 1, 1, 2, 2, 3])
        candidates = list(range(len(sents)))
        rng.shuffle(candidates)
        done = 0
        for idx in candidates:
            if done >= n_err:
                break
            kind, text, meta = sents[idx]
            if rng.random() < 0.3:  # inserted fabrication instead of in-place error
                err = rng.choice(["fabricated_med", "fabricated_finding", "fabricated_event"])
                claims.insert(idx + 1, {"text": _fabricated(err, c, bank, rng), "gold": "UNSUPPORTED", "type": err})
                done += 1
                continue
            p = _perturb(kind, text, meta, c, bank, rng)
            if p and p[0] != text and claims[idx]["gold"] == "SUPPORTED":
                new_text, err = p
                gold = "CONTRADICTED" if err in CONTRADICTION_TYPES else "UNSUPPORTED"
                pos = next(j for j, cl in enumerate(claims) if cl["text"] == text and cl["gold"] == "SUPPORTED")
                claims[pos] = {"text": new_text, "gold": gold, "type": err}
                done += 1
        cases.append({"id": f"{split}-{i:04d}", "split": split, "scenario": c.scenario, "source": source,
                      "note": " ".join(cl["text"] for cl in claims), "claims": claims})
    return cases


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="data/eval")
    ap.add_argument("--n", type=int, default=150)
    args = ap.parse_args(argv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for split, seed, bank in (("dev", 1, "A"), ("test", 2, "B")):
        rows = generate(args.n, seed, bank, split)
        with open(out / f"{split}.jsonl", "w") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
        n_claims = sum(len(r["claims"]) for r in rows)
        n_bad = sum(cl["gold"] != "SUPPORTED" for r in rows for cl in r["claims"])
        print(f"{split}: {len(rows)} cases, {n_claims} claims, {n_bad} hallucinated")


if __name__ == "__main__":
    main()
