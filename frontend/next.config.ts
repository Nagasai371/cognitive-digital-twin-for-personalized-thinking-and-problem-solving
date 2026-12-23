import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  typescript: {
    ignoreBuildErrors: true,
  },
  reactStrictMode: false,
  // Proxy /api/* requests to the Python backend on port 8000.
  // This makes the frontend work WITHOUT Caddy — just run the backend
  // on port 8000 and the frontend on port 3000, and the frontend will
  // transparently forward all /api/* calls to the backend.
  //
  // If you ARE using Caddy (the Caddyfile in the project root), you can
  // remove this rewrites block — Caddy will handle the routing instead.
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: "http://localhost:8000/api/:path*",
      },
    ];
  },
};

export default nextConfig;
