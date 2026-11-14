import type { NextConfig } from "next";

const origin = process.env.KIN_API_ORIGIN || "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  async rewrites() {
    return [{ source: "/backend/:path*", destination: `${origin}/:path*` }];
  },
};

export default nextConfig;
