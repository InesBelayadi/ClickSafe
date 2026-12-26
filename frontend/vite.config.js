import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The API serves the built site at /app/. Port 3000 is in the API's default CORS list.
export default defineConfig({
  base: "/app/",
  plugins: [react()],
  server: { port: 3000 },
  build: { chunkSizeWarningLimit: 700 },
});
