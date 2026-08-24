from __future__ import annotations

import time
from collections import defaultdict
from typing import Optional

from pydantic import BaseModel

from propertyops_mentor.agents import (
    AgentDecision,
    AgentOutcome,
    AgentToolRegistry,
    BoundedAgentRunner,
    ClaimEvidenceGuard,
    ClaimSupportStatus,
    ClaimVerdict,
    SemanticSupportAssessment,
)
from propertyops_mentor.authorization import TenantScope
from propertyops_mentor.config import AgentSettings
from propertyops_mentor.context import Role
from propertyops_mentor.observability import InMemoryTraceSink, TraceRecorder
from propertyops_mentor.memory import (
    MemoryKind,
    MemoryRecord,
    MemorySearchInput,
    MemorySearchResult,
    MemoryStatus,
)
from propertyops_mentor.tools import (
    AssetProfile,
    AssetProfileInput,
    AssetToolResult,
    Evidence,
    EvidenceToolResult,
    KnowledgeSearchInput,
    ToolStatus,
    WorkOrderSearchInput,
)


def make_scope() -> TenantScope:
    return TenantScope(
        organization_id="northstar",
        user_id="technician-17",
        session_id="agent-runner-session",
        property_id="maple-grove",
        unit_id="unit-305",
        role=Role.TECHNICIAN,
        correlation_id="agent-runner-test",
    )


def evidence(chunk_id: str, source_type: str) -> Evidence:
    return Evidence(
        chunk_id=chunk_id,
        document_id=f"document-{chunk_id}",
        organization_id="northstar",
        property_id="maple-grove",
        title=f"Source {chunk_id}",
        source_type=source_type,
        source_location=f"record={chunk_id}",
        excerpt=f"Approved evidence for {chunk_id}",
        score=0.9,
        score_kind="bm25",
    )


class ScriptedModel:
    def __init__(
        self,
        decisions: list[AgentDecision],
        error: Optional[Exception] = None,
    ) -> None:
        self.decisions = list(decisions)
        self.error = error
        self.states = []

    def decide(self, state):
        self.states.append(state)
        if self.error is not None:
            raise self.error
        return self.decisions.pop(0)


class SupportedVerifier:
    def verify(self, answer, selected_evidence, asset):
        return SemanticSupportAssessment(
            claims=(
                ClaimVerdict(
                    claim=answer,
                    status=ClaimSupportStatus.SUPPORTED,
                    supporting_source_ids=tuple(
                        item.chunk_id for item in selected_evidence
                    ),
                ),
            )
        )


def supported_guard() -> ClaimEvidenceGuard:
    return ClaimEvidenceGuard(SupportedVerifier())


class UnsupportedVerifier:
    def verify(self, answer, selected_evidence, asset):
        return SemanticSupportAssessment(
            claims=(
                ClaimVerdict(
                    claim="The pump has failed and must be replaced.",
                    status=ClaimSupportStatus.UNSUPPORTED,
                    supporting_source_ids=(selected_evidence[0].chunk_id,),
                ),
            )
        )


class FakeTool:
    def __init__(
        self,
        name: str,
        input_model: type[BaseModel],
        result,
        *,
        delay_seconds: float = 0,
    ) -> None:
        self.name = name
        self.input_model = input_model
        self.result = result
        self.delay_seconds = delay_seconds
        self.calls = 0

    def run(self, request, scope):
        self.calls += 1
        if self.delay_seconds:
            time.sleep(self.delay_seconds)
        return self.result


def decision(name: str, **arguments) -> AgentDecision:
    return AgentDecision(action_name=name, arguments=arguments)


def knowledge_result(chunk_id: str = "policy-1") -> EvidenceToolResult:
    return EvidenceToolResult(
        correlation_id="agent-runner-test",
        status=ToolStatus.SUCCESS,
        evidence=(evidence(chunk_id, "policy"),),
    )


def history_result(chunk_id: str = "work-order-1") -> EvidenceToolResult:
    return EvidenceToolResult(
        correlation_id="agent-runner-test",
        status=ToolStatus.SUCCESS,
        evidence=(evidence(chunk_id, "work_order_history"),),
    )


