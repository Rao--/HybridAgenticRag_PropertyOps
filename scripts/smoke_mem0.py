"""Verify live Mem0 user/session isolation using disposable synthetic records."""

from __future__ import annotations

import sys
import time
from pathlib import Path
from uuid import uuid4

from dotenv import dotenv_values


REPOSITORY_ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from propertyops_mentor.authorization import TenantScope  # noqa: E402
from propertyops_mentor.config import MemorySettings  # noqa: E402
from propertyops_mentor.context import Role  # noqa: E402
from propertyops_mentor.memory import (  # noqa: E402
    MemoryKind,
    MemoryService,
    ResponseStyle,
    SessionProgress,
    build_mem0_gateway,
)


def load_environment() -> dict[str, str]:
    return {
        key: value
        for key, value in dotenv_values(REPOSITORY_ROOT / ".env").items()
        if value is not None
    }


def make_scope(
    suffix: str,
    *,
    organization_id: str = "synthetic-northstar",
    user_id: str,
    session_id: str,
) -> TenantScope:
    return TenantScope(
        organization_id=organization_id,
        user_id=user_id,
        session_id=session_id,
        property_id="synthetic-maple-grove",
        unit_id="synthetic-unit-305",
        role=Role.TECHNICIAN,
        correlation_id=f"mem0-smoke-{suffix}",
    )


def main() -> int:
    settings = MemorySettings.from_environment(load_environment())
    gateway = build_mem0_gateway(settings)
    service = MemoryService(gateway, settings)
    suffix = uuid4().hex[:12]
    user = f"synthetic-user-{suffix}"
    session = f"synthetic-session-{suffix}"
    primary = make_scope(suffix, user_id=user, session_id=session)
    other_org = make_scope(
        suffix,
        organization_id="synthetic-urbannest",
        user_id=user,
        session_id=session,
    )
    other_user = make_scope(
        suffix,
        user_id=f"synthetic-other-user-{suffix}",
        session_id=session,
    )
    next_session = make_scope(
        suffix,
        user_id=user,
        session_id=f"synthetic-next-session-{suffix}",
    )
    query = "synthetic response preference and current troubleshooting progress"
    created_ids: dict[str, MemoryKind] = {}

    print("step=authenticate_mem0 status=success")
    try:
        service.store_preference(ResponseStyle.NUMBERED_CHECKLIST, primary)
        service.store_session_progress(SessionProgress.FILTER_INSPECTED, primary)
        print("step=write_allowlisted_memories status=queued count=2")

        primary_result = None
        for attempt in range(1, 11):
            primary_result = service.search_relevant(query, primary)
            for item in primary_result.memories:
                created_ids[item.memory_id] = item.kind
            if {item.kind for item in primary_result.memories} == {
                MemoryKind.USER_PREFERENCE,
                MemoryKind.SESSION_PROGRESS,
            }:
                print(
                    f"step=poll_primary status=success attempt={attempt} "
                    f"count={len(primary_result.memories)}"
                )
                break
            time.sleep(2)
        else:
            raise AssertionError("live Mem0 did not return both synthetic memories")

        cross_org = service.search_relevant(query, other_org)
        cross_user = service.search_relevant(query, other_user)
        next_session_result = service.search_relevant(query, next_session)
        next_session_kinds = {item.kind for item in next_session_result.memories}

        if cross_org.memories:
            raise AssertionError("cross-organization memory exposure detected")
        if cross_user.memories:
            raise AssertionError("cross-user memory exposure detected")
        if next_session_kinds != {MemoryKind.USER_PREFERENCE}:
            raise AssertionError(
                "user preference/session progress separation was not preserved"
            )

        print("step=cross_organization_isolation status=success count=0")
        print("step=cross_user_isolation status=success count=0")
        print(
            "step=new_session_visibility status=success "
            "user_preferences=1 session_progress=0"
        )
        return 0
    finally:
        deleted = 0
        for memory_id, kind in created_ids.items():
            service.delete_exact(memory_id, kind, primary)
            deleted += 1
        print(f"step=exact_scoped_cleanup status=success count={deleted}")


if __name__ == "__main__":
    raise SystemExit(main())
