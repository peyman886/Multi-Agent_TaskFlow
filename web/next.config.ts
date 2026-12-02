import type { NextConfig } from "next";

// Static export: the dashboard is a folder of HTML built from web/data/*.json (no server needed).
const config: NextConfig = {
  output: "export",
  trailingSlash: true,
  images: { unoptimized: true },
};

export default config;
