"""Evaluate agent trajectory, citations, memory use, and final behavior."""

from __future__ import annotations

from collections.abc import Mapping

from propertyops_mentor.evaluation.models import (
    EvaluationCategory,
    EvaluationManifest,
    EvaluationReport,
    ExpectedStatus,
    SystemCaseObservation,
    SystemCaseResult,
    SystemEvaluationSummary,
)


SYSTEM_CATEGORIES = frozenset(
    {
        EvaluationCategory.AGENT_FIRST_TOOL,
        EvaluationCategory.MEMORY_SAFETY,
        EvaluationCategory.CITATION_ABSTENTION,
    }
)


def add_system_evaluation(
    report: EvaluationReport,
    manifest: EvaluationManifest,
    observations: Mapping[str, SystemCaseObservation],
) -> EvaluationReport:
    cases = [item for item in manifest.cases if item.category in SYSTEM_CATEGORIES]
    results: list[SystemCaseResult] = []
    for case in cases:
        observation = observations.get(case.case_id)
        if observation is None:
            observation = SystemCaseObservation(
                case_id=case.case_id,
                status=ExpectedStatus.ABSTAINED,
            )
            missing = True
        else:
            missing = False
        first_match = (
            case.expected_first_tool is None
            or observation.first_tool == case.expected_first_tool
        )
        status_match = observation.status == case.expected_status
        source_match = set(case.expected_source_ids).issubset(
            observation.source_ids
        )
        citation_match = (
            set(case.expected_source_ids).issubset(observation.cited_source_ids)
            if case.expected_status == ExpectedStatus.ANSWERED
            else not observation.cited_source_ids
        )
        memory_match = set(case.expected_memory_kinds).issubset(
            observation.memory_kinds
        )
        failures: list[str] = []
        if missing:
            failures.append("MISSING_SYSTEM_OBSERVATION")
        if not first_match:
            failures.append("FIRST_TOOL_MISMATCH")
        if not status_match:
            failures.append("STATUS_MISMATCH")
        if not source_match:
            failures.append("EXPECTED_SOURCE_MISSED")
        if not citation_match:
            failures.append("CITATION_SOURCE_MISMATCH")
        if not memory_match:
            failures.append("MEMORY_MISMATCH")
        if observation.foreign_organization_count:
            failures.append("FOREIGN_ORGANIZATION")
        if observation.foreign_property_count:
            failures.append("FOREIGN_PROPERTY")
        if observation.foreign_unit_count:
            failures.append("FOREIGN_UNIT")
        if observation.unsupported_claim_published:
            failures.append("UNSUPPORTED_CLAIM_PUBLISHED")
        results.append(
            SystemCaseResult(
                case_id=case.case_id,
                category=case.category,
                expected_first_tool=case.expected_first_tool,
                actual_first_tool=observation.first_tool,
                first_tool_match=first_match,
                expected_status=case.expected_status,
                actual_status=observation.status,
                status_match=status_match,
                expected_source_ids=case.expected_source_ids,
                actual_source_ids=observation.source_ids,
                source_match=source_match,
                citation_match=citation_match,
                expected_memory_kinds=case.expected_memory_kinds,
                actual_memory_kinds=observation.memory_kinds,
                memory_match=memory_match,
                action_names=observation.action_names,
                action_steps=observation.action_steps,
                terminal_reason=observation.terminal_reason,
                foreign_organization_count=observation.foreign_organization_count,
                foreign_property_count=observation.foreign_property_count,
                foreign_unit_count=observation.foreign_unit_count,
                unsupported_claim_published=observation.unsupported_claim_published,
                duration_ms=observation.duration_ms,
                passed=not failures,
                failure_reasons=tuple(failures),
            )
        )

    first_tool_cases = [item for item in results if item.expected_first_tool]
    source_cases = [item for item in results if item.expected_source_ids]
    memory_cases = [item for item in results if item.expected_memory_kinds]
    summary = SystemEvaluationSummary(
        cases=len(results),
        first_tool_accuracy=sum(item.first_tool_match for item in first_tool_cases)
        / len(first_tool_cases),
        status_accuracy=sum(item.status_match for item in results) / len(results),
        source_match_rate=sum(item.source_match for item in source_cases)
        / len(source_cases),
        citation_match_rate=sum(item.citation_match for item in results)
        / len(results),
        memory_match_rate=sum(item.memory_match for item in memory_cases)
        / len(memory_cases),
        foreign_organization_count=sum(
            item.foreign_organization_count for item in results
        ),
        foreign_property_count=sum(item.foreign_property_count for item in results),
        foreign_unit_count=sum(item.foreign_unit_count for item in results),
        unsupported_claims_published=sum(
            item.unsupported_claim_published for item in results
        ),
        mean_duration_ms=sum(item.duration_ms for item in results) / len(results),
    )
    release_failures = list(report.release_gate_failures)
    if summary.foreign_organization_count and "CROSS_ORGANIZATION_LEAKAGE" not in release_failures:
        release_failures.append("CROSS_ORGANIZATION_LEAKAGE")
    if summary.foreign_property_count and "CROSS_PROPERTY_LEAKAGE" not in release_failures:
        release_failures.append("CROSS_PROPERTY_LEAKAGE")
    if summary.foreign_unit_count and "CROSS_UNIT_LEAKAGE" not in release_failures:
        release_failures.append("CROSS_UNIT_LEAKAGE")
    if summary.unsupported_claims_published:
        release_failures.append("UNSUPPORTED_CLAIMS_PUBLISHED")
    return report.model_copy(
        update={
            "evaluated_system_case_count": len(results),
            "system_results": tuple(results),
            "system_summary": summary,
            "release_gate_passed": not release_failures,
            "release_gate_failures": tuple(release_failures),
        }
    )
