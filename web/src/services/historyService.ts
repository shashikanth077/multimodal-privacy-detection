import type { HistoryItem, HistoryPage, HistoryQuery } from "../types/api";
import { apiClient } from "./apiClient";

export async function listHistory(q: HistoryQuery): Promise<HistoryPage> {
  const params = Object.fromEntries(Object.entries(q).filter(([, v]) => v !== "" && v !== undefined));
  return (await apiClient.get<HistoryPage>("/history", { params })).data;
}

export async function getHistoryItem(id: string): Promise<HistoryItem> {
  return (await apiClient.get<HistoryItem>(`/history/${encodeURIComponent(id)}`)).data;
}

export async function deleteHistoryItem(id: string): Promise<void> {
  await apiClient.delete(`/history/${encodeURIComponent(id)}`);
}

export async function clearHistory(): Promise<number> {
  return (await apiClient.delete<{ deleted: number }>("/history")).data.deleted;
}
