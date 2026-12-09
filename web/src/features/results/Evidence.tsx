import { Box, Typography } from "@mui/material";
import type { Finding, Span } from "../../types/api";
import { categoryLabel } from "../../utils/format";

export function ImageWithRegions({ src, findings }: { src: string; findings: Finding[] }) {
  const boxes = findings.filter((f) => f.image_region);
  return (
    <Box sx={{ position: "relative", display: "inline-block", maxWidth: "100%" }}>
      <Box
        component="img"
        src={src}
        alt="Your image (kept in this browser only)"
        sx={{ display: "block", maxWidth: "100%", maxHeight: 360, borderRadius: 1.5 }}
      />
      {boxes.map((f, i) => {
        const r = f.image_region!;
        return (
          <Box
            key={i}
            aria-label={`Region flagged for ${categoryLabel(f.category)}`}
            role="img"
            sx={{
              position: "absolute",
              left: `${r.x * 100}%`,
              top: `${r.y * 100}%`,
              width: `${r.w * 100}%`,
              height: `${r.h * 100}%`,
              border: "2px solid #f79009",
              borderRadius: 1,
              boxShadow: "0 0 0 1px rgba(0,0,0,0.5)",
            }}
          >
            <Box
              component="span"
              sx={{
                position: "absolute",
                top: -22,
                left: -2,
                px: 0.5,
                fontSize: 11,
                bgcolor: "#f79009",
                color: "#000",
                borderRadius: 0.5,
                whiteSpace: "nowrap",
              }}
            >
              {categoryLabel(f.category)}
            </Box>
          </Box>
        );
      })}
    </Box>
  );
}

/** Caption with the words that triggered a finding marked (spans from the API). */
export function CaptionHighlights({ caption, findings }: { caption: string; findings: Finding[] }) {
  if (!caption) return <Typography color="text.secondary">No caption.</Typography>;
  const spans: (Span & { cat: string })[] = findings
    .flatMap((f) => f.caption_spans.map((s) => ({ ...s, cat: f.category })))
    .sort((a, b) => a.start - b.start);
  const parts: React.ReactNode[] = [];
  let pos = 0;
  for (const s of spans) {
    if (s.start < pos) continue; // overlapping spans: keep the first
    parts.push(caption.slice(pos, s.start));
    parts.push(
      <mark key={`${s.start}-${s.end}`} className="caption-span" title={categoryLabel(s.cat)}>
        {caption.slice(s.start, s.end)}
      </mark>,
    );
    pos = s.end;
  }
  parts.push(caption.slice(pos));
  return (
    <Typography
      component="blockquote"
      sx={{
        m: 0,
        pl: 2,
        borderLeft: 3,
        borderColor: "divider",
        whiteSpace: "pre-wrap",
        wordBreak: "break-word",
      }}
    >
      {parts}
    </Typography>
  );
}
