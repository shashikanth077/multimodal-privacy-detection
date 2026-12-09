import { createTheme, type PaletteMode } from "@mui/material/styles";
import { tokens } from "./tokens";

const font =
  'Inter, system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, "Noto Sans", sans-serif';

export function buildTheme(mode: PaletteMode) {
  const dark = mode === "dark";
  return createTheme({
    palette: {
      mode,
      primary: { main: dark ? "#7aa2ff" : "#2f5bd3" },
      secondary: { main: tokens.navy[700] },
      error: { main: dark ? tokens.risk.critical.dark : tokens.risk.critical.main },
      warning: { main: dark ? tokens.risk.medium.dark : tokens.risk.medium.main },
      success: { main: dark ? tokens.risk.low.dark : tokens.risk.low.main },
      info: { main: dark ? tokens.risk.info.dark : tokens.risk.info.main },
      background: { default: dark ? "#0d1220" : "#f5f7fb", paper: dark ? "#141b2d" : "#ffffff" },
      divider: dark ? "rgba(255,255,255,0.10)" : "#e4e8f0",
      text: { primary: dark ? "#e8ecf5" : "#101828", secondary: dark ? "#a3adc2" : "#475467" },
    },
    shape: { borderRadius: tokens.radius },
    typography: {
      fontFamily: font,
      h1: { fontSize: "1.6rem", fontWeight: 700, letterSpacing: "-0.01em" },
      h2: { fontSize: "1.25rem", fontWeight: 650 },
      h3: { fontSize: "1.05rem", fontWeight: 650 },
      subtitle2: { fontWeight: 600 },
      button: { textTransform: "none", fontWeight: 600 },
    },
    components: {
      MuiCard: {
        defaultProps: { variant: "outlined" },
        styleOverrides: { root: { borderRadius: tokens.radius + 2 } },
      },
      MuiButton: { defaultProps: { disableElevation: true } },
      MuiTableCell: { styleOverrides: { head: { fontWeight: 600 } } },
      MuiChip: { styleOverrides: { root: { fontWeight: 600 } } },
    },
  });
}
