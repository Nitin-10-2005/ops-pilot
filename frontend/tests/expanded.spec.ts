import { expect, test, type Page } from "@playwright/test";

const screenshots = process.env.OPSPILOT_SCREENSHOT_DIR;
test.skip(!screenshots, "Requires the isolated expanded M5 workspace");

async function signIn(page: Page, role: "analyst" | "manager") {
  await page.goto("/");
  await page.getByLabel("Email").fill(`${role}@example.invalid`);
  await page.getByLabel("Password").fill("browser-fixture-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Operations Command Center" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Forecast overview" })).toBeVisible();
}

async function capture(page: Page, name: string) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: `${screenshots}/${name}.png`, fullPage: true });
}

test("expanded forecast, budget, observatory, and data quality at desktop size", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await signIn(page, "analyst");
  expect((await page.request.get("/api/v1/operations/administration")).status()).toBe(403);
  await capture(page, "command-center-desktop");
  await page.getByRole("link", { name: "Forecast Intelligence" }).click();
  await expect(page.locator(".interactive-forecast canvas").first()).toBeVisible();
  await page.getByRole("combobox", { name: "Store", exact: true }).selectOption("TX_1");
  await expect(page.locator(".interactive-forecast canvas").first()).toBeVisible();
  await capture(page, "forecast-desktop");
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export CSV" }).click();
  expect((await download).suggestedFilename()).toMatch(/\.csv$/);
  await page.getByRole("link", { name: "Model Observatory" }).click();
  await expect(page.getByRole("heading", { name: "Tree feature importance" })).toBeVisible();
  await page.getByRole("link", { name: "Data Quality Center" }).click();
  await expect(page.getByRole("heading", { name: "Historical drift check" })).toBeVisible();
  await page.getByRole("link", { name: "Inventory Intelligence" }).click();
  await page.locator(".product-options input").first().check();
  await page.locator(".product-options input").nth(1).check();
  await page.getByRole("button", { name: "Compare budget plans" }).click();
  await expect(page.getByRole("heading", { name: "Simulated budget allocation" })).toBeVisible();
});

test("persists a repeated inventory simulation on tablet", async ({ page }) => {
  await page.setViewportSize({ width: 820, height: 1050 });
  await signIn(page, "analyst");
  await page.getByRole("button", { name: "Workspace navigation" }).click();
  await page.getByRole("link", { name: "Scenario Laboratory" }).click();
  await page.getByRole("checkbox", { name: "Compare repeated ordering and disruptions" }).check();
  await page.getByRole("checkbox", { name: "Estimate safety stock from model calibration" }).check();
  await page.getByRole("button", { name: "Simulate scenario" }).click();
  await expect(page.getByRole("columnheader", { name: "Fill rate" })).toBeVisible();
  await page.getByRole("button", { name: "Save scenario" }).click();
  await expect(page.getByText("Scenario saved.", { exact: true })).toBeVisible();
  await capture(page, "scenario-tablet");
});

test("manager administration and dark mode fit a mobile viewport", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await signIn(page, "manager");
  await page.getByRole("button", { name: "Use dark theme" }).click();
  await page.getByRole("button", { name: "Workspace navigation" }).click();
  await page.getByRole("link", { name: "Administration" }).click();
  await expect(page.getByRole("heading", { name: "Workspace controls" })).toBeVisible();
  await capture(page, "administration-mobile-dark");
});

test("forecast range buttons redraw the chart and retain the selected range when changing theme", async ({ page }) => {
  await signIn(page, "analyst");
  await page.getByRole("link", { name: "Forecast Intelligence" }).click();
  const canvas = page.locator(".interactive-forecast canvas").first();
  await expect(canvas).toBeVisible();
  const original = await canvas.evaluate((element: HTMLCanvasElement) => element.toDataURL());
  const range = page.getByRole("button", { name: "Forecast window" });
  await range.click();
  await expect(range).toHaveAttribute("aria-pressed", "true");
  await expect.poll(() => canvas.evaluate((element: HTMLCanvasElement) => element.toDataURL())).not.toBe(original);
  const zoomed = await canvas.evaluate((element: HTMLCanvasElement) => element.toDataURL());
  await page.getByRole("button", { name: "Use dark theme" }).click();
  await expect(range).toHaveAttribute("aria-pressed", "true");
  await expect.poll(() => canvas.evaluate((element: HTMLCanvasElement) => element.toDataURL())).not.toBe(zoomed);
  await page.getByRole("button", { name: "All dates" }).click();
  await expect(range).toHaveAttribute("aria-pressed", "false");
});
