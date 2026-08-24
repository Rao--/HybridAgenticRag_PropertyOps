"""Narrow Mem0 Platform adapter without bulk-delete or unscoped operations."""

from __future__ import annotations

import os
from collections.abc import Sequence
from datetime import datetime
from typing import Any, Optional, Protocol

from propertyops_mentor.config import MemorySettings
from propertyops_mentor.memory.models import MemoryKind, MemoryRecord
from propertyops_mentor.memory.scope import MemoryScope


class Mem0Gateway(Protocol):
    def add(
        self,
        content: str,
        scope: MemoryScope,
        kind: MemoryKind,
        *,
        expiration_date: Optional[datetime] = None,
    ) -> Optional[str]: ...

    def search(
        self,
        query: str,
        scope: MemoryScope,
        kind: MemoryKind,
        *,
        top_k: int,
        threshold: float,
    ) -> Sequence[MemoryRecord]: ...

    def contains(
        self, memory_id: str, scope: MemoryScope, kind: MemoryKind
    ) -> bool: ...

    def delete(self, memory_id: str) -> None: ...


def _filters(scope: MemoryScope, kind: MemoryKind) -> dict[str, str]:
    if kind == MemoryKind.USER_PREFERENCE:
        return {"user_id": scope.user_id}
    return {"run_id": scope.run_id}


def _results(payload: object) -> list[dict[str, Any]]:
    if not isinstance(payload, dict):
        return []
    values = payload.get("results", [])
    return [item for item in values if isinstance(item, dict)] if isinstance(values, list) else []


def _record(item: dict[str, Any], expected_kind: MemoryKind) -> Optional[MemoryRecord]:
    metadata = item.get("metadata")
    if not isinstance(metadata, dict) or metadata.get("memory_kind") != expected_kind.value:
        return None
    memory_id = item.get("id") or item.get("memory_id")
    content = item.get("memory") or item.get("text")
    score = item.get("score", item.get("relevance_score"))
    if not isinstance(memory_id, str) or not isinstance(content, str):
        return None
    try:
        return MemoryRecord(
            memory_id=memory_id,
            kind=expected_kind,
            content=content,
            score=score if isinstance(score, (int, float)) else None,
        )
    except ValueError:
        return None


class Mem0PlatformGateway:
    """Use only exact, entity-filtered Mem0 API calls."""

    def __init__(self, client: object) -> None:
        self._client = client

    def add(
        self,
        content: str,
        scope: MemoryScope,
        kind: MemoryKind,
        *,
        expiration_date: Optional[datetime] = None,
    ) -> Optional[str]:
        entity_key, entity_value = next(iter(_filters(scope, kind).items()))
        kwargs: dict[str, object] = {
            # Mem0 2.0.18 documents add identities under filters, but the live
            # v3 add endpoint currently requires the entity at payload level.
            # This value still comes only from the server-derived opaque scope.
            entity_key: entity_value,
            "metadata": {"memory_kind": kind.value, "schema_version": "v1"},
            "infer": False,
        }
        if expiration_date is not None:
            kwargs["expiration_date"] = expiration_date.date().isoformat()
        payload = self._client.add(content, **kwargs)  # type: ignore[attr-defined]
        if not isinstance(payload, dict):
            return None
        reference = payload.get("event_id") or payload.get("id")
        return str(reference) if reference else None

    def search(
        self,
        query: str,
        scope: MemoryScope,
        kind: MemoryKind,
        *,
        top_k: int,
        threshold: float,
    ) -> Sequence[MemoryRecord]:
        payload = self._client.search(  # type: ignore[attr-defined]
            query,
            filters=_filters(scope, kind),
            metadata={"memory_kind": kind.value},
            top_k=top_k,
            threshold=threshold,
            rerank=False,
            latest_only=True,
        )
        return tuple(
            record
            for item in _results(payload)
            if (record := _record(item, kind)) is not None
        )[:top_k]

    def contains(
        self, memory_id: str, scope: MemoryScope, kind: MemoryKind
    ) -> bool:
        payload = self._client.get_all(  # type: ignore[attr-defined]
            filters=_filters(scope, kind),
            page=1,
            page_size=100,
            latest_only=False,
        )
        return any(
            (item.get("id") or item.get("memory_id")) == memory_id
            and isinstance(item.get("metadata"), dict)
            and item["metadata"].get("memory_kind") == kind.value
            for item in _results(payload)
        )

    def delete(self, memory_id: str) -> None:
        self._client.delete(memory_id, delete_linked=False)  # type: ignore[attr-defined]


def build_mem0_gateway(settings: MemorySettings) -> Mem0PlatformGateway:
    """Configure the SDK before importing it, avoiding home-directory state."""

    os.environ["MEM0_DIR"] = settings.local_dir
    os.environ["MEM0_TELEMETRY"] = "false"
    import httpx
    from mem0 import MemoryClient

    http_client = httpx.Client(timeout=settings.timeout_seconds)
    try:
        client = MemoryClient(
            api_key=settings.mem0_api_key.get_secret_value(),
            client=http_client,
        )
    except Exception:
        http_client.close()
        raise
    return Mem0PlatformGateway(client)
