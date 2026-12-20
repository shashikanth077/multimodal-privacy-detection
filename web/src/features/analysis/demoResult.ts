import type { AnalyzeResponse, Variant } from "../../types/api";

/**
 * DEMONSTRATION MODE ONLY. A fixed, hand-made example that shows what a result page looks like
 * when the API cannot be reached. It is NOT computed from the user's image or caption, it is
 * labelled as a demonstration everywhere it appears, and it is never saved to history.
 * Its numbers are illustrative and must never be cited (rule 5).
 */
export function demoResult(variant: Variant): AnalyzeResponse {
  return {
    action: "request_review",
    policy_on: true,
    policy_version: "demo",
    detector: variant,
    mock: true,
    model: null,
    analysis_id: null,
    comparison: null,
    inputs_checked: [],
    caption_baseline: null,
    findings: [
      {
        category: "health",
        score: 0.82,
        evidence: "caption",
        image_region: null,
        caption_spans: [],
        rule_id: "DEMO",
        reason: "Example reason: the post may reveal a health condition.",
      },
    ],
    categories: [
      {
        category: "health",
        risk: "high",
        score: 0.82,
        detected: true,
        evidence: "caption",
        threshold: 0.5,
        above_threshold: true,
        action: "request_review",
        rule_id: "DEMO",
      },
      {
        category: "address_or_identifier",
        risk: "high",
        score: 0.31,
        detected: true,
        evidence: "image",
        threshold: 0.6,
        above_threshold: false,
        action: "no_warning",
        rule_id: null,
      },
      {
        category: "financial",
        risk: "low",
        score: 0,
        detected: false,
        evidence: null,
        threshold: 0.7,
        above_threshold: false,
        action: "no_warning",
        rule_id: null,
      },
    ],
  };
}
