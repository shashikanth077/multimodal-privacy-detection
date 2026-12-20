import type { AnalyzeResponse, Policy, VersionInfo } from "../types/api";

export const version = (over: Partial<VersionInfo> = {}): VersionInfo => ({
  app_version: "0.1.0",
  git_sha: "abcdef123456",
  environment: "test",
  policy_version: "mock-0",
  detector: "mock",
  model: null,
  variants: ["M1", "M2", "M3", "M4"],
  history: true,
  ...over,
});

export const policy: Policy = {
  version: "mock-0",
  status: "mock",
  categories: { health: "high", financial: "low" },
  baseline: { warn_at_least: 0.5 },
  rules: [
    {
      id: "M03",
      category: "health",
      risk: "high",
      when: {
        score_at_least: 0.5,
        score_below: null,
        evidence: ["image", "caption", "both"],
        disagreement_at_least: null,
      },
      action: "request_review",
      reason: "The post may reveal a health condition. Please review before posting.",
      source: "placeholder (mock)",
    },
    {
      id: "M06",
      category: "financial",
      risk: "low",
      when: {
        score_at_least: 0.85,
        score_below: null,
        evidence: ["caption", "both"],
        disagreement_at_least: null,
      },
      action: "specific_warning",
      reason: "The caption may reveal financial details.",
      source: "placeholder (mock)",
    },
  ],
};

export const analyzeResponse: AnalyzeResponse = {
  action: "request_review",
  policy_on: true,
  policy_version: "mock-0",
  detector: "M2",
  mock: true,
  model: null,
  analysis_id: null,
  comparison: null,
  inputs_checked: ["caption"],
  caption_baseline: null,
  findings: [
    {
      category: "health",
      score: 0.85,
      evidence: "caption",
      image_region: null,
      caption_spans: [{ start: 14, end: 22 }],
      rule_id: "M03",
      reason: "The post may reveal a health condition. Please review before posting.",
    },
  ],
  categories: [
    {
      category: "health",
      risk: "high",
      score: 0.85,
      detected: true,
      evidence: "caption",
      threshold: 0.5,
      above_threshold: true,
      action: "request_review",
      rule_id: "M03",
    },
    {
      category: "financial",
      risk: "low",
      score: 0,
      detected: false,
      evidence: null,
      threshold: 0.85,
      above_threshold: false,
      action: "no_warning",
      rule_id: null,
    },
  ],
};
