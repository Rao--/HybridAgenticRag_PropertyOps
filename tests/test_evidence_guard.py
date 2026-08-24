from __future__ import annotations

import json
import time
from types import SimpleNamespace

from propertyops_mentor.agents import (
    ClaimEvidenceGuard,
    ClaimSupportStatus,
    ClaimVerdict,
    EvidenceGuardStatus,
    NebiusClaimSupportVerifier,
    SemanticSupportAssessment,
)
from propertyops_mentor.authorization import TenantScope
from propertyops_mentor.context import Role
from propertyops_mentor.tools import AssetProfile, Evidence


def scope() -> TenantScope:
    return TenantScope(
        organization_id="northstar",
        user_id="technician-17",
        session_id="evidence-guard-session",
        property_id="maple-grove",
        unit_id="unit-305",
        role=Role.TECHNICIAN,
        correlation_id="evidence-guard-test",
    )


def manual_evidence(
    *,
    organization_id: str = "northstar",
    property_id: str = "maple-grove",
) -> Evidence:
    return Evidence(
        chunk_id="bosch-e24-page-12",
        document_id="bosch-service-manual",
        organization_id=organization_id,
        property_id=property_id,
        title="Bosch SHEM63W55N Service Manual",
        source_type="manufacturer_manual",
        source_location="page=12",
        excerpt=(
            "E24 indicates that the dishwasher did not drain as expected. "
            "Inspect the filter and drain hose before evaluating the drain pump."
        ),
        score=0.95,
        score_kind="hybrid_rrf",
    )


def asset_profile(*, organization_id: str = "northstar") -> AssetProfile:
    return AssetProfile(
        asset_id="northstar-maple-grove-dishwasher-305",
        organization_id=organization_id,
        property_id="maple-grove",
        unit_id="unit-305",
        name="Unit 305 Dishwasher",
        category="dishwasher",
        manufacturer="Bosch",
        model_number="SHEM63W55N",
        location="Unit 305 kitchen",
    )


class ScriptedVerifier:
    def __init__(self, assessment: SemanticSupportAssessment) -> None:
        self.assessment = assessment
        self.calls = 0

    def verify(self, answer, evidence, asset):
        self.calls += 1
        return self.assessment


class DelayedVerifier:
    def verify(self, answer, evidence, asset):
        time.sleep(0.05)
        return SemanticSupportAssessment(
            claims=(
                ClaimVerdict(
                    claim="E24 indicates a drainage problem.",
                    status=ClaimSupportStatus.SUPPORTED,
                    supporting_source_ids=("bosch-e24-page-12",),
                ),
            )
        )


def assessment(status: ClaimSupportStatus) -> SemanticSupportAssessment:
    return SemanticSupportAssessment(
        claims=(
            ClaimVerdict(
                claim=(
                    "E24 indicates a drainage problem."
                    if status == ClaimSupportStatus.SUPPORTED
                    else "The drain pump has failed and must be replaced."
                ),
                status=status,
                supporting_source_ids=("bosch-e24-page-12",),
            ),
        )
    )


def validate(guard: ClaimEvidenceGuard, answer: str):
    return guard.validate(
        answer=answer,
        citation_chunk_ids=("bosch-e24-page-12",),
        evidence=(manual_evidence(),),
        scope=scope(),
        timeout_seconds=0.5,
    )


def test_supported_claim_passes_with_one_batched_verifier_call() -> None:
    verifier = ScriptedVerifier(assessment(ClaimSupportStatus.SUPPORTED))

    verdict = validate(
        ClaimEvidenceGuard(verifier),
        "E24 indicates a drainage problem. Inspect the filter and hose first.",
    )

    assert verdict.status == EvidenceGuardStatus.SUPPORTED
    assert verdict.supported_claim_count == 1
    assert verdict.unsupported_claim_count == 0
    assert verdict.verification_calls == 1
    assert verifier.calls == 1


def test_structured_asset_only_answer_can_pass_without_document_citation() -> None:
    verifier = ScriptedVerifier(
        SemanticSupportAssessment(
            claims=(
                ClaimVerdict(
                    claim="The assigned dishwasher model is SHEM63W55N.",
                    status=ClaimSupportStatus.SUPPORTED,
                    supporting_source_ids=(
                        "asset:northstar-maple-grove-dishwasher-305",
                    ),
                ),
            )
        )
    )

    verdict = ClaimEvidenceGuard(verifier).validate(
        answer="The assigned dishwasher model is SHEM63W55N.",
        citation_chunk_ids=(),
        evidence=(),
        scope=scope(),
        timeout_seconds=0.5,
        asset=asset_profile(),
    )

    assert verdict.status == EvidenceGuardStatus.SUPPORTED
    assert verdict.validated_citation_ids == ()
    assert verifier.calls == 1


def test_valid_citation_does_not_rescue_unsupported_replacement_claim() -> None:
    verdict = validate(
        ClaimEvidenceGuard(
            ScriptedVerifier(assessment(ClaimSupportStatus.UNSUPPORTED))
        ),
        "E24 confirms the pump failed and must be replaced.",
    )

    assert verdict.status == EvidenceGuardStatus.UNSUPPORTED
    assert verdict.error_code == "UNSUPPORTED_CLAIMS"
    assert verdict.unsupported_claim_count == 1


def test_negation_or_conditional_ambiguity_fails_closed_as_uncertain() -> None:
    verdict = validate(
        ClaimEvidenceGuard(
            ScriptedVerifier(assessment(ClaimSupportStatus.UNCERTAIN))
        ),
        "Replace the pump.",
    )

    assert verdict.status == EvidenceGuardStatus.UNSUPPORTED
    assert verdict.error_code == "UNSUPPORTED_CLAIMS"


