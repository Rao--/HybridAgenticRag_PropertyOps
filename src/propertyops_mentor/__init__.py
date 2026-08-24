"""PropertyOps Mentor application package."""

from propertyops_mentor.authorization import AuthorizationDenied, TenantGuard, TenantScope
from propertyops_mentor.config import AppSettings, ConfigurationError
from propertyops_mentor.context import RequestContext, Role
from propertyops_mentor.ingestion import IngestionContext, SourceStatus, SourceType
from propertyops_mentor.synthetic_data import (
    SyntheticCatalog,
    TenantPropertyData,
    build_synthetic_catalog,
)

__all__ = [
    "AppSettings",
    "AuthorizationDenied",
    "ConfigurationError",
    "RequestContext",
    "Role",
    "IngestionContext",
    "SourceStatus",
    "SourceType",
    "TenantGuard",
    "SyntheticCatalog",
    "TenantPropertyData",
    "TenantScope",
    "build_synthetic_catalog",
]
