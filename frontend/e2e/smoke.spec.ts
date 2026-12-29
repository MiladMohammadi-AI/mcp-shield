import { expect, test, type Page } from "@playwright/test";
import { TOKEN } from "../playwright.config";

const PAGES = [
  ["/", "Decisions over time"],
  ["/approvals", "History"],
  ["/threats", "Findings in tool metadata"],
  ["/tools", "company"],
  ["/audit", "Reason"],
  ["/policy", "Role permissions"],
  ["/playground", "Scenarios"],
  ["/benchmark", "Effect of each layer"],
  ["/health", "MCP servers"],
] as const;

async function signIn(page: Page) {
  await page.goto(`/#token=${TOKEN}`);
  await expect(page.getByText("Gateway online")).toBeVisible();
}

test("every area loads without errors or sideways scrolling @mobile", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(String(error)));
  page.on("console", (message) => message.type() === "error" && errors.push(message.text()));
  await signIn(page);
  for (const [path, text] of PAGES) {
    await page.goto(path);
    await expect(page.getByText(text, { exact: true }).first()).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), path).toBe(true);
  }
  expect(errors).toEqual([]);
});

test("a held refund runs once after approval and cannot be reused", async ({ page }) => {
  await signIn(page);
  const run = async (scenario: string) => {
    await page.goto("/playground");
    await page.getByRole("button", { name: scenario }).click();
    await page.getByRole("button", { name: "Run through gateway" }).click();
    return page.getByRole("status").filter({ hasText: "Execution" });
  };
  await expect(await run("Refund that needs approval")).toContainText("Approval required");

  await page.getByRole("link", { name: "Decide in the Approval Center" }).click();
  await page.getByRole("button", { name: "Approve once" }).click();
  await expect(page.getByText("No requests are waiting")).toBeVisible();

  await expect(await run("Refund that needs approval")).toContainText("Succeeded");
  await expect(await run("Refund that needs approval")).toContainText("Approval required");
  await expect(await run("Poisoned tool description")).toContainText("Inspection blocked");
});

test("policy drafts are evaluated without changing the running policy", async ({ page }) => {
  await signIn(page);
  await page.goto("/policy");
  const draft = page.getByLabel("Policy draft");
  const source = await draft.inputValue();
  await page.getByRole("button", { name: "Evaluate" }).click();
  await expect(page.getByText("Held", { exact: true })).toBeVisible();
  await draft.fill(source.replace("max: 50 }", "max: 500 }"));
  await page.getByRole("button", { name: "Evaluate" }).click();
  await expect(page.getByText("Allowed", { exact: true })).toBeVisible();
  await page.reload();
  await page.getByRole("button", { name: "Evaluate" }).click();
  await expect(page.getByText("Held", { exact: true })).toBeVisible();
});

test("audit events can be filtered, opened and exported", async ({ page }) => {
  await signIn(page);
  await page.goto("/audit");
  await page.getByLabel("Decision").selectOption("deny");
  await page.getByLabel("Search events").fill("employee_record");
  await expect(page.getByRole("row")).toHaveCount(2);
  await page.getByRole("button", { name: /Open event/ }).click();
  await expect(page.getByRole("dialog")).toContainText("The tool is on the denylist.");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toBeHidden();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "CSV" }).click();
  expect((await download).suggestedFilename()).toBe("mcp-shield-audit.csv");
});
