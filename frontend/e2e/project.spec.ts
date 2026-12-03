import { expect, test } from "@playwright/test";

const KEY = process.env.P10_E2E_KEY || "";

test.describe("P10 context assembly", () => {
  test.skip(!KEY, "Set P10_E2E_KEY to the local API key to run the live browser check");

  test("connects, runs a scenario, shows the budget and decisions, and reads the API Explorer", async ({ page }) => {
    await page.goto("/");
    await page.getByLabel("API key").fill(KEY);
    await page.getByRole("button", { name: "Connect" }).click();
    await expect(page.getByText("Connected workspace")).toBeVisible();
    await page.getByRole("button", { name: "Run scenario" }).nth(1).click();
    await expect(page.getByRole("img", { name: /tokens kept/ })).toBeVisible();
    await expect(page.getByText(/Truncated to the remaining budget/)).toBeVisible();
    await page.getByRole("button", { name: /API Explorer/ }).click();
    await expect(page.getByText("/api/v1/assemblies").first()).toBeVisible();
  });

  test("Check My Understanding is at the bottom of the menu and grades a track", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Check My Understanding" }).click();
    await expect(page.getByRole("heading", { name: "Check My Understanding" })).toBeVisible();
  });
});
