import { createContext, type ReactNode, useCallback, useContext, useMemo, useState } from "react";
import type { AnalyzeResponse } from "../types/api";

/**
 * The latest analysis, held in memory only (never localStorage, never the server): the image
 * preview URL and caption disappear on reload or when "Clear" is pressed.
 */
export interface AnalysisRun {
  response: AnalyzeResponse;
  demo: boolean; // true = fixed demonstration example, not a detector output
  imageUrl: string | null;
  caption: string;
  fileName: string;
  at: string;
}

interface Ctx {
  run: AnalysisRun | null;
  setRun: (r: AnalysisRun | null) => void;
}
const AnalysisContext = createContext<Ctx | null>(null);

export function AnalysisProvider({ children }: { children: ReactNode }) {
  const [run, setRunState] = useState<AnalysisRun | null>(null);
  const setRun = useCallback((r: AnalysisRun | null) => {
    setRunState((old) => {
      if (old?.imageUrl && old.imageUrl !== r?.imageUrl) URL.revokeObjectURL(old.imageUrl);
      return r;
    });
  }, []);
  const value = useMemo(() => ({ run, setRun }), [run, setRun]);
  return <AnalysisContext.Provider value={value}>{children}</AnalysisContext.Provider>;
}

export function useAnalysisRun(): Ctx {
  const c = useContext(AnalysisContext);
  if (!c) throw new Error("useAnalysisRun outside AnalysisProvider");
  return c;
}
