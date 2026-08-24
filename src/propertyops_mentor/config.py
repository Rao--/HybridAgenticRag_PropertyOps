"""Validated runtime configuration for PropertyOps Mentor."""

from __future__ import annotations

import os
import hashlib
from collections.abc import Mapping
from enum import Enum
from pathlib import Path
from typing import Literal, Optional
from urllib.parse import urlparse

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    ValidationError,
    field_validator,
    model_validator,
)


class ConfigurationError(RuntimeError):
    """Raised when required application configuration is missing or invalid."""


class RetrievalMode(str, Enum):
    """Trusted retrieval architecture selected outside the user prompt."""

    DENSE = "dense"
    SPARSE = "sparse"
    HYBRID = "hybrid"


class SearchSettings(BaseModel):
    """Validated controls for dense, sparse, and hybrid search experiments."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    mode: RetrievalMode = RetrievalMode.HYBRID
    dense_candidate_k: int = Field(default=10, gt=0)
    sparse_candidate_k: int = Field(default=10, gt=0)
    final_top_k: int = Field(default=5, gt=0)
    rrf_k: int = Field(default=60, gt=0)

    @classmethod
    def from_environment(
        cls, environment: Mapping[str, str] | None = None
    ) -> "SearchSettings":
        """Load non-secret search behavior from trusted application settings."""

        values = os.environ if environment is None else environment
        try:
            return cls(
                mode=values.get("PROPERTYOPS_RETRIEVAL_MODE", "hybrid"),
                dense_candidate_k=values.get(
                    "PROPERTYOPS_DENSE_CANDIDATE_K", "10"
                ),
                sparse_candidate_k=values.get(
                    "PROPERTYOPS_SPARSE_CANDIDATE_K", "10"
                ),
                final_top_k=values.get("PROPERTYOPS_FINAL_TOP_K", "5"),
                rrf_k=values.get("PROPERTYOPS_RRF_K", "60"),
            )
        except ValidationError as exc:
            raise ConfigurationError(
                f"Invalid PropertyOps search configuration: {exc}"
            ) from exc


class ObservabilitySettings(BaseModel):
    """Bounded local trace-file settings for the weekend application."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    enabled: bool = True
    trace_file: str = "logs/propertyops-trace.jsonl"
    max_bytes: int = Field(default=5_000_000, gt=0)
    backup_count: int = Field(default=3, ge=0, le=10)

    @field_validator("trace_file")
    @classmethod
    def require_repository_log_path(cls, value: str) -> str:
        candidate = Path(value.strip())
        if (
            not value.strip()
            or candidate.is_absolute()
            or ".." in candidate.parts
            or not candidate.parts
            or candidate.parts[0] != "logs"
        ):
            raise ValueError("trace file must be a relative path inside logs/")
        return candidate.as_posix()

    @classmethod
    def from_environment(
        cls, environment: Mapping[str, str] | None = None
    ) -> "ObservabilitySettings":
        values = os.environ if environment is None else environment
        try:
            return cls(
                enabled=values.get("PROPERTYOPS_TRACE_ENABLED", "true"),
                trace_file=values.get(
                    "PROPERTYOPS_TRACE_FILE", "logs/propertyops-trace.jsonl"
                ),
                max_bytes=values.get("PROPERTYOPS_TRACE_MAX_BYTES", "5000000"),
                backup_count=values.get("PROPERTYOPS_TRACE_BACKUP_COUNT", "3"),
            )
        except ValidationError as exc:
            raise ConfigurationError(
                f"Invalid PropertyOps observability configuration: {exc}"
            ) from exc


