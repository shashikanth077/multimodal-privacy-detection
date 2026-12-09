import type { AnalyzeRequest, AnalyzeResponse } from "../types/api";
import { apiClient } from "./apiClient";

/** POST /analyze. The image and caption go to the API in memory and are never stored (D-007). */
export async function analyzePost(req: AnalyzeRequest, signal?: AbortSignal): Promise<AnalyzeResponse> {
  const body = new FormData();
  body.append("image", req.image);
  body.append("caption", req.caption);
  body.append("variant", req.variant);
  body.append("policy_on", String(req.policy_on));
  body.append("save_history", String(req.save_history));
  if (req.compare) body.append("compare", "true");
  const r = await apiClient.post<AnalyzeResponse>("/analyze", body, { signal });
  return r.data;
}
