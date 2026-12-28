import { expect, type Page, test } from "@playwright/test";

// Follows defence/demo-script.md step by step, with pauses so a viewer can read the screen.
// The image is drawn synthetically at run time (no photo of a real person, nothing committed).
const CAPTION = "Back from the hospital again, insulin twice a day now.";
const pause = (page: Page, ms = 1800) => page.waitForTimeout(ms);

async function syntheticImage(page: Page): Promise<Buffer> {
  const dataUrl = await page.evaluate(() => {
    const c = document.createElement("canvas");
    c.width = 640;
    c.height = 640;
    const g = c.getContext("2d")!;
    const sky = g.createLinearGradient(0, 0, 0, 640);
    sky.addColorStop(0, "#9ec9f0");
    sky.addColorStop(1, "#e9f2fb");
    g.fillStyle = sky;
    g.fillRect(0, 0, 640, 640);
    g.fillStyle = "#d9d4cc";
    g.fillRect(90, 220, 460, 380); // building
    g.fillStyle = "#8aa4bf";
    for (let r = 0; r < 3; r++) for (let k = 0; k < 4; k++) g.fillRect(120 + k * 105, 260 + r * 95, 70, 60);
    g.fillStyle = "#c62828";
    g.fillRect(270, 140, 100, 100); // sign
    g.fillStyle = "#fff";
    g.fillRect(310, 155, 20, 70);
    g.fillRect(285, 180, 70, 20);
    return c.toDataURL("image/png");
  });
  return Buffer.from(dataUrl.split(",")[1], "base64");
}

test("defence demo", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible({ timeout: 90_000 });
  await pause(page, 2500);

  const png = await syntheticImage(page);
  await page
    .getByLabel("Image", { exact: true })
    .setInputFiles({ name: "demo.png", mimeType: "image/png", buffer: png });
  await pause(page);
  await page.getByLabel("Caption", { exact: true }).pressSequentially(CAPTION, { delay: 35 });
  await pause(page);

  await page.getByRole("button", { name: "Check My Post" }).click();
  await expect(page).toHaveURL(/\/report$/, { timeout: 90_000 });
  await pause(page, 3000);
  await page.locator("#found-h").scrollIntoViewIfNeeded();
  await pause(page, 3000);
  for (const name of [
    /Detector predictions/,
    /Policy recommendation/,
    /Image vs caption/,
    /How it was decided/,
  ]) {
    await page.getByRole("tab", { name }).click();
    await page.locator("#details-h").scrollIntoViewIfNeeded();
    await pause(page, 3000);
  }

  await page.getByRole("link", { name: /Research & Models/ }).click();
  const research = page.getByRole("navigation", { name: "Research" });
  await research.getByRole("link", { name: "Policy rules" }).click();
  await expect(page.getByRole("table", { name: /rules of policy/i })).toBeVisible();
  await pause(page, 2500);
  await page.getByRole("button", { name: "Run simulation" }).click();
  await pause(page, 2500);
  await research.getByRole("link", { name: "Evaluation" }).click();
  await pause(page, 3000);
});
