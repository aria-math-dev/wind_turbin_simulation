import type { NextConfig } from "next";

const backend = (process.env.SIMULATION_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const config: NextConfig = {
  async rewrites() {
    return [{ source: "/api/simulate", destination: backend + "/simulate" }];
  },
};
export default config;
