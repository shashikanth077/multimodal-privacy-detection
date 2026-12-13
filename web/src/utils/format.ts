export type RiskWord = "low" | "medium" | "high";

/** Reason before score: the score is shown as a word first, the number second. */
export function riskWord(score: number): RiskWord {
  if (score >= 0.8) return "high";
  if (score >= 0.5) return "medium";
  return "low";
}

export function categoryLabel(c: string): string {
  return c.replace(/_/g, " ").replace(/^\w/, (m) => m.toUpperCase());
}

export function pct(v: number | null | undefined, digits = 0): string {
  return v === null || v === undefined || Number.isNaN(v) ? "n/a" : `${(v * 100).toFixed(digits)}%`;
}

export function num(v: number | null | undefined, digits = 2): string {
  return v === null || v === undefined || Number.isNaN(v) ? "n/a" : v.toFixed(digits);
}

/**
 * A score next to its threshold. Two decimals, unless a score below the threshold would round
 * to the threshold's own value (0.199 vs 0.20): then three, so "below" never reads as "at".
 */
export function scoreText(score: number, threshold: number | null | undefined): string {
  const two = num(score);
  if (threshold === null || threshold === undefined || score >= threshold) return two;
  return two === num(threshold) ? num(score, 3) : two;
}

export function count(v: number | null | undefined): string {
  return v === null || v === undefined ? "n/a" : v.toLocaleString("en-GB");
}

export function dateTime(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? iso
    : d.toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });
}

export function bytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(0)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}
