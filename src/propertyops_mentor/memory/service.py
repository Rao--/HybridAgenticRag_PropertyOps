"""Application policy and observability around the Mem0 gateway."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from time import perf_counter
from typing import Optional

from propertyops_mentor.authorization import TenantScope
from propertyops_mentor.config import MemorySettings
from propertyops_mentor.memory.gateway import Mem0Gateway
from propertyops_mentor.memory.models import (
    MemoryKind,
    MemorySearchResult,
    MemoryStatus,
    ResponseStyle,
    SessionProgress,
)
from propertyops_mentor.memory.scope import MemoryScopeFactory
from propertyops_mentor.observability import TraceRecorder, query_trace_fields


_PREFERENCE_TEXT = {
    ResponseStyle.CONCISE: "User prefers concise responses.",
    ResponseStyle.DETAILED: "User prefers detailed responses.",
    ResponseStyle.NUMBERED_CHECKLIST: "User prefers numbered checklist responses.",
}

_PROGRESS_TEXT = {
    SessionProgress.FILTER_INSPECTED: "Current session progress: filter inspected.",
    SessionProgress.DRAIN_HOSE_PENDING: "Current session progress: drain hose inspection pending.",
    SessionProgress.DRAIN_HOSE_INSPECTED: "Current session progress: drain hose inspected.",
    SessionProgress.ESCALATION_REQUESTED: "Current session progress: escalation requested.",
}


class MemoryDeletionDenied(PermissionError):
    pass


class MemoryService:
    """Expose semantic reads and canonical, allowlisted writes."""

    def __init__(
        self,
        gateway: Mem0Gateway,
        settings: MemorySettings,
        *,
        trace: Optional[TraceRecorder] = None,
    ) -> None:
        self._gateway = gateway
        self._settings = settings
        self._scopes = MemoryScopeFactory(settings)
        self._trace = trace

    def _record(
        self,
        scope: TenantScope,
        *,
        operation: str,
        status: str,
        started: float,
        result_count: int = 0,
        error_code: Optional[str] = None,
        query: Optional[str] = None,
    ) -> None:
        if self._trace is None:
            return
        fields = query_trace_fields(query) if query is not None else {}
        self._trace.record(
            correlation_id=scope.correlation_id,
            layer="memory",
            operation=operation,
            status=status,
            duration_ms=(perf_counter() - started) * 1000,
            organization_id=scope.organization_id,
            property_id=scope.property_id,
            unit_id=scope.unit_id,
            result_count=result_count,
            error_code=error_code,
            **fields,
        )

    def store_preference(
        self, style: ResponseStyle, scope: TenantScope
    ) -> Optional[str]:
        started = perf_counter()
        reference = self._gateway.add(
            _PREFERENCE_TEXT[style],
            self._scopes.for_tenant_scope(scope),
            MemoryKind.USER_PREFERENCE,
        )
        self._record(
            scope,
            operation="store_user_preference",
            status="success",
            started=started,
            result_count=1,
        )
        return reference

    def store_session_progress(
        self, progress: SessionProgress, scope: TenantScope
    ) -> Optional[str]:
        started = perf_counter()
        expires = datetime.now(timezone.utc) + timedelta(
            days=self._settings.session_ttl_days
        )
        reference = self._gateway.add(
            _PROGRESS_TEXT[progress],
            self._scopes.for_tenant_scope(scope),
            MemoryKind.SESSION_PROGRESS,
            expiration_date=expires,
        )
        self._record(
            scope,
            operation="store_session_progress",
            status="success",
            started=started,
            result_count=1,
        )
        return reference

    def search_relevant(
        self,
        query: str,
        scope: TenantScope,
        *,
        top_k: Optional[int] = None,
    ) -> MemorySearchResult:
        started = perf_counter()
        cleaned = query.strip()
        limit = min(top_k or self._settings.top_k, self._settings.top_k)
        try:
            opaque_scope = self._scopes.for_tenant_scope(scope)
            preferences = self._gateway.search(
                cleaned,
                opaque_scope,
                MemoryKind.USER_PREFERENCE,
                top_k=limit,
                threshold=self._settings.threshold,
            )
            progress = self._gateway.search(
                cleaned,
                opaque_scope,
                MemoryKind.SESSION_PROGRESS,
                top_k=limit,
                threshold=self._settings.threshold,
            )
            memories = tuple((*preferences, *progress))[:limit]
        except Exception:
            result = MemorySearchResult(
                correlation_id=scope.correlation_id,
                status=MemoryStatus.FAILED,
                error_code="MEMORY_SEARCH_FAILED",
            )
        else:
            result = MemorySearchResult(
                correlation_id=scope.correlation_id,
                status=(MemoryStatus.SUCCESS if memories else MemoryStatus.NOT_FOUND),
                memories=memories,
                error_code=None if memories else "MEMORY_NOT_FOUND",
            )
        self._record(
            scope,
            operation="search_relevant",
            status=result.status.value,
            started=started,
            result_count=len(result.memories),
            error_code=result.error_code,
            query=cleaned,
        )
        return result

    def delete_exact(
        self, memory_id: str, kind: MemoryKind, scope: TenantScope
    ) -> None:
        started = perf_counter()
        opaque_scope = self._scopes.for_tenant_scope(scope)
        if not self._gateway.contains(memory_id, opaque_scope, kind):
            self._record(
                scope,
                operation="delete_exact",
                status="denied",
                started=started,
                error_code="MEMORY_DELETE_DENIED",
            )
            raise MemoryDeletionDenied("memory is outside the authenticated scope")
        self._gateway.delete(memory_id)
        self._record(
            scope,
            operation="delete_exact",
            status="success",
            started=started,
            result_count=1,
        )
