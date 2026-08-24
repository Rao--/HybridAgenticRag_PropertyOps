"""Tenant-bound implementations of the first three agent tools."""

from __future__ import annotations

from collections.abc import Sequence
from time import perf_counter
from typing import Optional, Protocol

from propertyops_mentor.authorization import TenantScope
from propertyops_mentor.observability import TraceRecorder, query_trace_fields
from propertyops_mentor.retrieval import RetrievalHit
from propertyops_mentor.synthetic_data import SyntheticCatalog
from propertyops_mentor.tools.contracts import (
    AssetProfile,
    AssetProfileInput,
    AssetToolResult,
    EvidenceToolResult,
    KnowledgeSearchInput,
    ToolStatus,
    WorkOrderSearchInput,
    evidence_from_hit,
)


class SearchService(Protocol):
    def search(
        self,
        query: str,
        scope: TenantScope,
        *,
        top_k: Optional[int] = None,
        source_types: Optional[Sequence[str]] = None,
    ) -> list[RetrievalHit]: ...


def _record_tool_result(
    trace: Optional[TraceRecorder],
    *,
    scope: TenantScope,
    operation: str,
    status: ToolStatus,
    started: float,
    query: str,
    result_count: int = 0,
    chunk_ids: tuple[str, ...] = (),
    source_types: tuple[str, ...] = (),
    error_code: Optional[str] = None,
) -> None:
    if trace is None:
        return
    trace.record(
        correlation_id=scope.correlation_id,
        layer="tool",
        operation=operation,
        status=status.value,
        duration_ms=(perf_counter() - started) * 1000,
        organization_id=scope.organization_id,
        property_id=scope.property_id,
        unit_id=scope.unit_id,
        result_count=result_count,
        chunk_ids=chunk_ids,
        source_types=source_types,
        error_code=error_code,
        **query_trace_fields(query),
    )


class SearchPropertyKnowledgeTool:
    """Search approved policies/manuals while retaining a server-owned scope."""

    name = "search_property_knowledge"
    input_model = KnowledgeSearchInput
    source_types = ("policy", "manufacturer_manual")

    def __init__(
        self,
        search_service: SearchService,
        *,
        trace: Optional[TraceRecorder] = None,
    ) -> None:
        self._search_service = search_service
        self._trace = trace

    def run(
        self, request: KnowledgeSearchInput, scope: TenantScope
    ) -> EvidenceToolResult:
        started = perf_counter()
        try:
            hits = self._search_service.search(
                request.query,
                scope,
                top_k=request.top_k,
                source_types=self.source_types,
            )
            evidence = tuple(evidence_from_hit(hit, scope) for hit in hits)
        except TimeoutError:
            result = EvidenceToolResult(
                correlation_id=scope.correlation_id,
                status=ToolStatus.TIMEOUT,
                error_code="TOOL_TIMEOUT",
            )
        except Exception:
            result = EvidenceToolResult(
                correlation_id=scope.correlation_id,
                status=ToolStatus.FAILED,
                error_code="TOOL_FAILED",
            )
        else:
            result = EvidenceToolResult(
                correlation_id=scope.correlation_id,
                status=ToolStatus.SUCCESS if evidence else ToolStatus.NOT_FOUND,
                evidence=evidence,
                error_code=None if evidence else "NOT_FOUND",
            )
        _record_tool_result(
            self._trace,
            scope=scope,
            operation=self.name,
            status=result.status,
            started=started,
            query=request.query,
            result_count=len(result.evidence),
            chunk_ids=tuple(item.chunk_id for item in result.evidence),
            source_types=self.source_types,
            error_code=result.error_code,
        )
        return result


