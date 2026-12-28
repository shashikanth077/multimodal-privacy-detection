import { Box, Drawer } from "@mui/material";
import { useEffect, useState } from "react";
import { Outlet, ScrollRestoration, useLocation } from "react-router-dom";
import { tokens } from "../../theme/tokens";
import { isActive, NAV } from "./nav";
import { Sidebar } from "./Sidebar";
import { TopBar } from "./TopBar";

/** Research area shell: dark sidebar with the technical views (D-073). */
export function ResearchShell() {
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  const current = NAV.find((n) => isActive(n.to, pathname));
  const title = current ? `${current.label} · Research` : "Research & Models";

  // Move focus to the page title on navigation (screen readers announce the new page).
  useEffect(() => {
    document.title = `${title} · Privacy Post-Check`;
    const h = document.getElementById("page-title");
    h?.focus({ preventScroll: true });
  }, [pathname, title]);

  const w = tokens.sidebarWidth;
  return (
    <Box sx={{ display: "flex", minHeight: "100vh" }}>
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <Box sx={{ width: { md: w }, flexShrink: 0, display: { xs: "none", md: "block" } }}>
        <Box sx={{ position: "fixed", width: w, top: 0, bottom: 0 }}>
          <Sidebar />
        </Box>
      </Box>
      <Drawer
        open={open}
        onClose={() => setOpen(false)}
        sx={{ display: { md: "none" }, "& .MuiDrawer-paper": { width: w, border: 0 } }}
      >
        <Sidebar onNavigate={() => setOpen(false)} />
      </Drawer>
      <Box sx={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column" }}>
        <TopBar onMenu={() => setOpen(true)} title={title} />
        <Box
          component="main"
          id="main"
          sx={{ p: { xs: 2, sm: 3 }, maxWidth: 1280, width: "100%", mx: "auto" }}
        >
          <Outlet />
          {/* new page → top (the report must open at its recommendation); back keeps the position */}
          <ScrollRestoration />
        </Box>
      </Box>
    </Box>
  );
}
