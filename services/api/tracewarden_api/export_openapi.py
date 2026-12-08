"""Export the OpenAPI schema for the TRACEWARDEN API.

Usage: python -m tracewarden_api.export_openapi > openapi.json

Writes the schema to stdout as pretty-printed JSON so CI can diff it
against the committed copy in docs/api/openapi.json. Importing the app
must not open database connections; create_app() only sets up routes and
handlers, so this is safe outside a running service.
"""

from __future__ import annotations

import json
import sys

from tracewarden_api.main import app


def main() -> int:
    schema = app.openapi()
    json.dump(schema, sys.stdout, indent=2, sort_keys=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
