"""Hierarchical retrieval scope for property-wide and unit-specific sources."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from propertyops_mentor.authorization import TenantScope


def metadata_is_permitted(metadata: Mapping[str, Any], scope: TenantScope) -> bool:
    if (
        metadata.get("organization_id") != scope.organization_id
        or metadata.get("property_id") != scope.property_id
    ):
        return False
    scope_level = metadata.get("scope_level")
    if scope_level == "property":
        return True
    if scope_level == "unit":
        return metadata.get("unit_id") == scope.unit_id
    return False


def pinecone_scope_clause(scope: TenantScope) -> dict[str, object]:
    return {
        "$or": [
            {"scope_level": {"$eq": "property"}},
            {
                "$and": [
                    {"scope_level": {"$eq": "unit"}},
                    {"unit_id": {"$eq": scope.unit_id}},
                ]
            },
        ]
    }
