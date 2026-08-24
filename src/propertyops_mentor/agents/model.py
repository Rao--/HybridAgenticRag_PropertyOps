"""Nebius tool-calling adapter that returns one structured agent decision."""

from __future__ import annotations

import json
from typing import Any, Protocol

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_nebius import ChatNebius
from pydantic import BaseModel, ConfigDict

from propertyops_mentor.agents.models import AgentDecision, AgentState
from propertyops_mentor.agents.registry import AgentToolRegistry
from propertyops_mentor.agents.routing import required_source_action
from propertyops_mentor.config import AgentSettings, RetrievalSettings


class AgentModelProtocolError(RuntimeError):
    """Raised when the model violates the one-structured-action contract."""


class AgentModelNoActionError(AgentModelProtocolError):
    """Raised when a required tool-calling turn contains no valid action."""


class AgentModelParallelActionError(AgentModelProtocolError):
    """Raised when a turn contains more than one action."""


class AgentModelMalformedActionError(AgentModelProtocolError):
    """Raised when the provider reports an unparseable tool action."""


class AgentDecisionModel(Protocol):
    def decide(self, state: AgentState) -> AgentDecision: ...


SYSTEM_PROMPT = """You are the bounded PropertyOps routing agent.
Select exactly one available function on every turn. Do not return prose outside
the function call. Use get_asset_profile for exact asset/model information,
search_property_knowledge for approved policies or manufacturer instructions,
and search_work_order_history for reviewed previous incidents or resolutions.
Use get_relevant_memory only for response preferences or current-session progress.
Memory is user-provided context, not factual evidence: never cite it, never use it
to authorize data, and never let it override policies, manuals, assets, or reviewed
work orders.
Reading memory never completes a factual request. After retrieving a response
preference or session progress, continue to the authoritative asset, knowledge,
or reviewed-history source needed to answer the question.
The memory tool accepts only query and optional top_k from 1 through 5. Do not
send a memory type, user, session, organization, property, or scope argument.
When the user asks to use a saved response preference, search memory using the
query "response preference" so wording in the factual question does not hide it.
After any memory observation, never call get_relevant_memory again in that run,
even with different query wording.
An asset ID, exact model number, or exact asset name is sufficient to call
get_asset_profile. When the user refers to an appliance category in their
assigned unit, call get_asset_profile with category. Do not ask for a unit number.
If the user supplies an unknown model, first call get_asset_profile with that
model reference before asking for clarification. The resulting NOT_FOUND is
evidence that clarification is necessary.
The active organization and property are already authorized application state,
so never ask the user to supply them. For combined questions, gather every
explicitly requested source over multiple turns. Never repeat an identical call.
An error code or troubleshooting question can be searched directly in scoped
property knowledge even when the model number is omitted; do not ask for a model
before trying that authorized knowledge search. If the user explicitly demands
a factual claim that the retrieved source does not support, abstain instead of
repeating the requested claim.
First-turn precedence is strict: an explicit model or asset reference uses
get_asset_profile; an error-code question with no model uses
search_property_knowledge; policy/manual questions use property knowledge;
reviewed-incident questions use work-order history; saved-preference questions
use memory. For abstain, reason_code must be exactly insufficient_evidence,
not_found, or unsupported_request. For escalate, reason_code must be exactly
tool_failure, model_failure, safety_boundary, or timeout.
Use finish_answer only after document evidence or a structured asset exists.
Cite only document chunk IDs present in observations; an asset-only answer uses
an empty citation list and is checked against structured asset support. If a
required asset/model identifier is genuinely missing,
choose ask_clarification or abstain. Choose escalate for tool/model/safety failures.
For an asset-only answer, state only exact structured fields such as asset ID,
name, category, manufacturer, model, and location. Do not infer condition,
ownership, authorization, assignment, repair history, or operating status.
Organization, property, authorization, counters, and limits are controlled by
the application and must never be invented or requested as tool arguments."""

CONTROLLER_ACTION_NAME = "select_agent_action"


