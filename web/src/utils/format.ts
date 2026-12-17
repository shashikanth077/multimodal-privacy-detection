export type ThresholdWord = "above threshold" | "below threshold";

/**
 * Reason before score: the word says what the policy did with the score, the number follows.
 * The word comes from the category's own threshold, never from a fixed score scale: a fixed
 * "low / medium / high" scale read "low (0.44)" next to a warning whose threshold was 0.26.
 * Without a threshold there is no honest word, so none is returned.
 */
export function thresholdWord(score: number, threshold: number | null | undefined): ThresholdWord | null {
  if (threshold === null || threshold === undefined) return null;
  return score >= threshold ? "above threshold" : "below threshold";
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