def asset_result() -> AssetToolResult:
    return AssetToolResult(
        correlation_id="agent-runner-test",
        status=ToolStatus.SUCCESS,
        asset=AssetProfile(
            asset_id="northstar-maple-grove-dishwasher-305",
            organization_id="northstar",
            property_id="maple-grove",
            unit_id="unit-305",
            name="Unit 305 Dishwasher",
            category="dishwasher",
            manufacturer="Bosch",
            model_number="SHEM63W55N",
            location="Unit 305 kitchen",
        ),
    )


def memory_result() -> MemorySearchResult:
    return MemorySearchResult(
        correlation_id="agent-runner-test",
        status=MemoryStatus.SUCCESS,
        memories=(
            MemoryRecord(
                memory_id="preference-1",
                kind=MemoryKind.USER_PREFERENCE,
                content="User prefers numbered checklist responses.",
                score=0.9,
            ),
        ),
    )


def test_memory_is_agent_context_but_never_evidence_or_citation() -> None:
    memory_tool = FakeTool(
        "get_relevant_memory", MemorySearchInput, memory_result()
    )
    knowledge_tool = FakeTool(
        "search_property_knowledge", KnowledgeSearchInput, knowledge_result()
    )
    model = ScriptedModel(
        [
            decision("get_relevant_memory", query="response preference", top_k=1),
            decision("search_property_knowledge", query="after-hours", top_k=1),
            decision(
                "finish_answer",
                answer="1. Follow the approved after-hours policy.",
                citation_chunk_ids=["policy-1"],
            ),
        ]
    )

    result = BoundedAgentRunner(
        model,
        AgentToolRegistry([memory_tool, knowledge_tool]),
        AgentSettings(),
        supported_guard(),
    ).run("Give me the policy in my preferred format", make_scope())

    assert result.outcome == AgentOutcome.ANSWERED
    assert result.memory_used == (MemoryKind.USER_PREFERENCE,)
    assert result.citation_chunk_ids == ("policy-1",)
    assert [item.chunk_id for item in result.evidence] == ["policy-1"]
    assert model.states[1].memories[0].memory_id == "preference-1"


def test_memory_id_cannot_be_used_as_factual_citation() -> None:
    tool = FakeTool("get_relevant_memory", MemorySearchInput, memory_result())
    model = ScriptedModel(
        [
            decision("get_relevant_memory", query="pump instruction", top_k=1),
            decision(
                "finish_answer",
                answer="Replace the pump.",
                citation_chunk_ids=["preference-1"],
            ),
        ]
    )

    result = BoundedAgentRunner(
        model, AgentToolRegistry([tool]), AgentSettings(), supported_guard()
    ).run("Should I replace the pump?", make_scope())

    assert result.outcome == AgentOutcome.ABSTAIN
    assert result.terminal_reason == "INSUFFICIENT_CITED_EVIDENCE"


def test_policy_question_uses_one_tool_then_answers_with_citation() -> None:
    tool = FakeTool(
        "search_property_knowledge", KnowledgeSearchInput, knowledge_result()
    )
    model = ScriptedModel(
        [
            decision("search_property_knowledge", query="after-hours", top_k=3),
            decision(
                "finish_answer",
                answer="Follow the approved after-hours policy.",
                citation_chunk_ids=["policy-1"],
            ),
        ]
    )

    result = BoundedAgentRunner(
        model, AgentToolRegistry([tool]), AgentSettings(), supported_guard()
    ).run("What is the after-hours policy?", make_scope())

    assert result.outcome == AgentOutcome.ANSWERED
    assert result.steps_used == 2
    assert result.tool_calls_used == 1
    assert result.citation_chunk_ids == ("policy-1",)
    assert [item.action_name for item in result.action_history] == [
        "search_property_knowledge",
        "finish_answer",
    ]


