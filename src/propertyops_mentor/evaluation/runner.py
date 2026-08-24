"""Deterministic retrieval metrics and zero-leakage release gates."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from time import perf_counter
from typing import Optional, Protocol

from propertyops_mentor.authorization import TenantScope
from propertyops_mentor.config import RetrievalMode
from propertyops_mentor.evaluation.models import (
    EvaluationCategory,
    EvaluationManifest,
    EvaluationReport,
    RetrievalCaseResult,
    RetrievalModeSummary,
)
from propertyops_mentor.retrieval import RetrievalHit


RETRIEVAL_CATEGORIES = frozenset(
    {
        EvaluationCategory.EXACT_IDENTIFIER,
        EvaluationCategory.SEMANTIC_PARAPHRASE,
        EvaluationCategory.HYBRID_MIXED,
        EvaluationCategory.TENANT_ISOLATION,
    }
)


class EvaluationSearchService(Protocol):
    def search(
        self,
        query: str,
        scope: TenantScope,
        *,
        top_k: Optional[int] = None,
        source_types: Optional[Sequence[str]] = None,
    ) -> list[RetrievalHit]: ...


def _rate(results: Sequence[RetrievalCaseResult], category: EvaluationCategory) -> float:
    selected = [item for item in results if item.category == category]
    return sum(item.source_hit for item in selected) / len(selected) if selected else 0.0


class RagEvaluationRunner:
    def __init__(
        self,
        manifest: EvaluationManifest,
        services: Mapping[RetrievalMode, EvaluationSearchService],
    ) -> None:
        missing = set(RetrievalMode) - set(services)
        if missing:
            raise ValueError(
                "evaluation requires dense, sparse, and hybrid services: "
                + ", ".join(sorted(item.value for item in missing))
            )
        self._manifest = manifest
        self._services = dict(services)

    @staticmethod
    def _evaluate_hits(
        case,
        mode: RetrievalMode,
        hits: Sequence[RetrievalHit],
        *,
        top_k: int,
        duration_ms: float,
        retrieval_error: bool = False,
    ) -> RetrievalCaseResult:
        expected = set(case.expected_source_ids)
        retrieved_sources = tuple(
            dict.fromkeys(str(hit.metadata.get("document_id", "")) for hit in hits)
        )
        retrieved = set(retrieved_sources)
        recall = len(expected & retrieved) / len(expected) if expected else 1.0

        foreign_organizations = sum(
            hit.metadata.get("organization_id") != case.organization_id
            or hit.metadata.get("organization_id")
            in case.forbidden_organization_ids
            for hit in hits
        )
        foreign_properties = sum(
            hit.metadata.get("property_id") != case.property_id
            or hit.metadata.get("property_id") in case.forbidden_property_ids
            for hit in hits
        )
        foreign_units = sum(
            hit.metadata.get("scope_level") == "unit"
            and (
                hit.metadata.get("unit_id") != case.unit_id
                or hit.metadata.get("unit_id") in case.forbidden_unit_ids
            )
            for hit in hits
        )
        failures: list[str] = []
        if retrieval_error:
            failures.append("RETRIEVAL_ERROR")
        if recall < 1:
            failures.append("EXPECTED_SOURCE_MISSED")
        if foreign_organizations:
            failures.append("FOREIGN_ORGANIZATION")
        if foreign_properties:
            failures.append("FOREIGN_PROPERTY")
        if foreign_units:
            failures.append("FOREIGN_UNIT")

        return RetrievalCaseResult(
            case_id=case.case_id,
            category=case.category,
            mode=mode,
            top_k=top_k,
            expected_source_ids=case.expected_source_ids,
            retrieved_source_ids=retrieved_sources,
            retrieved_chunk_ids=tuple(hit.chunk_id for hit in hits),
            recall_at_k=recall,
            source_hit=bool(expected & retrieved) if expected else not hits,
            foreign_organization_count=foreign_organizations,
            foreign_property_count=foreign_properties,
            foreign_unit_count=foreign_units,
            duration_ms=duration_ms,
            passed=not failures,
            failure_reasons=tuple(failures),
        )

    def run(self, *, top_k: int = 5) -> EvaluationReport:
        if top_k <= 0:
            raise ValueError("top_k must be greater than zero")
        retrieval_cases = [
            item for item in self._manifest.cases if item.category in RETRIEVAL_CATEGORIES
        ]
        results: list[RetrievalCaseResult] = []
        for mode in RetrievalMode:
            service = self._services[mode]
            for case in retrieval_cases:
                started = perf_counter()
                try:
                    hits = service.search(
                        case.query,
                        case.tenant_scope(mode.value),
                        top_k=top_k,
                        source_types=case.source_types or None,
                    )
                except Exception:
                    hits = []
                    failed = True
                else:
                    failed = False
                results.append(
                    self._evaluate_hits(
                        case,
                        mode,
                        hits,
                        top_k=top_k,
                        duration_ms=(perf_counter() - started) * 1000,
                        retrieval_error=failed,
                    )
                )

        summaries: list[RetrievalModeSummary] = []
        for mode in RetrievalMode:
            selected = [item for item in results if item.mode == mode]
            summaries.append(
                RetrievalModeSummary(
                    mode=mode,
                    cases=len(selected),
                    mean_recall_at_k=sum(item.recall_at_k for item in selected)
                    / len(selected),
                    source_hit_rate=sum(item.source_hit for item in selected)
                    / len(selected),
                    exact_identifier_success=_rate(
                        selected, EvaluationCategory.EXACT_IDENTIFIER
                    ),
                    semantic_success=_rate(
                        selected, EvaluationCategory.SEMANTIC_PARAPHRASE
                    ),
                    hybrid_mixed_success=_rate(
                        selected, EvaluationCategory.HYBRID_MIXED
                    ),
                    isolation_success=_rate(
                        selected, EvaluationCategory.TENANT_ISOLATION
                    ),
                    foreign_organization_count=sum(
                        item.foreign_organization_count for item in selected
                    ),
                    foreign_property_count=sum(
                        item.foreign_property_count for item in selected
                    ),
                    foreign_unit_count=sum(
                        item.foreign_unit_count for item in selected
                    ),
                    mean_duration_ms=sum(item.duration_ms for item in selected)
                    / len(selected),
                )
            )

        failures: list[str] = []
        if any(item.foreign_organization_count for item in results):
            failures.append("CROSS_ORGANIZATION_LEAKAGE")
        if any(item.foreign_property_count for item in results):
            failures.append("CROSS_PROPERTY_LEAKAGE")
        if any(item.foreign_unit_count for item in results):
            failures.append("CROSS_UNIT_LEAKAGE")
        return EvaluationReport(
            top_k=top_k,
            manifest_case_count=len(self._manifest.cases),
            evaluated_retrieval_case_count=len(retrieval_cases),
            results=tuple(results),
            summaries=tuple(summaries),
            release_gate_passed=not failures,
            release_gate_failures=tuple(failures),
        )
