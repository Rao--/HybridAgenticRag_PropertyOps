"""Format-aware LangChain splitting with deterministic chunk lineage."""

from __future__ import annotations

import hashlib
from collections import defaultdict
from collections.abc import Sequence

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pydantic import BaseModel, ConfigDict, Field, model_validator

from propertyops_mentor.ingestion.metadata import SourceType


class ChunkingError(RuntimeError):
    """Base error for controlled chunking failures."""


class ChunkLineageError(ChunkingError):
    """Raised when a source Document lacks required trusted metadata."""


class OversizedAtomicDocument(ChunkingError):
    """Raised when an atomic record is too large to keep safely as one chunk."""


class ChunkingConfig(BaseModel):
    """A named, immutable chunking profile used in retrieval experiments."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    profile_name: str = Field(min_length=1)
    chunk_size: int = Field(gt=0)
    chunk_overlap: int = Field(ge=0)
    max_atomic_characters: int = Field(default=4000, gt=0)

    @model_validator(mode="after")
    def overlap_must_be_smaller_than_chunk(self) -> "ChunkingConfig":
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        return self


SMALL_CHUNK_PROFILE = ChunkingConfig(
    profile_name="characters-500-overlap-75",
    chunk_size=500,
    chunk_overlap=75,
)

LARGE_CHUNK_PROFILE = ChunkingConfig(
    profile_name="characters-900-overlap-120",
    chunk_size=900,
    chunk_overlap=120,
)


REQUIRED_LINEAGE_FIELDS = frozenset(
    {
        "document_id",
        "organization_id",
        "property_id",
        "source_type",
        "source_location",
    }
)

ATOMIC_SOURCE_TYPES = frozenset(
    {
        SourceType.WORK_ORDER_HISTORY.value,
        SourceType.ASSET_INVENTORY.value,
    }
)


def _validate_lineage(document: Document) -> None:
    missing = sorted(
        field
        for field in REQUIRED_LINEAGE_FIELDS
        if not document.metadata.get(field)
    )
    if missing:
        joined = ", ".join(missing)
        raise ChunkLineageError(f"Document is missing required lineage: {joined}")


def _chunk_id(
    *,
    document_id: str,
    source_location: str,
    chunk_index: int,
    page_content: str,
    config: ChunkingConfig,
) -> str:
    identity = "\x00".join(
        (
            document_id,
            source_location,
            str(chunk_index),
            config.profile_name,
            page_content,
        )
    )
    digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16]
    return f"{document_id}-chunk-{chunk_index:04d}-{digest}"


def chunk_documents(
    documents: Sequence[Document], config: ChunkingConfig
) -> list[Document]:
    """Split source Documents while preserving trusted lineage metadata."""

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=config.chunk_size,
        chunk_overlap=config.chunk_overlap,
        add_start_index=True,
    )
    document_chunk_counts: defaultdict[str, int] = defaultdict(int)
    results: list[Document] = []

    for source_document in documents:
        _validate_lineage(source_document)
        document_id = str(source_document.metadata["document_id"])
        source_type = str(source_document.metadata["source_type"])
        source_location = str(source_document.metadata["source_location"])

        if source_type in ATOMIC_SOURCE_TYPES:
            if len(source_document.page_content) > config.max_atomic_characters:
                raise OversizedAtomicDocument(
                    f"Atomic source exceeds {config.max_atomic_characters} characters"
                )
            candidates = [
                Document(
                    page_content=source_document.page_content,
                    metadata={**source_document.metadata, "start_index": 0},
                )
            ]
            strategy = "atomic_record"
        else:
            candidates = splitter.split_documents([source_document])
            strategy = "recursive_character"

        for candidate in candidates:
            page_content = candidate.page_content.strip()
            if not page_content:
                raise ChunkingError("Text splitter produced an empty chunk")

            chunk_index = document_chunk_counts[document_id]
            document_chunk_counts[document_id] += 1
            metadata = {
                **source_document.metadata,
                "chunk_id": _chunk_id(
                    document_id=document_id,
                    source_location=source_location,
                    chunk_index=chunk_index,
                    page_content=page_content,
                    config=config,
                ),
                "chunk_index": chunk_index,
                "start_index": int(candidate.metadata.get("start_index", 0)),
                "chunk_size_characters": len(page_content),
                "chunk_profile": config.profile_name,
                "chunk_strategy": strategy,
            }
            results.append(Document(page_content=page_content, metadata=metadata))

    return results
