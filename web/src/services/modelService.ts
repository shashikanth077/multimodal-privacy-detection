import type { VersionInfo } from "../types/api";
import { apiClient } from "./apiClient";

export async function getVersion(): Promise<VersionInfo> {
  return (await apiClient.get<VersionInfo>("/version")).data;
}

export async function getHealth(): Promise<{ status: string }> {
  return (await apiClient.get<{ status: string }>("/health", { timeout: 90_000 })).data;
}
