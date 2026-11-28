import type { NextConfig } from "next";
import { PHASE_DEVELOPMENT_SERVER } from "next/constants";

// `/api/*` is forwarded at runtime by app/api/[...path]/route.ts using BACKEND_URL.
const nextConfig = (phase: string): NextConfig => ({
  // Keep production builds from overwriting a running dev server's output.
  distDir: phase === PHASE_DEVELOPMENT_SERVER ? ".next-dev" : ".next",
  output: "standalone",
  transpilePackages: ["@codesandbox/sandpack-react", "@codesandbox/sandpack-client"],
  async headers() {
    const everywhere = [
      { key: "X-Content-Type-Options", value: "nosniff" },
      { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
    ];
    return [
      { source: "/:path*", headers: everywhere },
      // App pages only: `/api/*` responses set their own policy (the prototype preview's sandbox is a
      // Content-Security-Policy header that must not be replaced). Other sites may not frame the app.
      {
        source: "/((?!api/).*)",
        headers: [
          { key: "Content-Security-Policy", value: "frame-ancestors 'self'; object-src 'none'; base-uri 'self'; form-action 'self'" },
          { key: "X-Frame-Options", value: "SAMEORIGIN" },
        ],
      },
    ];
  },
  async redirects() {
    return ["pipelines", "connections", "repositories"].flatMap((page) => [
      { source: `/${page}`, destination: `/settings/${page}`, permanent: false },
      { source: `/${page}/:rest*`, destination: `/settings/${page}/:rest*`, permanent: false },
    ]).concat(
      { source: "/settings/codebase", destination: "/settings/repositories", permanent: false },
      // Launches' old address: links in notes, emails and bookmarks keep working.
      { source: "/workspace/:workspace/marketing", destination: "/workspace/:workspace/launches", permanent: false },
      { source: "/workspace/:workspace/marketing/:rest*", destination: "/workspace/:workspace/launches/:rest*", permanent: false },
    );
  },
  experimental: {
    staleTimes: {
      dynamic: 30,
      static: 180,
    },
  },
});

export default nextConfig;