class AgentSettings(BaseModel):
    """Application-owned safety limits for the bounded agent loop."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    max_agent_steps: int = Field(default=6, ge=1, le=20)
    max_tool_calls: int = Field(default=4, ge=1, le=10)
    max_identical_tool_calls: int = Field(default=1, ge=1, le=3)
    max_evidence_guard_calls: int = Field(default=1, ge=1, le=1)
    tool_timeout_seconds: float = Field(default=20.0, gt=0, le=60)
    model_timeout_seconds: float = Field(default=30.0, gt=0, le=120)
    evidence_guard_timeout_seconds: float = Field(default=40.0, gt=0, le=60)

    @classmethod
    def from_environment(
        cls, environment: Mapping[str, str] | None = None
    ) -> "AgentSettings":
        values = os.environ if environment is None else environment
        try:
            return cls(
                max_agent_steps=values.get("PROPERTYOPS_MAX_AGENT_STEPS", "6"),
                max_tool_calls=values.get("PROPERTYOPS_MAX_TOOL_CALLS", "4"),
                max_identical_tool_calls=values.get(
                    "PROPERTYOPS_MAX_IDENTICAL_TOOL_CALLS", "1"
                ),
                max_evidence_guard_calls=values.get(
                    "PROPERTYOPS_MAX_EVIDENCE_GUARD_CALLS", "1"
                ),
                tool_timeout_seconds=values.get(
                    "PROPERTYOPS_TOOL_TIMEOUT_SECONDS", "20"
                ),
                model_timeout_seconds=values.get(
                    "PROPERTYOPS_MODEL_TIMEOUT_SECONDS", "30"
                ),
                evidence_guard_timeout_seconds=values.get(
                    "PROPERTYOPS_EVIDENCE_GUARD_TIMEOUT_SECONDS", "40"
                ),
            )
        except ValidationError as exc:
            raise ConfigurationError(
                f"Invalid PropertyOps agent configuration: {exc}"
            ) from exc


class MemorySettings(BaseModel):
    """Validated, privacy-bounded configuration for Mem0 user memory."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    mem0_api_key: SecretStr = Field(min_length=1)
    scope_secret: Optional[SecretStr] = None
    app_env: Literal["development", "test", "production"] = "development"
    local_dir: str = "tmp/mem0"
    telemetry_enabled: bool = False
    top_k: int = Field(default=3, ge=1, le=5)
    threshold: float = Field(default=0.2, ge=0, le=1)
    timeout_seconds: float = Field(default=10.0, gt=0, le=30)
    session_ttl_days: int = Field(default=1, ge=1, le=7)

    @field_validator("local_dir")
    @classmethod
    def require_repository_tmp_path(cls, value: str) -> str:
        candidate = Path(value.strip())
        if (
            not value.strip()
            or candidate.is_absolute()
            or ".." in candidate.parts
            or not candidate.parts
            or candidate.parts[0] != "tmp"
        ):
            raise ValueError("Mem0 local directory must be a relative path inside tmp/")
        return candidate.as_posix()

    @model_validator(mode="after")
    def enforce_privacy_configuration(self) -> "MemorySettings":
        if self.telemetry_enabled:
            raise ValueError("Mem0 telemetry must remain disabled")
        if self.app_env == "production" and self.scope_secret is None:
            raise ValueError(
                "PROPERTYOPS_MEMORY_SCOPE_SECRET is required in production"
            )
        return self

    def effective_scope_key(self) -> bytes:
        """Return a domain-separated key without exposing it in model output."""

        if self.scope_secret is not None:
            return self.scope_secret.get_secret_value().encode("utf-8")
        seed = self.mem0_api_key.get_secret_value().encode("utf-8")
        return hashlib.sha256(b"propertyops-memory-scope-key-v1\0" + seed).digest()

    @classmethod
    def from_environment(
        cls, environment: Mapping[str, str] | None = None
    ) -> "MemorySettings":
        values = os.environ if environment is None else environment
        if not values.get("MEM0_API_KEY"):
            raise ConfigurationError(
                "Missing required memory environment variable: MEM0_API_KEY"
            )
        try:
            return cls(
                mem0_api_key=values["MEM0_API_KEY"],
                scope_secret=(
                    values.get("PROPERTYOPS_MEMORY_SCOPE_SECRET") or None
                ),
                app_env=values.get("PROPERTYOPS_APP_ENV", "development"),
                local_dir=values.get("MEM0_DIR", "tmp/mem0"),
                telemetry_enabled=values.get("MEM0_TELEMETRY", "false"),
                top_k=values.get("PROPERTYOPS_MEMORY_TOP_K", "3"),
                threshold=values.get("PROPERTYOPS_MEMORY_THRESHOLD", "0.2"),
                timeout_seconds=values.get(
                    "PROPERTYOPS_MEMORY_TIMEOUT_SECONDS", "10"
                ),
                session_ttl_days=values.get(
                    "PROPERTYOPS_MEMORY_SESSION_TTL_DAYS", "1"
                ),
            )
        except ValidationError as exc:
            raise ConfigurationError(
                f"Invalid PropertyOps memory configuration: {exc}"
            ) from exc


