import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// `make dev` serves this on :5173 and passes API calls to the Python app.
const backend = process.env.BACKEND_URL ?? "http://127.0.0.1:8090";

export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": backend } },
});
