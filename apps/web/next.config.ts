import type { NextConfig } from "next";
import { PHASE_DEVELOPMENT_SERVER } from "next/constants.js";

export default function config(phase: string): NextConfig {
  const development = phase === PHASE_DEVELOPMENT_SERVER;
  const apiUrl = process.env.NEXT_PUBLIC_API_URL ?? "/api/v1";
  if (!development && apiUrl !== "/api/v1") {
    throw new Error("Production NEXT_PUBLIC_API_URL must be /api/v1. Route /api/v1 and /media on the web origin.");
  }

  return {
    reactStrictMode: true,
    output: "standalone",
    poweredByHeader: false,
    env: { NEXT_PUBLIC_API_URL: apiUrl },
    // Production routes these paths at the HTTPS ingress. Local rewrites also allow
    // the HTTPS development server to receive the FACEIT OAuth callback.
    ...(development && {
      devIndicators: false,
      // Provider callbacks contain one-time login codes in the request URL.
      logging: { incomingRequests: false },
      async rewrites() {
        const api = process.env.API_PROXY_TARGET ?? "http://localhost:8000";
        return [
          { source: "/api/v1/:path*", destination: `${api}/api/v1/:path*` },
          { source: "/media/:path*", destination: `${api}/media/:path*` },
        ];
      },
    }),
  };
}