class AppSettings(BaseModel):
    """Small configuration surface for the foundation slice.

    External-service credentials will be added with their integrations instead
    of creating unused configuration now.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    app_env: Literal["development", "test", "production"]
    mock_auth_enabled: bool
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    @model_validator(mode="after")
    def reject_mock_auth_in_production(self) -> "AppSettings":
        if self.app_env == "production" and self.mock_auth_enabled:
            raise ValueError("mock authentication cannot be enabled in production")
        return self

    @classmethod
    def from_environment(
        cls, environment: Mapping[str, str] | None = None
    ) -> "AppSettings":
        """Build settings from environment variables with clear failure output."""

        values = os.environ if environment is None else environment
        required = ("PROPERTYOPS_APP_ENV", "PROPERTYOPS_MOCK_AUTH_ENABLED")
        missing = [name for name in required if not values.get(name)]
        if missing:
            joined = ", ".join(missing)
            raise ConfigurationError(f"Missing required environment variables: {joined}")

        try:
            return cls(
                app_env=values["PROPERTYOPS_APP_ENV"],
                mock_auth_enabled=values["PROPERTYOPS_MOCK_AUTH_ENABLED"],
                log_level=values.get("PROPERTYOPS_LOG_LEVEL", "INFO").upper(),
            )
        except ValidationError as exc:
            raise ConfigurationError(f"Invalid PropertyOps configuration: {exc}") from exc


class RetrievalSettings(BaseModel):
    """Pinned external-service contract for dense retrieval."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    nebius_api_key: SecretStr = Field(min_length=1)
    nebius_base_url: str
    embedding_model: str = Field(min_length=1)
    embedding_dimension: int = Field(gt=0)
    chat_model: str = Field(min_length=1)
    evidence_guard_model: Optional[str] = None
    rerank_model: Optional[str] = None
    pinecone_api_key: SecretStr = Field(min_length=1)
    pinecone_index_name: str = Field(
        min_length=1,
        max_length=45,
        pattern=r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$",
    )
    pinecone_cloud: Literal["aws", "gcp", "azure"] = "aws"
    pinecone_region: str = Field(default="us-east-1", min_length=1)

    @field_validator(
        "nebius_base_url",
        "embedding_model",
        "chat_model",
        "evidence_guard_model",
        "rerank_model",
        "pinecone_index_name",
        "pinecone_region",
        mode="before",
    )
    @classmethod
    def normalize_optional_text(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned or None
        return value

    @model_validator(mode="after")
    def require_secure_nebius_endpoint(self) -> "RetrievalSettings":
        parsed = urlparse(self.nebius_base_url)
        if parsed.scheme != "https" or not parsed.hostname:
            raise ValueError("NEBIUS_BASE_URL must be an HTTPS endpoint")
        return self

    @classmethod
    def from_environment(
        cls, environment: Mapping[str, str] | None = None
    ) -> "RetrievalSettings":
        """Build the retrieval contract without ever returning raw secrets."""

        values = os.environ if environment is None else environment
        required = (
            "NEBIUS_API_KEY",
            "NEBIUS_BASE_URL",
            "NEBIUS_EMBEDDING_MODEL",
            "NEBIUS_EMBEDDING_DIMENSION",
            "NEBIUS_CHAT_MODEL",
            "PINECONE_API_KEY",
            "PINECONE_INDEX_NAME",
        )
        missing = [name for name in required if not values.get(name)]
        if missing:
            raise ConfigurationError(
                "Missing required retrieval environment variables: "
                + ", ".join(missing)
            )

        try:
            return cls(
                nebius_api_key=values["NEBIUS_API_KEY"],
                nebius_base_url=values["NEBIUS_BASE_URL"],
                embedding_model=values["NEBIUS_EMBEDDING_MODEL"],
                embedding_dimension=values["NEBIUS_EMBEDDING_DIMENSION"],
                chat_model=values["NEBIUS_CHAT_MODEL"],
                evidence_guard_model=(
                    values.get("NEBIUS_EVIDENCE_GUARD_MODEL") or None
                ),
                rerank_model=values.get("NEBIUS_RERANK_MODEL") or None,
                pinecone_api_key=values["PINECONE_API_KEY"],
                pinecone_index_name=values["PINECONE_INDEX_NAME"],
                pinecone_cloud=values.get("PINECONE_CLOUD", "aws"),
                pinecone_region=values.get("PINECONE_REGION", "us-east-1"),
            )
        except ValidationError as exc:
            raise ConfigurationError(
                f"Invalid PropertyOps retrieval configuration: {exc}"
            ) from exc
