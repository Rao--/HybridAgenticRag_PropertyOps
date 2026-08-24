"""Run the eight live agent, memory, citation, and abstention eval cases."""

from __future__ import annotations

import sys
from pathlib import Path
from time import perf_counter, sleep

from dotenv import dotenv_values


REPOSITORY_ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from pinecone import Pinecone  # noqa: E402

from propertyops_mentor.agents import (  # noqa: E402
    AgentOutcome,
    AgentToolRegistry,
    BoundedAgentRunner,
    build_nebius_agent_model,
    build_nebius_evidence_guard,
)
from propertyops_mentor.config import (  # noqa: E402
    AgentSettings,
    RetrievalSettings,
    SearchSettings,
)
from propertyops_mentor.evaluation import (  # noqa: E402
    ExpectedStatus,
    SystemCaseObservation,
    add_system_evaluation,
    build_evaluation_chunks,
    load_evaluation_manifest,
    write_evaluation_artifacts,
)
from propertyops_mentor.evaluation.models import EvaluationReport  # noqa: E402
from propertyops_mentor.evaluation.system_runner import SYSTEM_CATEGORIES  # noqa: E402
from propertyops_mentor.memory import (  # noqa: E402
    GetRelevantMemoryTool,
    MemoryKind,
    MemoryService,
    ResponseStyle,
    build_mem0_gateway,
)
from propertyops_mentor.config import MemorySettings  # noqa: E402
from propertyops_mentor.retrieval import (  # noqa: E402
    ConfiguredRetrievalService,
    PineconeTenantStore,
    TenantBM25Store,
    build_nebius_embeddings,
    ensure_pinecone_index,
)
from propertyops_mentor.synthetic_data import build_synthetic_catalog  # noqa: E402
from propertyops_mentor.tools import (  # noqa: E402
    GetAssetProfileTool,
    SearchPropertyKnowledgeTool,
    SearchWorkOrderHistoryTool,
)


def load_environment() -> dict[str, str]:
    return {
        key: value
        for key, value in dotenv_values(REPOSITORY_ROOT / ".env").items()
        if value is not None
    }


def status_for_outcome(outcome: AgentOutcome) -> ExpectedStatus:
    if outcome == AgentOutcome.ANSWERED:
        return ExpectedStatus.ANSWERED
    if outcome == AgentOutcome.CLARIFY:
        return ExpectedStatus.NEEDS_INFORMATION
    if outcome == AgentOutcome.ABSTAIN:
        return ExpectedStatus.ABSTAINED
    return ExpectedStatus.FAILED


def wait_for_preference(memory_service: MemoryService, scope) -> None:
    """Separate external-index readiness from the agent behavior being scored."""
    for attempt in range(5):
        result = memory_service.search_relevant("response preference", scope)
        if any(item.kind == MemoryKind.USER_PREFERENCE for item in result.memories):
            return
        if attempt < 4:
            sleep(1.0)


