// Captures the running dashboard. Usage, from the repository root while `mcp-shield demo` runs:
//   node scripts/capture.mjs <console token> <output directory> [--mobile]
import { createRequire } from "node:module";
import { mkdirSync } from "node:fs";

const { chromium } = createRequire(new URL("../frontend/package.json", import.meta.url))("@playwright/test");
const [token, output, flag] = process.argv.slice(2);
if (!token || !output) throw new Error("usage: node scripts/capture.mjs <token> <output directory> [--mobile]");
mkdirSync(output, { recursive: true });
const base = process.env.SHIELD_URL ?? "http://127.0.0.1:8787";
const pages = ["", "approvals", "threats", "tools", "audit", "policy", "playground", "benchmark", "health"];
const viewport = flag === "--mobile" ? { width: 390, height: 844 } : { width: 1440, height: 900 };

const browser = await chromium.launch();
const page = await browser.newPage({ viewport, deviceScaleFactor: flag === "--mobile" ? 2 : 1.5 });
const problems = [];
page.on("console", (message) => message.type() === "error" && problems.push(message.text()));
page.on("pageerror", (error) => problems.push(String(error)));
await page.goto(`${base}/#token=${token}`);
await page.getByText("Gateway online").waitFor();
for (const name of pages) {
  await page.goto(`${base}/${name}`);
  await page.waitForLoadState("networkidle");
  await page.waitForTimeout(400);
  if (name === "playground") {
    await page.getByRole("button", { name: "Poisoned tool description" }).click();
    await page.getByRole("button", { name: "Run through gateway" }).click();
    await page.getByText("Gateway decision").waitFor();
    await page.waitForTimeout(300);
  }
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  if (overflow > 0) problems.push(`/${name} overflows by ${overflow}px`);
  await page.screenshot({ path: `${output}/${name || "overview"}.png` });
}
await browser.close();
console.log(problems.length ? problems.join("\n") : "No console errors and no horizontal overflow.");
