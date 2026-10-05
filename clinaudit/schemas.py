"""Public request/response models."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field, model_validator


class Label(str, Enum):
    SUPPORTED = "SUPPORTED"
    CONTRADICTED = "CONTRADICTED"
    UNSUPPORTED = "UNSUPPORTED"


class Severity(str, Enum):
    CONTRADICTION = "contradiction"
    UNSUPPORTED = "unsupported"


class ReasonCode(str, Enum):
    NUMERIC_MISMATCH = "NUMERIC_MISMATCH"
    DOSE_MISMATCH = "DOSE_MISMATCH"
    MED_STATUS_CONFLICT = "MED_STATUS_CONFLICT"
    NEGATION_CONFLICT = "NEGATION_CONFLICT"
    LATERALITY_CONFLICT = "LATERALITY_CONFLICT"
    DEMOGRAPHIC_MISMATCH = "DEMOGRAPHIC_MISMATCH"
    NLI_CONTRADICTION = "NLI_CONTRADICTION"
    LLM_CONTRADICTION = "LLM_CONTRADICTION"
    MEASUREMENT_NOT_IN_SOURCE = "MEASUREMENT_NOT_IN_SOURCE"
    MEDICATION_NOT_IN_SOURCE = "MEDICATION_NOT_IN_SOURCE"
    FINDING_NOT_IN_SOURCE = "FINDING_NOT_IN_SOURCE"
    CERTAINTY_INFLATION = "CERTAINTY_INFLATION"
    NUMBER_NOT_IN_SOURCE = "NUMBER_NOT_IN_SOURCE"
    LOW_LEXICAL_SUPPORT = "LOW_LEXICAL_SUPPORT"
    LLM_UNSUPPORTED = "LLM_UNSUPPORTED"


class SourceSpan(BaseModel):
    text: str
    start: int = Field(description="Character offset into the source")
    end: int


class Reason(BaseModel):
    code: ReasonCode
    severity: Severity
    message: str
    claim_text: str | None = None
    source: list[SourceSpan] = Field(default_factory=list, description="Source text the claim conflicts with")


class Evidence(SourceSpan):
    score: float


class ClaimResult(BaseModel):
    index: int
    text: str
    start: int | None = Field(None, description="Character offset into the note (None if claims were given directly)")
    end: int | None = None
    label: Label
    support_score: float = Field(description="Share of the claim's content words found in the top evidence (0-1)")
    reasons: list[Reason] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)


class AuditSummary(BaseModel):
    claims: int
    supported: int
    contradicted: int
    unsupported: int
    flagged_rate: float


class AuditResponse(BaseModel):
    summary: AuditSummary
    claims: list[ClaimResult]
    backend: str
    version: str
    latency_ms: float
    disclaimer: str = (
        "Research prototype. Flags are prompts for human review, not clinical decisions. "
        "Do not use for patient care."
    )


class AuditRequest(BaseModel):
    source: str = Field(..., min_length=1, description="The ground-truth record (EHR excerpt, transcript, labs)")
    note: str | None = Field(None, description="The generated note to audit; split into claims automatically")
    claims: list[str] | None = Field(None, description="Pre-split claims to audit instead of `note`")
    backend: str | None = Field(None, description="rules | nli | llm (defaults to server setting)")

    @model_validator(mode="after")
    def _one_input(self) -> AuditRequest:
        if bool(self.note) == bool(self.claims):
            raise ValueError("Provide exactly one of `note` or `claims`.")
        return self

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "source": "72-year-old woman. Creatinine 1.4 mg/dL. Denies chest pain. Metformin held.",
                    "note": "72-year-old woman with creatinine of 4.1. She reports chest pain. Metformin was continued.",
                }
            ]
        }
    }
