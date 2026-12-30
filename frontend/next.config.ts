import type { NextConfig } from "next";

// API requests under /api/* are handled at runtime by app/api/[...path]/route.ts
// so SIMULATION_API_URL and optional VERCEL_AUTOMATION_BYPASS_SECRET work without rebuilds.
const config: NextConfig = {};

export default config;
