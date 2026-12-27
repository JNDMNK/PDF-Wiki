import { readFileSync } from "node:fs";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const app = JSON.parse(readFileSync(new URL("../app.json", import.meta.url), "utf-8"));

export default defineConfig({
  plugins: [
    react(),
    { name: "app-title", transformIndexHtml: (html) => html.replaceAll("%APP_TITLE%", app.title) },
  ],
  server: { proxy: { "/api": "http://localhost:3003", "/manifest.webmanifest": "http://localhost:3003" } },
  test: { environment: "jsdom" },
} as never);
