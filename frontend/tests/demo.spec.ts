import { expect, test, type Page } from "@playwright/test";

const password = process.env.OPSPILOT_DEMO_E2E_PASSWORD;
test.skip(!password, "Run against the independently provisioned synthetic demo with disposable QA accounts");

async function signIn(page: Page, role: "analyst" | "manager") {
  await page.goto("/");
  await page.getByLabel("Email").fill(`${role}@example.invalid`);
  await page.getByLabel("Password").fill(password!);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Operations Command Center" })).toBeVisible();
}

test("independent demo serves forecasts and persists an approved simulated recommendation", async ({ page, browser, baseURL }) => {
  await signIn(page, "analyst");
  const runs = await (await page.request.get("/api/v1/forecasts/runs")).json();
  expect(runs).toHaveLength(1);
  expect(runs[0]).toMatchObject({ source: "Independently generated synthetic demo", series_count: 16 });
  await page.getByRole("link", { name: "Forecast Intelligence" }).click();
  await expect(page.getByRole("heading", { name: "Daily units" })).toBeVisible();
  await expect(page.getByText("Observed sales · Independently generated synthetic demo")).toBeVisible();
  await page.getByRole("link", { name: "Scenario Laboratory" }).click();
  await page.getByRole("button", { name: "Simulate scenario" }).click();
  await expect(page.getByRole("heading", { name: "Scenario results" })).toBeVisible();
  await page.getByRole("button", { name: "Save scenario" }).click();
  await expect(page.getByText("Scenario saved.", { exact: true })).toBeVisible();
  const response = page.waitForResponse((reply) => reply.url().endsWith("/inventory/recommendations") && reply.request().method() === "POST");
  await page.getByRole("button", { name: "Submit recommendation" }).click();
  const submitted = await response;
  expect(submitted.status()).toBe(201);
  const recommendation = await submitted.json();

  const manager = await browser.newPage({ baseURL });
  try {
    await signIn(manager, "manager");
    await manager.getByRole("link", { name: "Approval Center" }).click();
    await manager.getByRole("button", { name: `Review ${recommendation.series_id}` }).first().click();
    await manager.getByRole("button", { name: "Approve", exact: true }).click();
    const detail = await manager.request.get(`/api/v1/inventory/recommendations/${recommendation.id}`);
    await expect.poll(async () => (await (await manager.request.get(detail.url())).json()).status).toBe("approved");
    const { audit } = await (await manager.request.get(detail.url())).json();
    expect(audit.map(({ action }: { action: string }) => action)).toEqual(["submitted", "approved"]);
  } finally {
    await manager.close();
  }
});
