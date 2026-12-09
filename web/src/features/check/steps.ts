import type { Variant } from "../../types/api";

export type StepState = "waiting" | "running" | "done" | "skipped" | "failed";
export interface Step {
  label: string;
  state: StepState;
  note?: string;
}

/** Fused detector when served (the thesis's combined view), else what the API serves. */
export function userVariant(served: Variant[]): Variant {
  for (const v of ["M4", "M3"] as Variant[]) if (served.includes(v)) return v;
  return served[0] ?? "M4";
}

/** Steps for a check of an image with or without a caption. */
export function checkSteps(phase: "running" | "done" | "failed", hasCaption: boolean): Step[] {
  const st = phase === "running" ? "running" : phase === "done" ? "done" : "failed";
  return [
    { label: "Reviewing image", state: st },
    hasCaption
      ? { label: "Reviewing caption", state: st }
      : { label: "Reviewing caption", state: "skipped", note: "no caption" },
    { label: "Combining privacy signals", state: st },
    { label: "Evaluating policy rules", state: st },
  ];
}
