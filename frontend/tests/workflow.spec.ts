import { expect, test, type Page } from "@playwright/test";

async function signIn(page: Page, role: "analyst" | "manager") {
  await page.goto("/");
  await page.getByLabel("Email").fill(`${role}@example.invalid`);
  await page.getByLabel("Password").fill("browser-fixture-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Operations Command Center" })).toBeVisible();
}

test("health recovers through the live proxy when Retry is clicked", async ({ page }) => {
  await page.addInitScript(() => Object.defineProperty(AbortSignal, "any", { value: undefined }));
  await page.route("**/api/v1/health", (route) => route.abort("connectionrefused"));
  await page.goto("/");
  await expect(page.getByText("Backend connection failed.")).toBeVisible();
  await page.unroute("**/api/v1/health");
  await page.getByRole("button", { name: "Retry" }).click();
  await expect(page.getByText("Backend connected.")).toBeVisible();
});

test("analyst submits a real API scenario and manager approval is audited", async ({ baseURL, browser, page }) => {
  await signIn(page, "analyst");
  await page.getByRole("link", { name: "Forecast Intelligence" }).click();
  await expect(page.getByRole("heading", { name: "Daily units" })).toBeVisible();
  await page.getByRole("combobox", { name: "Model", exact: true }).selectOption("seasonal_naive");
  await expect(page.getByText("Seasonal naive projects 28 days.", { exact: false })).toBeVisible();
  await page.getByRole("link", { name: "Scenario Laboratory" }).click();
  await page.getByLabel("Daily demand error standard deviation").fill("4");
  await page.getByRole("button", { name: "Simulate scenario" }).click();
  await expect(page.getByRole("heading", { name: "Scenario results" })).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "Backorder cost" })).toBeVisible();
  await page.getByRole("button", { name: "Save scenario" }).click();
  await expect(page.getByText("Scenario saved.", { exact: true })).toBeVisible();
  const submitted = page.waitForResponse((response) =>
    response.url().endsWith("/inventory/recommendations") && response.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Submit recommendation" }).click();
  const result = await submitted;
  expect(result.status()).toBe(201);
  const recommendation = await result.json();
  await expect(page.getByText("for manager approval.", { exact: false })).toBeVisible();

  const manager = await browser.newPage({ baseURL });
  try {
    await signIn(manager, "manager");
    const row = manager.getByRole("row").filter({ hasText: recommendation.series_id });
    await row.first().getByRole("button", { name: /Review/ }).click();
    await expect(manager.getByText(/Historical simulation.*Forecast origin.*Covers/)).toBeVisible();
    await expect(manager.getByRole("heading", { name: "Saved inventory assumptions" })).toBeVisible();
    await manager.getByLabel(/Decision reason/).fill("Verified opening inventory");
    const decided = manager.waitForResponse((response) =>
      response.url().endsWith(`/${recommendation.id}/decision`),
    );
    await manager.getByRole("button", { name: "Approve", exact: true }).click();
    expect((await decided).status()).toBe(200);
    await expect(manager.getByText("Verified opening inventory", { exact: true })).toBeVisible();
    const persisted = await page.request.get(`/api/v1/inventory/recommendations/${recommendation.id}`);
    expect(persisted.status()).toBe(200);
    expect((await persisted.json()).audit.map(({ action }: { action: string }) => action)).toEqual(["submitted", "approved"]);
  } finally {
    await manager.close();
  }
});

test("complete zero forecasts are visible and an incomplete forecast offers retry", async ({ page }) => {
  await signIn(page, "analyst");
  const pattern = "**/api/v1/forecasts/*/series/*?model=lightgbm";
  await page.getByRole("link", { name: "Forecast Intelligence" }).click();
  const picker = page.getByRole("combobox", { name: "Model", exact: true });
  await picker.selectOption("seasonal_naive");
  await page.route(pattern, (route) => route.fulfill({
    status: 409, json: { detail: "Published forecast does not cover 28 complete days" },
  }));
  await picker.selectOption("lightgbm");
  await expect(page.getByRole("alert")).toContainText("28 complete days");
  await expect(page.locator("[data-zero-forecast]")).toHaveCount(0);
  await page.unroute(pattern);
  await page.getByRole("button", { name: "Retry forecast" }).click();
  await expect(page.getByText("All 28 forecast days are present and predict zero units.")).toBeVisible();
  const zeroMarkers = page.locator("[data-zero-forecast]");
  await expect(zeroMarkers).toHaveCount(28);
  expect((await zeroMarkers.first().boundingBox())?.height).toBeGreaterThan(0);
});
