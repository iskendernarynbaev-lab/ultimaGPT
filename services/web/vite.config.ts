import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const withoutPrefix = (path: string) => path.replace(/^\/api/, "");

// Те же правила, что в nginx.conf: браузер знает только один адрес.
export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 3000,
    strictPort: true,
    proxy: {
      "^/api/(auth|users)/": {
        target: "http://127.0.0.1:8001",
        rewrite: withoutPrefix,
      },
      "^/api/(models|keys|approvals|workspace)(/|$)": {
        target: "http://127.0.0.1:8002",
        rewrite: withoutPrefix,
      },
      "^/api/sources(/|$)": {
        target: "http://127.0.0.1:8003",
        rewrite: withoutPrefix,
      },
      "/api/": { target: "http://127.0.0.1:8000", rewrite: withoutPrefix },
    },
  },
  test: { environment: "jsdom", restoreMocks: true, unstubGlobals: true },
});
