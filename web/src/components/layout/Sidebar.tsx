import {
  Box,
  List,
  ListItemButton,
  ListItemIcon,
  ListItemText,
  ListSubheader,
  Typography,
} from "@mui/material";
import { Shield } from "lucide-react";
import { NavLink, useLocation } from "react-router-dom";
import { tokens } from "../../theme/tokens";
import { NAV } from "./nav";

export function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { pathname } = useLocation();
  const groups = ["Post", "Check", "Research", "Account"] as const;
  return (
    <Box
      component="nav"
      aria-label="Main"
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
            Thesis prototype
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
              const active = n.to === "/" ? pathname === "/" : pathname.startsWith(n.to);
              const Icon = n.icon;
              return (
                <ListItemButton
                  key={n.to}
                  component={NavLink}
                  to={n.to}
                  end={n.to === "/"}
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
      <Typography variant="caption" sx={{ px: 2.5, py: 2, color: tokens.navy[300] }}>
        Uploads are processed in memory and never stored.
      </Typography>
    </Box>
  );
}
