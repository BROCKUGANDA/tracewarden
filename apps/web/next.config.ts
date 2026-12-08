import type { NextConfig } from "next";
import { SECURITY_HEADERS } from "./src/lib/security-headers";

const nextConfig: NextConfig = {
  // Self-contained server bundle for the production container (see web.Dockerfile).
  output: "standalone",
  // Same headers the edge applies; see src/lib/security-headers.ts for why.
  async headers() {
    return SECURITY_HEADERS.map(({ key, value }) => ({ source: "/:path*", headers: [{ key, value }] }));
  },
  // Workspace packages ship TypeScript sources; Next compiles them as part of the app.
  transpilePackages: [
    "@tracewarden/shared-types",
    "@tracewarden/design-system",
    "@tracewarden/security-taxonomy",
  ],
  experimental: {
    optimizePackageImports: ["lucide-react", "@react-three/drei"],
  },
  webpack: (config) => {
    // Workspace packages use ESM `.js` specifiers for `.ts` sources; map them so webpack resolves them.
    config.resolve.extensionAlias = {
      ...config.resolve.extensionAlias,
      ".js": [".ts", ".tsx", ".js"],
    };
    return config;
  },
};

export default nextConfig;
