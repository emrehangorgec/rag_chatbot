import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  
  // Next.js 16 uses Turbopack by default. We add this empty config to acknowledge it
  // while keeping the webpack config for fallback or specific needs.
  turbopack: {},

  webpack: (config) => {
    config.watchOptions = {
      poll: 1000,
      aggregateTimeout: 300,
    };
    return config;
  },
};

export default nextConfig;
