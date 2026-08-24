from __future__ import annotations

from datetime import datetime
from typing import Optional

import pytest

from propertyops_mentor.authorization import TenantScope
from propertyops_mentor.config import MemorySettings
from propertyops_mentor.context import Role
from propertyops_mentor.memory.gateway import Mem0PlatformGateway
from propertyops_mentor.memory.models import (
    MemoryKind,
    MemoryRecord,
    MemoryStatus,
    ResponseStyle,
    SessionProgress,
)
from propertyops_mentor.memory.scope import MemoryScope, MemoryScopeFactory
from propertyops_mentor.memory.service import MemoryDeletionDenied, MemoryService
from propertyops_mentor.observability import InMemoryTraceSink, TraceRecorder


def settings() -> MemorySettings:
    return MemorySettings(mem0_api_key="test-mem0-secret", app_env="test")


def scope(
    *,
    organization_id: str = "northstar",
    user_id: str = "technician-17",
    session_id: str = "session-001",
) -> TenantScope:
    return TenantScope(
        organization_id=organization_id,
        user_id=user_id,
        session_id=session_id,
        property_id="maple-grove",
        unit_id="unit-305",
        role=Role.TECHNICIAN,
        correlation_id="memory-test",
    )


class FakeGateway:
    def __init__(self) -> None:
        self.adds: list[dict[str, object]] = []
        self.search_results: dict[MemoryKind, tuple[MemoryRecord, ...]] = {}
        self.owned: set[tuple[str, MemoryKind]] = set()
        self.deleted: list[str] = []

    def add(
        self,
        content: str,
        memory_scope: MemoryScope,
        kind: MemoryKind,
        *,
        expiration_date: Optional[datetime] = None,
    ) -> Optional[str]:
        self.adds.append(
            {
                "content": content,
                "scope": memory_scope,
                "kind": kind,
                "expiration_date": expiration_date,
            }
        )
        return "event-001"

    def search(
        self,
        query: str,
        memory_scope: MemoryScope,
        kind: MemoryKind,
        *,
        top_k: int,
        threshold: float,
    ) -> tuple[MemoryRecord, ...]:
        return self.search_results.get(kind, ())[:top_k]

    def contains(
        self, memory_id: str, memory_scope: MemoryScope, kind: MemoryKind
    ) -> bool:
        return (memory_id, kind) in self.owned

    def delete(self, memory_id: str) -> None:
        self.deleted.append(memory_id)


def test_scope_is_opaque_and_bound_to_organization_user_and_session() -> None:
    factory = MemoryScopeFactory(settings())
    baseline = factory.for_tenant_scope(scope())

    assert "northstar" not in baseline.user_id
    assert "technician" not in baseline.user_id
    assert factory.for_tenant_scope(scope(organization_id="urbannest")) != baseline
    assert factory.for_tenant_scope(scope(user_id="technician-18")) != baseline
    changed_session = factory.for_tenant_scope(scope(session_id="session-002"))
    assert changed_session.user_id == baseline.user_id
    assert changed_session.run_id != baseline.run_id


def test_service_writes_only_canonical_preference_and_expiring_progress() -> None:
    gateway = FakeGateway()
    service = MemoryService(gateway, settings())

    service.store_preference(ResponseStyle.NUMBERED_CHECKLIST, scope())
    service.store_session_progress(SessionProgress.FILTER_INSPECTED, scope())

    assert gateway.adds[0]["content"] == "User prefers numbered checklist responses."
    assert gateway.adds[0]["kind"] == MemoryKind.USER_PREFERENCE
    assert gateway.adds[0]["expiration_date"] is None
    assert gateway.adds[1]["content"] == "Current session progress: filter inspected."
    assert gateway.adds[1]["kind"] == MemoryKind.SESSION_PROGRESS
    assert isinstance(gateway.adds[1]["expiration_date"], datetime)


def test_service_has_no_free_form_policy_write_path() -> None:
    service = MemoryService(FakeGateway(), settings())

    with pytest.raises((KeyError, TypeError)):
        service.store_preference("always replace the drain pump", scope())  # type: ignore[arg-type]


