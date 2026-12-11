import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  workers: 1,
  use: {
    baseURL: process.env.OPSPILOT_E2E_URL ?? "http://127.0.0.1:5173",
    channel: process.env.OPSPILOT_BROWSER_CHANNEL || undefined,
    trace: "retain-on-failure",
  },
});
