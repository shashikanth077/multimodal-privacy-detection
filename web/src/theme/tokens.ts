/** Design tokens. Risk colours are never the only signal: every action also has an icon and a word. */
export const tokens = {
  navy: { 950: "#0b1426", 900: "#0f1b33", 800: "#16264a", 700: "#1f3463", 300: "#9fb0d3", 100: "#e3e9f6" },
  risk: {
    critical: { main: "#b42318", light: "#fef3f2", dark: "#f97066" }, // block
    high: { main: "#c4320a", light: "#fff4ed", dark: "#fb6514" }, // request review
    medium: { main: "#b54708", light: "#fffaeb", dark: "#fdb022" }, // warn / mask
    low: { main: "#067647", light: "#ecfdf3", dark: "#47cd89" }, // allow
    info: { main: "#175cd3", light: "#eff8ff", dark: "#53b1fd" },
  },
  radius: 10,
  sidebarWidth: 248,
} as const;
