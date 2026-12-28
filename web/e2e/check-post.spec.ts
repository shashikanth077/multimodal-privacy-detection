import { expect, test } from "@playwright/test";

// 1x1 PNG, generated in the test: no real image is ever used or stored.
const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
  "base64",
);

// Main flow: check a post → privacy report (with the image/caption/combined comparison) →
// My Checks → research area (research check, policy sandbox, other pages).
// Works against the mock (all detectors, caption keywords) and against a served model
// (only M1, real image scores): the test reads which detectors the API serves.
test("check a post end to end", async ({ page }) => {
  const problems: string[] = [];
  page.on("console", (m) => m.type() === "error" && problems.push(m.text()));
  page.on("pageerror", (e) => problems.push(e.message));

  const version = page.waitForResponse((r) => r.url().endsWith("/version"), { timeout: 90_000 });
  await page.goto("/");
  const info = await (await version).json();
  const modelMode = !info.variants.includes("M2");
  await expect(
    page.getByRole("heading", { level: 1, name: "Before you share, check what you reveal." }),
  ).toBeVisible();

  // An invented example fills image and caption (canvas card, no real person) …
  await page.getByRole("button", { name: "Student card" }).click();
  await expect(page.getByLabel("Caption", { exact: true })).toHaveValue(/First day at uni/);
  await expect(page.getByAltText("Image of the post")).toBeVisible();

  // … then the user's own post: checked with the policy on and the comparison requested.
  await page
    .getByLabel("Image", { exact: true })
    .setInputFiles({ name: "post.png", mimeType: "image/png", buffer: PNG });
  await page.getByLabel("Caption", { exact: true }).fill("Back from the hospital, insulin twice a day now.");
  if (info.history) await page.getByLabel(/Keep a record in My Checks/).check();
  await page.getByRole("button", { name: "Check My Post" }).click();
  await expect(page).toHaveURL(/\/report$/, { timeout: 90_000 });
  await expect(page.getByRole("heading", { level: 1, name: "Your privacy report" })).toBeVisible();
  await expect(
    page
      .getByRole("table", { name: "Detector predictions per category" })
      .or(page.getByText("The detector gave every category a score of 0.")),
  ).toBeVisible();
  await expect(page.getByRole("heading", { name: "Things to check" })).toBeVisible();
  const tab = (name: RegExp) => page.getByRole("tab", { name }).click();
  if (!modelMode) {
    await tab(/Policy recommendation/);
    await expect(page.getByRole("table", { name: "Policy rules that matched" })).toContainText("M03");
  }
  await tab(/Image vs caption/);
  await expect(page.getByTestId("view-image")).toBeVisible();
  if (modelMode) {
    await expect(page.getByTestId("view-caption")).toContainText("Not available");
    await expect(page.getByText(/Scores from model interim-/)).toBeVisible();
  } else {
    await expect(page.getByText(/Recommendation: Request for review/)).toBeVisible(); // mock rule M03
    await expect(page.locator("mark.caption-span").first()).toHaveText(/hospital|insulin/i);
    await expect(page.getByTestId("view-caption")).toContainText("Request for review");
  }
  await tab(/How it was decided/);
  await expect(page.getByRole("list", { name: "How this decision was made" })).toBeVisible();

  // Edit post goes back to the same draft.
  await page.getByRole("link", { name: "Edit post" }).click();
  await expect(page.getByLabel("Caption", { exact: true })).toHaveValue(/hospital/);

  const nav = page.getByRole("navigation", { name: "Main" });
  if (info.history) {
    await nav.getByRole("link", { name: "My Checks" }).click();
    const rows = page.getByRole("table", { name: "Saved checks" }).getByRole("row");
    await expect(rows.nth(1)).toBeVisible();
    await rows
      .nth(1)
      .getByRole("link", { name: /open check/i })
      .click();
    await expect(page.getByText(/keeps metadata only/)).toBeVisible();
    await expect(page.getByText(/hospital|insulin/i)).toHaveCount(0); // caption never stored
  }
  await nav.getByRole("link", { name: "How It Works" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "How It Works" })).toBeVisible();

  // Research area: technical check with detector choice, then the policy sandbox.
  await page.getByRole("link", { name: /Research & Models/ }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Models" })).toBeVisible();
  const research = page.getByRole("navigation", { name: "Research" });
  await research.getByRole("link", { name: "Research check" }).click();
  await page
    .getByLabel("Image", { exact: true })
    .setInputFiles({ name: "post.png", mimeType: "image/png", buffer: PNG });
  await page.getByRole("combobox", { name: "Detector" }).click();
  const m2 = page.getByRole("option", { name: /M2 · caption only/ });
  if (modelMode) await expect(m2).toHaveAttribute("aria-disabled", "true");
  else await expect(m2).not.toHaveAttribute("aria-disabled", "true");
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: /analyse post/i }).click();
  await expect(page).toHaveURL(/\/research\/results$/, { timeout: 90_000 });
  // Wait for the table (count() does not retry): header + at least two category rows.
  const cats = page.getByRole("table", { name: /per category/i });
  await expect(cats.getByRole("row").nth(2)).toBeVisible();

  await research.getByRole("link", { name: "Policy rules" }).click();
  const table = page.getByRole("table", { name: /rules of policy/i });
  await expect(table.getByRole("row").nth(1)).toBeVisible();
  await page.getByRole("button", { name: "Run simulation" }).click();
  await expect(page.getByLabel("Simulation result").getByRole("status")).toContainText("No warning"); // all 0

  for (const name of ["Evaluation", "Datasets", "Settings"]) {
    await research.getByRole("link", { name }).click();
    await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
  }
  expect(problems, problems.join("\n")).toEqual([]); // no CSP violations, no runtime errors
});