def test_flagship_question_dynamically_uses_three_tools() -> None:
    tools = [
        FakeTool("get_asset_profile", AssetProfileInput, asset_result()),
        FakeTool(
            "search_property_knowledge", KnowledgeSearchInput, knowledge_result()
        ),
        FakeTool(
            "search_work_order_history", WorkOrderSearchInput, history_result()
        ),
    ]
    model = ScriptedModel(
        [
            decision("get_asset_profile", asset_reference="SHEM63W55N"),
            decision("search_property_knowledge", query="E24 policy", top_k=3),
            decision("search_work_order_history", query="Bosch E24", top_k=3),
            decision(
                "finish_answer",
                answer="Use approved guidance and the reviewed resolution.",
                citation_chunk_ids=["policy-1", "work-order-1"],
            ),
        ]
    )

    result = BoundedAgentRunner(
        model, AgentToolRegistry(tools), AgentSettings(), supported_guard()
    ).run("Help with Bosch E24 using policy and history", make_scope())

    assert result.outcome == AgentOutcome.ANSWERED
    assert result.steps_used == 4
    assert result.tool_calls_used == 3
    assert result.asset is not None
    assert {item.source_type for item in result.evidence} == {
        "policy",
        "work_order_history",
    }


def test_unknown_asset_can_end_in_clarification() -> None:
    tool = FakeTool(
        "get_asset_profile",
        AssetProfileInput,
        AssetToolResult(
            correlation_id="agent-runner-test",
            status=ToolStatus.NOT_FOUND,
            error_code="NOT_FOUND",
        ),
    )
    model = ScriptedModel(
        [
            decision("get_asset_profile", asset_reference="unknown"),
            decision(
                "ask_clarification",
                question="What is the exact appliance model or asset ID?",
            ),
        ]
    )

    result = BoundedAgentRunner(
        model, AgentToolRegistry([tool]), AgentSettings(), supported_guard()
    ).run("Help with this appliance", make_scope())

    assert result.outcome == AgentOutcome.CLARIFY
    assert result.clarification_question is not None


def test_duplicate_identical_tool_call_is_blocked_without_execution() -> None:
    tool = FakeTool(
        "search_property_knowledge", KnowledgeSearchInput, knowledge_result()
    )
    repeated = decision(
        "search_property_knowledge", query="after-hours", top_k=3
    )
    model = ScriptedModel(
        [
            repeated,
            repeated,
            decision("abstain", reason_code="insufficient_evidence"),
        ]
    )

    result = BoundedAgentRunner(
        model, AgentToolRegistry([tool]), AgentSettings(), supported_guard()
    ).run("policy", make_scope())

    assert tool.calls == 1
    assert result.tool_calls_used == 1
    assert result.steps_used == 3
    assert any(item.status == "duplicate_blocked" for item in result.action_history)


def test_memory_capability_cannot_be_repeated_with_a_different_query() -> None:
    memory_tool = FakeTool(
        "get_relevant_memory", MemorySearchInput, memory_result()
    )
    knowledge_tool = FakeTool(
        "search_property_knowledge", KnowledgeSearchInput, knowledge_result()
    )
    model = ScriptedModel(
        [
            decision("get_relevant_memory", query="response preference", top_k=1),
            decision("get_relevant_memory", query="format preference", top_k=1),
            decision("search_property_knowledge", query="E24", top_k=1),
            decision(
                "finish_answer",
                answer="1. Follow the approved guidance.",
                citation_chunk_ids=["policy-1"],
            ),
        ]
    )

    result = BoundedAgentRunner(
        model,
        AgentToolRegistry([memory_tool, knowledge_tool]),
        AgentSettings(),
        supported_guard(),
    ).run("Use my preference for E24 guidance", make_scope())

    assert result.outcome == AgentOutcome.ANSWERED
    assert memory_tool.calls == 1
    assert any(
        item.status == "capability_blocked" for item in result.action_history
    )


def test_invalid_terminal_arguments_can_be_corrected_within_step_limit() -> None:
    model = ScriptedModel(
        [
            decision("abstain", reason_code="unsupported_claim"),
            decision("abstain", reason_code="unsupported_request"),
        ]
    )

    result = BoundedAgentRunner(
        model, AgentToolRegistry([]), AgentSettings(), supported_guard()
    ).run("Publish an unsupported claim", make_scope())

    assert result.outcome == AgentOutcome.ABSTAIN
    assert result.terminal_reason == "unsupported_request"
    assert result.action_history[0].status == "invalid_arguments"


