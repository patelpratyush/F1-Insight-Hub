import type { NextConfig } from "next";

const config: NextConfig = {
  transpilePackages: ["@f1/ui", "@f1/contract"],
  // The saved copies are read from disk when a page renders without the API.
  outputFileTracingIncludes: { "/*": ["./public/saved/**/*"] },
  async headers() {
    return [
      { source: "/saved/d/:file*", headers: [{ key: "Cache-Control", value: "public, max-age=31536000, immutable" }] },
      { source: "/saved/:file(index.json|strategy-model.json)", headers: [{ key: "Cache-Control", value: "public, max-age=300, stale-while-revalidate=86400" }] },
      {
        source: "/(.*)",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
          // Content-Security-Policy is set per request in src/proxy.ts (runtime API_BASE_URL).
        ],
      },
    ];
  },
};
export default config;
