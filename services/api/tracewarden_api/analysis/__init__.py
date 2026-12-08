"""Pluggable analysis backends."""

from tracewarden_api.analysis.backend import AnalysisBackend, AnalysisOutcome, FindingOutcome
from tracewarden_api.analysis.local_core import LocalCoreBackend

_BACKENDS: dict[str, AnalysisBackend] = {LocalCoreBackend.name: LocalCoreBackend()}


def get_backend(name: str = "local-core") -> AnalysisBackend:
    try:
        return _BACKENDS[name]
    except KeyError:
        raise LookupError(f"unknown analysis backend: {name}") from None


def register_backend(backend: AnalysisBackend) -> None:
    _BACKENDS[backend.name] = backend


__all__ = [
    "AnalysisBackend",
    "AnalysisOutcome",
    "FindingOutcome",
    "LocalCoreBackend",
    "get_backend",
    "register_backend",
]
