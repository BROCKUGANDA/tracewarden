# @tracewarden/web

The TRACEWARDEN enterprise web app: Next.js App Router, React 19, TypeScript (strict), Tailwind CSS, shadcn/ui-style components on Radix primitives, Framer Motion, React Three Fiber + Drei, React Flow, Apache ECharts, TanStack Query, Zustand, Zod and React Hook Form.

## Run

```bash
bun install            # from the repo root
bun run --filter @tracewarden/web dev      # http://localhost:3000
bun run --filter @tracewarden/web build
bun run --filter @tracewarden/web typecheck
bun run --filter @tracewarden/web test
```

## Information architecture

The sidebar renders `src/lib/nav.ts` exactly: OVERVIEW, INVESTIGATE, NETWORK, RESEARCH, REMEDIATION, DEVELOPERS, ORGANIZATION, SETTINGS. Every leaf is a real route under `src/app/(workspace)/`. Navigation is permission-aware: items with a `roles` list are hidden from roles that cannot access them (change the preview role under **Settings → Network Configuration**). `Ctrl/Cmd+K` opens the command palette.

## Design

OBSIDIAN SIGNAL, from `@tracewarden/design-system`. `globals.css` imports its `tokens.css`; Tailwind reads `tokens.ts`. Obsidian surfaces, signal-cyan and intelligence-violet accents, semantic severity colors, tabular technical data, restrained motion. A high-contrast mode (`data-contrast="high"`) and reduced-motion preference are toggled from **Settings → Appearance** and persisted to localStorage.

## Data and provenance

Every number is labeled with its **source**, **mode** (`simulated` | `live`) and **observation period** via `<SourceLabel>`.

- `src/lib/api.ts` holds typed mock modules (deterministic, seeded) for every screen.
- `MOCK_API` is the default adapter (`simulated`).
- `createHttpApi(baseUrl)` is the real adapter, ready to point at `http://localhost:8000` (override with `NEXT_PUBLIC_TRACEWARDEN_API_URL`). Swap `api` in `api.ts` to go live; the UI does not change.

No chain data, emissions or miner results are invented: values that would come from the Bittensor chain are explicitly marked simulated.

## 3D subnet view

`/network/subnet-explorer` renders validators and miners from the typed node list with React Three Fiber. It is lazy-loaded (no WebGL in the main chunk), supports orbit/pan/zoom, and selecting a node opens a detail panel (hotkey, endpoint status, latency, benchmark score). Two fallbacks: a static, keyboard-navigable SVG when reduced motion is on, and the same SVG when WebGL is unavailable.

## Trace investigation

`/investigate/trace-explorer` uses the demo `Trace` fixture in `src/lib/fixtures.ts`, validated against `@tracewarden/shared-types`. It provides an execution timeline with expandable event details, a tool-invocation map, suspicious-event highlighting, evidence inspection, miner assessment comparison, validator verification, and a React Flow agent-execution graph that distinguishes observed edges from inferred (dashed amber) ones.
