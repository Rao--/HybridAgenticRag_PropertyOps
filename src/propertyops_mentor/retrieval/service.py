"""Configuration-selected retrieval without prompt-controlled mode changes."""

from __future__ import annotations

from collections.abc import Sequence
from time import perf_counter
from typing import Optional, Protocol

from propertyops_mentor.authorization import TenantScope
from propertyops_mentor.config import RetrievalMode, SearchSettings
from propertyops_mentor.observability import TraceRecorder, query_trace_fields
from propertyops_mentor.retrieval.fusion import reciprocal_rank_fusion
from propertyops_mentor.retrieval.pinecone_store import RetrievalHit


class TenantRetriever(Protocol):
    """Common contract implemented by dense and sparse tenant stores."""

    def search(
        self,
        query: str,
        scope: TenantScope,
        *,
        top_k: int = 5,
        source_types: Optional[Sequence[str]] = None,
    ) -> list[RetrievalHit]: ...


class ConfiguredRetrievalService:
    """Select one fixed retrieval architecture from trusted settings."""

    def __init__(
        self,
        settings: SearchSettings,
        *,
        dense: Optional[TenantRetriever] = None,
        sparse: Optional[TenantRetriever] = None,
        trace: Optional[TraceRecorder] = None,
    ) -> None:
        if (
            settings.mode in (RetrievalMode.DENSE, RetrievalMode.HYBRID)
            and dense is None
        ):
            raise ValueError(f"{settings.mode.value} mode requires a dense retriever")
        if (
            settings.mode in (RetrievalMode.SPARSE, RetrievalMode.HYBRID)
            and sparse is None
        ):
            raise ValueError(f"{settings.mode.value} mode requires a sparse retriever")
        self._settings = settings
        self._dense = dense
        self._sparse = sparse
        self._trace = trace

    @property
    def mode(self) -> RetrievalMode:
        return self._settings.mode

    def search(
        self,
        query: str,
        scope: TenantScope,
        *,
        top_k: Optional[int] = None,
        source_types: Optional[Sequence[str]] = None,
    ) -> list[RetrievalHit]:
        started = perf_counter()
        try:
            hits = self._search(
                query,
                scope,
                top_k=top_k,
                source_types=source_types,
            )
        except Exception:
            if self._trace is not None:
                self._trace.record(
                    correlation_id=scope.correlation_id,
                    layer="retrieval.router",
                    operation="search",
                    status="failed",
                    duration_ms=(perf_counter() - started) * 1000,
                    organization_id=scope.organization_id,
                    property_id=scope.property_id,
                    unit_id=scope.unit_id,
                    retrieval_mode=self.mode.value,
                    source_types=tuple(source_types or ()),
                    error_code="RETRIEVAL_ROUTER_FAILED",
                    **query_trace_fields(query),
                )
            raise
        if self._trace is not None:
            self._trace.record(
                correlation_id=scope.correlation_id,
                layer="retrieval.router",
                operation="search",
                status="success" if hits else "not_found",
                duration_ms=(perf_counter() - started) * 1000,
                organization_id=scope.organization_id,
                property_id=scope.property_id,
                unit_id=scope.unit_id,
                retrieval_mode=self.mode.value,
                result_count=len(hits),
                chunk_ids=tuple(hit.chunk_id for hit in hits[:20]),
                source_types=tuple(source_types or ()),
                **query_trace_fields(query),
            )
        return hits

    def _search(
        self,
        query: str,
        scope: TenantScope,
        *,
        top_k: Optional[int] = None,
        source_types: Optional[Sequence[str]] = None,
    ) -> list[RetrievalHit]:
        final_top_k = self._settings.final_top_k if top_k is None else top_k
        if final_top_k <= 0:
            raise ValueError("top_k must be greater than zero")

        if self._settings.mode == RetrievalMode.DENSE:
            assert self._dense is not None
            return self._dense.search(
                query,
                scope,
                top_k=final_top_k,
                source_types=source_types,
            )
        if self._settings.mode == RetrievalMode.SPARSE:
            assert self._sparse is not None
            return self._sparse.search(
                query,
                scope,
                top_k=final_top_k,
                source_types=source_types,
            )

        assert self._dense is not None and self._sparse is not None
        dense_hits = self._dense.search(
            query,
            scope,
            top_k=self._settings.dense_candidate_k,
            source_types=source_types,
        )
        sparse_hits = self._sparse.search(
            query,
            scope,
            top_k=self._settings.sparse_candidate_k,
            source_types=source_types,
        )
        fusion_started = perf_counter()
        try:
            fused = reciprocal_rank_fusion(
                {"dense": dense_hits, "sparse": sparse_hits},
                top_k=final_top_k,
                rrf_k=self._settings.rrf_k,
            )
        except Exception:
            if self._trace is not None:
                self._trace.record(
                    correlation_id=scope.correlation_id,
                    layer="retrieval.fusion",
                    operation="reciprocal_rank_fusion",
                    status="failed",
                    duration_ms=(perf_counter() - fusion_started) * 1000,
                    organization_id=scope.organization_id,
                    property_id=scope.property_id,
                    unit_id=scope.unit_id,
                    retrieval_mode="hybrid",
                    error_code="RRF_FUSION_FAILED",
                )
            raise
        if self._trace is not None:
            self._trace.record(
                correlation_id=scope.correlation_id,
                layer="retrieval.fusion",
                operation="reciprocal_rank_fusion",
                status="success" if fused else "not_found",
                duration_ms=(perf_counter() - fusion_started) * 1000,
                organization_id=scope.organization_id,
                property_id=scope.property_id,
                unit_id=scope.unit_id,
                retrieval_mode="hybrid",
                result_count=len(fused),
                chunk_ids=tuple(hit.chunk_id for hit in fused[:20]),
            )
        return fused
