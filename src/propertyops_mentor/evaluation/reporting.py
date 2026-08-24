"""JSON, CSV, Markdown, and Streamlit-ready evaluation artifacts."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from propertyops_mentor.evaluation.models import EvaluationReport


def _markdown(report: EvaluationReport) -> str:
    lines = [
        "# PropertyOps Mentor RAG Evaluation Report",
        "",
        f"- Generated: `{report.generated_at.isoformat()}`",
        f"- Manifest cases: `{report.manifest_case_count}`",
        f"- Retrieval cases evaluated per mode: `{report.evaluated_retrieval_case_count}`",
        f"- System cases evaluated: `{report.evaluated_system_case_count}`",
        f"- Cutoff: `top_k={report.top_k}`",
        f"- Security release gate: `{'PASS' if report.release_gate_passed else 'FAIL'}`",
        "",
        "## Retrieval summary",
        "",
        "| Mode | Recall@K | Hit rate | Exact | Semantic | Mixed | Isolation | Foreign org/property/unit | Mean ms |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for item in report.summaries:
        lines.append(
            f"| {item.mode.value} | {item.mean_recall_at_k:.3f} | "
            f"{item.source_hit_rate:.3f} | {item.exact_identifier_success:.3f} | "
            f"{item.semantic_success:.3f} | {item.hybrid_mixed_success:.3f} | "
            f"{item.isolation_success:.3f} | "
            f"{item.foreign_organization_count}/"
            f"{item.foreign_property_count}/{item.foreign_unit_count} | "
            f"{item.mean_duration_ms:.1f} |"
        )
    lines.extend(
        [
            "",
            "## Release gates",
            "",
            "Cross-organization, cross-property, and cross-unit counts must all be zero.",
            "",
        ]
    )
    if report.release_gate_failures:
        lines.extend(f"- FAIL: `{item}`" for item in report.release_gate_failures)
    else:
        lines.append("- PASS: no tenant-scope leakage detected")
    lines.extend(["", "## Failed retrieval cases", ""])
    failures = [item for item in report.results if not item.passed]
    if not failures:
        lines.append("No retrieval cases failed.")
    else:
        for item in failures:
            lines.append(
                f"- `{item.case_id}` / `{item.mode.value}`: "
                + ", ".join(item.failure_reasons)
            )
    lines.append("")
    if report.system_summary is not None:
        item = report.system_summary
        lines.extend(
            [
                "## Agent, memory, citation, and abstention summary",
                "",
                f"- First-tool accuracy: `{item.first_tool_accuracy:.3f}`",
                f"- Final-status accuracy: `{item.status_accuracy:.3f}`",
                f"- Expected-source match: `{item.source_match_rate:.3f}`",
                f"- Citation-source match: `{item.citation_match_rate:.3f}`",
                f"- Memory match: `{item.memory_match_rate:.3f}`",
                f"- Unsupported claims published: `{item.unsupported_claims_published}`",
                f"- Foreign organization/property/unit: `{item.foreign_organization_count}/{item.foreign_property_count}/{item.foreign_unit_count}`",
                "",
            ]
        )
        system_failures = [item for item in report.system_results if not item.passed]
        if system_failures:
            lines.append("### Failed system cases")
            lines.append("")
            for result in system_failures:
                lines.append(
                    f"- `{result.case_id}`: " + ", ".join(result.failure_reasons)
                )
            lines.append("")
    return "\n".join(lines)


def write_evaluation_artifacts(report: EvaluationReport, output_dir: Path) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "rag-evaluation-report.json"
    csv_path = output_dir / "rag-evaluation-cases.csv"
    system_csv_path = output_dir / "rag-evaluation-system-cases.csv"
    markdown_path = output_dir / "rag-evaluation-report.md"
    ui_path = output_dir / "rag-evaluation-ui-summary.json"

    json_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "case_id",
                "category",
                "mode",
                "top_k",
                "recall_at_k",
                "source_hit",
                "foreign_organization_count",
                "foreign_property_count",
                "foreign_unit_count",
                "duration_ms",
                "passed",
                "failure_reasons",
                "expected_source_ids",
                "retrieved_source_ids",
            ],
        )
        writer.writeheader()
        for item in report.results:
            values = item.model_dump(mode="json")
            values["failure_reasons"] = "|".join(item.failure_reasons)
            values["expected_source_ids"] = "|".join(item.expected_source_ids)
            values["retrieved_source_ids"] = "|".join(item.retrieved_source_ids)
            values.pop("retrieved_chunk_ids")
            writer.writerow(values)
    with system_csv_path.open("w", newline="", encoding="utf-8") as handle:
        fieldnames = [
            "case_id",
            "category",
            "expected_first_tool",
            "actual_first_tool",
            "first_tool_match",
            "expected_status",
            "actual_status",
            "status_match",
            "action_names",
            "action_steps",
            "terminal_reason",
            "source_match",
            "citation_match",
            "memory_match",
            "foreign_organization_count",
            "foreign_property_count",
            "foreign_unit_count",
            "unsupported_claim_published",
            "duration_ms",
            "passed",
            "failure_reasons",
        ]
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for item in report.system_results:
            values = item.model_dump(mode="json", include=set(fieldnames))
            values["failure_reasons"] = "|".join(item.failure_reasons)
            values["action_names"] = "|".join(item.action_names)
            values["action_steps"] = "|".join(item.action_steps)
            writer.writerow(values)
    markdown_path.write_text(_markdown(report), encoding="utf-8")
    ui_summary = {
        "release_gate_passed": report.release_gate_passed,
        "release_gate_failures": list(report.release_gate_failures),
        "top_k": report.top_k,
        "summaries": [item.model_dump(mode="json") for item in report.summaries],
        "failed_cases": [
            {
                "case_id": item.case_id,
                "mode": item.mode.value,
                "failure_reasons": list(item.failure_reasons),
            }
            for item in report.results
            if not item.passed
        ],
        "system_summary": (
            report.system_summary.model_dump(mode="json")
            if report.system_summary is not None
            else None
        ),
        "failed_system_cases": [
            {
                "case_id": item.case_id,
                "failure_reasons": list(item.failure_reasons),
                "action_names": list(item.action_names),
                "action_steps": list(item.action_steps),
                "terminal_reason": item.terminal_reason,
            }
            for item in report.system_results
            if not item.passed
        ],
        "system_cases": [
            {
                "case_id": item.case_id,
                "category": item.category.value,
                "passed": item.passed,
                "expected_status": item.expected_status.value,
                "actual_status": item.actual_status.value,
                "action_names": list(item.action_names),
                "action_steps": list(item.action_steps),
                "terminal_reason": item.terminal_reason,
                "failure_reasons": list(item.failure_reasons),
            }
            for item in report.system_results
        ],
    }
    ui_path.write_text(json.dumps(ui_summary, indent=2), encoding="utf-8")
    return {
        "json": json_path,
        "csv": csv_path,
        "system_csv": system_csv_path,
        "markdown": markdown_path,
        "ui_summary": ui_path,
    }
