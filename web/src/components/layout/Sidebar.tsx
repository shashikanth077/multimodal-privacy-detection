import {
  Box,
  List,
  ListItemButton,
  ListItemIcon,
  ListItemText,
  ListSubheader,
  Typography,
} from "@mui/material";
import { ArrowLeft, Shield } from "lucide-react";
import { NavLink, useLocation } from "react-router-dom";
import { tokens } from "../../theme/tokens";
import { isActive, NAV } from "./nav";

export function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { pathname } = useLocation();
  const groups = ["Results", "Tools"] as const;
  return (
    <Box
      component="nav"
      aria-label="Research"
      sx={{
        height: "100%",
        bgcolor: tokens.navy[950],
        color: tokens.navy[100],
        display: "flex",
        flexDirection: "column",
      }}
    >
      <Box sx={{ display: "flex", alignItems: "center", gap: 1.25, px: 2.5, py: 2.25 }}>
        <Box
          sx={{
            display: "grid",
            placeItems: "center",
            width: 34,
            height: 34,
            borderRadius: 2,
            bgcolor: "#2f5bd3",
          }}
        >
          <Shield size={18} color="#fff" aria-hidden />
        </Box>
        <Box>
          <Typography sx={{ fontWeight: 700, color: "#fff", lineHeight: 1.1 }}>Privacy Post-Check</Typography>
          <Typography variant="caption" sx={{ color: tokens.navy[300] }}>
            Research &amp; Models
          </Typography>
        </Box>
      </Box>
      <Box sx={{ flex: 1, overflowY: "auto" }}>
        {groups.map((g) => (
          <List
            key={g}
            dense
            subheader={
              <ListSubheader
                disableSticky
                sx={{
                  bgcolor: "transparent",
                  color: tokens.navy[300],
                  lineHeight: "32px",
                  fontSize: 11,
                  letterSpacing: "0.08em",
                  textTransform: "uppercase",
                }}
              >
                {g}
              </ListSubheader>
            }
          >
            {NAV.filter((n) => n.group === g).map((n) => {
              const active = isActive(n.to, pathname);
              const Icon = n.icon;
              return (
                <ListItemButton
                  key={n.to}
                  component={NavLink}
                  to={n.to}
                  end={n.to === "/research"}
                  onClick={onNavigate}
                  aria-current={active ? "page" : undefined}
                  sx={{
                    mx: 1,
                    borderRadius: 2,
                    color: active ? "#fff" : tokens.navy[100],
                    bgcolor: active ? tokens.navy[700] : "transparent",
                    "&:hover": { bgcolor: tokens.navy[800] },
                    "&.Mui-focusVisible": { outline: "2px solid #7aa2ff" },
                  }}
                >
                  <ListItemIcon sx={{ minWidth: 34, color: "inherit" }}>
                    <Icon size={18} aria-hidden />
                  </ListItemIcon>
                  <ListItemText
                    primary={n.label}
                    slotProps={{ primary: { fontSize: 14, fontWeight: active ? 650 : 500 } }}
                  />
                </ListItemButton>
              );
            })}
          </List>
        ))}
      </Box>
      <ListItemButton
        component={NavLink}
        to="/"
        onClick={onNavigate}
        sx={{
          mx: 1,
          mb: 1,
          borderRadius: 2,
          color: tokens.navy[100],
          "&:hover": { bgcolor: tokens.navy[800] },
        }}
      >
        <ListItemIcon sx={{ minWidth: 34, color: "inherit" }}>
          <ArrowLeft size={18} aria-hidden />
        </ListItemIcon>
        <ListItemText primary="Back to Check a post" slotProps={{ primary: { fontSize: 14 } }} />
      </ListItemButton>
      <Typography variant="caption" sx={{ px: 2.5, pb: 2, color: tokens.navy[300] }}>
        Technical area for the thesis. Uploads are processed in memory and never stored.
      </Typography>
    </Box>
  );
}
