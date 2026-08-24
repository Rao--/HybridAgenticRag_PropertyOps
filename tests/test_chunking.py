from datetime import date
from pathlib import Path

import pytest
from langchain_core.documents import Document
from pydantic import ValidationError

from propertyops_mentor.context import Role
from propertyops_mentor.ingestion import (
    LARGE_CHUNK_PROFILE,
    SMALL_CHUNK_PROFILE,
    ChunkingConfig,
    ChunkLineageError,
    IngestionContext,
    OversizedAtomicDocument,
    SourceStatus,
    SourceType,
    chunk_documents,
    load_source,
)


PROJECT_ROOT = Path(__file__).parents[1]


def make_context(
    document_id: str, title: str, source_type: SourceType
) -> IngestionContext:
    return IngestionContext(
        document_id=document_id,
        organization_id="northstar",
        property_id="maple-grove",
        title=title,
        source_type=source_type,
        status=SourceStatus.APPROVED,
        effective_date=date(2025, 3, 1),
        allowed_roles=(Role.TECHNICIAN,),
    )


def load_manual() -> list[Document]:
    return load_source(
        PROJECT_ROOT / "output/pdf/northstar-maple-grove-bosch-manual.pdf",
        make_context(
            "northstar-maple-grove-bosch-shem63w55n-v1",
            "Bosch SHEM63W55N Service Manual",
            SourceType.MANUFACTURER_MANUAL,
        ),
    )


def test_recursive_chunks_preserve_lineage_and_have_stable_unique_ids() -> None:
    source_documents = load_manual()

    first_run = chunk_documents(source_documents, SMALL_CHUNK_PROFILE)
    second_run = chunk_documents(source_documents, SMALL_CHUNK_PROFILE)

    assert len(first_run) > len(source_documents)
    assert [item.metadata["chunk_id"] for item in first_run] == [
        item.metadata["chunk_id"] for item in second_run
    ]
    assert len({item.metadata["chunk_id"] for item in first_run}) == len(first_run)
    for chunk in first_run:
        assert len(chunk.page_content) <= SMALL_CHUNK_PROFILE.chunk_size
        assert chunk.metadata["organization_id"] == "northstar"
        assert chunk.metadata["property_id"] == "maple-grove"
        assert chunk.metadata["document_id"] == (
            "northstar-maple-grove-bosch-shem63w55n-v1"
        )
        assert chunk.metadata["chunk_strategy"] == "recursive_character"
        assert chunk.metadata["chunk_size_characters"] == len(chunk.page_content)
        assert isinstance(chunk.metadata["start_index"], int)


def test_required_experiment_profiles_produce_different_chunk_counts() -> None:
    source_documents = load_manual()

    small_chunks = chunk_documents(source_documents, SMALL_CHUNK_PROFILE)
    large_chunks = chunk_documents(source_documents, LARGE_CHUNK_PROFILE)

    assert len(small_chunks) > len(large_chunks)
    assert {item.metadata["chunk_profile"] for item in small_chunks} == {
        "characters-500-overlap-75"
    }
    assert {item.metadata["chunk_profile"] for item in large_chunks} == {
        "characters-900-overlap-120"
    }


def test_work_order_rows_remain_atomic_even_when_larger_than_chunk_size() -> None:
    path = (
        PROJECT_ROOT
        / "datasets/northstar/maple-grove/work_orders/reviewed_work_orders.csv"
    )
    source_documents = load_source(
        path,
        make_context(
            "northstar-maple-grove-reviewed-work-orders-v1",
            "Reviewed dishwasher work orders",
            SourceType.WORK_ORDER_HISTORY,
        ),
    )
    deliberately_small = ChunkingConfig(
        profile_name="atomic-work-order-test",
        chunk_size=100,
        chunk_overlap=20,
    )

    chunks = chunk_documents(source_documents, deliberately_small)

    assert len(chunks) == len(source_documents)
    assert [item.page_content for item in chunks] == [
        item.page_content for item in source_documents
    ]
    assert all(item.metadata["chunk_strategy"] == "atomic_record" for item in chunks)


def test_overlap_equal_to_chunk_size_is_rejected() -> None:
    with pytest.raises(
        ValidationError, match="chunk_overlap must be smaller than chunk_size"
    ):
        ChunkingConfig(
            profile_name="invalid-overlap",
            chunk_size=500,
            chunk_overlap=500,
        )


def test_missing_trusted_lineage_is_rejected() -> None:
    source = Document(page_content="E24 troubleshooting content", metadata={})

    with pytest.raises(ChunkLineageError, match="missing required lineage"):
        chunk_documents([source], SMALL_CHUNK_PROFILE)


def test_oversized_atomic_record_requires_an_explicit_fallback() -> None:
    source = Document(
        page_content="x" * 101,
        metadata={
            "document_id": "northstar-maple-grove-wo-oversized",
            "organization_id": "northstar",
            "property_id": "maple-grove",
            "source_type": SourceType.WORK_ORDER_HISTORY.value,
            "source_location": "row 2",
        },
    )
    strict_config = ChunkingConfig(
        profile_name="strict-atomic-limit",
        chunk_size=100,
        chunk_overlap=20,
        max_atomic_characters=100,
    )

    with pytest.raises(OversizedAtomicDocument, match="exceeds 100 characters"):
        chunk_documents([source], strict_config)
