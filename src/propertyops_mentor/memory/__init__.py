"""Tenant-safe Mem0 integration for preferences and session progress only."""

from propertyops_mentor.memory.gateway import (
    Mem0Gateway,
    Mem0PlatformGateway,
    build_mem0_gateway,
)
from propertyops_mentor.memory.models import (
    MemoryKind,
    MemoryRecord,
    MemorySearchInput,
    MemorySearchResult,
    MemoryStatus,
    ResponseStyle,
    SessionProgress,
)
from propertyops_mentor.memory.scope import MemoryScope, MemoryScopeFactory
from propertyops_mentor.memory.service import MemoryService
from propertyops_mentor.memory.tool import GetRelevantMemoryTool

__all__ = [
    "Mem0Gateway",
    "Mem0PlatformGateway",
    "MemoryKind",
    "MemoryRecord",
    "MemorySearchInput",
    "MemoryScope",
    "MemoryScopeFactory",
    "MemorySearchResult",
    "MemoryService",
    "MemoryStatus",
    "ResponseStyle",
    "SessionProgress",
    "GetRelevantMemoryTool",
    "build_mem0_gateway",
]
