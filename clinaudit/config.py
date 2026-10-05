"""Runtime settings, read from environment variables prefixed CLINAUDIT_ (or a .env file)."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CLINAUDIT_", env_file=".env", extra="ignore")

    backend: Literal["rules", "nli", "llm"] = "rules"
    allowed_backends: list[str] = Field(default_factory=lambda: ["rules", "nli", "llm"])

    # Rules
    # Tuned on the ACI-Bench train split only (see results/aci_bench.md).
    low_support_threshold: float = Field(0.3, ge=0, le=1)
    evidence_k: int = Field(5, ge=1, le=10)
    local_numbers: bool = Field(True, description="Numbers must appear in the passages matching the claim")

    # NLI
    nli_model: str = "cross-encoder/nli-deberta-v3-base"
    nli_device: str = "cpu"
    nli_contradiction_threshold: float = Field(0.7, ge=0, le=1)
    nli_entailment_threshold: float = Field(0.7, ge=0, le=1)

    # LLM (any OpenAI-compatible endpoint)
    llm_api_key: SecretStr = SecretStr("")
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    llm_timeout_s: float = 30.0

    # API
    api_keys: list[SecretStr] = Field(default_factory=list, description="If set, X-API-Key is required")
    max_source_chars: int = 200_000
    max_note_chars: int = 50_000
    max_claims: int = 300
    cors_origins: list[str] = Field(default_factory=list)
    log_level: str = "INFO"
    log_text: bool = Field(False, description="Log request text. Keep False for anything resembling PHI.")


@lru_cache
def get_settings() -> Settings:
    return Settings()
