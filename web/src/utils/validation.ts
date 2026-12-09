import { z } from "zod";
import { ACCEPTED_IMAGE_TYPES, MAX_CAPTION_CHARS, MAX_IMAGE_BYTES } from "../services/apiClient";
import { VARIANTS } from "../types/api";

/** Same limits as the API (src/ppc/api/upload.py); the API checks again on its side. */
export function imageProblem(file: File | null | undefined): string | null {
  if (!file) return "Please choose an image.";
  if (!(ACCEPTED_IMAGE_TYPES as readonly string[]).includes(file.type))
    return "This file type is not supported. Please use a JPEG, PNG or WebP image.";
  if (file.size === 0) return "This file is empty.";
  if (file.size > MAX_IMAGE_BYTES) return "The image is too large. Please use an image under 5 MB.";
  return null;
}

export const analysisSchema = z.object({
  image: z
    .custom<File | null>((v) => v === null || v instanceof File)
    .superRefine((f, ctx) => {
      const p = imageProblem(f);
      if (p) ctx.addIssue({ code: z.ZodIssueCode.custom, message: p });
    }),
  caption: z.string().max(MAX_CAPTION_CHARS, `The caption must be at most ${MAX_CAPTION_CHARS} characters.`),
  variant: z.enum(VARIANTS as unknown as [string, ...string[]]),
  policy_on: z.boolean(),
  save_history: z.boolean(),
});

export type AnalysisFormValues = z.infer<typeof analysisSchema>;

export const settingsSchema = z.object({
  theme: z.enum(["system", "light", "dark"]),
  defaultVariant: z.enum(VARIANTS as unknown as [string, ...string[]]),
  policyOn: z.boolean(),
  saveHistory: z.boolean(),
  demoMode: z.boolean(),
});

export type SettingsValues = z.infer<typeof settingsSchema>;
