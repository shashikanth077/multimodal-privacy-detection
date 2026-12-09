// Mirrors src/ppc/api/schemas.py. src/api/contract.test.ts fails if they drift apart
// (regenerate openapi.json with `uv run python scripts/export_contract.py`).

export type Action = "no_warning" | "specific_warning" | "request_review";
export type Evidence = "image" | "caption" | "both";
export type Variant = "M1" | "M2" | "M3" | "M4";

export interface Region { x: number; y: number; w: number; h: number }
export interface Span { start: number; end: number }

export interface Finding {
  category: string;
  score: number;
  evidence: Evidence;
  image_region: Region | null;
  caption_spans: Span[];
  rule_id: string | null;
  reason: string | null;
}

export interface AnalyzeResponse {
  action: Action;
  policy_on: boolean;
  policy_version: string;
  detector: Variant;
  mock: boolean;
  model: string | null;
  findings: Finding[];
}

export interface VersionInfo {
  app_version: string;
  git_sha: string;
  environment: string;
  policy_version: string;
  detector: "mock" | "model";
  model: string | null;
  variants: Variant[];
}

// GET /policy — the written policy the API applies now (src/ppc/policy/schema.py, D-062).
export interface PolicyRule {
  id: string;
  category: string;
  risk: "low" | "high";
  when: {
    score_at_least: number;
    score_below: number | null;
    evidence: Evidence[];
    disagreement_at_least: number | null;
  };
  action: Exclude<Action, "no_warning">;
  reason: string;
  source: string;
}

export interface Policy {
  version: string;
  status: "mock" | "interim" | "draft" | "frozen";
  categories: Record<string, "low" | "high">;
  baseline: { warn_at_least: number };
  rules: PolicyRule[];
}

export interface AnalyzeRequest {
  image: File;
  caption: string;
  variant: Variant;
  policy_on: boolean;
}

// Field lists used by the contract test.
export const FINDING_FIELDS = ["category", "score", "evidence", "image_region", "caption_spans",
  "rule_id", "reason"] as const;
export const RESPONSE_FIELDS = ["action", "policy_on", "policy_version", "detector", "mock",
  "model", "findings"] as const;
export const ACTIONS: readonly Action[] = ["no_warning", "specific_warning", "request_review"];
export const VARIANTS: readonly Variant[] = ["M1", "M2", "M3", "M4"];