def test_unsupported_claim_may_omit_support_because_it_cannot_publish() -> None:
    verifier = ScriptedVerifier(
        SemanticSupportAssessment(
            claims=(
                ClaimVerdict(
                    claim="The pump must be replaced.",
                    status=ClaimSupportStatus.UNSUPPORTED,
                    supporting_source_ids=(),
                ),
            )
        )
    )

    verdict = validate(
        ClaimEvidenceGuard(verifier), "The pump must be replaced."
    )

    assert verdict.status == EvidenceGuardStatus.UNSUPPORTED
    assert verdict.error_code == "UNSUPPORTED_CLAIMS"


def test_unknown_citation_is_rejected_before_semantic_call() -> None:
    verifier = ScriptedVerifier(assessment(ClaimSupportStatus.SUPPORTED))

    verdict = ClaimEvidenceGuard(verifier).validate(
        answer="Invented answer",
        citation_chunk_ids=("made-up-chunk",),
        evidence=(manual_evidence(),),
        scope=scope(),
        timeout_seconds=0.5,
    )

    assert verdict.status == EvidenceGuardStatus.UNSUPPORTED
    assert verdict.error_code == "INVALID_CITATION_REFERENCE"
    assert verdict.verification_calls == 0
    assert verifier.calls == 0


def test_foreign_evidence_fails_before_semantic_call() -> None:
    verifier = ScriptedVerifier(assessment(ClaimSupportStatus.SUPPORTED))

    verdict = ClaimEvidenceGuard(verifier).validate(
        answer="Unsafe answer",
        citation_chunk_ids=("bosch-e24-page-12",),
        evidence=(manual_evidence(organization_id="urbannest"),),
        scope=scope(),
        timeout_seconds=0.5,
    )

    assert verdict.status == EvidenceGuardStatus.FAILED
    assert verdict.error_code == "EVIDENCE_SCOPE_VIOLATION"
    assert verdict.verification_calls == 0
    assert verifier.calls == 0


def test_structured_asset_is_a_scoped_support_source_without_fake_chunk() -> None:
    verifier = ScriptedVerifier(
        SemanticSupportAssessment(
            claims=(
                ClaimVerdict(
                    claim="The asset is a Bosch SHEM63W55N dishwasher.",
                    status=ClaimSupportStatus.SUPPORTED,
                    supporting_source_ids=(
                        "asset:northstar-maple-grove-dishwasher-305",
                    ),
                ),
            )
        )
    )

    verdict = ClaimEvidenceGuard(verifier).validate(
        answer="The asset is a Bosch SHEM63W55N dishwasher.",
        citation_chunk_ids=("bosch-e24-page-12",),
        evidence=(manual_evidence(),),
        scope=scope(),
        timeout_seconds=0.5,
        asset=asset_profile(),
    )

    assert verdict.status == EvidenceGuardStatus.SUPPORTED
    assert verdict.validated_citation_ids == ("bosch-e24-page-12",)
    assert verifier.calls == 1


def test_foreign_structured_asset_fails_before_semantic_call() -> None:
    verifier = ScriptedVerifier(assessment(ClaimSupportStatus.SUPPORTED))

    verdict = ClaimEvidenceGuard(verifier).validate(
        answer="Unsafe foreign asset answer.",
        citation_chunk_ids=("bosch-e24-page-12",),
        evidence=(manual_evidence(),),
        scope=scope(),
        timeout_seconds=0.5,
        asset=asset_profile(organization_id="urbannest"),
    )

    assert verdict.status == EvidenceGuardStatus.FAILED
    assert verdict.error_code == "EVIDENCE_SCOPE_VIOLATION"
    assert verdict.verification_calls == 0
    assert verifier.calls == 0


def test_verifier_timeout_fails_closed() -> None:
    verdict = ClaimEvidenceGuard(DelayedVerifier()).validate(
        answer="E24 indicates a drainage problem.",
        citation_chunk_ids=("bosch-e24-page-12",),
        evidence=(manual_evidence(),),
        scope=scope(),
        timeout_seconds=0.01,
    )

    assert verdict.status == EvidenceGuardStatus.FAILED
    assert verdict.error_code == "EVIDENCE_GUARD_TIMEOUT"
    assert verdict.verification_calls == 1


class FakeChatModel:
    def __init__(self, response) -> None:
        self.response = response
        self.bound = self
        self.messages = None
        self.bind_arguments = {}

    def bind_tools(self, tools, **kwargs):
        self.bind_arguments = {"tools": tools, **kwargs}
        return self.bound

    def invoke(self, messages):
        self.messages = messages
        return SimpleNamespace(
            tool_calls=[
                {
                    "name": "submit_evidence_verdict",
                    "args": {
                        "verdict": self.response.model_dump(mode="json")
                    },
                    "id": "guard-call-1",
                }
            ],
            invalid_tool_calls=[],
            content="",
        )


def test_nebius_verifier_uses_one_structured_call_without_tenant_selectors() -> None:
    chat = FakeChatModel(assessment(ClaimSupportStatus.SUPPORTED))
    verifier = NebiusClaimSupportVerifier(chat)  # type: ignore[arg-type]

    result = verifier.verify(
        "E24 indicates a drainage problem.", (manual_evidence(),), None
    )

    assert result.claims[0].status == ClaimSupportStatus.SUPPORTED
    assert chat.bind_arguments["tool_choice"] == "required"
    assert chat.bind_arguments["parallel_tool_calls"] is False
    payload = json.loads(chat.messages[1].content)
    serialized = json.dumps(payload)
    assert "organization_id" not in serialized
    assert "property_id" not in serialized
    assert "northstar" not in serialized
