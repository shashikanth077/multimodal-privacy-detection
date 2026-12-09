import type { DatasetsResponse, ResultsResponse } from "../types/api";
import { apiClient } from "./apiClient";

/** Committed results only; sections say `available: false` until a script has produced them. */
export async function getResults(): Promise<ResultsResponse> {
  return (await apiClient.get<ResultsResponse>("/results")).data;
}

export async function getDatasets(): Promise<DatasetsResponse> {
  return (await apiClient.get<DatasetsResponse>("/datasets")).data;
}
