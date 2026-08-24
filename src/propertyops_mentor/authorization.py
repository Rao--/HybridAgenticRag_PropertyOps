"""Tenant and property authorization enforced before any data access."""

from __future__ import annotations

from time import perf_counter
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from propertyops_mentor.context import RequestContext, Role, UnitAssignment
from propertyops_mentor.observability import (
    SAFE_IDENTIFIER_PATTERN,
    TraceRecorder,
)


class AuthorizationDenied(PermissionError):
    """Generic denial that does not reveal whether a resource exists."""

    public_message = "You do not have permission to access the requested property or unit."

    def __init__(self) -> None:
        super().__init__(self.public_message)


class TenantScope(BaseModel):
    """Authorized scope passed to repositories and retrieval services."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    organization_id: str
    user_id: str = Field(
        min_length=1, max_length=128, pattern=SAFE_IDENTIFIER_PATTERN
    )
    session_id: str = Field(
        min_length=1, max_length=128, pattern=SAFE_IDENTIFIER_PATTERN
    )
    property_id: str
    unit_id: str
    role: Role
    correlation_id: str = Field(
        min_length=1, max_length=128, pattern=SAFE_IDENTIFIER_PATTERN
    )


class TenantGuard:
    """Derive data-access scope exclusively from authenticated context."""

    @staticmethod
    def authorize_property(
        context: RequestContext,
        requested_property_id: Optional[str] = None,
        *,
        requested_unit_id: Optional[str] = None,
        trace: Optional[TraceRecorder] = None,
    ) -> TenantScope:
        started = perf_counter()
        property_id = requested_property_id or context.active_property_id

        if property_id not in context.allowed_property_ids:
            if trace is not None:
                trace.record(
                    correlation_id=context.correlation_id,
                    layer="authorization",
                    operation="authorize_property",
                    status="denied",
                    duration_ms=(perf_counter() - started) * 1000,
                    organization_id=context.organization_id,
                    property_id=context.active_property_id,
                    unit_id=context.active_unit_id,
                    error_code="AUTHORIZATION_DENIED",
                )
            raise AuthorizationDenied()

        if requested_unit_id is not None:
            unit_id = requested_unit_id
        elif property_id == context.active_property_id:
            unit_id = context.active_unit_id
        else:
            candidates = [
                item.unit_id
                for item in context.allowed_units
                if item.property_id == property_id
            ]
            unit_id = candidates[0] if len(candidates) == 1 else ""

        if UnitAssignment(property_id=property_id, unit_id=unit_id or "missing") not in context.allowed_units:
            if trace is not None:
                trace.record(
                    correlation_id=context.correlation_id,
                    layer="authorization",
                    operation="authorize_unit",
                    status="denied",
                    duration_ms=(perf_counter() - started) * 1000,
                    organization_id=context.organization_id,
                    property_id=context.active_property_id,
                    unit_id=context.active_unit_id,
                    error_code="AUTHORIZATION_DENIED",
                )
            raise AuthorizationDenied()

        scope = TenantScope(
            organization_id=context.organization_id,
            user_id=context.user_id,
            session_id=context.session_id,
            property_id=property_id,
            unit_id=unit_id,
            role=context.role,
            correlation_id=context.correlation_id,
        )
        if trace is not None:
            trace.record(
                correlation_id=scope.correlation_id,
                layer="authorization",
                operation="authorize_property",
                status="success",
                duration_ms=(perf_counter() - started) * 1000,
                organization_id=scope.organization_id,
                property_id=scope.property_id,
                unit_id=scope.unit_id,
            )
        return scope
