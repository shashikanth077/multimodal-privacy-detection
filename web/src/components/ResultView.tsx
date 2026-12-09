import { useEffect, useRef } from "react";
import type { AnalyzeResponse, Finding, Span } from "../api/types";
import { ACTION_META, EVIDENCE_LABEL, categoryLabel, riskWord } from "../lib/risk";

export function CaptionHighlight({ caption, spans }: { caption: string; spans: Span[] }) {
  if (!spans.length) return null;
  const sorted = [...spans].sort((a, b) => a.start - b.start);
  const parts: React.ReactNode[] = [];
  let pos = 0;
  sorted.forEach((s, i) => {
    if (s.start > pos) parts.push(caption.slice(pos, s.start));
    parts.push(<mark key={i} className="rounded bg-amber-200 px-0.5 text-stone-900">{caption.slice(s.start, s.end)}</mark>);
    pos = Math.max(pos, s.end);
  });
  parts.push(caption.slice(pos));
  return <blockquote className="mt-2 border-l-4 border-stone-300 pl-3 text-sm italic" aria-label="Caption with the words that caused this finding highlighted">{parts}</blockquote>;
}

function FindingCard({ f, caption }: { f: Finding; caption: string }) {
  const word = riskWord(f.score);
  return (
    <li className="rounded-lg border border-stone-300 bg-white p-4 dark:border-stone-600 dark:bg-stone-800">
      {f.reason && <p className="font-semibold">{f.reason}</p>}
      <p className="mt-1 text-sm">
        <span className="font-semibold">{categoryLabel(f.category)}</span> · found in {EVIDENCE_LABEL[f.evidence]} ·{" "}
        <span title={`score ${f.score.toFixed(2)}`} className="underline decoration-dotted">{word} confidence</span>
        {f.rule_id && <> · rule <code>{f.rule_id}</code></>}
      </p>
      {f.evidence !== "image" && <CaptionHighlight caption={caption} spans={f.caption_spans} />}
    </li>
  );
}

export function ImageWithRegions({ src, findings }: { src: string; findings: Finding[] }) {
  const boxes = findings.filter((f) => f.image_region);
  return (
    <figure className="relative inline-block max-w-full">
      <img src={src} alt="Your post's image" className="max-h-80 max-w-full rounded-md" />
      {boxes.map((f, i) => {
        const r = f.image_region!;
        return (
          <span key={i} data-testid="region" title={categoryLabel(f.category)}
            className="absolute rounded border-2 border-red-600"
            style={{ left: `${r.x * 100}%`, top: `${r.y * 100}%`, width: `${r.w * 100}%`, height: `${r.h * 100}%` }}>
            <span className="absolute -top-5 left-0 rounded bg-red-600 px-1 text-xs text-white">{categoryLabel(f.category)}</span>
          </span>
        );
      })}
      {boxes.length > 0 && <figcaption className="sr-only">{boxes.length} highlighted image region(s)</figcaption>}
    </figure>
  );
}

export function ResultView({ result, caption, imageUrl }: { result: AnalyzeResponse; caption: string; imageUrl: string | null }) {
  const meta = ACTION_META[result.action];
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => heading.current?.focus(), [result]);
  return (
    <section aria-labelledby="result-h" className="space-y-4">
      <div role="status" className={`rounded-lg border-l-8 p-4 ${meta.tone}`}>
        <h2 id="result-h" ref={heading} tabIndex={-1} className="text-xl font-bold outline-none">
          <span aria-hidden="true">{meta.icon}</span> {meta.label}
        </h2>
        <p>{meta.summary}</p>
      </div>
      {imageUrl && <ImageWithRegions src={imageUrl} findings={result.findings} />}
      {result.findings.length > 0 ? (
        <ul className="space-y-3" aria-label="Findings">
          {result.findings.map((f) => <FindingCard key={f.category} f={f} caption={caption} />)}
        </ul>
      ) : (
        <p className="text-sm">No category was detected in this post.</p>
      )}
      <p className="text-xs text-stone-500">
        Detector {result.detector} · policy {result.policy_on ? `on (version ${result.policy_version})` : "off — model only"}
        {result.mock && " · mock results: no trained model is connected yet"}
        {!result.mock && result.model && ` · model ${result.model} (interim: image only, trained on FineViP — not the thesis result)`}
      </p>
    </section>
  );
}
