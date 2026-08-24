from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from propertyops_mentor.ui.evaluation import (
    EvaluationArtifactError,
    load_evaluation_dashboard,
)


REPOSITORY_ROOT = Path(__file__).parents[1]
ARTIFACT_PATH = (
    REPOSITORY_ROOT
    / "output/evaluation/top-k-5/rag-evaluation-ui-summary.json"
)


def test_checked_in_evaluation_artifact_is_release_gate_ready() -> None:
    artifact = load_evaluation_dashboard(ARTIFACT_PATH)

    assert artifact.release_gate_passed is True
    assert artifact.top_k == 5
    assert [item.mode for item in artifact.summaries] == [
        "dense",
        "sparse",
        "hybrid",
    ]
    assert all(item.mean_recall_at_k == 1.0 for item in artifact.summaries)
    assert artifact.security_violation_count == 0
    assert artifact.passed_system_cases == 7
    assert artifact.system_summary.cases == 8
    assert artifact.system_summary.status_accuracy == 0.875
    assert len(artifact.failed_system_cases) == 1


@pytest.mark.parametrize("content", ["not-json", "{}"])
def test_invalid_evaluation_artifact_fails_with_controlled_error(
    tmp_path: Path, content: str
) -> None:
    artifact_path = tmp_path / "evaluation.json"
    artifact_path.write_text(content, encoding="utf-8")

    with pytest.raises(EvaluationArtifactError):
        load_evaluation_dashboard(artifact_path)


def test_missing_evaluation_artifact_fails_with_controlled_error(
    tmp_path: Path,
) -> None:
    with pytest.raises(EvaluationArtifactError):
        load_evaluation_dashboard(tmp_path / "missing.json")


def test_evaluation_screen_renders_offline_measured_results() -> None:
    app = AppTest.from_file(str(REPOSITORY_ROOT / "app.py")).run(timeout=15)

    app.radio[0].set_value("Evaluation").run(timeout=15)

    assert not app.exception
    rendered = "\n".join(item.value for item in app.markdown)
    assert "Release evidence, without hiding the limitation" in rendered
    assert "Security release gate" in rendered
    assert "Verifier protocol reliability needs a fallback" in rendered
    assert "How each measurement should be read" in rendered
    assert "Hard gate: every result must remain inside" in rendered
    assert "preferences can shape presentation" in rendered
    assert len(app.selectbox) == 0
