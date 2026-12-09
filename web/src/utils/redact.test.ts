import { analyzeResponse } from "../test/fixtures";
import type { AnalyzeResponse } from "../types/api";
import { maskPlan, mergeSpans, redactCaption } from "./redact";

test("redaction keeps length and merges overlapping spans", () => {
  expect(
    redactCaption("my salary and bank", [
      { start: 3, end: 9 },
      { start: 14, end: 18 },
    ]),
  ).toBe("my ██████ and ████");
  expect(
    mergeSpans(
      [
        { start: 2, end: 6 },
        { start: 4, end: 9 },
        { start: 20, end: 30 },
      ],
      12,
    ),
  ).toEqual([{ start: 2, end: 9 }]);
  expect(redactCaption("abc", [])).toBe("abc");
});

const masked: AnalyzeResponse = {
  ...analyzeResponse,
  action: "mask_redact",
  findings: [
    {
      category: "financial",
      score: 0.9,
      evidence: "caption",
      image_region: null,
      caption_spans: [{ start: 3, end: 9 }],
      rule_id: "M07",
      reason: "r",
    },
    {
      category: "health",
      score: 0.6,
      evidence: "image",
      image_region: { x: 0.1, y: 0.1, w: 0.2, h: 0.2 },
      caption_spans: [],
      rule_id: "M03",
      reason: "r",
    },
  ],
  categories: [
    { ...analyzeResponse.categories[1], score: 0.9, detected: true, action: "mask_redact", rule_id: "M07" },
    { ...analyzeResponse.categories[0], action: "specific_warning" },
  ],
};

test("only categories the engine masked are hidden", () => {
  const plan = maskPlan(masked, "my salary went to the bank");
  expect(plan.spans).toEqual([{ start: 3, end: 9 }]);
  expect(plan.regions).toEqual([]); // health was warned, not masked
  expect(plan.unlocalised).toEqual([]);
});

test("a masked category without span or region is reported, not guessed", () => {
  const noSpan = { ...masked, findings: [{ ...masked.findings[0], caption_spans: [] }] };
  expect(maskPlan(noSpan, "x").unlocalised).toEqual(["financial"]);
});
