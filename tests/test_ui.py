from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from propertyops_mentor.agents.models import (
    AgentActionRecord,
    AgentOutcome,
    AgentResult,
)

from propertyops_mentor.authorization import AuthorizationDenied, TenantGuard
from propertyops_mentor.tools import Evidence
from propertyops_mentor.ui.service import (
    DEFAULT_DEMO_ASSIGNMENT_KEY,
    build_demo_assignments,
    build_demo_request_context,
    build_operations_context,
    build_response_view,
)


REPOSITORY_ROOT = Path(__file__).parents[1]


def test_screen_context_comes_from_locked_demo_identity() -> None:
    request = build_demo_request_context("ui-test-context")
    scope = TenantGuard.authorize_property(request)
    view = build_operations_context()

    assert scope.organization_id == "northstar"
    assert scope.property_id == "maple-grove"
    assert scope.unit_id == "unit-305"
    assert view.property_name == "Maple Grove Apartments"
    assert view.unit_label == "Unit 305"
    assert view.model_number == "SHEM63W55N"


def test_demo_assignments_are_an_explicit_northstar_allowlist() -> None:
    assignments = build_demo_assignments()

    assert [item.key for item in assignments] == [
        "maple-grove:unit-305",
        "maple-grove:unit-306",
        "river-bend:unit-210",
    ]
    assert {item.organization_id for item in assignments} == {"northstar"}
    assert DEFAULT_DEMO_ASSIGNMENT_KEY == assignments[0].key


@pytest.mark.parametrize(
    ("assignment_key", "property_id", "unit_id", "model_number"),
    [
        ("maple-grove:unit-305", "maple-grove", "unit-305", "SHEM63W55N"),
        ("maple-grove:unit-306", "maple-grove", "unit-306", "SHEM63W55N"),
        ("river-bend:unit-210", "river-bend", "unit-210", "WDT750SAKZ"),
    ],
)
def test_each_demo_assignment_rebuilds_scope_asset_and_session(
    assignment_key: str,
    property_id: str,
    unit_id: str,
    model_number: str,
) -> None:
    request = build_demo_request_context("ui-switch-test", assignment_key)
    scope = TenantGuard.authorize_property(request)
    view = build_operations_context(assignment_key)

    assert scope.organization_id == "northstar"
    assert scope.property_id == property_id
    assert scope.unit_id == unit_id
    assert request.session_id == f"propertyops-ui-{property_id}-{unit_id}"
    assert view.model_number == model_number
    assert unit_id.removeprefix("unit-") in view.unit_label


def test_unknown_demo_assignment_fails_before_context_creation() -> None:
    with pytest.raises(AuthorizationDenied):
        build_demo_request_context(
            "ui-invalid-switch", "urbannest:unit-112"
        )


def test_agent_result_becomes_safe_cited_ui_view() -> None:
    scope = TenantGuard.authorize_property(
        build_demo_request_context("ui-test-response")
    )
    cited = Evidence(
        chunk_id="manual-e24-1",
        document_id="northstar-maple-grove-manual-shem63w55n",
        organization_id="northstar",
        property_id="maple-grove",
        title="Bosch SHEM63W55N service manual",
        source_type="manufacturer_manual",
        source_location="section=troubleshooting",
        excerpt="E24 indicates the dishwasher did not drain as expected.",
        score=1.0,
        score_kind="hybrid_rrf",
    )
    result = AgentResult(
        correlation_id=scope.correlation_id,
        outcome=AgentOutcome.ANSWERED,
        answer="E24 means the dishwasher did not drain as expected.",
        citation_chunk_ids=(cited.chunk_id,),
        evidence=(cited,),
        steps_used=2,
        tool_calls_used=1,
        evidence_guard_calls_used=1,
        action_history=(
            AgentActionRecord(
                step=1,
                action_name="search_property_knowledge",
                status="success",
            ),
            AgentActionRecord(
                step=2,
                action_name="finish_answer",
                status="selected",
            ),
        ),
    )

    view = build_response_view(result, scope, 321.0)

    assert view.outcome == "answered"
    assert view.scope_protected is True
    assert view.evidence_verified is True
    assert [item.chunk_id for item in view.citations] == ["manual-e24-1"]
    assert [item.label for item in view.stages] == [
        "Scope verified",
        "Knowledge retrieved",
        "Evidence verified",
    ]


def test_foreign_evidence_is_visible_only_as_failed_scope_protection() -> None:
    scope = TenantGuard.authorize_property(
        build_demo_request_context("ui-test-foreign")
    )
    foreign = Evidence(
        chunk_id="foreign-1",
        document_id="foreign-document",
        organization_id="urbannest",
        property_id="cedar-court",
        title="Foreign source",
        source_type="policy",
        source_location="page=1",
        excerpt="Foreign content must never be rendered.",
        score=1.0,
        score_kind="dense",
    )
    result = AgentResult(
        correlation_id=scope.correlation_id,
        outcome=AgentOutcome.ABSTAIN,
        evidence=(foreign,),
        steps_used=1,
        tool_calls_used=1,
        evidence_guard_calls_used=0,
    )

    view = build_response_view(result, scope, 10.0)

    assert view.scope_protected is False
    assert view.citations == ()
    assert "Foreign content" not in view.answer


def test_operations_screen_renders_without_initializing_live_services() -> None:
    app = AppTest.from_file(str(REPOSITORY_ROOT / "app.py")).run(timeout=15)

    assert not app.exception
    assert {item.label for item in app.button} >= {
        "What does E24 indicate?",
        "Show after-hours policy",
        "Review prior incidents",
        "Start a new conversation",
    }
    assert app.text_input[0].placeholder == "Ask about this assigned unit…"
    assert len(app.selectbox) == 1


def test_operations_screen_keeps_chat_in_a_rounded_scrollable_viewport() -> None:
    app_source = (REPOSITORY_ROOT / "app.py").read_text(encoding="utf-8")
    styles = (
        REPOSITORY_ROOT
        / "src/propertyops_mentor/ui/styles.py"
    ).read_text(encoding="utf-8")

    assert 'st.container(key="chat_scroll", height=360, border=False)' in app_source
    assert ".st-key-chat_scroll" in styles
    assert "border-radius: 22px" in styles
    assert "scrollbar-width: thin" in styles


def test_context_rail_footer_stays_in_normal_flow() -> None:
    styles = (
        REPOSITORY_ROOT
        / "src/propertyops_mentor/ui/styles.py"
    ).read_text(encoding="utf-8")
    context_rail_rule = styles.split(".context-rail {", 1)[1].split("}", 1)[0]
    rail_footer_rule = styles.split(".rail-footer {", 1)[1].split("}", 1)[0]

    assert "display: flex" in context_rail_rule
    assert "flex-direction: column" in context_rail_rule
    assert "position: relative" in rail_footer_rule
    assert "position: absolute" not in rail_footer_rule
    assert "margin-top: auto" in rail_footer_rule


def test_question_form_clears_after_each_submission() -> None:
    app_source = (REPOSITORY_ROOT / "app.py").read_text(encoding="utf-8")

    assert (
        'st.form("ask_form", border=False, clear_on_submit=True)'
        in app_source
    )


def test_assignment_change_clears_chat_and_pending_question_state() -> None:
    app_source = (REPOSITORY_ROOT / "app.py").read_text(encoding="utf-8")

    assert "def change_demo_assignment()" in app_source
    assert "st.session_state.messages = []" in app_source
    assert 'st.session_state.operational_question = ""' in app_source
