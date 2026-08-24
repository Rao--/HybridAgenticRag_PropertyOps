"""Measured RAG evaluation contracts and report generation."""

from propertyops_mentor.evaluation.corpus import build_evaluation_chunks
from propertyops_mentor.evaluation.models import (
    EvaluationCase,
    EvaluationCategory,
    EvaluationManifest,
    EvaluationReport,
    ExpectedStatus,
    RetrievalCaseResult,
    RetrievalModeSummary,
    SystemCaseObservation,
    load_evaluation_manifest,
)
from propertyops_mentor.evaluation.reporting import write_evaluation_artifacts
from propertyops_mentor.evaluation.runner import RagEvaluationRunner
from propertyops_mentor.evaluation.system_runner import add_system_evaluation

__all__ = [
    "EvaluationCase",
    "EvaluationCategory",
    "EvaluationManifest",
    "EvaluationReport",
    "ExpectedStatus",
    "RagEvaluationRunner",
    "RetrievalCaseResult",
    "RetrievalModeSummary",
    "SystemCaseObservation",
    "add_system_evaluation",
    "build_evaluation_chunks",
    "load_evaluation_manifest",
    "write_evaluation_artifacts",
]
