import {
  AppBar,
  Box,
  Button,
  Container,
  Drawer,
  IconButton,
  List,
  ListItemButton,
  ListItemText,
  Toolbar,
  Typography,
} from "@mui/material";
import { alpha, useTheme } from "@mui/material/styles";
import { FlaskConical, Menu, Moon, Shield, Sun } from "lucide-react";
import { useEffect, useState } from "react";
import { NavLink, Outlet, Link as RouterLink, ScrollRestoration, useLocation } from "react-router-dom";
import { useSettings } from "../../app/settings";
import { isActive, USER_NAV } from "./nav";

const TITLES: Record<string, string> = {
  "/": "Check a post",
  "/report": "Privacy report",
  "/checks": "My Checks",
  "/how": "How It Works",
};

/**
 * The user area (D-073): a light top bar and a single column, like a writing tool, not a
 * dashboard. The research area keeps its own sidebar shell.
 */
export function UserShell() {
  const { pathname } = useLocation();
  const { settings, update } = useSettings();
  const theme = useTheme();
  const dark = theme.palette.mode === "dark";
  const [open, setOpen] = useState(false);

  useEffect(() => {
    document.title = `${TITLES[pathname] ?? "Page not found"} · Privacy Post-Check`;
    document.getElementById("page-title")?.focus({ preventScroll: true });
  }, [pathname]);

  return (
    <Box
      sx={{
        minHeight: "100vh",
        display: "flex",
        flexDirection: "column",
        bgcolor: "background.default",
        // A soft wash of the brand colour behind the top of every user page.
        backgroundImage: `radial-gradient(1100px 420px at 50% -160px, ${alpha(theme.palette.primary.main, dark ? 0.16 : 0.11)}, transparent 70%)`,
        backgroundRepeat: "no-repeat",
      }}
    >
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <AppBar
        position="sticky"
        color="inherit"
        elevation={0}
        sx={{
          borderBottom: 1,
          borderColor: "divider",
          bgcolor: alpha(theme.palette.background.paper, 0.82),
          backdropFilter: "saturate(180%) blur(12px)",
          WebkitBackdropFilter: "saturate(180%) blur(12px)",
        }}
      >
        <Toolbar sx={{ gap: 1, maxWidth: 1120, width: "100%", mx: "auto" }}>
          <Box
            component={RouterLink}
            to="/"
            sx={{
              display: "flex",
              alignItems: "center",
              gap: 1,
              color: "inherit",
              textDecoration: "none",
              mr: 2,
            }}
          >
            <Box
              sx={{
                display: "grid",
                placeItems: "center",
                width: 32,
                height: 32,
                borderRadius: 2.5,
                background: `linear-gradient(135deg, ${theme.palette.primary.main}, ${dark ? "#5b7cfa" : "#1f3fa8"})`,
                boxShadow: `0 4px 12px -4px ${alpha(theme.palette.primary.main, 0.6)}`,
              }}
            >
              <Shield size={16} color="#fff" aria-hidden />
            </Box>
            <Typography sx={{ fontWeight: 750, letterSpacing: "-0.01em" }} noWrap>
              Privacy Post-Check
            </Typography>
          </Box>
          <Box
            component="nav"
            aria-label="Main"
            sx={{ display: { xs: "none", md: "flex" }, gap: 0.5, flex: 1 }}
          >
            {USER_NAV.map((n) => {
              const active = isActive(n.to, pathname) || (n.to === "/" && pathname === "/report");
              return (
                <Button
                  key={n.to}
                  component={NavLink}
                  to={n.to}
                  end={n.to === "/"}
                  color="inherit"
                  aria-current={active ? "page" : undefined}
                  sx={{
                    fontWeight: active ? 700 : 500,
                    color: active ? "primary.main" : "text.secondary",
                    bgcolor: active ? alpha(theme.palette.primary.main, dark ? 0.16 : 0.08) : "transparent",
                    borderRadius: 2.5,
                    px: 1.5,
                    "&:hover": { bgcolor: alpha(theme.palette.primary.main, 0.08), color: "text.primary" },
                  }}
                >
                  {n.label}
                </Button>
              );
            })}
          </Box>
          <Box sx={{ flex: { xs: 1, md: 0 } }} />
          <Button
            component={RouterLink}
            to="/research"
            size="small"
            color="inherit"
            startIcon={<FlaskConical size={16} />}
            sx={{ display: { xs: "none", md: "inline-flex" }, color: "text.secondary", whiteSpace: "nowrap" }}
          >
            Research &amp; Models
          </Button>
          <IconButton
            aria-label={dark ? "Switch to light theme" : "Switch to dark theme"}
            onClick={() => update({ theme: dark ? "light" : "dark" })}
          >
            {dark ? <Sun size={18} /> : <Moon size={18} />}
          </IconButton>
          <IconButton
            aria-label="Open navigation"
            onClick={() => setOpen(true)}
            sx={{ display: { md: "none" } }}
          >
            <Menu size={20} />
          </IconButton>
        </Toolbar>
      </AppBar>
      <Drawer anchor="right" open={open} onClose={() => setOpen(false)}>
        <List component="nav" aria-label="Main" sx={{ width: 260 }}>
          {[...USER_NAV, { to: "/research", label: "Research & Models" }].map((n) => (
            <ListItemButton
              key={n.to}
              component={NavLink}
              to={n.to}
              end={n.to === "/"}
              onClick={() => setOpen(false)}
              selected={isActive(n.to, pathname)}
            >
              <ListItemText primary={n.label} />
            </ListItemButton>
          ))}
        </List>
      </Drawer>
      {settings.demoMode && (
        <Box
          role="note"
          sx={{ bgcolor: "warning.main", color: "warning.contrastText", textAlign: "center", py: 0.5 }}
        >
          <Typography variant="body2">
            Demonstration mode is on: checks return a fixed example, no detector runs.
          </Typography>
        </Box>
      )}
      <Container
        component="main"
        id="main"
        maxWidth="lg"
        sx={{ flex: 1, py: { xs: 2, sm: 4 }, px: { xs: 2, sm: 3 } }}
      >
        <Outlet />
        {/* new page → top (the report must open at its recommendation); back keeps the position */}
        <ScrollRestoration />
      </Container>
      <Box
        component="footer"
        sx={{ borderTop: 1, borderColor: "divider", py: 2.5, px: 2, textAlign: "center", mt: 4 }}
      >
        <Typography variant="body2" color="text.secondary">
          Research prototype for a master thesis. It never publishes anything and never stores your image or
          caption.
        </Typography>
      </Box>
    </Box>
  );
}
