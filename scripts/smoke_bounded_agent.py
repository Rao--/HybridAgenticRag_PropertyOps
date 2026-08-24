"""Run the bounded Agentic RAG flagship flow with live Nebius/Pinecone."""

from __future__ import annotations

import sys
from pathlib import Path
from time import perf_counter
from uuid import uuid4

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
from propertyops_mentor.authorization import TenantGuard  # noqa: E402
from propertyops_mentor.config import (  # noqa: E402
    AgentSettings,
    MemorySettings,
    ObservabilitySettings,
    RetrievalSettings,
    SearchSettings,
)
from propertyops_mentor.context import RequestContext, Role  # noqa: E402
from propertyops_mentor.memory import (  # noqa: E402
    GetRelevantMemoryTool,
    MemoryKind,
    MemoryService,
    ResponseStyle,
    build_mem0_gateway,
)
from propertyops_mentor.observability import (  # noqa: E402
    JsonlTraceSink,
    TraceRecorder,
)
from propertyops_mentor.retrieval import (  # noqa: E402
    ConfiguredRetrievalService,
    PineconeTenantStore,
    TenantBM25Store,
    build_nebius_embeddings,
    build_smoke_chunks,
    ensure_pinecone_index,
    safe_preview,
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


def main() -> int:
    environment = load_environment()
    retrieval_settings = RetrievalSettings.from_environment(environment)
    search_settings = SearchSettings.from_environment(environment)
    agent_settings = AgentSettings.from_environment(environment)
    observability_settings = ObservabilitySettings.from_environment(environment)
    if not observability_settings.enabled:
        raise RuntimeError("live agent smoke requires observability to be enabled")

    trace_path = REPOSITORY_ROOT / observability_settings.trace_file
    sink = JsonlTraceSink(
        trace_path,
        max_bytes=observability_settings.max_bytes,
        backup_count=observability_settings.backup_count,
    )
    trace = TraceRecorder(sink)
    correlation_id = f"agent-smoke-{uuid4().hex[:12]}"
    started = perf_counter()
    memory_service = None
    scope = None

    try:
        context = RequestContext(
            organization_id="northstar",
            user_id=f"synthetic-agent-{correlation_id[-12:]}",
            session_id="synthetic-agent-session",
            role=Role.TECHNICIAN,
            allowed_property_ids={"maple-grove"},
            allowed_units=[{"property_id": "maple-grove", "unit_id": "unit-305"}],
            active_property_id="maple-grove",
            active_unit_id="unit-305",
            correlation_id=correlation_id,
        )
        scope = TenantGuard.authorize_property(context, trace=trace)
        memory_settings = MemorySettings.from_environment(environment)
        memory_service = MemoryService(
            build_mem0_gateway(memory_settings),
            memory_settings,
            trace=trace,
        )
        memory_service.store_preference(
            ResponseStyle.NUMBERED_CHECKLIST,
            scope,
        )
        chunks = build_smoke_chunks()
        embeddings = build_nebius_embeddings(retrieval_settings)
        pinecone = Pinecone(
            api_key=retrieval_settings.pinecone_api_key.get_secret_value()
        )
        index = ensure_pinecone_index(retrieval_settings, pinecone)
        dense = PineconeTenantStore(
            index=index,
            embeddings=embeddings,
            dimension=retrieval_settings.embedding_dimension,
            trace=trace,
        )
        dense.upsert_chunks(chunks)
        sparse = TenantBM25Store(chunks, trace=trace)
        search = ConfiguredRetrievalService(
            search_settings,
            dense=dense,
            sparse=sparse,
            trace=trace,
        )
        tools = [
            GetRelevantMemoryTool(memory_service),
            GetAssetProfileTool(build_synthetic_catalog(), trace=trace),
            SearchPropertyKnowledgeTool(search, trace=trace),
            SearchWorkOrderHistoryTool(search, trace=trace),
        ]
        registry = AgentToolRegistry(tools)
        model = build_nebius_agent_model(
            retrieval_settings, agent_settings, registry
        )
        evidence_guard = build_nebius_evidence_guard(
            retrieval_settings, agent_settings
        )
        runner = BoundedAgentRunner(
            model,
            registry,
            agent_settings,
            evidence_guard,
            trace=trace,
        )
        question = (
            "Use my saved response preference. For Bosch model SHEM63W55N at "
            "this property, identify the asset, "
            "find the approved after-hours dishwasher policy, find how Bosch E24 "
            "was resolved in reviewed work-order history, and answer with citations."
        )
        result = runner.run(question, scope)
        foreign_evidence = sum(
            item.organization_id != scope.organization_id
            or item.property_id != scope.property_id
            for item in result.evidence
        )
        if foreign_evidence:
            raise AssertionError("live agent returned foreign evidence")
        request_status = (
            "success" if result.outcome == AgentOutcome.ANSWERED else "failed"
        )
        trace.record(
            correlation_id=correlation_id,
            layer="request",
            operation="smoke_bounded_agent",
            status=request_status,
            duration_ms=(perf_counter() - started) * 1000,
            organization_id=scope.organization_id,
            property_id=scope.property_id,
            result_count=len(result.evidence),
            chunk_ids=result.citation_chunk_ids,
            error_code=(
                None
                if request_status == "success"
                else f"AGENT_{result.outcome.value.upper()}"
            ),
        )
    finally:
        if memory_service is not None and scope is not None:
            cleanup = memory_service.search_relevant(
                "saved response preference",
                scope,
            )
            for item in cleanup.memories:
                if item.kind == MemoryKind.USER_PREFERENCE:
                    memory_service.delete_exact(item.memory_id, item.kind, scope)
        sink.close()

    print(f"correlation_id={correlation_id}")
    print(f"trace_file={observability_settings.trace_file}")
    print(f"retrieval_mode={search_settings.mode.value}")
    print(f"outcome={result.outcome.value}")
    print(f"steps_used={result.steps_used}/{agent_settings.max_agent_steps}")
    print(f"tool_calls_used={result.tool_calls_used}/{agent_settings.max_tool_calls}")
    print(
        "evidence_guard_calls_used="
        f"{result.evidence_guard_calls_used}/"
        f"{agent_settings.max_evidence_guard_calls}"
    )
    print(
        "actions="
        + ",".join(
            f"{item.action_name}:{item.status}" for item in result.action_history
        )
    )
    print(f"citations={len(result.citation_chunk_ids)}")
    print(
        "memory_used="
        + ",".join(kind.value for kind in result.memory_used)
    )
    print(f"foreign_evidence={foreign_evidence}")
    if result.answer:
        print(f"answer_preview={safe_preview(result.answer)}")
    return 0 if result.outcome == AgentOutcome.ANSWERED else 1


if __name__ == "__main__":
    raise SystemExit(main())
