import { expect, test, type Page } from "@playwright/test";

async function signIn(page: Page, role: "analyst" | "manager") {
  await page.goto("/");
  await page.getByLabel("Email").fill(`${role}@example.invalid`);
  await page.getByLabel("Password").fill("browser-fixture-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Operations Command Center" })).toBeVisible();
}

test("mobile navigation restores keyboard focus and theme persists across reloads", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await signIn(page, "manager");
  const trigger = page.getByRole("button", { name: "Workspace navigation" });
  const drawer = page.getByRole("dialog", { name: "Workspace navigation" });
  await trigger.focus();
  await page.keyboard.press("Enter");
  await expect(drawer).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(drawer).toBeHidden();
  await expect(trigger).toBeFocused();
  await trigger.click();
  await drawer.getByRole("link", { name: "Administration" }).click();
  await expect(page.getByRole("heading", { name: "System Administration" })).toBeFocused();
  await expect(drawer).toBeHidden();
  await page.getByRole("button", { name: "Use dark theme" }).click();
  await page.reload();
  await expect(page.locator(".shell")).toHaveAttribute("data-theme", "dark");
  await expect(page.getByRole("button", { name: "Use light theme" })).toBeVisible();
  await trigger.click();
  await page.setViewportSize({ width: 1440, height: 1000 });
  await expect(drawer).toBeHidden();
  await expect(page.getByRole("navigation", { name: "Workspace" })).toBeVisible();
});

test("budget exposes remaining simulated risk and opens the correct scenario", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await signIn(page, "analyst");
  await page.getByRole("button", { name: "Workspace navigation" }).click();
  await page.getByRole("link", { name: "Inventory Intelligence" }).click();
  await page.locator(".product-options input").first().check();
  await page.getByLabel("Maximum purchasing spend").fill("0");
  await page.getByRole("button", { name: "Compare budget plans" }).click();
  await expect(page.getByText("Review remaining stockouts before submitting an order.")).toBeVisible();
  const result = page.getByRole("region", { name: "Budget allocation results" });
  await expect(result.getByRole("cell", { name: "28 → 28" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  const seriesId = await result.locator("tbody th").first().innerText();
  await result.getByRole("button", { name: "Inspect" }).click();
  await expect(page.getByRole("combobox", { name: "Product", exact: true })).toHaveValue(seriesId);
  await page.getByRole("button", { name: "Simulate scenario" }).click();
  await expect(page.getByRole("heading", { name: "Scenario results" })).toBeFocused();
  await expect(page.locator(".policy-item")).toHaveCount(3);
});

test("manager readiness state recovers after an explicit retry", async ({ page }) => {
  await signIn(page, "manager");
  await page.route("**/api/v1/ready", (route) => route.fulfill({ status: 503, json: { detail: "Database unavailable" } }));
  await page.getByRole("link", { name: "Administration" }).click();
  const readiness = page.locator("section").filter({ has: page.getByRole("heading", { name: "Service readiness" }) });
  await expect(readiness.getByRole("status")).toHaveText("Unavailable");
  await page.unroute("**/api/v1/ready");
  await readiness.getByRole("button", { name: "Check again" }).click();
  await expect(readiness.getByRole("status")).toHaveText("Ready");
});

test("scenario inputs wait for a product before accepting changes", async ({ page }) => {
  await signIn(page, "analyst");
  const products = "**/api/v1/forecasts/*/series";
  let releaseProducts: () => void = () => {};
  const productGate = new Promise<void>((resolve) => { releaseProducts = resolve; });
  await page.route(products, async (route) => {
    await productGate;
    await route.continue();
  });
  await page.getByRole("link", { name: "Scenario Laboratory" }).click();
  const repeated = page.getByRole("checkbox", { name: "Compare repeated ordering and disruptions" });
  try {
    await expect(page.getByText("Loading products for the scenario.")).toBeVisible();
    await expect(repeated).toHaveCount(0);
  } finally {
    releaseProducts();
  }
  await repeated.check();
  await expect(page.getByRole("checkbox", { name: "Estimate safety stock from model calibration" })).toBeVisible();
});
