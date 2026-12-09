import { Ban, CheckCircle2, EyeOff, type LucideIcon, ShieldAlert, TriangleAlert } from "lucide-react";
import type { Action, Evidence } from "../types/api";
import { tokens } from "../theme/tokens";

type Tone = keyof typeof tokens.risk;

/** Five actions, by severity (D-066). Colour is never the only signal: icon + word + summary. */
export const ACTION_META: Record<
  Action,
  { label: string; short: string; icon: LucideIcon; tone: Tone; severity: number; summary: string }
> = {
  no_warning: {
    label: "Allow",
    short: "Allow",
    icon: CheckCircle2,
    tone: "low",
    severity: 0,
    summary: "No privacy risk above the policy's thresholds was found.",
  },
  specific_warning: {
    label: "Warn",
    short: "Warn",
    icon: TriangleAlert,
    tone: "medium",
    severity: 1,
    summary: "This post may reveal something private. See the reasons below.",
  },
  mask_redact: {
    label: "Mask / redact",
    short: "Mask",
    icon: EyeOff,
    tone: "medium",
    severity: 2,
    summary: "Hide the flagged region or words before posting.",
  },
  request_review: {
    label: "Human review",
    short: "Review",
    icon: ShieldAlert,
    tone: "high",
    severity: 3,
    summary: "This post may reveal sensitive information. Please review it before posting.",
  },
  block: {
    label: "Block",
    short: "Block",
    icon: Ban,
    tone: "critical",
    severity: 4,
    summary: "Image and caption together point to a high-risk disclosure. Do not post as is.",
  },
};

export const EVIDENCE_LABEL: Record<Evidence, string> = {
  image: "the image",
  caption: "the caption",
  both: "the image and the caption",
};

export function toneColor(tone: Tone, mode: "light" | "dark" = "light"): string {
  return mode === "dark" ? tokens.risk[tone].dark : tokens.risk[tone].main;
}
