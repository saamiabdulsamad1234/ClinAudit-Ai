import pytest

from clinaudit.config import Settings
from clinaudit.pipeline import Auditor

SOURCE = (
    "HPI: 72-year-old woman with 3 days of productive cough and fever. She denies chest pain or hemoptysis.\n"
    "Vitals: HR 112, BP 98/62, RR 24, Temp 38.9 C, SpO2 91% on room air.\n"
    "Labs: WBC 15.2, creatinine 1.4 mg/dL (baseline 0.9), lactate 2.8.\n"
    "Imaging: Chest x-ray shows right lower lobe consolidation. Possible small pleural effusion.\n"
    "Medications: ceftriaxone 1 g IV daily, azithromycin 500 mg PO daily. Metformin held."
)


@pytest.fixture
def source() -> str:
    return SOURCE


@pytest.fixture
def auditor() -> Auditor:
    return Auditor(Settings(_env_file=None))


def labels(auditor: Auditor, source: str, claims: list[str]) -> list[str]:
    return [c.label.value for c in auditor.audit(source, claims=claims).claims]


def codes(auditor: Auditor, source: str, claim: str) -> set[str]:
    return {r.code.value for r in auditor.audit(source, claims=[claim]).claims[0].reasons}
