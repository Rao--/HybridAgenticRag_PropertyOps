"""Explicit bounded loop for model decisions, tools, and terminal outcomes."""

from __future__ import annotations

from time import perf_counter
from typing import Optional

from pydantic import ValidationError

from propertyops_mentor.agents.actions import (
    AbstainInput,
    AskClarificationInput,
    EscalateInput,
    FinishAnswerInput,
    TERMINAL_ACTION_MODELS,
)
from propertyops_mentor.agents.evidence_guard import (
    EvidenceGuard,
    EvidenceGuardStatus,
)
from propertyops_mentor.agents.model import (
    AgentDecisionModel,
    AgentModelMalformedActionError,
    AgentModelNoActionError,
    AgentModelParallelActionError,
    AgentModelProtocolError,
)
from propertyops_mentor.agents.models import (
    AgentActionRecord,
    AgentOutcome,
    AgentResult,
    AgentState,
    ToolObservation,
)
from propertyops_mentor.agents.registry import (
    AgentToolCallError,
    AgentToolRegistry,
)
from propertyops_mentor.authorization import TenantScope
from propertyops_mentor.config import AgentSettings
from propertyops_mentor.memory.models import MemorySearchResult
from propertyops_mentor.observability import TraceRecorder, query_trace_fields
from propertyops_mentor.tools import AssetToolResult, EvidenceToolResult, ToolStatus


SINGLE_USE_CAPABILITIES = frozenset({"get_relevant_memory", "get_asset_profile"})


