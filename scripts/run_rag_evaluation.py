"""Run dense, sparse, and hybrid RAG evaluation and save UI-ready reports."""

from __future__ import annotations

import sys
from pathlib import Path

from dotenv import dotenv_values


REPOSITORY_ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT / "src"))

from pinecone import Pinecone  # noqa: E402

from propertyops_mentor.config import (  # noqa: E402
    RetrievalMode,
    RetrievalSettings,
    SearchSettings,
)
from propertyops_mentor.evaluation import (  # noqa: E402
    RagEvaluationRunner,
    build_evaluation_chunks,
    load_evaluation_manifest,
    write_evaluation_artifacts,
)
from propertyops_mentor.retrieval import (  # noqa: E402
    ConfiguredRetrievalService,
    PineconeTenantStore,
    TenantBM25Store,
    build_nebius_embeddings,
    ensure_pinecone_index,
)


def load_environment() -> dict[str, str]:
    return {
        key: value
        for key, value in dotenv_values(REPOSITORY_ROOT / ".env").items()
        if value is not None
    }


def main() -> int:
    environment = load_environment()
    retrieval_settings = RetrievalSettings.from_environment(environment)
    evaluation_index_name = environment.get(
        "PINECONE_EVAL_INDEX_NAME", "propertyops-eval-qwen3-1536"
    )
    retrieval_settings = retrieval_settings.model_copy(
        update={"pinecone_index_name": evaluation_index_name}
    )
    base_search = SearchSettings.from_environment(environment)
    manifest = load_evaluation_manifest(
        REPOSITORY_ROOT / "datasets/evaluation/rag_eval_cases.json"
    )
    chunks = build_evaluation_chunks()

    print(f"step=load_manifest status=success cases={len(manifest.cases)}")
    print(f"step=build_corpus status=success chunks={len(chunks)}")
    embeddings = build_nebius_embeddings(retrieval_settings)
    pinecone = Pinecone(
        api_key=retrieval_settings.pinecone_api_key.get_secret_value()
    )
    index = ensure_pinecone_index(retrieval_settings, pinecone)
    dense = PineconeTenantStore(
        index=index,
        embeddings=embeddings,
        dimension=retrieval_settings.embedding_dimension,
    )
    upserted = dense.upsert_chunks(chunks)
    sparse = TenantBM25Store(chunks)
    print(
        f"step=index_evaluation_corpus status=success records={upserted} "
        f"index={evaluation_index_name}"
    )

    services = {
        mode: ConfiguredRetrievalService(
            base_search.model_copy(update={"mode": mode}),
            dense=dense if mode != RetrievalMode.SPARSE else None,
            sparse=sparse if mode != RetrievalMode.DENSE else None,
        )
        for mode in RetrievalMode
    }
    runner = RagEvaluationRunner(manifest, services)
    exit_code = 0
    for top_k in (5, 8):
        report = runner.run(top_k=top_k)
        paths = write_evaluation_artifacts(
            report,
            REPOSITORY_ROOT / f"output/evaluation/top-k-{top_k}",
        )
        for summary in report.summaries:
            print(
                f"top_k={top_k} mode={summary.mode.value} "
                f"recall={summary.mean_recall_at_k:.3f} "
                f"hit_rate={summary.source_hit_rate:.3f} "
                f"exact={summary.exact_identifier_success:.3f} "
                f"semantic={summary.semantic_success:.3f} "
                f"mixed={summary.hybrid_mixed_success:.3f} "
                f"isolation={summary.isolation_success:.3f} "
                f"foreign_org={summary.foreign_organization_count} "
                f"foreign_property={summary.foreign_property_count} "
                f"foreign_unit={summary.foreign_unit_count}"
            )
        print(
            f"top_k={top_k} release_gate="
            f"{'pass' if report.release_gate_passed else 'fail'} "
            f"report={paths['markdown'].relative_to(REPOSITORY_ROOT)}"
        )
        if not report.release_gate_passed:
            exit_code = 1
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