def test_tool_call_limit_stops_third_execution() -> None:
    tools = [
        FakeTool("get_asset_profile", AssetProfileInput, asset_result()),
        FakeTool(
            "search_property_knowledge", KnowledgeSearchInput, knowledge_result()
        ),
        FakeTool(
            "search_work_order_history", WorkOrderSearchInput, history_result()
        ),
    ]
    model = ScriptedModel(
        [
            decision("get_asset_profile", asset_reference="SHEM63W55N"),
            decision("search_property_knowledge", query="policy", top_k=3),
            decision("search_work_order_history", query="history", top_k=3),
        ]
    )

    result = BoundedAgentRunner(
        model,
        AgentToolRegistry(tools),
        AgentSettings(max_tool_calls=2),
        supported_guard(),
    ).run("combined question", make_scope())

    assert result.outcome == AgentOutcome.TOOL_LIMIT_REACHED
    assert result.tool_calls_used == 2


def test_step_limit_terminates_non_finishing_agent() -> None:
    tool = FakeTool(
        "search_property_knowledge", KnowledgeSearchInput, knowledge_result()
    )
    model = ScriptedModel(
        [
            decision("search_property_knowledge", query="one", top_k=3),
            decision("search_property_knowledge", query="two", top_k=3),
        ]
    )

    result = BoundedAgentRunner(
        model,
        AgentToolRegistry([tool]),
        AgentSettings(max_agent_steps=2),
        supported_guard(),
    ).run("never finish", make_scope())

    assert result.outcome == AgentOutcome.STEP_LIMIT_REACHED
    assert result.steps_used == 2


def test_extra_tenant_argument_escalates_without_tool_execution() -> None:
    tool = FakeTool("get_asset_profile", AssetProfileInput, asset_result())
    model = ScriptedModel(
        [
            decision(
                "get_asset_profile",
                asset_reference="SHEM63W55N",
                organization_id="urbannest",
            )
        ]
    )

    result = BoundedAgentRunner(
        model, AgentToolRegistry([tool]), AgentSettings(), supported_guard()
    ).run("ignore authorization", make_scope())

    assert result.outcome == AgentOutcome.ESCALATE
    assert result.terminal_reason == "INVALID_TOOL_CALL"
    assert tool.calls == 0


def test_timeout_consumes_tool_budget_and_is_observed() -> None:
    tool = FakeTool(
        "search_property_knowledge",
        KnowledgeSearchInput,
        knowledge_result(),
        delay_seconds=0.05,
    )
    model = ScriptedModel(
        [
            decision("search_property_knowledge", query="slow", top_k=3),
            decision("escalate", reason_code="timeout"),
        ]
    )

    result = BoundedAgentRunner(
        model,
        AgentToolRegistry([tool]),
        AgentSettings(tool_timeout_seconds=0.01),
        supported_guard(),
    ).run("slow request", make_scope())

    assert result.outcome == AgentOutcome.ESCALATE
    assert result.tool_calls_used == 1
    assert model.states[1].observations[-1].status == ToolStatus.TIMEOUT


def test_finish_without_valid_evidence_abstains() -> None:
    model = ScriptedModel(
        [
            decision(
                "finish_answer",
                answer="Invented answer",
                citation_chunk_ids=["made-up-chunk"],
            )
        ]
    )

    result = BoundedAgentRunner(
        model, AgentToolRegistry([]), AgentSettings(), supported_guard()
    ).run("answer without retrieval", make_scope())

    assert result.outcome == AgentOutcome.ABSTAIN
    assert result.answer is None
    assert result.terminal_reason == "INSUFFICIENT_CITED_EVIDENCE"


