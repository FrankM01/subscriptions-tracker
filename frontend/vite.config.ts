import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    proxy: {
      "/auth": "http://127.0.0.1:8000",
      "/subscriptions": "http://127.0.0.1:8000",
      "/utilities": "http://127.0.0.1:8000",
      "/debts": "http://127.0.0.1:8000",
      "/incomes": "http://127.0.0.1:8000",
      "/income-categories": "http://127.0.0.1:8000",
      "/income-accounts": "http://127.0.0.1:8000",
      "/expenses": "http://127.0.0.1:8000",
      "/expense-categories": "http://127.0.0.1:8000",
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: "./src/shared/test/setup.ts",
    css: true,
    exclude: ["**/node_modules/**", "**/dist/**", "e2e/**", "scripts/**"],
  },
});
