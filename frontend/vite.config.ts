import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// `base` lets the built site live under a sub-path (e.g. GitHub Pages: /<repo>/).
export default defineConfig({
  base: process.env.VITE_BASE ?? "/",
  plugins: [react()],
  server: {
    port: 5173,
    // During development, /api calls go to the FastAPI server.
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
});
