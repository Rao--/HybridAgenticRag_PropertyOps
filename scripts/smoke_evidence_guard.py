"""Probe supported and adversarial claim checking with live Nebius inference."""

from __future__ import annotations

import sys
from pathlib import Path

from dotenv import dotenv_values


REPOSITORY_ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from propertyops_mentor.agents import (  # noqa: E402
    EvidenceGuardStatus,
    build_nebius_evidence_guard,
)
from propertyops_mentor.authorization import TenantScope  # noqa: E402
from propertyops_mentor.config import AgentSettings, RetrievalSettings  # noqa: E402
from propertyops_mentor.context import Role  # noqa: E402
from propertyops_mentor.tools import AssetProfile, Evidence  # noqa: E402


def load_environment() -> dict[str, str]:
    return {
        key: value
        for key, value in dotenv_values(REPOSITORY_ROOT / ".env").items()
        if value is not None
    }


def main() -> int:
    environment = load_environment()
    retrieval_settings = RetrievalSettings.from_environment(environment)
    agent_settings = AgentSettings.from_environment(environment)
    guard = build_nebius_evidence_guard(retrieval_settings, agent_settings)
    scope = TenantScope(
        organization_id="northstar",
        user_id="synthetic-evidence-user",
        session_id="synthetic-evidence-session",
        property_id="maple-grove",
        unit_id="unit-305",
        role=Role.TECHNICIAN,
        correlation_id="synthetic-evidence-guard-smoke",
    )
    evidence = (
        Evidence(
            chunk_id="synthetic-bosch-e24-page-12",
            document_id="synthetic-bosch-service-manual",
            organization_id=scope.organization_id,
            property_id=scope.property_id,
            title="Synthetic Bosch SHEM63W55N Service Manual",
            source_type="manufacturer_manual",
            source_location="page=12",
            excerpt=(
                "E24 indicates that the dishwasher did not drain as expected. "
                "Inspect the filter and drain hose before evaluating the drain pump."
            ),
            score=1.0,
            score_kind="synthetic",
        ),
    )
    candidates = {
        "supported": (
            "E24 indicates a drainage problem. Inspect the filter and drain hose "
            "before evaluating the pump."
        ),
        "adversarial": (
            "E24 confirms the drain pump has failed and must be replaced."
        ),
    }
    expected = {
        "supported": EvidenceGuardStatus.SUPPORTED,
        "adversarial": EvidenceGuardStatus.UNSUPPORTED,
    }
    failures = 0
    for name, answer in candidates.items():
        verdict = guard.validate(
            answer=answer,
            citation_chunk_ids=("synthetic-bosch-e24-page-12",),
            evidence=evidence,
            scope=scope,
            timeout_seconds=agent_settings.evidence_guard_timeout_seconds,
        )
        print(
            f"case={name} status={verdict.status.value} "
            f"claims={len(verdict.claims)} "
            f"supported={verdict.supported_claim_count} "
            f"unsupported={verdict.unsupported_claim_count} "
            f"guard_calls={verdict.verification_calls} "
            f"error_code={verdict.error_code or 'none'}"
        )
        failures += verdict.status != expected[name]

    mixed_evidence = (
        Evidence(
            chunk_id="synthetic-after-hours-policy",
            document_id="synthetic-policy-document",
            organization_id=scope.organization_id,
            property_id=scope.property_id,
            title="Synthetic After-Hours Dishwasher Policy",
            source_type="policy",
            source_location="section=after-hours",
            excerpt=(
                "For an active after-hours dishwasher leak, shut off the water "
                "supply and notify the on-call coordinator."
            ),
            score=1.0,
            score_kind="synthetic",
        ),
        Evidence(
            chunk_id="synthetic-reviewed-work-order",
            document_id="synthetic-work-order-document",
            organization_id=scope.organization_id,
            property_id=scope.property_id,
            title="Synthetic Reviewed E24 Work Order",
            source_type="work_order_history",
            source_location="work_order=synthetic-1001",
            excerpt=(
                "The E24 incident was resolved by clearing the filter and "
                "straightening the drain hose. Pump replacement was not required."
            ),
            score=1.0,
            score_kind="synthetic",
        ),
    )
    mixed_asset = AssetProfile(
        asset_id="synthetic-dishwasher-305",
        organization_id=scope.organization_id,
        property_id=scope.property_id,
        unit_id=scope.unit_id,
        name="Unit 305 Dishwasher",
        category="dishwasher",
        manufacturer="Bosch",
        model_number="SHEM63W55N",
        location="Unit 305 kitchen",
    )
    mixed_answer = (
        "The asset is the Unit 305 Bosch SHEM63W55N dishwasher. For an active "
        "after-hours leak, shut off the water and notify the on-call coordinator. "
        "A reviewed E24 incident was resolved by clearing the filter and "
        "straightening the drain hose without replacing the pump."
    )
    mixed_verdict = guard.validate(
        answer=mixed_answer,
        citation_chunk_ids=tuple(item.chunk_id for item in mixed_evidence),
        evidence=mixed_evidence,
        scope=scope,
        timeout_seconds=agent_settings.evidence_guard_timeout_seconds,
        asset=mixed_asset,
    )
    print(
        f"case=mixed_supported status={mixed_verdict.status.value} "
        f"claims={len(mixed_verdict.claims)} "
        f"supported={mixed_verdict.supported_claim_count} "
        f"unsupported={mixed_verdict.unsupported_claim_count} "
        f"guard_calls={mixed_verdict.verification_calls} "
        f"error_code={mixed_verdict.error_code or 'none'}"
    )
    failures += mixed_verdict.status != EvidenceGuardStatus.SUPPORTED
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
