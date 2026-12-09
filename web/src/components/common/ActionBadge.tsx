import { Box, Chip, useTheme } from "@mui/material";
import type { Action } from "../../types/api";
import { ACTION_META, toneColor } from "../../utils/actions";

/** Icon + word + colour: colour is never the only signal. */
export function ActionBadge({ action, size = "small" }: { action: Action; size?: "small" | "medium" }) {
  const theme = useTheme();
  const m = ACTION_META[action];
  const Icon = m.icon;
  const color = toneColor(m.tone, theme.palette.mode);
  return (
    <Chip
      size={size}
      variant="outlined"
      icon={<Icon size={size === "small" ? 14 : 18} aria-hidden color={color} />}
      label={m.label}
      sx={{ borderColor: color, color, bgcolor: "transparent", "& .MuiChip-icon": { color } }}
    />
  );
}

/** Large decision banner shown above the reasons on the results page. */
export function DecisionBanner({ action, children }: { action: Action; children?: React.ReactNode }) {
  const theme = useTheme();
  const m = ACTION_META[action];
  const Icon = m.icon;
  const color = toneColor(m.tone, theme.palette.mode);
  return (
    <Box
      role="status"
      aria-live="polite"
      sx={{
        display: "flex",
        gap: 2,
        alignItems: "flex-start",
        p: 2,
        borderRadius: 2,
        border: `2px solid ${color}`,
        bgcolor: theme.palette.mode === "dark" ? "transparent" : `${color}0d`,
      }}
    >
      <Icon size={32} color={color} aria-hidden />
      <Box>
        <Box component="p" sx={{ m: 0, fontWeight: 700, fontSize: "1.15rem", color }}>
          {m.label}
        </Box>
        <Box component="p" sx={{ m: 0, mt: 0.5 }}>
          {m.summary}
        </Box>
        {children}
      </Box>
    </Box>
  );
}