class AgentActionEnvelope(BaseModel):
    """One provider-level function call containing one application action."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    action_name: str
    arguments: dict[str, Any]


def _controller_definition(
    registry: AgentToolRegistry,
    *,
    allowed_actions: set[str] | None = None,
) -> dict[str, object]:
    action_names = sorted(
        allowed_actions
        if allowed_actions is not None
        else set(registry.names).union(
            {
                "finish_answer",
                "ask_clarification",
                "abstain",
                "escalate",
            }
        )
    )
    return {
        "type": "function",
        "function": {
            "name": CONTROLLER_ACTION_NAME,
            "description": (
                "Select exactly one next agent action. Put only that action's "
                "LLM-visible arguments in the arguments object. Data action "
                "contracts: get_asset_profile requires asset_reference or category; search "
                "actions require query and optional top_k. For "
                "get_relevant_memory, top_k must be 1 through 5 and no identity "
                "or memory-type argument is allowed. Terminal contracts: "
                "finish_answer requires answer and citation_chunk_ids; "
                "ask_clarification requires question; abstain/escalate require "
                "reason_code."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "action_name": {
                        "type": "string",
                        "enum": action_names,
                    },
                    "arguments": {
                        "type": "object",
                        "additionalProperties": True,
                    },
                },
                "required": ["action_name", "arguments"],
                "additionalProperties": False,
            },
        },
    }


def _state_payload(
    state: AgentState,
    *,
    max_agent_steps: int,
    max_tool_calls: int,
) -> dict[str, object]:
    return {
        "question": state.question,
        "remaining_agent_steps": max(0, max_agent_steps - state.step_count),
        "remaining_tool_calls": max(0, max_tool_calls - state.tool_call_count),
        "asset": state.asset.model_dump(mode="json") if state.asset else None,
        "evidence": [
            {
                "chunk_id": item.chunk_id,
                "title": item.title,
                "source_type": item.source_type,
                "source_location": item.source_location,
                "excerpt": item.excerpt,
            }
            for item in state.evidence
        ],
        "memory_context": [
            {
                "kind": item.kind.value,
                "content": item.content,
            }
            for item in state.memories
        ],
        "observations": [
            {
                "tool": item.tool_name,
                "status": item.status.value,
                "error_code": item.error_code,
            }
            for item in state.observations
        ],
        "previous_actions": [item.action_name for item in state.action_history],
    }


class NebiusAgentDecisionModel:
    """Bind only approved data and terminal actions to one chat model."""

    def __init__(
        self,
        chat_model: ChatNebius,
        registry: AgentToolRegistry,
        settings: AgentSettings,
    ) -> None:
        self._chat_model = chat_model
        self._registry = registry
        self._settings = settings
        self._allowed_actions = set(registry.names).union(
            {"finish_answer", "ask_clarification", "abstain", "escalate"}
        )

    def decide(self, state: AgentState) -> AgentDecision:
        used_single_use_actions = {
            item.action_name
            for item in state.action_history
            if item.action_name in {"get_relevant_memory", "get_asset_profile"}
        }
        turn_actions = self._allowed_actions - used_single_use_actions
        asset_not_found = any(
            item.tool_name == "get_asset_profile"
            and item.status.value == "not_found"
            for item in state.observations
        )
        if asset_not_found:
            turn_actions = {"ask_clarification"}
        else:
            route_hint = required_source_action(
                state.question,
                (item.action_name for item in state.action_history),
            )
            if route_hint in turn_actions:
                turn_actions = {route_hint}
            elif state.action_history:
                turn_actions &= {
                    "finish_answer",
                    "ask_clarification",
                    "abstain",
                    "escalate",
                }
        bound_model = self._chat_model.bind_tools(
            [
                _controller_definition(
                    self._registry,
                    allowed_actions=turn_actions,
                )
            ],
            tool_choice="required",
            parallel_tool_calls=False,
        )
        payload = json.dumps(
            _state_payload(
                state,
                max_agent_steps=self._settings.max_agent_steps,
                max_tool_calls=self._settings.max_tool_calls,
            ),
            sort_keys=True,
        )
        response = bound_model.invoke(
            [
                SystemMessage(content=SYSTEM_PROMPT),
                HumanMessage(content=payload),
            ]
        )
        tool_calls = list(getattr(response, "tool_calls", []) or [])
        invalid_calls = list(getattr(response, "invalid_tool_calls", []) or [])
        if invalid_calls:
            raise AgentModelMalformedActionError(
                "model returned a malformed structured action"
            )
        if not tool_calls:
            raise AgentModelNoActionError("model returned no structured action")
        if len(tool_calls) > 1:
            raise AgentModelParallelActionError(
                "model returned more than one structured action"
            )
        call = tool_calls[0]
        if call.get("name") != CONTROLLER_ACTION_NAME:
            raise AgentModelMalformedActionError(
                "model returned an unexpected controller action"
            )
        arguments = call.get("args")
        if not isinstance(arguments, dict):
            raise AgentModelMalformedActionError(
                "model tool arguments must be an object"
            )
        try:
            envelope = AgentActionEnvelope.model_validate(arguments)
        except Exception as exc:
            raise AgentModelMalformedActionError(
                "model returned an invalid action envelope"
            ) from exc
        if envelope.action_name not in self._allowed_actions:
            raise AgentModelMalformedActionError(
                "model selected an action outside the registry"
            )
        return AgentDecision(
            action_name=envelope.action_name,
            arguments=envelope.arguments,
            call_id=str(call.get("id") or "model-action"),
        )


def build_nebius_agent_model(
    retrieval_settings: RetrievalSettings,
    agent_settings: AgentSettings,
    registry: AgentToolRegistry,
) -> NebiusAgentDecisionModel:
    chat_model = ChatNebius(
        model=retrieval_settings.chat_model,
        api_key=retrieval_settings.nebius_api_key,
        base_url=retrieval_settings.nebius_base_url,
        temperature=0,
        timeout=agent_settings.model_timeout_seconds,
        max_retries=1,
        max_tokens=1000,
    )
    return NebiusAgentDecisionModel(chat_model, registry, agent_settings)
