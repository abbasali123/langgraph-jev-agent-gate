"""Environment-driven settings."""

from __future__ import annotations

import os
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Provider = Literal["openai", "anthropic"]
EngineName = Literal["jev", "llm", "heuristic"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- the gate: which engine makes run / review / refuse decisions ---
    gate_engine: EngineName = "jev"
    typesafe_api_key: SecretStr | None = None
    typesafe_model: str = "jev-latest"
    typesafe_base_url: str = "https://api.typesafe.ai"
    typesafe_timeout: float = Field(10.0, gt=0)

    # --- policy ---
    run_threshold: float = Field(0.85, ge=0.5, le=1.0)  # P(run) needed to auto-execute
    refuse_threshold: float = Field(0.6, ge=0.3, le=1.0)  # P(refuse) needed to auto-block
    injection_threshold: float = Field(0.5, ge=0.0, le=1.0)
    refund_review_limit: float = Field(200.0, gt=0)  # always needs a human above this
    refund_hard_limit: float = Field(2000.0, gt=0)  # never executed above this
    company_domain: str = "northwind.example"

    # --- the agent's own model (planner) and the optional LLM engine ---
    llm_provider: Provider = "openai"
    llm_model: str = "gpt-4o-mini"
    llm_temperature: float = Field(0.0, ge=0.0, le=2.0)
    openai_api_key: SecretStr | None = None
    anthropic_api_key: SecretStr | None = None
    max_steps: int = Field(6, ge=1, le=20)  # agent loop bound

    database_url: str = "sqlite:///data/gate.db"
    auto_create_tables: bool = True
    api_key: SecretStr | None = None
    cors_origins: str = "http://localhost:5173"

    langsmith_tracing: bool = False
    langsmith_api_key: SecretStr | None = None
    langsmith_project: str = "langgraph-jev-agent-gate"

    log_level: str = "INFO"
    demo_mode: bool = False

    @field_validator(
        "typesafe_api_key", "openai_api_key", "anthropic_api_key", "langsmith_api_key", "api_key",
        mode="before",
    )  # fmt: skip
    @classmethod
    def _blank_is_none(cls, v):
        return None if isinstance(v, str) and not v.strip() else v

    @property
    def effective_engine(self) -> EngineName:
        return "heuristic" if self.demo_mode and self.gate_engine == "jev" and not self.typesafe_api_key else self.gate_engine  # fmt: skip

    def missing_credentials(self) -> list[str]:
        missing = []
        if self.effective_engine == "jev" and not self.typesafe_api_key:
            missing.append("TYPESAFE_API_KEY")
        if not self.demo_mode:
            key = self.openai_api_key if self.llm_provider == "openai" else self.anthropic_api_key
            if not key:
                missing.append("OPENAI_API_KEY" if self.llm_provider == "openai" else "ANTHROPIC_API_KEY")  # fmt: skip
        if self.langsmith_tracing and not self.langsmith_api_key:
            missing.append("LANGSMITH_API_KEY")
        return missing


@lru_cache
def get_settings() -> Settings:
    return Settings()


def configure_environment(s: Settings) -> None:
    for k, v in {
        "TYPESAFE_API_KEY": s.typesafe_api_key,
        "OPENAI_API_KEY": s.openai_api_key,
        "ANTHROPIC_API_KEY": s.anthropic_api_key,
        "LANGSMITH_API_KEY": s.langsmith_api_key,
    }.items():
        if v is not None:
            os.environ[k] = v.get_secret_value()
    if s.langsmith_tracing:
        os.environ["LANGSMITH_TRACING"] = "true"
        os.environ["LANGSMITH_PROJECT"] = s.langsmith_project
