"""Tenant-scoped dense retrieval contracts and integrations."""

from propertyops_mentor.retrieval.bm25_store import (
    BM25IndexError,
    TenantBM25Store,
    tokenize_for_bm25,
)

from propertyops_mentor.retrieval.embeddings import (
    DimensionCheckedEmbeddings,
    EmbeddingContractError,
    build_nebius_embeddings,
)
from propertyops_mentor.retrieval.diagnostics import (
    catalog_diagnostics,
    print_diagnostics,
    retrieval_diagnostics,
    safe_preview,
)
from propertyops_mentor.retrieval.pinecone_store import (
    PineconeTenantStore,
    RetrievalHit,
    TenantIsolationViolation,
    VectorRecordError,
    build_vector_records,
    ensure_pinecone_index,
    namespace_for_organization,
)
from propertyops_mentor.retrieval.fusion import FusionError, reciprocal_rank_fusion
from propertyops_mentor.retrieval.service import (
    ConfiguredRetrievalService,
    TenantRetriever,
)
from propertyops_mentor.retrieval.smoke_corpus import build_smoke_chunks

__all__ = [
    "BM25IndexError",
    "ConfiguredRetrievalService",
    "DimensionCheckedEmbeddings",
    "EmbeddingContractError",
    "FusionError",
    "PineconeTenantStore",
    "RetrievalHit",
    "TenantBM25Store",
    "TenantIsolationViolation",
    "TenantRetriever",
    "VectorRecordError",
    "build_nebius_embeddings",
    "build_smoke_chunks",
    "build_vector_records",
    "catalog_diagnostics",
    "ensure_pinecone_index",
    "namespace_for_organization",
    "print_diagnostics",
    "reciprocal_rank_fusion",
    "retrieval_diagnostics",
    "safe_preview",
    "tokenize_for_bm25",
]
