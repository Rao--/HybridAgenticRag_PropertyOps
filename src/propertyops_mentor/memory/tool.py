"""Read-only agent capability for non-evidentiary memory context."""

from __future__ import annotations

from propertyops_mentor.authorization import TenantScope
from propertyops_mentor.memory.models import MemorySearchInput, MemorySearchResult
from propertyops_mentor.memory.service import MemoryService


class GetRelevantMemoryTool:
    name = "get_relevant_memory"
    input_model = MemorySearchInput

    def __init__(self, service: MemoryService) -> None:
        self._service = service

    def run(
        self, request: MemorySearchInput, scope: TenantScope
    ) -> MemorySearchResult:
        return self._service.search_relevant(
            request.query,
            scope,
            top_k=request.top_k,
        )
