import { defineConfig, devices } from "@playwright/test";
import { PORT, STUB } from "./e2e/ports";

const python = process.env.MEDPLAIN_PYTHON ?? (process.platform === "win32" ? "..\\backend\\.venv\\Scripts\\python.exe" : "../backend/.venv/bin/python");

export default defineConfig({
  testDir: "e2e",
  outputDir: `test-results/${PORT}`,
  // One server and one database are shared, so journeys run one after another.
  workers: 1,
  timeout: 90_000,
  expect: { timeout: 10_000 },
  reporter: [["list"]],
  use: { ...devices["Desktop Chrome"], baseURL: `http://127.0.0.1:${PORT}`, trace: "retain-on-failure", viewport: { width: 1280, height: 900 } },
  webServer: { command: `${python} e2e/server.py ${PORT} ${STUB}`, url: `http://127.0.0.1:${PORT}/api/health`, timeout: 60_000, reuseExistingServer: false },
});
