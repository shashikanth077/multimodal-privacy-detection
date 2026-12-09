import type { AnalyzeResponse, Finding, Region, Span } from "../types/api";

/** Categories the policy engine decided to mask (action mask_redact) for this post. */
export function maskedCategories(r: AnalyzeResponse): Set<string> {
  return new Set(r.categories.filter((c) => c.action === "mask_redact").map((c) => c.category));
}

/** Findings of masked categories (the API's regions and character spans, nothing inferred). */
export function maskFindings(r: AnalyzeResponse): Finding[] {
  const cats = maskedCategories(r);
  return r.findings.filter((f) => cats.has(f.category));
}

/** Merge overlapping spans and keep them inside the caption. */
export function mergeSpans(spans: Span[], length: number): Span[] {
  const sorted = spans
    .map((s) => ({ start: Math.max(0, s.start), end: Math.min(length, s.end) }))
    .filter((s) => s.end > s.start)
    .sort((a, b) => a.start - b.start);
  const out: Span[] = [];
  for (const s of sorted) {
    const last = out[out.length - 1];
    if (last && s.start <= last.end) last.end = Math.max(last.end, s.end);
    else out.push({ ...s });
  }
  return out;
}

/** Replace each flagged span by block characters of the same length (keeps the layout). */
export function redactCaption(caption: string, spans: Span[]): string {
  let out = "";
  let pos = 0;
  for (const s of mergeSpans(spans, caption.length)) {
    out += caption.slice(pos, s.start) + "█".repeat(s.end - s.start);
    pos = s.end;
  }
  return out + caption.slice(pos);
}

export interface MaskPlan {
  spans: Span[];
  regions: Region[];
  /** Masked categories the detector did not localise (no span, no region): cannot be masked. */
  unlocalised: string[];
}

export function maskPlan(r: AnalyzeResponse, caption: string): MaskPlan {
  const fs = maskFindings(r);
  const spans = mergeSpans(
    fs.flatMap((f) => f.caption_spans),
    caption.length,
  );
  const regions = fs.flatMap((f) => (f.image_region ? [f.image_region] : []));
  const localised = new Set(
    fs.filter((f) => f.image_region || f.caption_spans.length).map((f) => f.category),
  );
  const unlocalised = [...maskedCategories(r)].filter((c) => !localised.has(c));
  return { spans, regions, unlocalised };
}
