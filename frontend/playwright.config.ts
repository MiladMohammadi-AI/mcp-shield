import { readFileSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { defineConfig, devices } from "@playwright/test";

const root = resolve(import.meta.dirname, "..");
const port = 8799;
export const TOKEN = "e2e-console-token-0123456789";

// Playwright loads this file once per process, and only the first one may choose the database.
process.env.SHIELD_E2E_RUN ??= String(Date.now());
const config = join(root, "config", ".e2e.yaml");
const demo = readFileSync(join(root, "config", "demo.yaml"), "utf-8");
writeFileSync(config, demo.replace("../data/demo.db", `../data/e2e-${process.env.SHIELD_E2E_RUN}.db`));

const python =
  process.env.SHIELD_PYTHON ?? join(root, process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python");

export default defineConfig({
  testDir: "e2e",
  workers: 1,
  retries: 0,
  reporter: "list",
  use: { baseURL: `http://127.0.0.1:${port}` },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "mobile", use: { ...devices["Pixel 7"] }, grep: /@mobile/, dependencies: ["desktop"] },
  ],
  webServer: {
    command: `"${python}" -m mcp_shield demo -c "${config}" --port ${port}`,
    cwd: root,
    url: `http://127.0.0.1:${port}/api/health`,
    env: { SHIELD_CONSOLE_TOKEN: TOKEN },
    timeout: 60_000,
  },
});
