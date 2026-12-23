import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: process.env.PRAKRITI_STANDALONE === "1" ? "standalone" : undefined,
  async rewrites() {
    const base = (process.env.PRAKRITI_API_BASE || "http://127.0.0.1:8000").replace(/\/$/, "");
    return [{ source: "/api/:path*", destination: base + "/:path*" }];
  },
  async headers() {
    return [{ source: "/:path*", headers: [{ key: "Referrer-Policy", value: "no-referrer" }] }];
  },
};
export default nextConfig;
