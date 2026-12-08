# Web dashboard (Next.js, Bun). Build context is the repository root.
#   docker build -f infrastructure/docker/web.Dockerfile -t tracewarden/web .
FROM oven/bun:1.4 AS deps
WORKDIR /app
COPY package.json bun.lock* ./
COPY apps/web/package.json apps/web/
COPY packages/shared-types/package.json packages/shared-types/
COPY packages/security-taxonomy/package.json packages/security-taxonomy/
COPY packages/design-system/package.json packages/design-system/
RUN bun install --frozen-lockfile || bun install

FROM oven/bun:1.4 AS build
WORKDIR /app
# bun resolves each workspace's deps into its own node_modules (not hoisted),
# so copy every workspace tree or transitive deps (zod etc.) go missing.
COPY --from=deps /app/node_modules ./node_modules
COPY --from=deps /app/apps/web/node_modules ./apps/web/node_modules
COPY --from=deps /app/packages/shared-types/node_modules ./packages/shared-types/node_modules
COPY --from=deps /app/packages/security-taxonomy/node_modules ./packages/security-taxonomy/node_modules
COPY --from=deps /app/packages/design-system/node_modules ./packages/design-system/node_modules
COPY . .
# NEXT_PUBLIC_* values are inlined into the client bundle at build time;
# pass them as build args, never as runtime-only env.
ARG NEXT_PUBLIC_TRACEWARDEN_API_URL=""
ARG NEXT_PUBLIC_TRACEWARDEN_API_KEY=""
ENV NEXT_PUBLIC_TRACEWARDEN_API_URL=$NEXT_PUBLIC_TRACEWARDEN_API_URL
ENV NEXT_PUBLIC_TRACEWARDEN_API_KEY=$NEXT_PUBLIC_TRACEWARDEN_API_KEY
# Call the hoisted next binary directly: bun run from a workspace subdir does
# not reliably put apps/web/node_modules/.bin on PATH inside the container.
RUN cd apps/web && ./node_modules/.bin/next build

FROM oven/bun:1.4 AS runtime
WORKDIR /app
ENV NODE_ENV=production
ENV PORT=3000
ENV HOSTNAME=0.0.0.0
# The standalone output is unusable here: bun-installed node_modules make
# .next/standalone emit symlinks into node_modules/.bun, which breaks outside
# the build tree. Run next start with the real dependency trees instead.
COPY --from=build /app/node_modules ./node_modules
COPY --from=build /app/apps/web/node_modules ./apps/web/node_modules
COPY --from=build /app/packages/shared-types ./packages/shared-types
COPY --from=build /app/packages/security-taxonomy ./packages/security-taxonomy
COPY --from=build /app/packages/design-system ./packages/design-system
COPY --from=build /app/apps/web/.next ./apps/web/.next
COPY --from=build /app/apps/web/public ./apps/web/public
COPY --from=build /app/apps/web/package.json ./apps/web/package.json
EXPOSE 3000
USER bun
WORKDIR /app/apps/web
CMD ["./node_modules/.bin/next", "start"]
