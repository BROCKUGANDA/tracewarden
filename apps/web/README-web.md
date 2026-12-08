# Web: data sources, Signature Demo and browser E2E

## Runtime data source

`src/lib/api-source.ts` probes the API (`/healthz`) at runtime. With
`NEXT_PUBLIC_TRACEWARDEN_API_KEY` set and the API reachable, pages use
`createHttpApi()`; otherwise they render the clearly-labeled `MOCK_API` demo
data and an offline banner (`components/data/offline-banner.tsx`). TanStack
Query hooks live in `src/lib/use-api.ts`.

Wired to the live path (`/api/v1`): Trace Explorer, Incidents, Usage & Billing,
Webhooks, Benchmark Foundry datasets.

Start the API:

```bash
cd services/api
.venv/Scripts/python.exe -m uvicorn tracewarden_api.main:app --port 8000
```

## Signature Demo page

`/research/signature-demo` renders a `demo-run.json` produced by
`scripts/demo/orchestrate.py`:

```bash
# from the repository root
services/demo-personas/.venv/Scripts/python.exe scripts/demo/orchestrate.py \
    --web-out apps/web/public/demo/demo-run.json
```

The page fetches `/demo/demo-run.json` (or `NEXT_PUBLIC_DEMO_RUN_URL`). A
checked-in copy of a real run lives at `public/demo/demo-run.json`; regenerate
it any time. Every service's status (available / simulated / unavailable) is
printed verbatim from the document.

## Tests

```bash
bun run typecheck                 # tsc --noEmit
bun run test                     # bun unit tests (tests/)
bun run e2e:routes               # static route coverage (no browser)
bun run e2e                      # Playwright, all 42 nav routes + demo page
```

Playwright needs its browser once: `bunx playwright install chromium`. The e2e
config builds the app and serves it on port 3100 automatically. If browsers
cannot be installed, `bun run e2e:routes` verifies every nav href has a page
file statically.
