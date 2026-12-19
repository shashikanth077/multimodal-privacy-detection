import { alpha, createTheme, type PaletteMode } from "@mui/material/styles";
import { tokens } from "./tokens";

const font =
  'Inter, system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, "Noto Sans", sans-serif';

export function buildTheme(mode: PaletteMode) {
  const dark = mode === "dark";
  const primary = dark ? "#8aa8ff" : "#3456d1";
  const divider = dark ? "rgba(255,255,255,0.09)" : "#e6e9f1";
  const paper = dark ? "#131a2b" : "#ffffff";
  return createTheme({
    palette: {
      mode,
      primary: { main: primary },
      secondary: { main: tokens.navy[700] },
      error: { main: dark ? tokens.risk.critical.dark : tokens.risk.critical.main },
      warning: { main: dark ? tokens.risk.medium.dark : tokens.risk.medium.main },
      success: { main: dark ? tokens.risk.low.dark : tokens.risk.low.main },
      info: { main: dark ? tokens.risk.info.dark : tokens.risk.info.main },
      background: { default: dark ? "#0b1020" : "#f6f7fb", paper },
      divider,
      text: { primary: dark ? "#e8ecf5" : "#0f172a", secondary: dark ? "#a3adc2" : "#4b5567" },
    },
    shape: { borderRadius: tokens.radius },
    typography: {
      fontFamily: font,
      h1: { fontSize: "1.85rem", fontWeight: 750, letterSpacing: "-0.02em", lineHeight: 1.15 },
      h2: { fontSize: "1.2rem", fontWeight: 700, letterSpacing: "-0.01em" },
      h3: { fontSize: "1.05rem", fontWeight: 650 },
      subtitle2: { fontWeight: 600 },
      overline: { fontWeight: 700, letterSpacing: "0.08em", lineHeight: 1.6 },
      button: { textTransform: "none", fontWeight: 600 },
    },
    components: {
      MuiCssBaseline: { styleOverrides: { body: { backgroundColor: dark ? "#0b1020" : "#f6f7fb" } } },
      MuiCard: {
        defaultProps: { variant: "outlined" },
        styleOverrides: {
          root: {
            borderRadius: tokens.radius + 6,
            borderColor: divider,
            boxShadow: dark ? "none" : "0 1px 2px rgba(15,23,42,0.04), 0 8px 24px -12px rgba(15,23,42,0.10)",
          },
        },
      },
      MuiCardContent: {
        styleOverrides: { root: { padding: 20, "&:last-child": { paddingBottom: 20 } } },
      },
      MuiButton: {
        defaultProps: { disableElevation: true },
        styleOverrides: {
          root: { borderRadius: 10 },
          sizeLarge: { padding: "10px 22px", fontSize: "1rem" },
          containedPrimary: {
            boxShadow: dark
              ? "none"
              : `0 1px 2px rgba(15,23,42,0.08), 0 6px 16px -6px ${alpha(primary, 0.55)}`,
            "&:hover": { boxShadow: dark ? "none" : `0 8px 20px -6px ${alpha(primary, 0.6)}` },
          },
        },
      },
      MuiOutlinedInput: {
        styleOverrides: {
          root: { borderRadius: 12, backgroundColor: paper },
          notchedOutline: { borderColor: dark ? "rgba(255,255,255,0.16)" : "#d5dae5" },
        },
      },
      MuiTableCell: {
        styleOverrides: {
          root: { borderColor: divider },
          head: {
            fontWeight: 650,
            fontSize: "0.75rem",
            letterSpacing: "0.04em",
            textTransform: "uppercase",
            color: dark ? "#a3adc2" : "#4b5567",
          },
        },
      },
      MuiTableRow: {
        styleOverrides: {
          root: { "&.MuiTableRow-hover:hover, tbody &:hover": { backgroundColor: alpha(primary, 0.04) } },
        },
      },
      MuiChip: { styleOverrides: { root: { fontWeight: 600, borderRadius: 8 } } },
      MuiAlert: { styleOverrides: { root: { borderRadius: 12 } } },
      MuiTooltip: { styleOverrides: { tooltip: { fontSize: "0.8rem", borderRadius: 8 } } },
    },
  });
}
