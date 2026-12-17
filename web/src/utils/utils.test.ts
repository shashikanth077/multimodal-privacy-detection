import { ACTIONS } from "../types/api";
import { ACTION_META } from "./actions";
import { categoryLabel, num, pct, scoreText, thresholdWord } from "./format";
import { analysisSchema, imageProblem } from "./validation";

test("score words follow the category threshold, not a fixed scale", () => {
  expect(thresholdWord(0.44, 0.26)).toBe("above threshold");
  expect(thresholdWord(0.26, 0.26)).toBe("above threshold");
  expect(thresholdWord(0.9, 0.95)).toBe("below threshold");
  expect(thresholdWord(0.44, null)).toBeNull();
});

test("missing numbers are shown as n/a, never as zero", () => {
  expect(num(null)).toBe("n/a");
  expect(pct(undefined)).toBe("n/a");
  expect(num(0.1234, 3)).toBe("0.123");
  expect(categoryLabel("address_or_identifier")).toBe("Address or identifier");
});

test("five actions, strictly ordered by severity, each with icon + word", () => {
  expect(ACTIONS.map((a) => ACTION_META[a].severity)).toEqual([0, 1, 2, 3, 4]);
  for (const a of ACTIONS) {
    expect(ACTION_META[a].label.length).toBeGreaterThan(2);
    expect(ACTION_META[a].icon).toBeTruthy();
  }
});

test("image validation mirrors the API limits", () => {
  expect(imageProblem(null)).toMatch(/choose/);
  expect(imageProblem(new File(["x"], "a.gif", { type: "image/gif" }))).toMatch(/not supported/);
  expect(imageProblem(new File([], "a.png", { type: "image/png" }))).toMatch(/empty/);
  const big = new File([new Uint8Array(5 * 1024 * 1024 + 1)], "a.png", { type: "image/png" });
  expect(imageProblem(big)).toMatch(/too large/);
  expect(imageProblem(new File(["x"], "a.webp", { type: "image/webp" }))).toBeNull();
});

test("caption limit and variants in the form schema", () => {
  const base = {
    image: new File(["x"], "a.png", { type: "image/png" }),
    caption: "",
    variant: "M4",
    policy_on: true,
    save_history: false,
  };
  expect(analysisSchema.safeParse(base).success).toBe(true);
  expect(analysisSchema.safeParse({ ...base, caption: "x".repeat(2201) }).success).toBe(false);
  expect(analysisSchema.safeParse({ ...base, variant: "M9" }).success).toBe(false);
});

test("scoreText never shows a below-threshold score as equal to the threshold", () => {
  expect(scoreText(0.1992, 0.2)).toBe("0.199");
  expect(scoreText(0.33, 0.44)).toBe("0.33");
  expect(scoreText(0.4, 0.4)).toBe("0.40");
  expect(scoreText(0.41, null)).toBe("0.41");
});
