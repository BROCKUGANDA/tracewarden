"""CLI: serve the API, ingest one file, or print the failure catalog."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import Settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="tracewarden-ingest", description=__doc__)
    sub = parser.add_subparsers(dest="command")

    serve = sub.add_parser("serve", help="run the HTTP API")
    serve.add_argument("--host", default=None)
    serve.add_argument("--port", type=int, default=None)

    ingest = sub.add_parser("ingest", help="ingest one JSON file and print the status")
    ingest.add_argument("file", type=Path)
    ingest.add_argument("--adapter", default="structured-json")
    ingest.add_argument("--tenant", default="default")
    ingest.add_argument("--trace-id", default=None)
    ingest.add_argument("--idempotency-key", default=None)

    sub.add_parser("catalog", help="print the ingestion failure catalog as JSON")

    args = parser.parse_args(argv)
    settings = Settings()

    if args.command == "catalog":
        from .codes import CATALOG

        json.dump({"failures": [spec.as_dict() for spec in CATALOG.values()]}, sys.stdout, indent=2)
        sys.stdout.write("\n")
        return 0

    if args.command == "ingest":
        from .codes import IngestionFailure
        from .jsonio import HardenedJSONError, loads_hardened, to_failure
        from .service import IngestionService

        service = IngestionService(settings)
        try:
            payload = loads_hardened(
                args.file.read_bytes(),
                max_depth=settings.max_json_depth,
                max_string_length=settings.max_string_length,
            )
            record, replayed = service.submit(
                payload,
                adapter=args.adapter,
                tenant_id=args.tenant,
                trace_id=args.trace_id,
                idempotency_key=args.idempotency_key,
            )
        except HardenedJSONError as exc:
            json.dump(to_failure(exc).as_problem(), sys.stdout, indent=2)
            sys.stdout.write("\n")
            return 1
        except IngestionFailure as exc:
            json.dump(exc.as_problem(), sys.stdout, indent=2)
            sys.stdout.write("\n")
            return 1
        out = record.result.status_payload()
        out["submission_id"] = record.submission_id
        out["replayed"] = replayed
        json.dump(out, sys.stdout, indent=2)
        sys.stdout.write("\n")
        return 0

    import uvicorn

    from .api.app import create_app

    host = args.host if getattr(args, "host", None) else settings.host
    port = args.port if getattr(args, "port", None) else settings.port
    settings.validate_bind_host(host)
    tls_options = {}
    if settings.tls_cert_file and settings.tls_key_file:
        tls_options = {
            "ssl_certfile": str(settings.tls_cert_file),
            "ssl_keyfile": str(settings.tls_key_file),
        }
    uvicorn.run(create_app(settings), host=host, port=port, **tls_options)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
