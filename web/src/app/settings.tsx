import { createContext, type ReactNode, useCallback, useContext, useMemo, useState } from "react";
import { readStore, writeStore } from "../utils/storage";
import type { SettingsValues } from "../utils/validation";

const KEY = "ppc-settings-v1";
export const DEFAULT_SETTINGS: SettingsValues = {
  theme: "system",
  defaultVariant: "M4",
  policyOn: true,
  saveHistory: false, // opt-in (D-065)
  demoMode: false,
};

interface Ctx {
  settings: SettingsValues;
  update: (patch: Partial<SettingsValues>) => void;
  reset: () => void;
}
const SettingsContext = createContext<Ctx | null>(null);

export function SettingsProvider({ children, initial }: { children: ReactNode; initial?: SettingsValues }) {
  const [settings, setSettings] = useState<SettingsValues>(() => initial ?? readStore(KEY, DEFAULT_SETTINGS));
  const update = useCallback((patch: Partial<SettingsValues>) => {
    setSettings((s) => {
      const next = { ...s, ...patch };
      writeStore(KEY, next);
      return next;
    });
  }, []);
  const reset = useCallback(() => {
    writeStore(KEY, DEFAULT_SETTINGS);
    setSettings(DEFAULT_SETTINGS);
  }, []);
  const value = useMemo(() => ({ settings, update, reset }), [settings, update, reset]);
  return <SettingsContext.Provider value={value}>{children}</SettingsContext.Provider>;
}

export function useSettings(): Ctx {
  const c = useContext(SettingsContext);
  if (!c) throw new Error("useSettings outside SettingsProvider");
  return c;
}
