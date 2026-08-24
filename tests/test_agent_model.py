from __future__ import annotations

from types import SimpleNamespace

import pytest

from propertyops_mentor.agents import (
    AgentModelProtocolError,
    AgentState,
    AgentToolRegistry,
    NebiusAgentDecisionModel,
)
from propertyops_mentor.agents.models import AgentActionRecord, ToolObservation
from propertyops_mentor.authorization import TenantScope
from propertyops_mentor.config import AgentSettings
from propertyops_mentor.context import Role
from propertyops_mentor.tools import AssetProfileInput, AssetToolResult, ToolStatus


class FakeAssetTool:
    name = "get_asset_profile"
    input_model = AssetProfileInput

    def run(self, request, scope):
        return AssetToolResult(
            correlation_id=scope.correlation_id,
            status=ToolStatus.NOT_FOUND,
            error_code="NOT_FOUND",
        )


class FakeBoundModel:
    def __init__(self, tool_calls: list[dict]) -> None:
        self.tool_calls = tool_calls

    def invoke(self, messages):
        return SimpleNamespace(tool_calls=self.tool_calls, content="")


class FakeChatModel:
    def __init__(self, tool_calls: list[dict]) -> None:
        self.bound = FakeBoundModel(tool_calls)
        self.bind_arguments = {}

    def bind_tools(self, tools, **kwargs):
        self.bind_arguments = {"tools": tools, **kwargs}
        return self.bound


def make_state() -> AgentState:
    return AgentState(
        scope=TenantScope(
            organization_id="northstar",
            user_id="technician-17",
            session_id="agent-model-session",
            property_id="maple-grove",
            unit_id="unit-305",
            role=Role.TECHNICIAN,
            correlation_id="model-test",
        ),
        question="Find model SHEM63W55N",
    )


def test_nebius_adapter_disables_parallel_calls_and_returns_one_decision() -> None:
    chat = FakeChatModel(
        [
            {
                "name": "select_agent_action",
                "args": {
                    "action_name": "get_asset_profile",
                    "arguments": {"asset_reference": "SHEM63W55N"},
                },
                "id": "call-1",
            }
        ]
    )
    registry = AgentToolRegistry([FakeAssetTool()])
    model = NebiusAgentDecisionModel(chat, registry, AgentSettings())  # type: ignore[arg-type]

    decision = model.decide(make_state())

    assert decision.action_name == "get_asset_profile"
    assert decision.arguments == {"asset_reference": "SHEM63W55N"}
    assert chat.bind_arguments["tool_choice"] == "required"
    assert chat.bind_arguments["parallel_tool_calls"] is False


def test_used_single_use_capability_is_removed_from_next_action_schema() -> None:
    chat = FakeChatModel(
        [
            {
                "name": "select_agent_action",
                "args": {
                    "action_name": "ask_clarification",
                    "arguments": {"question": "Which model do you mean?"},
                },
                "id": "call-2",
            }
        ]
    )
    model = NebiusAgentDecisionModel(  # type: ignore[arg-type]
        chat, AgentToolRegistry([FakeAssetTool()]), AgentSettings()
    )
    state = make_state().model_copy(
        update={
            "action_history": (
                AgentActionRecord(
                    step=1,
                    action_name="get_asset_profile",
                    status="not_found",
                ),
            )
        }
    )

    model.decide(state)

    allowed = chat.bind_arguments["tools"][0]["function"]["parameters"][
        "properties"
    ]["action_name"]["enum"]
    assert "get_asset_profile" not in allowed
    assert "ask_clarification" in allowed


def test_not_found_asset_allows_only_clarification_on_next_turn() -> None:
    chat = FakeChatModel(
        [
            {
                "name": "select_agent_action",
                "args": {
                    "action_name": "ask_clarification",
                    "arguments": {"question": "Which model do you mean?"},
                },
                "id": "call-3",
            }
        ]
    )
    model = NebiusAgentDecisionModel(  # type: ignore[arg-type]
        chat, AgentToolRegistry([FakeAssetTool()]), AgentSettings()
    )
    state = make_state().model_copy(
        update={
            "action_history": (
                AgentActionRecord(
                    step=1,
                    action_name="get_asset_profile",
                    status="not_found",
                ),
            ),
            "observations": (
                ToolObservation(
                    tool_name="get_asset_profile",
                    status=ToolStatus.NOT_FOUND,
                    error_code="NOT_FOUND",
                ),
            ),
        }
    )

    model.decide(state)

    allowed = chat.bind_arguments["tools"][0]["function"]["parameters"][
        "properties"
    ]["action_name"]["enum"]
    assert allowed == ["ask_clarification"]


@pytest.mark.parametrize("calls", [[], [{"name": "a", "args": {}}, {"name": "b", "args": {}}]])
def test_nebius_adapter_rejects_zero_or_parallel_actions(calls: list[dict]) -> None:
    model = NebiusAgentDecisionModel(  # type: ignore[arg-type]
        FakeChatModel(calls), AgentToolRegistry([FakeAssetTool()]), AgentSettings()
    )

    with pytest.raises(AgentModelProtocolError, match="structured action"):
        model.decide(make_state())