class BoundedAgentRunner:
    """Model proposes; application validates, counts, executes, and terminates."""

    def __init__(
        self,
        model: AgentDecisionModel,
        registry: AgentToolRegistry,
        settings: AgentSettings,
        evidence_guard: EvidenceGuard,
        *,
        trace: Optional[TraceRecorder] = None,
    ) -> None:
        self._model = model
        self._registry = registry
        self._settings = settings
        self._evidence_guard = evidence_guard
        self._trace = trace

    def _record(
        self,
        state: AgentState,
        *,
        layer: str,
        operation: str,
        status: str,
        started: float,
        result_count: Optional[int] = None,
        chunk_ids: tuple[str, ...] = (),
        source_types: tuple[str, ...] = (),
        error_code: Optional[str] = None,
        include_query_fingerprint: bool = False,
        claim_count: Optional[int] = None,
        supported_claim_count: Optional[int] = None,
        unsupported_claim_count: Optional[int] = None,
        evidence_guard_call_count: Optional[int] = None,
    ) -> None:
        if self._trace is None:
            return
        values: dict[str, object] = {}
        if include_query_fingerprint:
            values.update(query_trace_fields(state.question))
        self._trace.record(
            correlation_id=state.scope.correlation_id,
            layer=layer,
            operation=operation,
            status=status,
            duration_ms=(perf_counter() - started) * 1000,
            organization_id=state.scope.organization_id,
            property_id=state.scope.property_id,
            unit_id=state.scope.unit_id,
            result_count=result_count,
            chunk_ids=chunk_ids,
            source_types=source_types,
            error_code=error_code,
            claim_count=claim_count,
            supported_claim_count=supported_claim_count,
            unsupported_claim_count=unsupported_claim_count,
            evidence_guard_call_count=evidence_guard_call_count,
            **values,
        )

    def _finish(
        self,
        state: AgentState,
        outcome: AgentOutcome,
        *,
        answer: Optional[str] = None,
        clarification: Optional[str] = None,
        citations: tuple[str, ...] = (),
        reason: Optional[str] = None,
    ) -> AgentResult:
        completed = state.model_copy(
            update={
                "outcome": outcome,
                "final_answer": answer,
                "clarification_question": clarification,
                "citation_chunk_ids": citations,
                "terminal_reason": reason,
            }
        )
        started = perf_counter()
        status = "success" if outcome in {
            AgentOutcome.ANSWERED,
            AgentOutcome.CLARIFY,
            AgentOutcome.ABSTAIN,
        } else "failed"
        self._record(
            completed,
            layer="agent.terminal",
            operation=outcome.value,
            status=status,
            started=started,
            result_count=len(completed.evidence),
            chunk_ids=completed.citation_chunk_ids,
            error_code=reason if status == "failed" else None,
        )
        return AgentResult.from_state(completed)

    @staticmethod
    def _merge_evidence(state: AgentState, observation: ToolObservation) -> tuple:
        by_id = {item.chunk_id: item for item in state.evidence}
        for item in observation.evidence:
            by_id.setdefault(item.chunk_id, item)
        return tuple(by_id.values())

    @staticmethod
    def _observation(tool_name: str, result: object) -> ToolObservation:
        if isinstance(result, MemorySearchResult):
            return ToolObservation(
                tool_name=tool_name,
                status=ToolStatus(result.status.value),
                memories=result.memories,
                error_code=result.error_code,
            )
        if isinstance(result, EvidenceToolResult):
            return ToolObservation(
                tool_name=tool_name,
                status=result.status,
                evidence=result.evidence,
                error_code=result.error_code,
            )
        if isinstance(result, AssetToolResult):
            return ToolObservation(
                tool_name=tool_name,
                status=result.status,
                asset=result.asset,
                error_code=result.error_code,
            )
        raise TypeError("agent registry returned an unsupported result type")

    def run(self, question: str, scope: TenantScope) -> AgentResult:
        state = AgentState(scope=scope, question=question.strip())

        while state.step_count < self._settings.max_agent_steps:
            model_started = perf_counter()
            try:
                decision = self._model.decide(state)
            except Exception as exc:
                if isinstance(exc, AgentModelNoActionError):
                    model_error_code = "AGENT_MODEL_NO_ACTION"
                elif isinstance(exc, AgentModelParallelActionError):
                    model_error_code = "AGENT_MODEL_PARALLEL_ACTIONS"
                elif isinstance(exc, AgentModelMalformedActionError):
                    model_error_code = "AGENT_MODEL_MALFORMED_ACTION"
                elif isinstance(exc, AgentModelProtocolError):
                    model_error_code = "AGENT_MODEL_PROTOCOL_FAILED"
                elif isinstance(exc, ValidationError):
                    model_error_code = "AGENT_MODEL_OUTPUT_INVALID"
                else:
                    model_error_code = "AGENT_MODEL_FAILED"
                state = state.model_copy(
                    update={"step_count": state.step_count + 1}
                )
                self._record(
                    state,
                    layer="agent.model",
                    operation="decide",
                    status="failed",
                    started=model_started,
                    error_code=model_error_code,
                    include_query_fingerprint=True,
                )
                return self._finish(
                    state,
                    AgentOutcome.ESCALATE,
                    reason=model_error_code,
                )

            step = state.step_count + 1
            state = state.model_copy(update={"step_count": step})
            self._record(
                state,
                layer="agent.model",
                operation="decide",
                status="success",
                started=model_started,
                result_count=1,
                include_query_fingerprint=True,
            )
            decision_started = perf_counter()
            self._record(
                state,
                layer="agent.decision",
                operation=f"select_{decision.action_name}",
                status="success",
                started=decision_started,
            )

            if decision.action_name in TERMINAL_ACTION_MODELS:
                try:
                    terminal = TERMINAL_ACTION_MODELS[
                        decision.action_name
                    ].model_validate(decision.arguments)
                except ValidationError:
                    observation = ToolObservation(
                        tool_name=decision.action_name,
                        status=ToolStatus.FAILED,
                        error_code="INVALID_TERMINAL_ACTION",
                    )
                    state = state.model_copy(
                        update={
                            "observations": state.observations + (observation,),
                            "action_history": state.action_history
                            + (
                                AgentActionRecord(
                                    step=step,
                                    action_name=decision.action_name,
                                    status="invalid_arguments",
                                ),
                            ),
                        }
                    )
                    self._record(
                        state,
                        layer="agent.control",
                        operation="invalid_terminal_action_blocked",
                        status="denied",
                        started=perf_counter(),
                        error_code="INVALID_TERMINAL_ACTION",
                    )
                    continue

                history = state.action_history + (
                    AgentActionRecord(
                        step=step,
                        action_name=decision.action_name,
                        status="selected",
                    ),
                )
                state = state.model_copy(update={"action_history": history})

                if isinstance(terminal, FinishAnswerInput):
                    citations = tuple(dict.fromkeys(terminal.citation_chunk_ids))
                    if not citations and state.evidence:
                        citations = (state.evidence[0].chunk_id,)
                    if (
                        state.evidence_guard_call_count
                        >= self._settings.max_evidence_guard_calls
                    ):
                        return self._finish(
                            state,
                            AgentOutcome.ESCALATE,
                            reason="EVIDENCE_GUARD_CALL_LIMIT_REACHED",
                        )
                    guard_started = perf_counter()
                    verdict = self._evidence_guard.validate(
                        answer=terminal.answer,
                        citation_chunk_ids=citations,
                        evidence=state.evidence,
                        scope=state.scope,
                        timeout_seconds=(
                            self._settings.evidence_guard_timeout_seconds
                        ),
                        asset=state.asset,
                    )
                    state = state.model_copy(
                        update={
                            "evidence_guard_call_count": (
                                state.evidence_guard_call_count
                                + verdict.verification_calls
                            )
                        }
                    )
                    guard_trace_status = (
                        "success"
                        if verdict.status == EvidenceGuardStatus.SUPPORTED
                        else "denied"
                        if verdict.status == EvidenceGuardStatus.UNSUPPORTED
                        else "failed"
                    )
                    self._record(
                        state,
                        layer="evidence_guard",
                        operation="validate_answer",
                        status=guard_trace_status,
                        started=guard_started,
                        result_count=len(verdict.validated_citation_ids),
                        chunk_ids=verdict.validated_citation_ids,
                        error_code=verdict.error_code,
                        claim_count=len(verdict.claims),
                        supported_claim_count=verdict.supported_claim_count,
                        unsupported_claim_count=verdict.unsupported_claim_count,
                        evidence_guard_call_count=(
                            state.evidence_guard_call_count
                        ),
                    )
                    if verdict.status == EvidenceGuardStatus.UNSUPPORTED:
                        return self._finish(
                            state,
                            AgentOutcome.ABSTAIN,
                            reason=verdict.error_code,
                        )
                    if verdict.status == EvidenceGuardStatus.FAILED:
                        return self._finish(
                            state,
                            AgentOutcome.ESCALATE,
                            reason=verdict.error_code,
                        )
                    return self._finish(
                        state,
                        AgentOutcome.ANSWERED,
                        answer=terminal.answer,
                        citations=verdict.validated_citation_ids,
                    )
                if isinstance(terminal, AskClarificationInput):
                    return self._finish(
                        state,
                        AgentOutcome.CLARIFY,
                        clarification=terminal.question,
                    )
                if isinstance(terminal, AbstainInput):
                    return self._finish(
                        state,
                        AgentOutcome.ABSTAIN,
                        reason=terminal.reason_code,
                    )
                if isinstance(terminal, EscalateInput):
                    return self._finish(
                        state,
                        AgentOutcome.ESCALATE,
                        reason=terminal.reason_code.upper(),
                    )

            try:
                call = self._registry.validate_call(
                    decision.action_name, decision.arguments
                )
            except AgentToolCallError:
                return self._finish(
                    state,
                    AgentOutcome.ESCALATE,
                    reason="INVALID_TOOL_CALL",
                )

            identical_count = state.called_signatures.count(call.signature)
            prior_capability_calls = sum(
                item.action_name == call.tool.name
                and item.status not in {"duplicate_blocked", "capability_blocked"}
                for item in state.action_history
            )
            capability_limit_reached = (
                call.tool.name in SINGLE_USE_CAPABILITIES
                and prior_capability_calls >= 1
            )
            if (
                identical_count >= self._settings.max_identical_tool_calls
                or capability_limit_reached
            ):
                error_code = (
                    "CAPABILITY_CALL_LIMIT_REACHED"
                    if capability_limit_reached
                    else "DUPLICATE_TOOL_CALL"
                )
                history_status = (
                    "capability_blocked"
                    if capability_limit_reached
                    else "duplicate_blocked"
                )
                observation = ToolObservation(
                    tool_name=call.tool.name,
                    status=ToolStatus.FAILED,
                    error_code=error_code,
                )
                state = state.model_copy(
                    update={
                        "observations": state.observations + (observation,),
                        "action_history": state.action_history
                        + (
                            AgentActionRecord(
                                step=step,
                                action_name=call.tool.name,
                                status=history_status,
                            ),
                        ),
                    }
                )
                self._record(
                    state,
                    layer="agent.control",
                    operation=f"{history_status}_tool_call",
                    status="denied",
                    started=perf_counter(),
                    error_code=error_code,
                )
                continue

            if state.tool_call_count >= self._settings.max_tool_calls:
                return self._finish(
                    state,
                    AgentOutcome.TOOL_LIMIT_REACHED,
                    reason="TOOL_CALL_LIMIT_REACHED",
                )

            state = state.model_copy(
                update={
                    "tool_call_count": state.tool_call_count + 1,
                    "called_signatures": state.called_signatures + (call.signature,),
                }
            )
            tool_started = perf_counter()
            result = self._registry.execute(
                call,
                scope,
                timeout_seconds=self._settings.tool_timeout_seconds,
            )
            observation = self._observation(call.tool.name, result)
            evidence = self._merge_evidence(state, observation)
            memories = tuple(
                {
                    item.memory_id: item
                    for item in (*state.memories, *observation.memories)
                }.values()
            )[:5]
            history = state.action_history + (
                AgentActionRecord(
                    step=step,
                    action_name=call.tool.name,
                    status=observation.status.value,
                ),
            )
            state = state.model_copy(
                update={
                    "observations": state.observations + (observation,),
                    "evidence": evidence,
                    "memories": memories,
                    "asset": observation.asset or state.asset,
                    "action_history": history,
                }
            )
            self._record(
                state,
                layer="agent.tool",
                operation=call.tool.name,
                status=observation.status.value,
                started=tool_started,
                result_count=len(observation.evidence)
                + len(observation.memories)
                + (1 if observation.asset is not None else 0),
                chunk_ids=tuple(item.chunk_id for item in observation.evidence),
                source_types=tuple(
                    sorted({item.source_type for item in observation.evidence})
                ),
                error_code=observation.error_code,
            )

        return self._finish(
            state,
            AgentOutcome.STEP_LIMIT_REACHED,
            reason="AGENT_STEP_LIMIT_REACHED",
        )
