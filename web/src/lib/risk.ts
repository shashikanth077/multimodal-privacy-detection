import type { Action, Evidence } from "../api/types";

// Reason before score: the score is shown as a word; the number only on hover.
export type RiskWord = "low" | "medium" | "high";
export function riskWord(score: number): RiskWord {
  if (score >= 0.8) return "high";
  if (score >= 0.5) return "medium";
  return "low";
}

// Colour is never the only signal: every action has an icon and a word.
export const ACTION_META: Record<Action, { label: string; icon: string; tone: string; summary: string }> = {
  no_warning: {
    label: "No warning", icon: "✓",
    tone: "border-emerald-600 bg-emerald-50 text-emerald-900 dark:bg-emerald-950 dark:text-emerald-100",
    summary: "No privacy risk above the policy's thresholds was found.",
  },
  specific_warning: {
    label: "Warning", icon: "⚠",
    tone: "border-amber-600 bg-amber-50 text-amber-900 dark:bg-amber-950 dark:text-amber-100",
    summary: "This post may reveal something private. See the reasons below.",
  },
  request_review: {
    label: "Please review", icon: "✋",
    tone: "border-red-600 bg-red-50 text-red-900 dark:bg-red-950 dark:text-red-100",
    summary: "This post may reveal sensitive information. Please review it before posting.",
  },
};

export const EVIDENCE_LABEL: Record<Evidence, string> = {
  image: "the image",
  caption: "the caption",
  both: "the image and the caption",
};

export function categoryLabel(c: string): string {
  return c.replace(/_/g, " ").replace(/^\w/, (m) => m.toUpperCase());
}
