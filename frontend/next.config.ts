import type { NextConfig } from "next";

// The /api handler resolves SIMULATION_API_URL at request time.
const config: NextConfig = {
  poweredByHeader: false,
  ...(process.env.CONTAINER_BUILD === "1" ? { output: "standalone" as const } : {}),
};

export default config;
