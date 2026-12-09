import { expect, test } from "@playwright/test";

// 1x1 PNG, generated in the test: no real image is ever used or stored.
const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
  "base64",
);

// Main flow: dashboard → upload → detection results → history → policy (+ sandbox).
// Works against the mock (all detectors, caption keywords) and against a served model
// (only M1, real image scores): the test reads which detectors the API serves.
test("analyse a post end to end", async ({ page }) => {
  const problems: string[] = [];
  page.on("console", (m) => m.type() === "error" && problems.push(m.text()));
  page.on("pageerror", (e) => problems.push(e.message));

  const version = page.waitForResponse((r) => r.url().endsWith("/version"), { timeout: 90_000 });
  await page.goto("/");
  const info = await (await version).json();
  const modelMode = !info.variants.includes("M2");
  await expect(page.getByRole("heading", { level: 1, name: "Dashboard" })).toBeVisible();

  // User view: write a post; the check runs when Post is pressed (mock rule M03 → human review).
  const nav = page.getByRole("navigation", { name: "Main" });
  await nav.getByRole("link", { name: "Create Post" }).click();
  await page
    .getByLabel("Image", { exact: true })
    .setInputFiles({ name: "post.png", mimeType: "image/png", buffer: PNG });
  await page.getByLabel("Caption", { exact: true }).fill("Back from the hospital, insulin twice a day now.");
  await page.getByRole("button", { name: "Post", exact: true }).click();
  await expect(page.getByRole("button", { name: "Edit post" })).toBeVisible({ timeout: 90_000 });
  if (!modelMode) {
    const post = page.getByRole("button", { name: "Post after review" });
    await expect(post).toBeDisabled();
    await page.getByLabel(/I have reviewed/).check();
    await post.click();
    await expect(page.getByRole("status").filter({ hasText: "Posted (simulated)" })).toBeVisible();
  }

  await page
    .getByRole("navigation", { name: "Main" })
    .getByRole("link", { name: "Privacy Analysis" })
    .click();
  await expect(page.getByRole("note").first()).toContainText("Research prototype");
  await page
    .getByLabel("Image", { exact: true })
    .setInputFiles({ name: "post.png", mimeType: "image/png", buffer: PNG });
  await expect(page.getByAltText(/preview of the selected image/i)).toBeVisible();
  await page.getByLabel("Caption", { exact: true }).fill("Back from the hospital, insulin twice a day now.");

  await page.getByRole("combobox", { name: "Detector" }).click();
  const m2 = page.getByRole("option", { name: /M2 · caption only/ });
  if (modelMode) await expect(m2).toHaveAttribute("aria-disabled", "true");
  else await expect(m2).not.toHaveAttribute("aria-disabled", "true");
  if (modelMode) await page.keyboard.press("Escape");
  else await m2.click();
  if (info.history) await page.getByLabel(/save to history/i).check();

  await page.getByRole("button", { name: /analyse post/i }).click();
  await expect(page).toHaveURL(/\/results$/, { timeout: 90_000 });
  const status = page.getByRole("status").first();
  if (modelMode) {
    await expect(status).toBeVisible(); // any action: real scores on a 1x1 image
    await expect(page.getByText(/Scores from model interim-/)).toBeVisible();
  } else {
    await expect(status).toContainText("Human review"); // mock rule M03
    await expect(page.getByRole("list", { name: "Findings" })).toContainText("health condition");
    await expect(page.locator("mark.caption-span").first()).toHaveText(/hospital|insulin/i);
    await expect(page.getByText(/mock results/i)).toBeVisible();
  }
  const cats = page.getByRole("table", { name: /per category/i });
  expect(await cats.getByRole("row").count()).toBeGreaterThan(2);
  await expect(page.getByRole("list", { name: "How this decision was made" })).toBeVisible();

  if (info.history) {
    await page
      .getByRole("navigation", { name: "Main" })
      .getByRole("link", { name: "Analysis History" })
      .click();
    const rows = page.getByRole("table", { name: "Saved analyses" }).getByRole("row");
    await expect(rows.nth(1)).toBeVisible();
    await rows
      .nth(1)
      .getByRole("link", { name: /open analysis/i })
      .click();
    await expect(page.getByText(/History keeps metadata only/)).toBeVisible();
    await expect(page.getByText(/hospital|insulin/i)).toHaveCount(0); // caption never stored
  }

  // The Policy screen reads the policy the API serves; the sandbox runs the real engine.
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Policy Rules" }).click();
  const table = page.getByRole("table", { name: /rules of policy/i });
  await expect(table).toBeVisible();
  expect(await table.getByRole("row").count()).toBeGreaterThan(1);
  await page.getByRole("button", { name: "Run simulation" }).click();
  await expect(page.getByLabel("Simulation result").getByRole("status")).toContainText("Allow"); // all scores 0

  for (const name of ["Model Evaluation", "Dataset Explorer", "Settings"]) {
    await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name }).click();
    await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
  }
  expect(problems, problems.join("\n")).toEqual([]); // no CSP violations, no runtime errors
});
