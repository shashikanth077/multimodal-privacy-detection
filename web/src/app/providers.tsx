import { CssBaseline, ThemeProvider, useMediaQuery } from "@mui/material";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { type ReactNode, useMemo, useState } from "react";
import { buildTheme } from "../theme/theme";
import { AnalysisProvider } from "./analysisStore";
import { SettingsProvider, useSettings } from "./settings";
import type { SettingsValues } from "../utils/validation";

export function makeQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: 1, staleTime: 30_000, refetchOnWindowFocus: false },
      mutations: { retry: 0 },
    },
  });
}

function Themed({ children }: { children: ReactNode }) {
  const { settings } = useSettings();
  const prefersDark = useMediaQuery("(prefers-color-scheme: dark)");
  const mode = settings.theme === "system" ? (prefersDark ? "dark" : "light") : settings.theme;
  const theme = useMemo(() => buildTheme(mode), [mode]);
  return (
    <ThemeProvider theme={theme}>
      <CssBaseline />
      {children}
    </ThemeProvider>
  );
}

export function AppProviders({
  children,
  client,
  settings,
}: {
  children: ReactNode;
  client?: QueryClient;
  settings?: SettingsValues;
}) {
  const [qc] = useState(() => client ?? makeQueryClient());
  return (
    <QueryClientProvider client={qc}>
      <SettingsProvider initial={settings}>
        <AnalysisProvider>
          <Themed>{children}</Themed>
        </AnalysisProvider>
      </SettingsProvider>
    </QueryClientProvider>
  );
}
