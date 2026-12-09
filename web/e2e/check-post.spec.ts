import { expect, test } from "@playwright/test";

// 1x1 PNG, generated in the test: no real image is ever used or stored.
const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
  "base64",
);

// Works against the mock (all detectors, caption keywords) and against a served model
// (only M1, real image scores): the test reads which detectors the app offers.
test("check a post end to end", async ({ page }) => {
  const problems: string[] = [];
  page.on("console", (m) => m.type() === "error" && problems.push(m.text()));
  page.on("pageerror", (e) => problems.push(e.message));

  // The app asks the API which detectors it serves; wait for that answer before branching.
  const version = page.waitForResponse((r) => r.url().endsWith("/version"), { timeout: 90_000 });
  await page.goto("/");
  const served: string[] = (await (await version).json()).variants;
  const modelMode = !served.includes("M2");
  await expect(page.getByRole("note")).toContainText("Research prototype");
  await page.getByLabel("Image", { exact: true }).setInputFiles({ name: "post.png", mimeType: "image/png", buffer: PNG });
  await page.getByLabel("Caption", { exact: true }).fill("Back from the hospital, insulin twice a day now.");
  await page.getByText("Research settings").click();
  const m2 = page.getByLabel("Detector").locator('option[value="M2"]');
  await expect(m2).toHaveJSProperty("disabled", modelMode);

  if (modelMode) {
    await expect(page.getByLabel("Detector")).toHaveValue("M1");
    await page.getByRole("button", { name: "Check my post" }).click();
    await expect(page.getByRole("status")).toBeVisible(); // any action: real scores on a 1x1 image
    await expect(page.getByText(/model interim-/)).toBeVisible();
    await expect(page.getByText(/mock results/i)).toHaveCount(0);
  } else {
    await page.getByLabel("Detector").selectOption("M2");
    await page.getByRole("button", { name: "Check my post" }).click();
    await expect(page.getByRole("status")).toContainText("Please review"); // mock rule M03
    const card = page.getByRole("list", { name: "Findings" }).getByRole("listitem").first();
    await expect(card).toContainText("health condition");
    await expect(card.locator("mark").first()).toHaveText(/hospital|insulin/i);
    await expect(page.getByText(/mock results/i)).toBeVisible();
  }
  await expect(page.getByRole("heading", { level: 2 })).toBeFocused();
  // The Policy screen reads the policy the API serves (D-062): same version as the answer.
  await page.getByRole("button", { name: "Policy" }).click();
  const table = page.getByRole("table", { name: /rules of policy/i });
  await expect(table).toBeVisible();
  expect(await table.getByRole("row").count()).toBeGreaterThan(1);
  expect(problems, problems.join("\n")).toEqual([]); // no CSP violations, no runtime errors
});
