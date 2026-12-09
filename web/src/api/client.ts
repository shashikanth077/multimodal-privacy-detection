import type { AnalyzeRequest, AnalyzeResponse, Policy, VersionInfo } from "./types";

export const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";
export const MAX_IMAGE_BYTES = 5 * 1024 * 1024;
export const MAX_CAPTION_CHARS = 2200;

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

const FRIENDLY: Record<number, string> = {
  409: "This detector is not available yet: it needs the thesis labels. Please choose another one.",
  411: "The upload could not be sent. Please try again.",
  413: "The image is too large. Please use an image under 5 MB.",
  415: "This file type is not supported. Please use a JPEG, PNG or WebP image.",
  422: "Something in the form is not valid. Please check the image and the caption.",
};

export async function getVersion(): Promise<VersionInfo> {
  const r = await fetch(`${API_URL}/version`);
  if (!r.ok) throw new ApiError(r.status, "version unavailable");
  return (await r.json()) as VersionInfo;
}

export async function getPolicy(): Promise<Policy> {
  const r = await fetch(`${API_URL}/policy`);
  if (!r.ok) throw new ApiError(r.status, "The policy could not be loaded.");
  return (await r.json()) as Policy;
}

export async function analyze(req: AnalyzeRequest, signal?: AbortSignal): Promise<AnalyzeResponse> {
  const body = new FormData();
  body.append("image", req.image);
  body.append("caption", req.caption);
  body.append("variant", req.variant);
  body.append("policy_on", String(req.policy_on));
  let r: Response;
  try {
    r = await fetch(`${API_URL}/analyze`, { method: "POST", body, signal });
  } catch {
    throw new ApiError(0, "The checking service cannot be reached. It may be starting up — try again in a few seconds.");
  }
  if (!r.ok) throw new ApiError(r.status, FRIENDLY[r.status] ?? `The check failed (error ${r.status}).`);
  return (await r.json()) as AnalyzeResponse;
}
