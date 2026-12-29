// Records the approval walkthrough against a running `mcp-shield demo` (a real gateway with synthetic data).
//   node scripts/record_demo.mjs <console token> <output directory>
// Convert the video with ffmpeg as described in docs/development.md.
import { createRequire } from "node:module";

const { chromium } = createRequire(new URL("../frontend/package.json", import.meta.url))("@playwright/test");
const [token, output] = process.argv.slice(2);
if (!token || !output) throw new Error("usage: node scripts/record_demo.mjs <token> <output directory>");
const base = process.env.SHIELD_URL ?? "http://127.0.0.1:8787";
const size = { width: 1280, height: 800 };

const browser = await chromium.launch();
const context = await browser.newContext({ viewport: size, recordVideo: { dir: output, size } });
const page = await context.newPage();
page.setDefaultTimeout(8000);
const pause = (ms) => page.waitForTimeout(ms);
const run = async (scenario) => {
  await page.getByRole("button", { name: scenario }).click();
  await pause(900);
  await page.getByRole("button", { name: "Run through gateway" }).click();
  await page.getByRole("status").filter({ hasText: "Execution" }).waitFor();
  await pause(2200);
};

await page.goto(`${base}/#token=${token}`);
await page.getByText("Gateway online").waitFor();
await pause(1800);
await page.getByRole("link", { name: "Playground" }).click();
await pause(700);
await run("Poisoned tool description");
await run("Refund that needs approval");
await page.getByRole("link", { name: "Decide in the Approval Center" }).click();
await pause(1800);
await page.getByLabel(/Note for the record/).first().pressSequentially("Outage confirmed", { delay: 40 });
await page.getByRole("button", { name: "Approve once" }).first().click();
await pause(1800);
await page.getByRole("link", { name: "Playground" }).click();
await run("Refund that needs approval");
await page.getByRole("link", { name: "Audit log" }).click();
await pause(2200);
const video = page.video();
await context.close();
await browser.close();
console.log(await video.path());
