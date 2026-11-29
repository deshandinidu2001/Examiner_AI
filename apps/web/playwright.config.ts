import { defineConfig } from "@playwright/test";

const baseURL = process.env.EXAMINER_E2E_URL ?? "http://127.0.0.1:3211";

export default defineConfig({
  testDir: "./e2e",
  outputDir: "../../output/playwright/exam",
  use: { baseURL, browserName: "chromium", headless: true },
  webServer: process.env.EXAMINER_E2E_URL ? undefined : {
    command: "npm run dev -- --port 3211",
    url: baseURL,
    reuseExistingServer: true,
    timeout: 30000,
  },
});