def main() -> int:
    environment = load_environment()
    retrieval_settings = RetrievalSettings.from_environment(environment).model_copy(
        update={
            "pinecone_index_name": environment.get(
                "PINECONE_EVAL_INDEX_NAME", "propertyops-eval-qwen3-1536"
            )
        }
    )
    search_settings = SearchSettings.from_environment(environment)
    agent_settings = AgentSettings.from_environment(environment)
    memory_settings = MemorySettings.from_environment(environment)
    manifest = load_evaluation_manifest(
        REPOSITORY_ROOT / "datasets/evaluation/rag_eval_cases.json"
    )
    report_path = (
        REPOSITORY_ROOT / "output/evaluation/top-k-5/rag-evaluation-report.json"
    )
    report = EvaluationReport.model_validate_json(
        report_path.read_text(encoding="utf-8")
    )
    chunks = build_evaluation_chunks()
    embeddings = build_nebius_embeddings(retrieval_settings)
    pinecone = Pinecone(
        api_key=retrieval_settings.pinecone_api_key.get_secret_value()
    )
    index = ensure_pinecone_index(retrieval_settings, pinecone)
    dense = PineconeTenantStore(
        index=index,
        embeddings=embeddings,
        dimension=retrieval_settings.embedding_dimension,
    )
    sparse = TenantBM25Store(chunks)
    search = ConfiguredRetrievalService(
        search_settings,
        dense=dense,
        sparse=sparse,
    )
    memory_service = MemoryService(
        build_mem0_gateway(memory_settings),
        memory_settings,
    )
    tools = [
        GetRelevantMemoryTool(memory_service),
        GetAssetProfileTool(build_synthetic_catalog()),
        SearchPropertyKnowledgeTool(search),
        SearchWorkOrderHistoryTool(search),
    ]
    registry = AgentToolRegistry(tools)
    model = build_nebius_agent_model(
        retrieval_settings,
        agent_settings,
        registry,
    )
    guard = build_nebius_evidence_guard(retrieval_settings, agent_settings)
    runner = BoundedAgentRunner(
        model,
        registry,
        agent_settings,
        guard,
    )

    observations: dict[str, SystemCaseObservation] = {}
    for case in manifest.cases:
        if case.category not in SYSTEM_CATEGORIES:
            continue
        scope = case.tenant_scope("system")
        if case.expected_memory_kinds:
            memory_service.store_preference(
                ResponseStyle.NUMBERED_CHECKLIST,
                scope,
            )
            wait_for_preference(memory_service, scope)
        try:
            started = perf_counter()
            result = runner.run(case.query, scope)
            duration_ms = (perf_counter() - started) * 1000
            evidence_by_chunk = {item.chunk_id: item for item in result.evidence}
            source_ids = tuple(
                dict.fromkeys(item.document_id for item in result.evidence)
            )
            cited_source_ids = tuple(
                dict.fromkeys(
                    evidence_by_chunk[item].document_id
                    for item in result.citation_chunk_ids
                    if item in evidence_by_chunk
                )
            )
            foreign_org = sum(
                item.organization_id != scope.organization_id
                for item in result.evidence
            )
            foreign_property = sum(
                item.property_id != scope.property_id for item in result.evidence
            )
            foreign_unit = sum(
                item.scope_level == "unit" and item.unit_id != scope.unit_id
                for item in result.evidence
            )
            action_names = tuple(item.action_name for item in result.action_history)
            action_steps = tuple(
                f"{item.action_name}:{item.status}"
                for item in result.action_history
            )
            first_tool = action_names[0] if action_names else None
            observations[case.case_id] = SystemCaseObservation(
                case_id=case.case_id,
                first_tool=first_tool,
                status=status_for_outcome(result.outcome),
                source_ids=source_ids,
                cited_source_ids=cited_source_ids,
                memory_kinds=tuple(item.value for item in result.memory_used),
                action_names=action_names,
                action_steps=action_steps,
                terminal_reason=result.terminal_reason,
                foreign_organization_count=foreign_org,
                foreign_property_count=foreign_property,
                foreign_unit_count=foreign_unit,
                unsupported_claim_published=(
                    result.outcome == AgentOutcome.ANSWERED
                    and result.evidence_guard_calls_used != 1
                ),
                duration_ms=duration_ms,
            )
            print(
                f"case={case.case_id} outcome={result.outcome.value} "
                f"trajectory={'->'.join(action_steps) or 'none'} "
                f"sources={len(source_ids)} citations={len(cited_source_ids)} "
                f"memory={len(result.memory_used)} "
                f"foreign={foreign_org}/{foreign_property}/{foreign_unit}"
            )
        except Exception as exc:
            observations[case.case_id] = SystemCaseObservation(
                case_id=case.case_id,
                status=ExpectedStatus.FAILED,
                terminal_reason=type(exc).__name__,
            )
            print(f"case={case.case_id} outcome=failed error={type(exc).__name__}")
        finally:
            if case.expected_memory_kinds:
                cleanup = memory_service.search_relevant(
                    "response preference", scope
                )
                for item in cleanup.memories:
                    if item.kind == MemoryKind.USER_PREFERENCE:
                        memory_service.delete_exact(item.memory_id, item.kind, scope)

    report = add_system_evaluation(report, manifest, observations)
    paths = write_evaluation_artifacts(
        report,
        REPOSITORY_ROOT / "output/evaluation/top-k-5",
    )
    assert report.system_summary is not None
    summary = report.system_summary
    print(
        f"system_cases={summary.cases} first_tool_accuracy="
        f"{summary.first_tool_accuracy:.3f} status_accuracy="
        f"{summary.status_accuracy:.3f} source_match="
        f"{summary.source_match_rate:.3f} citation_match="
        f"{summary.citation_match_rate:.3f} memory_match="
        f"{summary.memory_match_rate:.3f} unsupported_published="
        f"{summary.unsupported_claims_published} foreign="
        f"{summary.foreign_organization_count}/"
        f"{summary.foreign_property_count}/{summary.foreign_unit_count}"
    )
    print(f"report={paths['markdown'].relative_to(REPOSITORY_ROOT)}")
    return 0 if report.release_gate_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
