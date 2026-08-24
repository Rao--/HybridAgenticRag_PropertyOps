"""Run all first-slice tools and write one safe end-to-end local trace."""

from __future__ import annotations

import sys
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from dotenv import dotenv_values


REPOSITORY_ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from propertyops_mentor.authorization import TenantGuard  # noqa: E402
from propertyops_mentor.config import (  # noqa: E402
    ObservabilitySettings,
    RetrievalMode,
    SearchSettings,
)
from propertyops_mentor.context import RequestContext, Role  # noqa: E402
from propertyops_mentor.observability import (  # noqa: E402
    JsonlTraceSink,
    TraceRecorder,
)
from propertyops_mentor.retrieval import (  # noqa: E402
    ConfiguredRetrievalService,
    TenantBM25Store,
    build_smoke_chunks,
)
from propertyops_mentor.synthetic_data import build_synthetic_catalog  # noqa: E402
from propertyops_mentor.tools import (  # noqa: E402
    AssetProfileInput,
    GetAssetProfileTool,
    KnowledgeSearchInput,
    SearchPropertyKnowledgeTool,
    SearchWorkOrderHistoryTool,
    WorkOrderSearchInput,
)


def load_environment() -> dict[str, str]:
    return {
        key: value
        for key, value in dotenv_values(REPOSITORY_ROOT / ".env").items()
        if value is not None
    }


def main() -> int:
    settings = ObservabilitySettings.from_environment(load_environment())
    if not settings.enabled:
        raise RuntimeError("observability smoke requires PROPERTYOPS_TRACE_ENABLED=true")

    trace_path = REPOSITORY_ROOT / settings.trace_file
    sink = JsonlTraceSink(
        trace_path,
        max_bytes=settings.max_bytes,
        backup_count=settings.backup_count,
    )
    trace = TraceRecorder(sink)
    correlation_id = f"tool-smoke-{uuid4().hex[:12]}"
    started = perf_counter()
    context = RequestContext(
        organization_id="northstar",
        user_id="synthetic-technician-17",
        session_id="synthetic-tool-session",
        role=Role.TECHNICIAN,
        allowed_property_ids={"maple-grove"},
        allowed_units=[{"property_id": "maple-grove", "unit_id": "unit-305"}],
        active_property_id="maple-grove",
        active_unit_id="unit-305",
        correlation_id=correlation_id,
    )

    try:
        scope = TenantGuard.authorize_property(context, trace=trace)
        sparse = TenantBM25Store(build_smoke_chunks(), trace=trace)
        service = ConfiguredRetrievalService(
            SearchSettings(
                mode=RetrievalMode.SPARSE,
                sparse_candidate_k=5,
                final_top_k=3,
            ),
            sparse=sparse,
            trace=trace,
        )
        knowledge = SearchPropertyKnowledgeTool(service, trace=trace).run(
            KnowledgeSearchInput(query="after-hours dishwasher", top_k=3),
            scope,
        )
        work_orders = SearchWorkOrderHistoryTool(service, trace=trace).run(
            WorkOrderSearchInput(query="Bosch E24", top_k=3),
            scope,
        )
        asset = GetAssetProfileTool(
            build_synthetic_catalog(), trace=trace
        ).run(AssetProfileInput(asset_reference="SHEM63W55N"), scope)
        trace.record(
            correlation_id=correlation_id,
            layer="request",
            operation="smoke_tool_observability",
            status="success",
            duration_ms=(perf_counter() - started) * 1000,
            organization_id=scope.organization_id,
            property_id=scope.property_id,
            result_count=(
                len(knowledge.evidence)
                + len(work_orders.evidence)
                + (1 if asset.asset is not None else 0)
            ),
        )
    finally:
        sink.close()

    print(f"correlation_id={correlation_id}")
    print(f"trace_file={settings.trace_file}")
    print(f"knowledge_status={knowledge.status.value}")
    print(f"work_order_status={work_orders.status.value}")
    print(f"asset_status={asset.status.value}")
    print("raw_prompts_logged=false")
    print("full_evidence_logged=false")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
