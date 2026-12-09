import { useCallback, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ApiError, analyze, getVersion } from "./api/client";
import type { AnalyzeRequest } from "./api/types";
import { VARIANTS } from "./api/types";
import { CheckPostForm } from "./components/CheckPostForm";
import { ResultView } from "./components/ResultView";

export function App() {
  const [imageUrl, setImageUrl] = useState<string | null>(null);
  const [sentCaption, setSentCaption] = useState("");
  const check = useMutation({ mutationFn: (req: AnalyzeRequest) => analyze(req) });
  // Which detectors the API serves (all four on the mock; only M1 for the interim model).
  const version = useQuery({ queryKey: ["version"], queryFn: getVersion, retry: 1, staleTime: Infinity });
  const available = version.data?.variants ?? VARIANTS;
  const onImage = useCallback((u: string | null) => setImageUrl(u), []);

  return (
    <main className="mx-auto max-w-3xl px-4 py-8">
      <p role="note" className="mb-4 rounded-md bg-amber-100 px-3 py-2 text-sm text-amber-950">
        Research prototype for a master thesis — not a finished product. Your image is checked in
        memory and is never stored.
      </p>
      <h1 className="mb-1 text-3xl font-bold">Privacy Post-Check</h1>
      <p className="mb-6 text-stone-600 dark:text-stone-300">
        Check an image and its caption before you post them. You will see what might be private,
        why, and where it was found.
      </p>
      <div className="grid gap-8 md:grid-cols-2">
        <CheckPostForm busy={check.isPending} available={available} onImage={onImage}
          onSubmit={(req) => { setSentCaption(req.caption); check.mutate(req); }} />
        <div aria-live="polite">
          {check.isError && (
            <p role="alert" className="rounded-md border-l-8 border-red-600 bg-red-50 p-3 text-red-900">
              ⚠ {check.error instanceof ApiError ? check.error.message : "The check failed."}
            </p>
          )}
          {check.data && <ResultView result={check.data} caption={sentCaption} imageUrl={imageUrl} />}
        </div>
      </div>
    </main>
  );
}
