import math

import pytest
from langchain_core.embeddings import Embeddings

from propertyops_mentor.retrieval import (
    DimensionCheckedEmbeddings,
    EmbeddingContractError,
)


class FakeEmbeddings(Embeddings):
    def __init__(
        self,
        *,
        document_vectors: list[list[float]],
        query_vector: list[float],
    ) -> None:
        self.document_vectors = document_vectors
        self.query_vector = query_vector

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self.document_vectors

    def embed_query(self, text: str) -> list[float]:
        return self.query_vector


def test_dimension_contract_accepts_matching_document_and_query_vectors() -> None:
    embeddings = DimensionCheckedEmbeddings(
        FakeEmbeddings(
            document_vectors=[[0.1, 0.2], [0.3, 0.4]],
            query_vector=[0.5, 0.6],
        ),
        expected_dimension=2,
    )

    assert embeddings.embed_documents(["first", "second"]) == [
        [0.1, 0.2],
        [0.3, 0.4],
    ]
    assert embeddings.embed_query("question") == [0.5, 0.6]


def test_dimension_contract_rejects_incompatible_query_vector() -> None:
    embeddings = DimensionCheckedEmbeddings(
        FakeEmbeddings(document_vectors=[], query_vector=[0.1, 0.2, 0.3]),
        expected_dimension=2,
    )

    with pytest.raises(EmbeddingContractError, match="does not match"):
        embeddings.embed_query("question")


def test_dimension_contract_rejects_missing_document_vector() -> None:
    embeddings = DimensionCheckedEmbeddings(
        FakeEmbeddings(document_vectors=[[0.1, 0.2]], query_vector=[0.1, 0.2]),
        expected_dimension=2,
    )

    with pytest.raises(EmbeddingContractError, match="different number"):
        embeddings.embed_documents(["first", "second"])


def test_dimension_contract_rejects_non_finite_values() -> None:
    embeddings = DimensionCheckedEmbeddings(
        FakeEmbeddings(document_vectors=[], query_vector=[math.nan, 0.2]),
        expected_dimension=2,
    )

    with pytest.raises(EmbeddingContractError, match="non-finite"):
        embeddings.embed_query("question")
