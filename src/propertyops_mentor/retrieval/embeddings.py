"""Nebius embeddings guarded by an explicit model-dimension contract."""

from __future__ import annotations

import math
from collections.abc import Sequence

from langchain_core.embeddings import Embeddings
from langchain_nebius import NebiusEmbeddings

from propertyops_mentor.config import RetrievalSettings


class EmbeddingContractError(RuntimeError):
    """Raised when an embedding provider violates the pinned vector contract."""


class DimensionCheckedEmbeddings(Embeddings):
    """Fail closed when vector count, dimension, or values are invalid."""

    def __init__(self, delegate: Embeddings, expected_dimension: int) -> None:
        if expected_dimension <= 0:
            raise ValueError("expected_dimension must be greater than zero")
        self._delegate = delegate
        self.expected_dimension = expected_dimension

    def _validate_vector(self, vector: Sequence[float], label: str) -> list[float]:
        if len(vector) != self.expected_dimension:
            raise EmbeddingContractError(
                f"{label} vector dimension {len(vector)} does not match "
                f"the pinned dimension {self.expected_dimension}"
            )
        normalized = [float(value) for value in vector]
        if not all(math.isfinite(value) for value in normalized):
            raise EmbeddingContractError(f"{label} vector contains a non-finite value")
        return normalized

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        vectors = self._delegate.embed_documents(texts)
        if len(vectors) != len(texts):
            raise EmbeddingContractError(
                "embedding provider returned a different number of document vectors"
            )
        return [
            self._validate_vector(vector, f"document {position}")
            for position, vector in enumerate(vectors)
        ]

    def embed_query(self, text: str) -> list[float]:
        return self._validate_vector(self._delegate.embed_query(text), "query")


def build_nebius_embeddings(settings: RetrievalSettings) -> DimensionCheckedEmbeddings:
    """Create the official LangChain Nebius adapter with pinned dimensions."""

    delegate = NebiusEmbeddings(
        model=settings.embedding_model,
        dimensions=settings.embedding_dimension,
        api_key=settings.nebius_api_key.get_secret_value(),
        base_url=settings.nebius_base_url,
    )
    return DimensionCheckedEmbeddings(delegate, settings.embedding_dimension)
