import path from "node:path";

import { loadEnvConfig } from "@next/env";
import type { NextConfig } from "next";

// The whole project shares one .env at the repository root (next to docker-compose.yml).
// Next.js only looks inside frontend/ on its own, so load the root file first.
loadEnvConfig(path.resolve(process.cwd(), ".."));

const API_ORIGIN = process.env.API_PROXY_ORIGIN ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  allowedDevOrigins: ["localhost", "127.0.0.1"],
  // Django's APPEND_SLASH expects trailing slashes; without this, Next.js strips them
  // before the rewrite runs and the two servers redirect-loop each other.
  skipTrailingSlashRedirect: true,
  // Proxies API calls through the frontend's own origin so the session cookie is always
  // same-site, regardless of whether the browser used "localhost" or "127.0.0.1".
  // Two rules are needed because a catch-all `:path*` drops the trailing slash when
  // reconstructing the destination, and Django's APPEND_SLASH requires it.
  async rewrites() {
    return [
      { source: "/api/:path*/", destination: `${API_ORIGIN}/api/:path*/` },
      { source: "/api/:path*", destination: `${API_ORIGIN}/api/:path*` },
    ];
  },
};

export default nextConfig;
