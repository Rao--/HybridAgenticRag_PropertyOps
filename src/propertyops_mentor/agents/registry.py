"""Server-owned registry that validates and executes model-selected tools."""

from __future__ import annotations

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from contextvars import copy_context
from dataclasses import dataclass
from typing import Protocol, Union

from pydantic import BaseModel, ValidationError

from propertyops_mentor.authorization import TenantScope
from propertyops_mentor.memory.models import MemorySearchResult, MemoryStatus
from propertyops_mentor.tools import AssetToolResult, EvidenceToolResult, ToolStatus


ToolResult = Union[EvidenceToolResult, AssetToolResult, MemorySearchResult]


class AgentToolCallError(RuntimeError):
    """Raised when a model proposes an unknown or invalid tool call."""


class AgentTool(Protocol):
    name: str
    input_model: type[BaseModel]

    def run(self, request: BaseModel, scope: TenantScope) -> ToolResult: ...


@dataclass(frozen=True)
class RegisteredTool:
    name: str
    description: str
    input_model: type[BaseModel]
    implementation: AgentTool


@dataclass(frozen=True)
class ValidatedToolCall:
    tool: RegisteredTool
    request: BaseModel
    signature: str


TOOL_DESCRIPTIONS = {
    "search_property_knowledge": (
        "Search approved property policies and manufacturer knowledge."
    ),
    "search_work_order_history": (
        "Search reviewed prior work-order issues and resolutions."
    ),
    "get_asset_profile": (
        "Look up an exact asset, model, manufacturer, and location."
    ),
    "get_relevant_memory": (
        "Read response preferences and current-session progress; never factual evidence."
    ),
}


class AgentToolRegistry:
    """Expose schemas to the model while retaining scope in application code."""

    def __init__(self, tools: list[AgentTool]) -> None:
        registered: dict[str, RegisteredTool] = {}
        for tool in tools:
            if tool.name not in TOOL_DESCRIPTIONS:
                raise ValueError(f"unapproved agent tool: {tool.name}")
            if tool.name in registered:
                raise ValueError(f"duplicate agent tool: {tool.name}")
            registered[tool.name] = RegisteredTool(
                name=tool.name,
                description=TOOL_DESCRIPTIONS[tool.name],
                input_model=tool.input_model,
                implementation=tool,
            )
        self._tools = registered

    @property
    def names(self) -> frozenset[str]:
        return frozenset(self._tools)

    def model_tool_definitions(self) -> list[dict[str, object]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.input_model.model_json_schema(),
                },
            }
            for tool in self._tools.values()
        ]

    def validate_call(
        self, name: str, arguments: dict[str, object]
    ) -> ValidatedToolCall:
        tool = self._tools.get(name)
        if tool is None:
            raise AgentToolCallError("model selected an unknown tool")
        try:
            request = tool.input_model.model_validate(arguments)
        except ValidationError as exc:
            raise AgentToolCallError("model supplied invalid tool arguments") from exc
        canonical = json.dumps(
            request.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
        )
        signature = hashlib.sha256(
            f"{name}:{canonical}".encode("utf-8")
        ).hexdigest()
        return ValidatedToolCall(tool=tool, request=request, signature=signature)

    def execute(
        self,
        call: ValidatedToolCall,
        scope: TenantScope,
        *,
        timeout_seconds: float,
    ) -> ToolResult:
        executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="propertyops-tool")
        request_context = copy_context()
        future = executor.submit(
            request_context.run,
            call.tool.implementation.run,
            call.request,
            scope,
        )
        try:
            return future.result(timeout=timeout_seconds)
        except FutureTimeout:
            future.cancel()
            if call.tool.name == "get_relevant_memory":
                return MemorySearchResult(
                    correlation_id=scope.correlation_id,
                    status=MemoryStatus.TIMEOUT,
                    error_code="TOOL_TIMEOUT",
                )
            if call.tool.name == "get_asset_profile":
                return AssetToolResult(
                    correlation_id=scope.correlation_id,
                    status=ToolStatus.TIMEOUT,
                    error_code="TOOL_TIMEOUT",
                )
            return EvidenceToolResult(
                correlation_id=scope.correlation_id,
                status=ToolStatus.TIMEOUT,
                error_code="TOOL_TIMEOUT",
            )
        except Exception:
            if call.tool.name == "get_relevant_memory":
                return MemorySearchResult(
                    correlation_id=scope.correlation_id,
                    status=MemoryStatus.FAILED,
                    error_code="TOOL_FAILED",
                )
            if call.tool.name == "get_asset_profile":
                return AssetToolResult(
                    correlation_id=scope.correlation_id,
                    status=ToolStatus.FAILED,
                    error_code="TOOL_FAILED",
                )
            return EvidenceToolResult(
                correlation_id=scope.correlation_id,
                status=ToolStatus.FAILED,
                error_code="TOOL_FAILED",
            )
        finally:
            executor.shutdown(wait=False, cancel_futures=True)
