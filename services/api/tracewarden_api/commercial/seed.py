"""Seed the plan catalog into the database.

Usage::

    .venv/Scripts/python.exe -m tracewarden_api.commercial.seed
    .venv/Scripts/python.exe -m tracewarden_api.commercial.seed --catalog config/plans.yaml

Reads ``config/plans.yaml`` (or ``--catalog``), validates it, and upserts it into
``subscription_plans``. Idempotent: re-running with an unchanged catalog makes
no new plan versions.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from tracewarden_api.commercial.plans import (
    DEFAULT_CATALOG_PATH,
    PlanCatalog,
    load_catalog,
    seed_catalog,
)
from tracewarden_api.config import get_settings
from tracewarden_api.db import create_db_engine, create_session_factory


def seed(catalog: PlanCatalog | None = None, catalog_path: str | Path | None = None) -> dict[str, int]:
    """Seed the catalog using application settings; returns slug -> version."""
    catalog = catalog or load_catalog(catalog_path)
    engine = create_db_engine(get_settings())
    factory = create_session_factory(engine)
    try:
        with factory() as session:
            rows = seed_catalog(session, catalog)
            session.commit()
            return {slug: row.version for slug, row in rows.items()}
    finally:
        engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seed the TRACEWARDEN plan catalog.")
    parser.add_argument(
        "--catalog",
        default=str(DEFAULT_CATALOG_PATH),
        help="Path to the plan catalog (default: config/plans.yaml).",
    )
    args = parser.parse_args(argv)
    versions = seed(catalog_path=args.catalog)
    for slug, version in sorted(versions.items()):
        print(f"{slug}: v{version}")
    return 0


if __name__ == "__main__":  # pragma: no cover - CLI entry point
    sys.exit(main())
