"""TRACEWARDEN trace ingestion service."""

from tracewarden_ingestion.canonical import Adapter, AdapterRegistry, CanonicalEvent, default_registry
from tracewarden_ingestion.codes import CATALOG, IngestionErrorCode, IngestionFailure, IngestionIssue
from tracewarden_ingestion.config import Settings
from tracewarden_ingestion.service import IngestionService

__all__ = [
    "Adapter",
    "AdapterRegistry",
    "CATALOG",
    "CanonicalEvent",
    "IngestionErrorCode",
    "IngestionFailure",
    "IngestionIssue",
    "IngestionService",
    "Settings",
    "default_registry",
]

SCHEMA_VERSION = "1.0.0"
