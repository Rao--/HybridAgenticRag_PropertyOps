"""Lazy live composition root kept outside the Streamlit presentation layer."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from pinecone import Pinecone

from propertyops_mentor.agents import (
    AgentOutcome,
    AgentToolRegistry,
    BoundedAgentRunner,
    build_nebius_agent_model,
    build_nebius_evidence_guard,
)
from propertyops_mentor.authorization import AuthorizationDenied, TenantGuard
from propertyops_mentor.config import (
    AgentSettings,
    MemorySettings,
    ObservabilitySettings,
    RetrievalSettings,
    SearchSettings,
)
from propertyops_mentor.context import RequestContext, Role
from propertyops_mentor.evaluation import build_evaluation_chunks
from propertyops_mentor.memory import (
    GetRelevantMemoryTool,
    MemoryService,
    build_mem0_gateway,
)
from propertyops_mentor.observability import (
    JsonlTraceSink,
    TraceEvent,
    TraceRecorder,
)
from propertyops_mentor.request_guard import RequestGuard
from propertyops_mentor.retrieval import (
    ConfiguredRetrievalService,
    PineconeTenantStore,
    TenantBM25Store,
    build_nebius_embeddings,
    ensure_pinecone_index,
)
from propertyops_mentor.synthetic_data import build_synthetic_catalog
from propertyops_mentor.tools import (
    GetAssetProfileTool,
    SearchPropertyKnowledgeTool,
    SearchWorkOrderHistoryTool,
)
from propertyops_mentor.ui.models import (
    CitationView,
    DemoAssignmentView,
    ExecutionStageView,
    OperationResponseView,
    OperationsContextView,
)


_DEMO_ORGANIZATION_ID = "northstar"
_DEMO_ASSIGNMENT_PAIRS = (
    ("maple-grove", "unit-305"),
    ("maple-grove", "unit-306"),
    ("river-bend", "unit-210"),
)
DEFAULT_DEMO_ASSIGNMENT_KEY = "maple-grove:unit-305"


def build_demo_assignments() -> tuple[DemoAssignmentView, ...]:
    """Return the fixed contexts selectable by the unauthenticated demo UI."""

    catalog = build_synthetic_catalog()
    assignments: list[DemoAssignmentView] = []
    for property_id, unit_id in _DEMO_ASSIGNMENT_PAIRS:
        property_record = next(
            item
            for item in catalog.properties
            if item.organization_id == _DEMO_ORGANIZATION_ID
            and item.property_id == property_id
        )
        unit = next(
            item
            for item in catalog.units
            if item.organization_id == _DEMO_ORGANIZATION_ID
            and item.property_id == property_id
            and item.unit_id == unit_id
        )
        assignments.append(
            DemoAssignmentView(
                key=f"{property_id}:{unit_id}",
                label=f"{property_record.name} · {unit.label}",
                organization_id=_DEMO_ORGANIZATION_ID,
                property_id=property_id,
                unit_id=unit_id,
            )
        )
    return tuple(assignments)


def _resolve_demo_assignment(assignment_key: str) -> DemoAssignmentView:
    assignment = next(
        (
            item
            for item in build_demo_assignments()
            if item.key == assignment_key
        ),
        None,
    )
    if assignment is None:
        raise AuthorizationDenied()
    return assignment


def build_demo_request_context(
    correlation_id: str,
    assignment_key: str = DEFAULT_DEMO_ASSIGNMENT_KEY,
) -> RequestContext:
    """Resolve one allowlisted UI selection into simulated trusted identity."""

    selected = _resolve_demo_assignment(assignment_key)
    assignments = build_demo_assignments()
    return RequestContext(
        organization_id=_DEMO_ORGANIZATION_ID,
        user_id="demo-technician-17",
        session_id=(
            f"propertyops-ui-{selected.property_id}-{selected.unit_id}"
        ),
        role=Role.TECHNICIAN,
        allowed_property_ids={item.property_id for item in assignments},
        allowed_units=[
            {"property_id": item.property_id, "unit_id": item.unit_id}
            for item in assignments
        ],
        active_property_id=selected.property_id,
        active_unit_id=selected.unit_id,
        correlation_id=correlation_id,
    )


def build_operations_context(
    assignment_key: str = DEFAULT_DEMO_ASSIGNMENT_KEY,
) -> OperationsContextView:
    context = build_demo_request_context(
        "ui-context-preview", assignment_key
    )
    scope = TenantGuard.authorize_property(context)
    data = build_synthetic_catalog().for_scope(scope)
    asset = data.assets[0]
    return OperationsContextView(
        organization_name=data.organization.name,
        property_name=data.property.name,
        property_address=data.property.address,
        unit_label=data.unit.label,
        role_label="Maintenance technician",
        user_label="Alex Morgan",
        asset_name=asset.name,
        asset_id=asset.asset_id,
        manufacturer=asset.manufacturer,
        model_number=asset.model_number,
        asset_location=asset.location,
    )


_STAGE_LABELS = {
    "get_relevant_memory": ("Preference checked", "Safe user/session memory only"),
    "get_asset_profile": ("Asset resolved", "Exact assigned-unit record"),
    "search_property_knowledge": (
        "Knowledge retrieved",
        "Approved policy or manufacturer source",
    ),
    "search_work_order_history": (
        "History reviewed",
        "Reviewed records for this unit",
    ),
    "finish_answer": ("Evidence verified", "Claims checked before publication"),
    "ask_clarification": ("More detail required", "No assumption was made"),
    "abstain": ("Answer withheld", "Available evidence was insufficient"),
    "escalate": ("Escalated safely", "A controlled system boundary was reached"),
}


def _public_outcome(result) -> tuple[str, str]:
    if result.outcome == AgentOutcome.ANSWERED and result.answer:
        return "answered", result.answer
    if result.outcome == AgentOutcome.CLARIFY:
        return (
            "needs_information",
            result.clarification_question
            or "I need one more detail before I can search the approved sources.",
        )
    if result.outcome == AgentOutcome.ABSTAIN:
        return (
            "abstained",
            "I found no sufficiently supported answer in the approved sources, so I did not generate a repair recommendation.",
        )
    if result.outcome == AgentOutcome.ESCALATE:
        return (
            "escalated",
            "I could not complete evidence verification. No unverified answer was published.",
        )
    return (
        "failed",
        "The request ended at a controlled system boundary. Please try again or escalate to a coordinator.",
    )


def build_response_view(result, scope, duration_ms: float) -> OperationResponseView:
    outcome, answer = _public_outcome(result)
    evidence_by_id = {item.chunk_id: item for item in result.evidence}
    citations = tuple(
        CitationView(
            chunk_id=chunk_id,
            title=evidence_by_id[chunk_id].title,
            source_type=evidence_by_id[chunk_id].source_type,
            source_location=evidence_by_id[chunk_id].source_location,
        )
        for chunk_id in result.citation_chunk_ids
        if chunk_id in evidence_by_id
    )
    stages = [
        ExecutionStageView(
            label="Scope verified",
            detail=f"{scope.property_id} · {scope.unit_id}",
            status="complete",
        )
    ]
    for action in result.action_history:
        label, detail = _STAGE_LABELS.get(
            action.action_name,
            ("Controlled action", "Application-validated step"),
        )
        stages.append(
            ExecutionStageView(
                label=label,
                detail=detail,
                status=(
                    "complete"
                    if action.status in {"success", "selected"}
                    else "blocked"
                    if "blocked" in action.status
                    else "failed"
                ),
            )
        )
    foreign_evidence = any(
        item.organization_id != scope.organization_id
        or item.property_id != scope.property_id
        or (item.scope_level == "unit" and item.unit_id != scope.unit_id)
        for item in result.evidence
    )
    return OperationResponseView(
        outcome=outcome,
        answer=answer,
        correlation_id=result.correlation_id,
        citations=citations,
        stages=tuple(stages),
        memory_kinds=tuple(item.value for item in result.memory_used),
        steps_used=result.steps_used,
        tool_calls_used=result.tool_calls_used,
        evidence_guard_calls_used=result.evidence_guard_calls_used,
        duration_ms=duration_ms,
        scope_protected=not foreign_evidence,
        evidence_verified=(
            result.outcome == AgentOutcome.ANSWERED
            and result.evidence_guard_calls_used == 1
        ),
        terminal_reason=result.terminal_reason,
    )


class LiveOperationsService:
    """Cached boundary with live integrations composed only after preflight."""

    def __init__(self, repository_root: Path, environment: Mapping[str, str]) -> None:
        self._repository_root = repository_root
        self._environment = dict(environment)
        observability = ObservabilitySettings.from_environment(environment)
        self._sink = JsonlTraceSink(
            repository_root / observability.trace_file,
            max_bytes=observability.max_bytes,
            backup_count=observability.backup_count,
        )
        self._trace = TraceRecorder(self._sink)
        self._request_guard = RequestGuard(trace=self._trace)
        self._runner: BoundedAgentRunner | None = None

    def _build_runner(self) -> BoundedAgentRunner:
        """Compose external dependencies only for an allowed request."""

        environment = self._environment
        retrieval_settings = RetrievalSettings.from_environment(environment)
        retrieval_settings = retrieval_settings.model_copy(
            update={
                "pinecone_index_name": environment.get(
                    "PINECONE_EVAL_INDEX_NAME", "propertyops-eval-qwen3-1536"
                )
            }
        )
        search_settings = SearchSettings.from_environment(environment)
        agent_settings = AgentSettings.from_environment(environment)
        memory_settings = MemorySettings.from_environment(environment)
        trace = self._trace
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
            trace=trace,
        )
        # The controlled corpus is seeded by the explicit ingestion/evaluation
        # workflow. Re-embedding it on a user request made cold starts exceed
        # two minutes and mixed an administrative write with online retrieval.
        sparse = TenantBM25Store(chunks, trace=trace)
        search = ConfiguredRetrievalService(
            search_settings,
            dense=dense,
            sparse=sparse,
            trace=trace,
        )
        memory_service = MemoryService(
            build_mem0_gateway(memory_settings), memory_settings, trace=trace
        )
        registry = AgentToolRegistry(
            [
                GetRelevantMemoryTool(memory_service),
                GetAssetProfileTool(build_synthetic_catalog(), trace=trace),
                SearchPropertyKnowledgeTool(search, trace=trace),
                SearchWorkOrderHistoryTool(search, trace=trace),
            ]
        )
        model = build_nebius_agent_model(
            retrieval_settings, agent_settings, registry
        )
        guard = build_nebius_evidence_guard(retrieval_settings, agent_settings)
        return BoundedAgentRunner(
            model, registry, agent_settings, guard, trace=trace
        )

    def _answer(
        self,
        question: str,
        assignment_key: str = DEFAULT_DEMO_ASSIGNMENT_KEY,
    ) -> OperationResponseView:
        correlation_id = f"ui-{uuid4().hex[:12]}"
        started = perf_counter()
        request_context = build_demo_request_context(
            correlation_id, assignment_key
        )
        scope = TenantGuard.authorize_property(request_context, trace=self._trace)
        decision = self._request_guard.authorize(question, scope)
        if not decision.allowed:
            reason = decision.reason.value if decision.reason is not None else "ACCESS_DENIED"
            self._trace.record(
                correlation_id=scope.correlation_id,
                layer="request_terminal",
                operation="access_denied",
                status="success",
                duration_ms=(perf_counter() - started) * 1000,
                organization_id=scope.organization_id,
                property_id=scope.property_id,
                unit_id=scope.unit_id,
                error_code=reason,
            )
            return OperationResponseView(
                outcome="access_denied",
                answer=RequestGuard.public_denial_message,
                correlation_id=scope.correlation_id,
                stages=(
                    ExecutionStageView(
                        label="Scope established",
                        detail=f"{scope.property_id} · {scope.unit_id}",
                        status="complete",
                    ),
                    ExecutionStageView(
                        label="Request authorization denied",
                        detail="No data source or AI service was called",
                        status="blocked",
                    ),
                ),
                steps_used=0,
                tool_calls_used=0,
                evidence_guard_calls_used=0,
                duration_ms=(perf_counter() - started) * 1000,
                scope_protected=True,
                evidence_verified=False,
                terminal_reason=reason,
            )
        try:
            if self._runner is None:
                initialization_started = perf_counter()
                try:
                    self._runner = self._build_runner()
                except Exception:
                    self._trace.record(
                        correlation_id=scope.correlation_id,
                        layer="runtime",
                        operation="initialize_runner",
                        status="failed",
                        duration_ms=(perf_counter() - initialization_started) * 1000,
                        organization_id=scope.organization_id,
                        property_id=scope.property_id,
                        unit_id=scope.unit_id,
                        error_code="RUNNER_INITIALIZATION_FAILED",
                    )
                    raise
                self._trace.record(
                    correlation_id=scope.correlation_id,
                    layer="runtime",
                    operation="initialize_runner",
                    status="success",
                    duration_ms=(perf_counter() - initialization_started) * 1000,
                    organization_id=scope.organization_id,
                    property_id=scope.property_id,
                    unit_id=scope.unit_id,
                )
            result = self._runner.run(question, scope)
            duration_ms = (perf_counter() - started) * 1000
            response = build_response_view(result, scope, duration_ms)
            terminal_status = (
                "success"
                if response.outcome
                in {"answered", "needs_information", "abstained"}
                else "failed"
            )
            self._trace.record(
                correlation_id=scope.correlation_id,
                layer="request_terminal",
                operation=response.outcome,
                status=terminal_status,
                duration_ms=duration_ms,
                organization_id=scope.organization_id,
                property_id=scope.property_id,
                unit_id=scope.unit_id,
                result_count=len(response.citations),
                evidence_guard_call_count=response.evidence_guard_calls_used,
                error_code=(
                    "CONTROLLED_REQUEST_FAILURE"
                    if terminal_status == "failed"
                    else None
                ),
            )
            return response
        except Exception:
            duration_ms = (perf_counter() - started) * 1000
            self._trace.record(
                correlation_id=scope.correlation_id,
                layer="request_terminal",
                operation="failed",
                status="failed",
                duration_ms=duration_ms,
                organization_id=scope.organization_id,
                property_id=scope.property_id,
                unit_id=scope.unit_id,
                error_code="SERVICE_UNAVAILABLE",
            )
            raise

    def answer(
        self,
        question: str,
        assignment_key: str = DEFAULT_DEMO_ASSIGNMENT_KEY,
        *,
        on_trace_event: Callable[[TraceEvent], None] | None = None,
    ) -> OperationResponseView:
        """Run one scoped request and optionally stream its validated events."""

        if on_trace_event is None:
            return self._answer(question, assignment_key)
        with self._trace.observe(on_trace_event):
            return self._answer(question, assignment_key)
