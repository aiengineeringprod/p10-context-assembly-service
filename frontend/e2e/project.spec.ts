import { expect, test } from "@playwright/test";
import { fileURLToPath } from "node:url";
import { join } from "node:path";

const KEY = process.env.P10_API_KEY || "";
const screenshots = process.env.P10_SCREENSHOT_DIR ||
  fileURLToPath(new URL("../../docs/screenshots", import.meta.url));

test.describe("P10 context assembly", () => {
  test("connects, runs a scenario, shows the budget and decisions, and reads the API Explorer", async ({ page }) => {
    if (!KEY) throw new Error("P10_API_KEY is required for end-to-end testing");
    await page.goto("/");
    await page.getByLabel("API key").fill(KEY);
    await page.getByRole("button", { name: "Connect" }).click();
    await expect(page.getByText("Connected workspace")).toBeVisible();
    await page.getByRole("button", { name: "Assemble context", exact: true }).click();
    await expect(page.getByLabel("Rendered context")).toContainText("annual leave");
    await page.screenshot({ path: join(screenshots, "assembly-lab.png"), fullPage: true });
    await page.locator(".scenario").filter({ hasText: "Budget squeeze with three long documents" })
      .getByRole("button", { name: "Run scenario" }).click();
    await expect(page.getByRole("img", { name: /tokens kept/ })).toBeVisible();
    await expect(page.getByText(/Truncated to the remaining budget/)).toBeVisible();
    await page.screenshot({ path: join(screenshots, "context-budget.png"), fullPage: true });
    await page.locator(".scenario").filter({ hasText: "Prompt injection inside retrieved content" })
      .getByRole("button", { name: "Run scenario" }).click();
    await expect(page.getByText("Instruction-like text from untrusted content").first()).toBeVisible();
    await page.screenshot({ path: join(screenshots, "injection-quarantine.png"), fullPage: true });
    await page.getByRole("button", { name: "Corpus", exact: true }).click();
    await page.getByRole("button", { name: "Store item" }).click();
    await expect(page.getByRole("heading", { name: "Travel policy" })).toBeVisible();
    await page.screenshot({ path: join(screenshots, "corpus.png"), fullPage: true });
    await page.getByRole("button", { name: "History", exact: true }).click();
    await expect(page.locator(".history-row")).toHaveCount(3);
    await page.screenshot({ path: join(screenshots, "history.png"), fullPage: true });
    for (const [label, filename] of [
      ["About this Project", "knowledge-base.png"], ["Code Explained", "code-explained.png"],
      ["Tools & Frameworks", "tools-frameworks.png"], ["Term Glossary", "term-glossary.png"],
    ]) {
      await page.getByRole("button", { name: label, exact: true }).click();
      if (label === "Code Explained") await expect(page.locator(".source-code")).toContainText("def ");
      await page.screenshot({ path: join(screenshots, filename), fullPage: true });
    }
    await page.getByRole("button", { name: /API Explorer/ }).click();
    await expect(page.getByText("/api/v1/assemblies").first()).toBeVisible();
    await page.getByRole("button", { name: "Show interactive Swagger" }).click();
    await expect(page.frameLocator("iframe").locator(".swagger-ui")).toBeVisible();
    await page.screenshot({ path: join(screenshots, "api-explorer.png"), fullPage: true });
    await page.setViewportSize({ width: 390, height: 844 });
    await page.getByRole("button", { name: "Assembly Lab", exact: true }).click();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth))
      .toBeLessThanOrEqual(1);
    await page.screenshot({ path: join(screenshots, "mobile.png"), fullPage: true });
  });

  test("Check My Understanding is at the bottom of the menu and grades a track", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Check My Understanding" }).click();
    await expect(page.getByRole("heading", { name: "Check My Understanding" })).toBeVisible();
    const menu = page.getByRole("button", { name: "Check My Understanding" });
    await expect(menu.locator("..")).toHaveClass("sidebar-bottom");
    const tracks = page.getByLabel("Quiz categories").getByRole("button");
    for (let track = 0; track < await tracks.count(); track += 1) {
      await tracks.nth(track).click();
      await expect(page.locator("article.question")).toHaveCount(7);
      const grade = page.getByRole("button", { name: "Check all 7 answers" });
      await expect(grade).toBeDisabled();
      for (let index = 0; index < 7; index += 1) {
        await page.locator("article.question").nth(index).getByRole("button").first().click();
      }
      await grade.click();
      await expect(page.getByRole("status")).toContainText("/ 7 correct");
    }
    await page.screenshot({ path: join(screenshots, "check-my-understanding.png"), fullPage: true });
  });
});
