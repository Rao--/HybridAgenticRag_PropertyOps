import pytest
from pydantic import ValidationError

from propertyops_mentor.authorization import AuthorizationDenied, TenantGuard
from propertyops_mentor.context import RequestContext, Role
from propertyops_mentor.observability import InMemoryTraceSink, TraceRecorder


def make_context() -> RequestContext:
    return RequestContext(
        organization_id="northstar",
        user_id="technician-17",
        session_id="session-001",
        role=Role.TECHNICIAN,
        allowed_property_ids={"maple-grove", "river-bend"},
        allowed_units=[
            {"property_id": "maple-grove", "unit_id": "unit-305"},
            {"property_id": "river-bend", "unit_id": "unit-210"},
        ],
        active_property_id="maple-grove",
        active_unit_id="unit-305",
        correlation_id="request-001",
    )


def test_authorized_property_produces_server_derived_tenant_scope() -> None:
    scope = TenantGuard.authorize_property(make_context(), "river-bend")

    assert scope.organization_id == "northstar"
    assert scope.property_id == "river-bend"
    assert scope.unit_id == "unit-210"
    assert scope.role is Role.TECHNICIAN
    assert scope.correlation_id == "request-001"


def test_cross_unit_request_is_denied_without_confirming_unit_exists() -> None:
    with pytest.raises(AuthorizationDenied) as error:
        TenantGuard.authorize_property(
            make_context(),
            "maple-grove",
            requested_unit_id="unit-306",
        )

    assert str(error.value) == AuthorizationDenied.public_message


def test_active_property_is_used_when_no_property_is_requested() -> None:
    scope = TenantGuard.authorize_property(make_context())

    assert scope.property_id == "maple-grove"


def test_unauthorized_property_is_denied_without_confirming_existence() -> None:
    with pytest.raises(AuthorizationDenied) as captured:
        TenantGuard.authorize_property(make_context(), "urbannest-private-property")

    assert str(captured.value) == AuthorizationDenied.public_message
    assert "urbannest-private-property" not in str(captured.value)


def test_context_rejects_active_property_outside_authenticated_scope() -> None:
    with pytest.raises(ValidationError, match="outside the authenticated property scope"):
        RequestContext(
            organization_id="northstar",
            user_id="technician-17",
            session_id="session-002",
            role=Role.TECHNICIAN,
            allowed_property_ids={"maple-grove"},
            allowed_units=[{"property_id": "maple-grove", "unit_id": "unit-305"}],
            active_property_id="urbannest-private-property",
            active_unit_id="unit-305",
            correlation_id="request-002",
        )


def test_context_is_immutable_after_authentication() -> None:
    context = make_context()

    with pytest.raises(ValidationError, match="frozen"):
        context.organization_id = "urbannest"  # type: ignore[misc]


def test_denial_trace_does_not_record_requested_foreign_property() -> None:
    sink = InMemoryTraceSink()
    trace = TraceRecorder(sink)

    with pytest.raises(AuthorizationDenied):
        TenantGuard.authorize_property(
            make_context(),
            "urbannest-private-property",
            trace=trace,
        )

    assert len(sink.events) == 1
    assert sink.events[0].status == "denied"
    assert sink.events[0].error_code == "AUTHORIZATION_DENIED"
    assert sink.events[0].property_id == "maple-grove"
    assert "urbannest-private-property" not in sink.events[0].model_dump_json()


def test_request_context_rejects_log_forging_correlation_id() -> None:
    with pytest.raises(ValidationError, match="String should match pattern"):
        RequestContext(
            organization_id="northstar",
            user_id="technician-17",
            session_id="session-003",
            role=Role.TECHNICIAN,
            allowed_property_ids={"maple-grove"},
            allowed_units=[{"property_id": "maple-grove", "unit_id": "unit-305"}],
            active_property_id="maple-grove",
            active_unit_id="unit-305",
            correlation_id="request-001\nforged-event",
        )
