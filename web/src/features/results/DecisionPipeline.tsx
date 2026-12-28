import { Box, Typography, useTheme } from "@mui/material";
import { ArrowRight, ArrowDown } from "lucide-react";
import type { AnalyzeResponse } from "../../types/api";
import { ACTION_META } from "../../utils/actions";

/** Input → detector → scores → thresholds → rules → action, filled with this result's values. */
export function DecisionPipeline({
  r,
}: {
  r: Pick<
    AnalyzeResponse,
    "detector" | "mock" | "model" | "policy_on" | "policy_version" | "action" | "categories"
  > &
    Partial<Pick<AnalyzeResponse, "inputs_checked" | "caption_baseline">>;
}) {
  const theme = useTheme();
  const detected = r.categories.filter((c) => c.score > 0).length;
  const above = r.categories.filter((c) => c.above_threshold).length;
  const fired = new Set(r.categories.map((c) => c.rule_id).filter(Boolean)).size;
  const steps = [
    {
      t: "Input",
      d: r.inputs_checked?.length
        ? r.inputs_checked.join(" + ")
        : r.detector === "M1"
          ? "image"
          : r.detector === "M2"
            ? "caption"
            : "image + caption",
    },
    {
      t: "Detector",
      d: `${r.detector} · ${r.mock ? "mock" : (r.model ?? "model")}${r.caption_baseline ? " + caption keywords" : ""}`,
    },
    { t: "Scores", d: `${detected} of ${r.categories.length} categories scored` },
    {
      t: "Thresholds",
      d: r.policy_on ? `policy ${r.policy_version}: ${above} above` : `baseline: ${above} above`,
    },
    { t: "Rules", d: r.policy_on ? `${fired} rule${fired === 1 ? "" : "s"} fired` : "policy off" },
    { t: "Action", d: `${ACTION_META[r.action].label} (most severe wins)` },
  ];
  return (
    <Box
      component="ol"
      aria-label="How this decision was made"
      sx={{
        listStyle: "none",
        p: 0,
        m: 0,
        display: "flex",
        flexDirection: { xs: "column", md: "row" },
        gap: 1,
        alignItems: "stretch",
      }}
    >
      {steps.map((s, i) => (
        <Box
          component="li"
          key={s.t}
          sx={{
            display: "flex",
            flexDirection: { xs: "column", md: "row" },
            alignItems: "center",
            gap: 1,
            flex: 1,
          }}
        >
          <Box
            sx={{
              flex: 1,
              width: "100%",
              p: 1.25,
              borderRadius: 2,
              border: 1,
              borderColor: i === steps.length - 1 ? "primary.main" : "divider",
              bgcolor: theme.palette.background.default,
            }}
          >
            <Typography variant="caption" color="text.secondary">
              {i + 1}. {s.t}
            </Typography>
            <Typography variant="body2" sx={{ fontWeight: 600 }}>
              {s.d}
            </Typography>
          </Box>
          {i < steps.length - 1 && (
            <Box sx={{ color: "text.secondary", display: "flex" }} aria-hidden>
              <Box sx={{ display: { xs: "none", md: "flex" } }}>
                <ArrowRight size={16} />
              </Box>
              <Box sx={{ display: { xs: "flex", md: "none" } }}>
                <ArrowDown size={16} />
              </Box>
            </Box>
          )}
        </Box>
      ))}
    </Box>
  );
}
