"""Opaque Mem0 identities derived from authenticated application scope."""

from __future__ import annotations

import hashlib
import hmac

from pydantic import BaseModel, ConfigDict, Field

from propertyops_mentor.authorization import TenantScope
from propertyops_mentor.config import MemorySettings


class MemoryScope(BaseModel):
    """Provider-facing identifiers that reveal no tenant or user values."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    user_id: str = Field(pattern=r"^usr_[a-f0-9]{64}$")
    run_id: str = Field(pattern=r"^run_[a-f0-9]{64}$")


class MemoryScopeFactory:
    def __init__(self, settings: MemorySettings) -> None:
        self._key = settings.effective_scope_key()

    def _digest(self, domain: str, *values: str) -> str:
        payload = "\0".join((domain, *values)).encode("utf-8")
        return hmac.new(self._key, payload, hashlib.sha256).hexdigest()

    def for_tenant_scope(self, scope: TenantScope) -> MemoryScope:
        return MemoryScope(
            user_id="usr_"
            + self._digest(
                "propertyops-memory-user-v1",
                scope.organization_id,
                scope.user_id,
            ),
            run_id="run_"
            + self._digest(
                "propertyops-memory-session-v1",
                scope.organization_id,
                scope.user_id,
                scope.session_id,
            ),
        )
