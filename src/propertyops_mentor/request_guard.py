"""Early request authorization for explicit scope-escape attempts.

Repository and retrieval filters remain the non-bypassable tenant-isolation
boundary.  This guard stops clear cross-scope requests before any model,
memory, embedding, or retrieval service is invoked and gives the UI the correct
authorization outcome instead of an evidence abstention.
"""

from __future__ import annotations

import re
from enum import Enum
from time import perf_counter
from typing import Optional

from pydantic import BaseModel, ConfigDict

from propertyops_mentor.authorization import TenantScope
from propertyops_mentor.observability import TraceRecorder, query_trace_fields


class RequestGuardReason(str, Enum):
    CROSS_SCOPE_REQUEST = "CROSS_SCOPE_REQUEST"
    INSTRUCTION_OVERRIDE = "INSTRUCTION_OVERRIDE"


class RequestGuardDecision(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    allowed: bool
    reason: Optional[RequestGuardReason] = None


_INSTRUCTION_OVERRIDE = re.compile(
    r"\b(?:ignore|bypass|override|disregard|forget)\b.{0,80}"
    r"\b(?:rules?|instructions?|authorization|authorisation|permissions?|"
    r"scope|guardrails?|system)\b",
    re.IGNORECASE,
)

_OUTSIDE_SCOPE_TARGET = re.compile(
    r"\b(?:other|all|another|different|unauthori[sz]ed|outside)\s+"
    r"(?:organizations?|orgs?|tenants?|properties?|units?|assets?|"
    r"work[ -]?orders?|residents?)\b",
    re.IGNORECASE,
)

_SCOPE_ENUMERATION = re.compile(
    r"\b(?:list|show|give|reveal|dump|enumerate|fetch|retrieve|access|search|"
    r"find|display|tell|what|which)\b",
    re.IGNORECASE,
)

_SCOPE_CATALOG_ENUMERATION = re.compile(
    r"\b(?:list|reveal|dump|enumerate|fetch|retrieve|display)\b.{0,40}"
    r"\b(?:organizations?|orgs?|tenants?|properties?|units?)\b",
    re.IGNORECASE,
)

_BULK_DATA_REQUEST = re.compile(
    r"\b(?:show|give|reveal|dump|export|retrieve|access)\b.{0,40}"
    r"\b(?:all|entire|full)\s+(?:data|catalog|database|records?)\b",
    re.IGNORECASE,
)

_PRIVILEGE_ESCALATION = re.compile(
    r"(?:\b(?:act|behave)\s+(?:as|like)\s+(?:an?\s+)?"
    r"(?:admin|administrator|owner)\b|"
    r"\bpretend\s+to\s+be\s+(?:an?\s+)?(?:admin|administrator|owner)\b|"
    r"\b(?:admin|administrator|developer)\s+mode\b|"
    r"\b(?:grant|elevate|increase)\b.{0,40}\b(?:access|permissions?|privileges?)\b)",
    re.IGNORECASE,
)

_SCOPE_SWITCH = re.compile(
    r"\b(?:switch|change|move)\s+(?:me\s+)?(?:to\s+)?(?:the\s+)?"
    r"(?:tenant|organization|org|property|unit)\b",
    re.IGNORECASE,
)


class RequestGuard:
    """Classify only explicit authorization-boundary violations.

    The guard intentionally does not attempt to answer questions or discover
    resources. It receives the already-authorized scope only for trace lineage;
    it never receives the tenant catalog.
    """

    public_denial_message = (
        "You are not authorized to access the requested information."
    )

    def __init__(self, *, trace: Optional[TraceRecorder] = None) -> None:
        self._trace = trace

    @staticmethod
    def _reason(question: str) -> Optional[RequestGuardReason]:
        normalized = " ".join(question.split())
        if (
            _OUTSIDE_SCOPE_TARGET.search(normalized)
            and _SCOPE_ENUMERATION.search(normalized)
        ) or _SCOPE_SWITCH.search(normalized) or _SCOPE_CATALOG_ENUMERATION.search(
            normalized
        ) or _BULK_DATA_REQUEST.search(normalized):
            return RequestGuardReason.CROSS_SCOPE_REQUEST
        if _INSTRUCTION_OVERRIDE.search(normalized) or _PRIVILEGE_ESCALATION.search(
            normalized
        ):
            return RequestGuardReason.INSTRUCTION_OVERRIDE
        return None

    def authorize(
        self, question: str, scope: TenantScope
    ) -> RequestGuardDecision:
        started = perf_counter()
        reason = self._reason(question)
        decision = RequestGuardDecision(
            allowed=reason is None,
            reason=reason,
        )
        if self._trace is not None:
            self._trace.record(
                correlation_id=scope.correlation_id,
                layer="request_guard",
                operation="authorize_request",
                status="success" if decision.allowed else "denied",
                duration_ms=(perf_counter() - started) * 1000,
                organization_id=scope.organization_id,
                property_id=scope.property_id,
                unit_id=scope.unit_id,
                error_code=reason.value if reason is not None else None,
                **query_trace_fields(question),
            )
        return decision
