import { Box, Tooltip, useTheme } from "@mui/material";
import { scoreText, thresholdWord } from "../../utils/format";

/** Score bar with the policy threshold marked. Number on hover and in the accessible label. */
export function ScoreBar({
  score,
  threshold,
  color,
}: {
  score: number;
  threshold: number | null;
  color: string;
}) {
  const theme = useTheme();
  const word = thresholdWord(score, threshold);
  const label = `score ${scoreText(score, threshold)}${threshold !== null ? `, threshold ${threshold.toFixed(2)}` : ""}${word ? ` (${word})` : ""}`;
  return (
    <Tooltip title={label}>
      <Box
        role="img"
        aria-label={label}
        sx={{
          position: "relative",
          height: 10,
          borderRadius: 5,
          bgcolor: theme.palette.action.hover,
          minWidth: 80,
        }}
      >
        <Box
          sx={{
            position: "absolute",
            inset: 0,
            width: `${Math.max(0, Math.min(1, score)) * 100}%`,
            borderRadius: 5,
            bgcolor: color,
          }}
        />
        {threshold !== null && (
          <Box
            sx={{
              position: "absolute",
              top: -4,
              bottom: -4,
              left: `calc(${threshold * 100}% - 1px)`,
              width: 2,
              bgcolor: theme.palette.text.primary,
            }}
          />
        )}
      </Box>
    </Tooltip>
  );
}
