import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Production build is served by the FastAPI app from src/rcpt/web/static.
export default defineConfig({
  plugins: [react()],
  build: { outDir: "../src/rcpt/web/static", emptyOutDir: true },
  server: { port: 5173, proxy: { "/api": "http://127.0.0.1:8470" } },
});
