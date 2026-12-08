"""Documentation and reference tests: the failure catalog doc matches the code,
and every cataloged code is exercised somewhere in the test suite."""

from __future__ import annotations

import re
from pathlib import Path

from tracewarden_ingestion.codes import CATALOG

DOC = Path(__file__).resolve().parents[1] / "docs" / "ingestion-failure-catalog.md"


def test_catalog_doc_lists_every_code():
    text = DOC.read_text(encoding="utf-8")
    for spec in CATALOG.values():
        assert f"`{spec.code.value}`" in text, spec.code
        assert f"`{spec.name}`" in text, spec.code


def test_catalog_doc_has_no_unknown_codes():
    text = DOC.read_text(encoding="utf-8")
    documented = set(re.findall(r"`(TW-ING-\d{3})`", text))
    known = {spec.code.value for spec in CATALOG.values()}
    assert documented <= known


def test_every_cataloged_code_is_covered_by_tests():
    """Each cataloged code appears in the test suite (by enum member or code)."""
    tests_dir = Path(__file__).resolve().parent
    sources = "\n".join(p.read_text(encoding="utf-8") for p in tests_dir.glob("test_*.py"))
    missing = [
        spec.code
        for spec in CATALOG.values()
        if f"IngestionErrorCode.{spec.code.name}" not in sources
        and spec.code.value not in sources
    ]
    assert not missing, missing
