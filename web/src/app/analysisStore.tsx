import { createContext, type ReactNode, useCallback, useContext, useMemo, useState } from "react";
import type { AnalyzeResponse } from "../types/api";

/**
 * The draft post and the latest check, held in memory only (never localStorage, never the
 * server): image and caption disappear on reload or when the user starts a new post.
 */
export interface AnalysisRun {
  response: AnalyzeResponse;
  demo: boolean; // true = fixed demonstration example, not a detector output
  imageUrl: string | null;
  caption: string;
  fileName: string;
  at: string;
}

export interface Draft {
  image: File | null;
  caption: string;
}

interface Ctx {
  run: AnalysisRun | null;
  setRun: (r: AnalysisRun | null) => void;
  draft: Draft;
  setDraft: (d: Draft) => void;
}
const AnalysisContext = createContext<Ctx | null>(null);
const EMPTY: Draft = { image: null, caption: "" };

export function AnalysisProvider({ children }: { children: ReactNode }) {
  const [run, setRunState] = useState<AnalysisRun | null>(null);
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const setRun = useCallback((r: AnalysisRun | null) => {
    setRunState((old) => {
      if (old?.imageUrl && old.imageUrl !== r?.imageUrl) URL.revokeObjectURL(old.imageUrl);
      return r;
    });
  }, []);
  const value = useMemo(() => ({ run, setRun, draft, setDraft }), [run, setRun, draft]);
  return <AnalysisContext.Provider value={value}>{children}</AnalysisContext.Provider>;
}

export function useAnalysisRun(): Ctx {
  const c = useContext(AnalysisContext);
  if (!c) throw new Error("useAnalysisRun outside AnalysisProvider");
  return c;
}
