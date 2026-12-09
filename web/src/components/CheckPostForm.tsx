import { useEffect, useId, useState } from "react";
import { MAX_CAPTION_CHARS, MAX_IMAGE_BYTES } from "../api/client";
import type { AnalyzeRequest, Variant } from "../api/types";
import { VARIANTS } from "../api/types";

const VARIANT_LABEL: Record<Variant, string> = {
  M1: "M1 · image only",
  M2: "M2 · caption only",
  M3: "M3 · late fusion",
  M4: "M4 · early fusion",
};
const ACCEPT = ["image/jpeg", "image/png", "image/webp"];

interface Props {
  busy: boolean;
  available: readonly Variant[];
  onSubmit: (req: AnalyzeRequest) => void;
  onImage: (url: string | null) => void;
}

export function CheckPostForm({ busy, available, onSubmit, onImage }: Props) {
  const [image, setImage] = useState<File | null>(null);
  const [caption, setCaption] = useState("");
  const [variant, setVariant] = useState<Variant>("M4");
  // Pick the best available detector once the API says which ones it serves.
  useEffect(() => {
    if (!available.includes(variant)) setVariant(available[available.length - 1] ?? "M4");
  }, [available, variant]);
  const [policyOn, setPolicyOn] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const ids = { img: useId(), cap: useId(), counter: useId(), err: useId() };

  useEffect(() => {
    if (!image) return onImage(null);
    const url = URL.createObjectURL(image); // local preview only
    onImage(url);
    return () => URL.revokeObjectURL(url);
  }, [image, onImage]);

  function pick(f: File | null) {
    setError(null);
    if (f && !ACCEPT.includes(f.type)) return setError("Please choose a JPEG, PNG or WebP image.");
    if (f && f.size > MAX_IMAGE_BYTES) return setError("The image is too large. Please use one under 5 MB.");
    setImage(f);
  }

  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!image) return setError("Please choose an image.");
    onSubmit({ image, caption, variant, policy_on: policyOn });
  }

  return (
    <form onSubmit={submit} noValidate className="space-y-4" aria-describedby={error ? ids.err : undefined}>
      <div>
        <label htmlFor={ids.img} className="block font-semibold">Image</label>
        <input id={ids.img} type="file" accept={ACCEPT.join(",")}
          onChange={(e) => pick(e.target.files?.[0] ?? null)}
          className="mt-1 block w-full text-sm file:mr-3 file:rounded-md file:border file:border-stone-300 file:bg-white file:px-3 file:py-1.5 dark:file:bg-stone-800" />
      </div>
      <div>
        <label htmlFor={ids.cap} className="block font-semibold">Caption</label>
        <textarea id={ids.cap} value={caption} maxLength={MAX_CAPTION_CHARS} rows={4}
          aria-describedby={ids.counter} onChange={(e) => setCaption(e.target.value)}
          className="mt-1 w-full rounded-md border border-stone-300 bg-white p-2 dark:border-stone-600 dark:bg-stone-800" />
        <div id={ids.counter} className="text-right text-xs text-stone-500">{caption.length} / {MAX_CAPTION_CHARS}</div>
      </div>
      <details className="rounded-md border border-stone-300 p-3 dark:border-stone-600">
        <summary className="cursor-pointer font-semibold">Research settings</summary>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          <label className="block text-sm">Detector
            <select value={variant} onChange={(e) => setVariant(e.target.value as Variant)}
              className="mt-1 block w-full rounded-md border border-stone-300 bg-white p-1.5 dark:border-stone-600 dark:bg-stone-800">
              {VARIANTS.map((v) => (
                <option key={v} value={v} disabled={!available.includes(v)}>
                  {VARIANT_LABEL[v]}{available.includes(v) ? "" : " (needs the thesis labels)"}
                </option>
              ))}
            </select>
          </label>
          <label className="flex items-center gap-2 text-sm sm:mt-6">
            <input type="checkbox" checked={policyOn} onChange={(e) => setPolicyOn(e.target.checked)} />
            Apply the written policy
          </label>
        </div>
      </details>
      {error && <p id={ids.err} role="alert" className="text-sm font-semibold text-red-700 dark:text-red-300">⚠ {error}</p>}
      <button type="submit" disabled={busy}
        className="rounded-md bg-blue-700 px-4 py-2 font-semibold text-white hover:bg-blue-800 disabled:opacity-60">
        {busy ? "Checking…" : "Check my post"}
      </button>
    </form>
  );
}
