import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  // Lets https://localhost:3000/api/v1/... reach the Django API. FACEIT only allows https
  // redirect URIs, so its OAuth callback arrives here in local dev (npm run dev:https).
  async rewrites() {
    const api = process.env.API_PROXY_TARGET ?? "http://localhost:8000";
    return [
      { source: "/api/v1/:path*", destination: `${api}/api/v1/:path*` },
      // Rendered clips: same origin as the page, so <video> works over https.
      { source: "/media/:path*", destination: `${api}/media/:path*` },
    ];
  },
};

export default nextConfig;
