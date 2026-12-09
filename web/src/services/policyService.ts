import type { Policy, SimulateRequest, SimulateResponse } from "../types/api";
import { apiClient } from "./apiClient";

export async function getPolicy(): Promise<Policy> {
  return (await apiClient.get<Policy>("/policy")).data;
}

/** Sandbox: the real engine on a draft copy of the policy. Nothing is stored or deployed. */
export async function simulatePolicy(req: SimulateRequest): Promise<SimulateResponse> {
  return (await apiClient.post<SimulateResponse>("/policy/simulate", req)).data;
}