class SearchWorkOrderHistoryTool:
    """Search only reviewed tenant work-order evidence."""

    name = "search_work_order_history"
    input_model = WorkOrderSearchInput
    source_types = ("work_order_history",)

    def __init__(
        self,
        search_service: SearchService,
        *,
        trace: Optional[TraceRecorder] = None,
    ) -> None:
        self._search_service = search_service
        self._trace = trace

    def run(
        self, request: WorkOrderSearchInput, scope: TenantScope
    ) -> EvidenceToolResult:
        started = perf_counter()
        try:
            hits = self._search_service.search(
                request.query,
                scope,
                top_k=request.top_k,
                source_types=self.source_types,
            )
            evidence = tuple(evidence_from_hit(hit, scope) for hit in hits)
        except TimeoutError:
            result = EvidenceToolResult(
                correlation_id=scope.correlation_id,
                status=ToolStatus.TIMEOUT,
                error_code="TOOL_TIMEOUT",
            )
        except Exception:
            result = EvidenceToolResult(
                correlation_id=scope.correlation_id,
                status=ToolStatus.FAILED,
                error_code="TOOL_FAILED",
            )
        else:
            result = EvidenceToolResult(
                correlation_id=scope.correlation_id,
                status=ToolStatus.SUCCESS if evidence else ToolStatus.NOT_FOUND,
                evidence=evidence,
                error_code=None if evidence else "NOT_FOUND",
            )
        _record_tool_result(
            self._trace,
            scope=scope,
            operation=self.name,
            status=result.status,
            started=started,
            query=request.query,
            result_count=len(result.evidence),
            chunk_ids=tuple(item.chunk_id for item in result.evidence),
            source_types=self.source_types,
            error_code=result.error_code,
        )
        return result


class GetAssetProfileTool:
    """Perform an exact structured lookup only within TenantScope."""

    name = "get_asset_profile"
    input_model = AssetProfileInput

    def __init__(
        self,
        catalog: SyntheticCatalog,
        *,
        trace: Optional[TraceRecorder] = None,
    ) -> None:
        self._catalog = catalog
        self._trace = trace

    def run(
        self, request: AssetProfileInput, scope: TenantScope
    ) -> AssetToolResult:
        started = perf_counter()
        try:
            scoped_data = self._catalog.for_scope(scope)
            reference = (
                request.asset_reference.casefold()
                if request.asset_reference is not None
                else None
            )
            asset = next(
                (
                    item
                    for item in scoped_data.assets
                    if (
                        reference is not None
                        and (
                            reference == item.asset_id.casefold()
                            or reference == item.model_number.casefold()
                            or reference == item.name.casefold()
                            or item.asset_id.casefold() in reference
                            or item.model_number.casefold() in reference
                        )
                    )
                    or (
                        request.category is not None
                        and request.category == item.category.value
                    )
                ),
                None,
            )
            profile = (
                AssetProfile(
                    asset_id=asset.asset_id,
                    organization_id=asset.organization_id,
                    property_id=asset.property_id,
                    unit_id=asset.unit_id,
                    name=asset.name,
                    category=asset.category.value,
                    manufacturer=asset.manufacturer,
                    model_number=asset.model_number,
                    location=asset.location,
                )
                if asset is not None
                else None
            )
        except TimeoutError:
            result = AssetToolResult(
                correlation_id=scope.correlation_id,
                status=ToolStatus.TIMEOUT,
                error_code="TOOL_TIMEOUT",
            )
        except Exception:
            result = AssetToolResult(
                correlation_id=scope.correlation_id,
                status=ToolStatus.FAILED,
                error_code="TOOL_FAILED",
            )
        else:
            result = AssetToolResult(
                correlation_id=scope.correlation_id,
                status=ToolStatus.SUCCESS if profile is not None else ToolStatus.NOT_FOUND,
                asset=profile,
                error_code=None if profile is not None else "NOT_FOUND",
            )
        _record_tool_result(
            self._trace,
            scope=scope,
            operation=self.name,
            status=result.status,
            started=started,
            query=request.asset_reference or request.category or "asset",
            result_count=1 if result.asset is not None else 0,
            error_code=result.error_code,
        )
        return result
