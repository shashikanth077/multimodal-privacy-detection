import axios, { AxiosError } from "axios";
import { historyClientKey } from "../utils/clientId";

/** Base URL of the FastAPI service (VITE_API_BASE_URL). Never holds secrets: the API has none. */
export const API_BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";
export const MAX_IMAGE_BYTES = 5 * 1024 * 1024;
export const MAX_CAPTION_CHARS = 2200;
export const ACCEPTED_IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"] as const;

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public body?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

const FRIENDLY: Record<number, string> = {
  400: "The request was not accepted. Please reload the page and try again.",
  404: "This item was not found. It may have been deleted or expired.",
  409: "This detector is not available yet: it needs the thesis labels. Please choose another one.",
  411: "The upload could not be sent. Please try again.",
  413: "The image is too large. Please use an image under 5 MB.",
  415: "This file type is not supported. Please use a JPEG, PNG or WebP image.",
  422: "Something in the request is not valid. Please check the inputs.",
  503: "This feature is switched off on the server.",
};

export function toApiError(e: unknown): ApiError {
  if (e instanceof ApiError) return e;
  const ax = e as AxiosError<{ detail?: unknown }>;
  if (ax?.isAxiosError) {
    if (!ax.response) {
      return new ApiError(
        0,
        "The checking service cannot be reached. It may be starting up — try again in a few seconds.",
      );
    }
    const { status, data } = ax.response;
    const detail = typeof data?.detail === "string" && status === 409 ? data.detail : undefined;
    return new ApiError(status, detail ?? FRIENDLY[status] ?? `The request failed (error ${status}).`, data);
  }
  return new ApiError(-1, "Unexpected error.");
}

export const apiClient = axios.create({ baseURL: API_BASE_URL, timeout: 120_000 });

// The random per-browser history key (D-065) goes only to the history endpoints and /analyze.
apiClient.interceptors.request.use((config) => {
  const url = config.url ?? "";
  if (url.startsWith("/history") || url.startsWith("/analyze")) {
    const key = historyClientKey();
    if (key) config.headers.set("X-PPC-Client", key);
  }
  return config;
});

apiClient.interceptors.response.use(
  (r) => r,
  (e) => Promise.reject(toApiError(e)),
);
