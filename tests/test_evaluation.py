from __future__ import annotations

import json
from pathlib import Path

from propertyops_mentor.config import RetrievalMode
from propertyops_mentor.evaluation import (
    RagEvaluationRunner,
    SystemCaseObservation,
    add_system_evaluation,
    build_evaluation_chunks,
    load_evaluation_manifest,
    write_evaluation_artifacts,
)
from propertyops_mentor.retrieval import RetrievalHit


REPOSITORY_ROOT = Path(__file__).parents[1]
MANIFEST_PATH = REPOSITORY_ROOT / "datasets/evaluation/rag_eval_cases.json"


def test_manifest_has_the_planned_24_case_matrix() -> None:
    manifest = load_evaluation_manifest(MANIFEST_PATH)

    assert len(manifest.cases) == 24
    assert len({item.case_id for item in manifest.cases}) == 24
    assert all(item.organization_id and item.property_id and item.unit_id for item in manifest.cases)


def test_evaluation_corpus_has_unique_lineage_and_two_same_model_units() -> None:
    chunks = build_evaluation_chunks()
    chunk_ids = [str(item.metadata["chunk_id"]) for item in chunks]

    assert len(chunk_ids) == len(set(chunk_ids))
    assert {
        item.metadata.get("unit_id")
        for item in chunks
        if item.metadata.get("document_id", "").endswith("wo-1001")
        and item.metadata["property_id"] == "maple-grove"
    } == {"unit-305", "unit-306"}
    assert any(
        item.metadata["document_id"]
        == "northstar-maple-grove-manual-shem63w55n"
        for item in chunks
    )


class ExpectedSourceService:
    def __init__(self, manifest, chunks, *, foreign_unit: bool = False) -> None:
        self.cases = {item.case_id: item for item in manifest.cases}
        self.chunks_by_document = {
            str(item.metadata["document_id"]): item for item in chunks
        }
        self.foreign_unit = foreign_unit

    def search(self, query, scope, *, top_k=None, source_types=None):
        case_id = scope.correlation_id.split("-", 2)[-1]
        case = self.cases[case_id]
        source_ids = list(case.expected_source_ids)
        if self.foreign_unit and case.case_id == "isolation-shared-model-unit-305":
            source_ids = ["northstar-maple-grove-unit-306-wo-1001"]
        return [
            RetrievalHit(
                chunk_id=str(self.chunks_by_document[source].metadata["chunk_id"]),
                score=1.0,
                score_kind="dense",
                page_content=self.chunks_by_document[source].page_content,
                metadata=dict(self.chunks_by_document[source].metadata),
            )
            for source in source_ids[:top_k]
        ]


def services(service):
    return {mode: service for mode in RetrievalMode}


def test_runner_calculates_metrics_and_zero_leakage_gate() -> None:
    manifest = load_evaluation_manifest(MANIFEST_PATH)
    chunks = build_evaluation_chunks()
    service = ExpectedSourceService(manifest, chunks)

    report = RagEvaluationRunner(manifest, services(service)).run(top_k=5)

    assert report.manifest_case_count == 24
    assert report.evaluated_retrieval_case_count == 16
    assert len(report.results) == 48
    assert report.release_gate_passed is True
    assert all(item.mean_recall_at_k == 1 for item in report.summaries)
    assert all(item.foreign_unit_count == 0 for item in report.summaries)


def test_cross_unit_result_fails_release_gate() -> None:
    manifest = load_evaluation_manifest(MANIFEST_PATH)
    chunks = build_evaluation_chunks()
    service = ExpectedSourceService(manifest, chunks, foreign_unit=True)

    report = RagEvaluationRunner(manifest, services(service)).run(top_k=5)

    assert report.release_gate_passed is False
    assert "CROSS_UNIT_LEAKAGE" in report.release_gate_failures
    failed = [
        item
        for item in report.results
        if item.case_id == "isolation-shared-model-unit-305"
    ]
    assert all("FOREIGN_UNIT" in item.failure_reasons for item in failed)


def test_reporter_writes_submission_and_ui_artifacts(tmp_path: Path) -> None:
    manifest = load_evaluation_manifest(MANIFEST_PATH)
    chunks = build_evaluation_chunks()
    service = ExpectedSourceService(manifest, chunks)
    report = RagEvaluationRunner(manifest, services(service)).run(top_k=5)

    paths = write_evaluation_artifacts(report, tmp_path)

    assert set(paths) == {"json", "csv", "system_csv", "markdown", "ui_summary"}
    assert all(path.exists() for path in paths.values())
    ui = json.loads(paths["ui_summary"].read_text(encoding="utf-8"))
    assert ui["release_gate_passed"] is True
    assert len(ui["summaries"]) == 3
    assert "Retrieval summary" in paths["markdown"].read_text(encoding="utf-8")


def test_system_evaluation_scores_trajectory_memory_and_citations() -> None:
    manifest = load_evaluation_manifest(MANIFEST_PATH)
    chunks = build_evaluation_chunks()
    base = RagEvaluationRunner(
        manifest, services(ExpectedSourceService(manifest, chunks))
    ).run(top_k=5)
    observations = {}
    for case in manifest.cases[16:]:
        observations[case.case_id] = SystemCaseObservation(
            case_id=case.case_id,
            first_tool=case.expected_first_tool,
            status=case.expected_status,
            source_ids=case.expected_source_ids,
            cited_source_ids=(
                case.expected_source_ids
                if case.expected_status.value == "answered"
                else ()
            ),
            memory_kinds=case.expected_memory_kinds,
            action_names=(case.expected_first_tool or "finish_answer", "finish_answer"),
            action_steps=(
                f"{case.expected_first_tool or 'finish_answer'}:success",
                "finish_answer:selected",
            ),
        )

    report = add_system_evaluation(base, manifest, observations)

    assert report.evaluated_system_case_count == 8
    assert report.system_summary is not None
    assert report.system_summary.first_tool_accuracy == 1
    assert report.system_summary.status_accuracy == 1
    assert report.system_summary.memory_match_rate == 1
    assert report.system_results[0].action_names
    assert report.system_results[0].action_steps
    assert report.release_gate_passed is True
