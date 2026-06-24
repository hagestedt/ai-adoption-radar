import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Vite config for the AI Adoption Radar dashboard.
// In dev, /api and /health are proxied to the FastAPI server on :8000 so the
// frontend and backend can run on separate ports without CORS friction.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": { target: "http://localhost:8000", changeOrigin: true },
      "/health": { target: "http://localhost:8000", changeOrigin: true },
    },
  },
  build: {
    outDir: "dist",
    sourcemap: true,
  },
});