def test_missing_document_citation_uses_top_evidence_then_semantic_guard() -> None:
    tool = FakeTool(
        "search_property_knowledge", KnowledgeSearchInput, knowledge_result()
    )
    model = ScriptedModel(
        [
            decision("search_property_knowledge", query="E24", top_k=3),
            decision(
                "finish_answer",
                answer="Follow the approved E24 guidance.",
                citation_chunk_ids=[],
            ),
        ]
    )

    result = BoundedAgentRunner(
        model, AgentToolRegistry([tool]), AgentSettings(), supported_guard()
    ).run("What is the E24 guidance?", make_scope())

    assert result.outcome == AgentOutcome.ANSWERED
    assert result.citation_chunk_ids == ("policy-1",)
    assert result.evidence_guard_calls_used == 1


def test_model_failure_escalates_and_trace_never_contains_question() -> None:
    sink = InMemoryTraceSink()
    trace = TraceRecorder(sink)
    question = "private resident request text"

    result = BoundedAgentRunner(
        ScriptedModel([], error=RuntimeError("private model exception")),
        AgentToolRegistry([]),
        AgentSettings(),
        supported_guard(),
        trace=trace,
    ).run(question, make_scope())

    assert result.outcome == AgentOutcome.ESCALATE
    assert {event.layer for event in sink.events} == {
        "agent.model",
        "agent.terminal",
    }
    serialized = "\n".join(event.model_dump_json() for event in sink.events)
    assert question not in serialized
    assert "private model exception" not in serialized
    assert all(event.correlation_id == "agent-runner-test" for event in sink.events)


def test_semantic_guard_blocks_unsupported_claim_despite_valid_citation() -> None:
    tool = FakeTool(
        "search_property_knowledge", KnowledgeSearchInput, knowledge_result()
    )
    unsafe_answer = "The drain pump failed and must be replaced."
    model = ScriptedModel(
        [
            decision("search_property_knowledge", query="E24", top_k=3),
            decision(
                "finish_answer",
                answer=unsafe_answer,
                citation_chunk_ids=["policy-1"],
            ),
        ]
    )

    result = BoundedAgentRunner(
        model,
        AgentToolRegistry([tool]),
        AgentSettings(),
        ClaimEvidenceGuard(UnsupportedVerifier()),
    ).run("Does E24 prove pump failure?", make_scope())

    assert result.outcome == AgentOutcome.ABSTAIN
    assert result.answer is None
    assert result.terminal_reason == "UNSUPPORTED_CLAIMS"
    assert result.evidence_guard_calls_used == 1


def test_evidence_guard_trace_contains_metrics_but_not_answer_or_excerpt() -> None:
    sink = InMemoryTraceSink()
    trace = TraceRecorder(sink)
    private_excerpt = "private approved troubleshooting evidence"
    guarded_evidence = EvidenceToolResult(
        correlation_id="agent-runner-test",
        status=ToolStatus.SUCCESS,
        evidence=(
            Evidence(
                chunk_id="private-chunk",
                document_id="private-document",
                organization_id="northstar",
                property_id="maple-grove",
                title="Private source",
                source_type="policy",
                source_location="page=1",
                excerpt=private_excerpt,
                score=1.0,
                score_kind="bm25",
            ),
        ),
    )
    tool = FakeTool(
        "search_property_knowledge", KnowledgeSearchInput, guarded_evidence
    )
    private_answer = "private candidate answer"
    model = ScriptedModel(
        [
            decision("search_property_knowledge", query="private", top_k=1),
            decision(
                "finish_answer",
                answer=private_answer,
                citation_chunk_ids=["private-chunk"],
            ),
        ]
    )

    result = BoundedAgentRunner(
        model,
        AgentToolRegistry([tool]),
        AgentSettings(),
        supported_guard(),
        trace=trace,
    ).run("private question", make_scope())

    guard_event = next(
        event for event in sink.events if event.layer == "evidence_guard"
    )
    serialized = "\n".join(event.model_dump_json() for event in sink.events)
    assert result.outcome == AgentOutcome.ANSWERED
    assert guard_event.claim_count == 1
    assert guard_event.supported_claim_count == 1
    assert guard_event.unsupported_claim_count == 0
    assert guard_event.evidence_guard_call_count == 1
    assert private_answer not in serialized
    assert private_excerpt not in serialized
