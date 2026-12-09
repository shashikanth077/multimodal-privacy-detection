import { Box, CircularProgress, Typography } from "@mui/material";
import { CheckCircle2, Circle, MinusCircle, XCircle } from "lucide-react";

import type { Step, StepState } from "./steps";

/**
 * The steps of one check. The API runs them in a single request, so they are honestly shown
 * as running together and done together: there is no per-step progress and no percentage.
 */
export function ProcessingSteps({ steps }: { steps: Step[] }) {
  return (
    <Box
      component="ol"
      aria-label="Checking your post"
      sx={{ listStyle: "none", p: 0, m: 0, display: "grid", gap: 1 }}
    >
      {steps.map((s) => (
        <Box component="li" key={s.label} sx={{ display: "flex", gap: 1.25, alignItems: "center" }}>
          <Box sx={{ width: 20, display: "grid", placeItems: "center" }} aria-hidden>
            {s.state === "running" && <CircularProgress size={16} />}
            {s.state === "done" && <CheckCircle2 size={18} color="#12b76a" />}
            {s.state === "waiting" && <Circle size={18} opacity={0.4} />}
            {s.state === "skipped" && <MinusCircle size={18} opacity={0.5} />}
            {s.state === "failed" && <XCircle size={18} color="#d92d20" />}
          </Box>
          <Typography sx={{ fontWeight: s.state === "running" ? 600 : 400 }}>
            {s.label}
            <span className="visually-hidden"> ({STATE_WORD[s.state]})</span>
          </Typography>
          {s.note && (
            <Typography variant="body2" color="text.secondary">
              · {s.note}
            </Typography>
          )}
        </Box>
      ))}
    </Box>
  );
}

const STATE_WORD: Record<StepState, string> = {
  waiting: "waiting",
  running: "in progress",
  done: "done",
  skipped: "skipped",
  failed: "failed",
};
