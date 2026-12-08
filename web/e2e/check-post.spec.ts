import { expect, test } from "@playwright/test";

// 1x1 PNG, generated in the test: no real image is ever used or stored.
const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
  "base64",
);

test("check a post end to end against the mock API", async ({ page }) => {
  const problems: string[] = [];
  page.on("console", (m) => m.type() === "error" && problems.push(m.text()));
  page.on("pageerror", (e) => problems.push(e.message));

  await page.goto("/");
  await expect(page.getByRole("note")).toContainText("Research prototype");
  await page.getByLabel("Image", { exact: true }).setInputFiles({ name: "post.png", mimeType: "image/png", buffer: PNG });
  await page.getByLabel("Caption", { exact: true }).fill("Back from the hospital, insulin twice a day now.");
  await page.getByText("Research settings").click();
  await page.getByLabel("Detector").selectOption("M2");
  await page.getByRole("button", { name: "Check my post" }).click();

  const status = page.getByRole("status");
  await expect(status).toContainText("Please review"); // mock rule M03 (health → request_review)
  const card = page.getByRole("list", { name: "Findings" }).getByRole("listitem").first();
  await expect(card).toContainText("health condition");
  await expect(card.locator("mark").first()).toHaveText(/hospital|insulin/i);
  await expect(page.getByText(/mock results/i)).toBeVisible();
  await expect(page.getByRole("heading", { level: 2 })).toBeFocused();
  expect(problems, problems.join("\n")).toEqual([]); // no CSP violations, no runtime errors
});
