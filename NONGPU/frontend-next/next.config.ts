import type { NextConfig } from "next";

const BACKEND_URL = process.env.BACKEND_INTERNAL_URL || "http://127.0.0.1:8090";

const nextConfig: NextConfig = {
  output: "standalone",
  images: {
    unoptimized: true,
  },
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${BACKEND_URL}/api/:path*` },
      { source: "/video_feed/:path*", destination: `${BACKEND_URL}/video_feed/:path*` },
      { source: "/captures/:path*", destination: `${BACKEND_URL}/captures/:path*` },
      { source: "/face_gallery/:path*", destination: `${BACKEND_URL}/face_gallery/:path*` },
    ];
  },
};

export default nextConfig;
