import { AppBar, Box, Chip, IconButton, Toolbar, Tooltip, Typography } from "@mui/material";
import { Menu, Moon, Sun } from "lucide-react";
import { useSettings } from "../../app/settings";
import { useVersion } from "../../hooks/queries";
import { useTheme } from "@mui/material/styles";

export function TopBar({ onMenu, title }: { onMenu: () => void; title: string }) {
  const { data, isError, isLoading } = useVersion();
  const { settings, update } = useSettings();
  const theme = useTheme();
  const dark = theme.palette.mode === "dark";
  const status = isLoading
    ? { label: "Connecting…", color: "default" as const }
    : isError
      ? { label: "API offline", color: "error" as const }
      : data?.detector === "model"
        ? { label: `Model: ${data.model}`, color: "success" as const }
        : { label: "Mock detector", color: "warning" as const };
  return (
    <AppBar position="sticky" color="inherit" elevation={0} sx={{ borderBottom: 1, borderColor: "divider" }}>
      <Toolbar sx={{ gap: 1 }}>
        <IconButton
          aria-label="Open navigation"
          onClick={onMenu}
          sx={{ display: { md: "none" } }}
          edge="start"
        >
          <Menu size={20} />
        </IconButton>
        <Typography sx={{ fontWeight: 600, flex: 1, minWidth: 0 }} noWrap>
          {title}
        </Typography>
        <Box sx={{ display: "flex", gap: 1, alignItems: "center", minWidth: 0 }}>
          {settings.demoMode && <Chip size="small" color="warning" label="Demo mode" />}
          <Tooltip
            title={
              data ? `Policy ${data.policy_version} · API ${data.app_version} (${data.environment})` : ""
            }
          >
            <Chip
              size="small"
              variant="outlined"
              color={status.color}
              label={status.label}
              sx={{ maxWidth: { xs: 130, sm: 280 } }}
              data-testid="api-status"
            />
          </Tooltip>
          <IconButton
            aria-label={dark ? "Switch to light theme" : "Switch to dark theme"}
            onClick={() => update({ theme: dark ? "light" : "dark" })}
          >
            {dark ? <Sun size={18} /> : <Moon size={18} />}
          </IconButton>
        </Box>
      </Toolbar>
    </AppBar>
  );
}