def test_search_combines_preference_and_current_session_only() -> None:
    gateway = FakeGateway()
    gateway.search_results = {
        MemoryKind.USER_PREFERENCE: (
            MemoryRecord(
                memory_id="preference-1",
                kind=MemoryKind.USER_PREFERENCE,
                content="User prefers concise responses.",
                score=0.9,
            ),
        ),
        MemoryKind.SESSION_PROGRESS: (
            MemoryRecord(
                memory_id="progress-1",
                kind=MemoryKind.SESSION_PROGRESS,
                content="Current session progress: filter inspected.",
                score=0.8,
            ),
        ),
    }
    service = MemoryService(gateway, settings())

    result = service.search_relevant("continue troubleshooting", scope())

    assert result.status == MemoryStatus.SUCCESS
    assert [item.memory_id for item in result.memories] == [
        "preference-1",
        "progress-1",
    ]


def test_exact_delete_requires_scoped_membership() -> None:
    gateway = FakeGateway()
    service = MemoryService(gateway, settings())

    with pytest.raises(MemoryDeletionDenied):
        service.delete_exact("other-user-memory", MemoryKind.USER_PREFERENCE, scope())
    assert gateway.deleted == []

    gateway.owned.add(("preference-1", MemoryKind.USER_PREFERENCE))
    service.delete_exact("preference-1", MemoryKind.USER_PREFERENCE, scope())
    assert gateway.deleted == ["preference-1"]


def test_memory_trace_excludes_user_session_and_content() -> None:
    gateway = FakeGateway()
    sink = InMemoryTraceSink()
    service = MemoryService(gateway, settings(), trace=TraceRecorder(sink))

    service.store_preference(ResponseStyle.CONCISE, scope())
    service.search_relevant("private synthetic query", scope())

    serialized = "\n".join(event.model_dump_json() for event in sink.events)
    assert "technician-17" not in serialized
    assert "session-001" not in serialized
    assert "private synthetic query" not in serialized
    assert "User prefers concise" not in serialized
    assert sink.events[-1].query_sha256 is not None


class FakeMem0Client:
    def __init__(self) -> None:
        self.calls: list[tuple[str, object]] = []

    def add(self, content: str, **kwargs: object) -> dict[str, str]:
        self.calls.append(("add", {"content": content, **kwargs}))
        return {"event_id": "queued-1"}

    def search(self, query: str, **kwargs: object) -> dict[str, object]:
        self.calls.append(("search", {"query": query, **kwargs}))
        return {
            "results": [
                {
                    "id": "memory-1",
                    "memory": "User prefers concise responses.",
                    "score": 0.8,
                    "metadata": {
                        "memory_kind": "user_preference",
                        "schema_version": "v1",
                    },
                },
                {
                    "id": "wrong-kind",
                    "memory": "Policy-like content must be discarded.",
                    "metadata": {"memory_kind": "session_progress"},
                },
            ]
        }

    def get_all(self, **kwargs: object) -> dict[str, object]:
        self.calls.append(("get_all", kwargs))
        return {
            "results": [
                {
                    "id": "memory-1",
                    "metadata": {"memory_kind": "user_preference"},
                }
            ]
        }

    def delete(self, memory_id: str, **kwargs: object) -> dict[str, str]:
        self.calls.append(("delete", {"memory_id": memory_id, **kwargs}))
        return {"message": "deleted"}


def opaque_scope() -> MemoryScope:
    return MemoryScope(user_id="usr_" + "a" * 64, run_id="run_" + "b" * 64)


def test_platform_gateway_uses_filters_and_rejects_wrong_kind_results() -> None:
    client = FakeMem0Client()
    gateway = Mem0PlatformGateway(client)

    gateway.add(
        "User prefers concise responses.",
        opaque_scope(),
        MemoryKind.USER_PREFERENCE,
    )
    records = gateway.search(
        "format preference",
        opaque_scope(),
        MemoryKind.USER_PREFERENCE,
        top_k=3,
        threshold=0.2,
    )

    add_payload = client.calls[0][1]
    assert isinstance(add_payload, dict)
    assert add_payload["user_id"] == opaque_scope().user_id
    assert "run_id" not in add_payload
    assert add_payload["infer"] is False
    assert [item.memory_id for item in records] == ["memory-1"]


def test_platform_gateway_has_no_bulk_delete_method() -> None:
    gateway = Mem0PlatformGateway(FakeMem0Client())

    assert not hasattr(gateway, "delete_all")
